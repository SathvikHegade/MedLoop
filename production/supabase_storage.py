"""Private immutable document archives. Database transactions never span HTTP calls."""

import hashlib
import os
import re
from pathlib import Path
from uuid import uuid4

import httpx

from db import connect
from settings import training

MAX_OBJECT_BYTES = 32 * 1024 * 1024


class ArchiveError(Exception):
    """A static error suitable for the existing redacted worker boundary."""


def object_key(tenant, patient, version, payload, rendition):
    if not tenant or patient <= 0 or version <= 0 or rendition not in ("original", "preview"):
        raise ValueError("Invalid document reference")
    scope = hashlib.sha256(tenant.encode()).hexdigest()
    document = hashlib.sha256(f"{patient}/{version}".encode()).hexdigest()
    checksum = hashlib.sha256(payload).hexdigest()
    return f"{scope}/{document}/{checksum}.{rendition}"


class SupabaseArchive:
    def __init__(self, origin, bucket, secret, transport=None):
        if not re.fullmatch(r"https://[a-z0-9]{20}\.supabase\.co", origin):
            raise ValueError("Use the configured Supabase project HTTPS origin")
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{2,62}", bucket):
            raise ValueError("Invalid private document bucket")
        if not secret.startswith("sb_secret_") or any(ch.isspace() for ch in secret):
            raise ValueError("Use a managed Supabase backend secret key")
        self.origin = origin
        self.bucket = bucket
        self.secret = secret
        self.transport = transport

    @classmethod
    def configured(cls):
        secret = Path(os.environ["SUPABASE_STORAGE_KEY_FILE"]).read_text().strip()
        return cls(os.environ["SUPABASE_URL"], os.environ["SUPABASE_STORAGE_BUCKET"], secret)

    def client(self):
        return httpx.Client(
            base_url=self.origin + "/storage/v1/",
            headers={"apikey": self.secret},
            timeout=10,
            follow_redirects=False,
            trust_env=False,
            transport=self.transport,
        )

    def preflight(self):
        try:
            with self.client() as client:
                response = client.get("bucket/" + self.bucket)
                if response.status_code != 200:
                    raise ArchiveError("Private bucket unavailable")
                bucket = response.json()
                if (
                    not isinstance(bucket, dict)
                    or bucket.get("id") != self.bucket
                    or bucket.get("public") is not False
                ):
                    raise ArchiveError("A private bucket is required")
        except (httpx.HTTPError, ValueError, TypeError):
            raise ArchiveError("Private bucket check failed") from None

    def put_verified(self, key, payload, content_type):
        if not re.fullmatch(r"[a-f0-9]{64}/[a-f0-9]{64}/[a-f0-9]{64}\.(original|preview)", key):
            raise ValueError("Invalid immutable document key")
        if not 0 < len(payload) <= MAX_OBJECT_BYTES:
            raise ValueError("Invalid archive object size")
        suffix = key.rsplit("/", 1)[1].split(".")[0]
        if hashlib.sha256(payload).hexdigest() != suffix:
            raise ValueError("Document key checksum mismatch")
        path = "object/" + self.bucket + "/" + key
        try:
            with self.client() as client:
                response = client.post(
                    path,
                    content=payload,
                    headers={"Content-Type": content_type, "x-upsert": "false"},
                )
                # A lost response or a prior attempt may have created this exact immutable object.
                if response.status_code not in (200, 201, 400, 409):
                    raise ArchiveError("Archive submission failed")
                if response.status_code == 400:
                    refusal = response.json()
                    if not isinstance(refusal, dict) or str(refusal.get("statusCode")) != "409":
                        raise ArchiveError("Archive submission refused")
                checksum = hashlib.sha256()
                size = 0
                with client.stream(
                    "GET", "object/authenticated/" + self.bucket + "/" + key
                ) as saved:
                    if saved.status_code != 200:
                        raise ArchiveError("Archive verification failed")
                    for block in saved.iter_bytes():
                        size += len(block)
                        if size > MAX_OBJECT_BYTES:
                            raise ArchiveError("Archive size mismatch")
                        checksum.update(block)
                if size != len(payload) or checksum.hexdigest() != suffix:
                    raise ArchiveError("Archive checksum mismatch")
        except (httpx.HTTPError, ValueError, TypeError):
            raise ArchiveError("Private archive unavailable") from None


def enqueue_existing(limit=25):
    """Bounded catch-up for earlier versions. This changes no document bytes."""
    if type(limit) is not int or not 1 <= limit <= 100:
        raise ValueError("Invalid archive reconciliation limit")
    with connect() as connection:
        return len(
            connection.execute(
                """insert into document_archive_jobs(tenant,patient,version)
            select p.tenant,d.patient,d.version from documents d join patients p on p.id=d.patient
            where not exists(select 1 from document_archive_jobs j
                where (j.patient,j.version)=(d.patient,d.version))
            order by d.patient,d.version limit %s on conflict do nothing returning patient""",
                (limit,),
            ).fetchall()
        )


def claim():
    lease = uuid4()
    with connect() as connection:
        connection.execute(
            """update document_archive_jobs set state=case when attempts<5 then 'retry' else 'failed' end,
            lease=null,lease_until=null,due=now() where state='leased' and lease_until<now()"""
        )
        job = connection.execute(
            """update document_archive_jobs set state='leased',lease=%s,
            lease_until=now()+interval '5 minutes',attempts=attempts+1
            where (patient,version)=(select patient,version from document_archive_jobs
                where state in ('queued','retry') and due<=now() and attempts<5
                order by due,patient,version limit 1 for update skip locked)
            returning tenant,patient,version,attempts""",
            (lease,),
        ).fetchone()
        if not job:
            return None
        document = connection.execute(
            """select d.image,d.original,d.source_hash from documents d
            join patients p on p.id=d.patient where p.tenant=%s and d.patient=%s and d.version=%s""",
            (job["tenant"], job["patient"], job["version"]),
        ).fetchone()
        return dict(
            job,
            lease=lease,
            image=bytes(document["image"]),
            original=bytes(document["original"] or document["image"]),
            source_hash=document["source_hash"],
        )


def archive_pending(store=None, limit=5):
    """Call after the worker transaction. Default configuration performs no HTTP requests."""
    if os.getenv("DOCUMENT_ARCHIVE", "off") != "supabase" or training():
        return
    if type(limit) is not int or not 1 <= limit <= 25:
        raise ValueError("Invalid archive batch size")
    archive = store or SupabaseArchive.configured()
    archive.preflight()
    enqueue_existing()
    for _ in range(limit):
        job = claim()
        if not job:
            return
        original_hash = hashlib.sha256(job["original"]).hexdigest()
        preview_hash = hashlib.sha256(job["image"]).hexdigest()
        original_key = object_key(
            job["tenant"], job["patient"], job["version"], job["original"], "original"
        )
        preview_key = object_key(
            job["tenant"], job["patient"], job["version"], job["image"], "preview"
        )
        try:
            if job["source_hash"] and job["source_hash"] != original_hash:
                raise ArchiveError("Original document checksum mismatch")
            archive.put_verified(original_key, job["original"], "application/octet-stream")
            archive.put_verified(preview_key, job["image"], "image/png")
        except ArchiveError:
            with connect() as connection:
                connection.execute(
                    """update document_archive_jobs set state=case when attempts>=5 then 'failed' else 'retry' end,
                    due=now()+interval '30 seconds'*power(2,attempts),lease=null,lease_until=null
                    where patient=%s and version=%s and lease=%s and state='leased'""",
                    (job["patient"], job["version"], job["lease"]),
                )
            continue
        with connect() as connection:
            connection.execute(
                """update document_archive_jobs set state='complete',completed=now(),
                original_key=%s,preview_key=%s,original_hash=%s,preview_hash=%s,lease=null,lease_until=null
                where patient=%s and version=%s and lease=%s and state='leased'""",
                (
                    original_key,
                    preview_key,
                    original_hash,
                    preview_hash,
                    job["patient"],
                    job["version"],
                    job["lease"],
                ),
            )
