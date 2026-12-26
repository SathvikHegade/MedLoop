"""Private archive contracts use synthetic bytes and an in-memory HTTP provider."""

import hashlib

import httpx
import pytest

import supabase_storage as storage
from db import connect
from private_docs import PostgresDocuments
from seed import sample
from test_lifecycle import case as case

ORIGIN = "https://abcdefghijklmnopqrst.supabase.co"
BUCKET = "medloop-prescriptions"
KEY = "sb_secret_fictional_server_key"


def test_archive_keys_are_opaque_and_versioned():
    data = b"synthetic-document"
    key = storage.object_key("Fictional Clinic", 23, 1, data, "original")
    assert "Fictional" not in key and "/23/" not in key
    assert key.endswith(hashlib.sha256(data).hexdigest() + ".original")
    assert key != storage.object_key("Another Clinic", 23, 1, data, "original")
    assert key != storage.object_key("Fictional Clinic", 23, 2, data, "original")
    with pytest.raises(ValueError):
        storage.object_key("Fictional Clinic", 23, 0, data, "original")


@pytest.mark.parametrize("public", [True, None])
def test_archive_refuses_nonprivate_bucket(public):
    def provider(request):
        assert request.method == "GET"
        return httpx.Response(200, json={"id": BUCKET, "public": public})

    archive = storage.SupabaseArchive(ORIGIN, BUCKET, KEY, httpx.MockTransport(provider))
    with pytest.raises(storage.ArchiveError):
        archive.preflight()


def test_archive_upload_is_immutable_and_checksum_verified():
    objects = {}
    uploads = []

    def provider(request):
        assert request.headers["apikey"] == KEY
        assert "authorization" not in request.headers
        assert "/public/" not in request.url.path
        if request.url.path == "/storage/v1/bucket/" + BUCKET:
            return httpx.Response(200, json={"id": BUCKET, "public": False})
        if request.method == "POST":
            assert request.headers["x-upsert"] == "false"
            uploads.append(request.url.path)
            if request.url.path in objects:
                return httpx.Response(400, json={"statusCode": "409"})
            objects[request.url.path] = request.content
            return httpx.Response(201, json={})
        return httpx.Response(200, content=objects[request.url.path.replace("/authenticated", "")])

    archive = storage.SupabaseArchive(ORIGIN, BUCKET, KEY, httpx.MockTransport(provider))
    data = b"synthetic-original"
    key = storage.object_key("Fictional", 1, 1, data, "original")
    archive.preflight()
    archive.put_verified(key, data, "application/octet-stream")
    archive.put_verified(key, data, "application/octet-stream")
    assert len(objects) == 1 and len(uploads) == 2
    objects[next(iter(objects))] = b"wrong-object"
    with pytest.raises(storage.ArchiveError):
        archive.put_verified(key, data, "application/octet-stream")


def test_archive_redirect_and_wrong_key_never_download():
    calls = []

    def provider(request):
        calls.append(request.method)
        return httpx.Response(302, headers={"location": "https://another.example.test"})

    archive = storage.SupabaseArchive(ORIGIN, BUCKET, KEY, httpx.MockTransport(provider))
    data = b"synthetic-original"
    key = storage.object_key("Fictional", 1, 1, data, "original")
    with pytest.raises(storage.ArchiveError):
        archive.put_verified(key, data, "application/octet-stream")
    assert calls == ["POST"]
    with pytest.raises(ValueError):
        archive.put_verified(key, b"wrong", "application/octet-stream")
    assert calls == ["POST"]


def test_archive_save_and_worker_recover_without_open_transaction(case, monkeypatch):
    patient = case.new()
    with connect() as connection:
        before = connection.execute(
            "select image from documents where patient=%s", (patient.p,)
        ).fetchone()["image"]
        assert (
            connection.execute(
                "select state from document_archive_jobs where patient=%s", (patient.p,)
            ).fetchone()["state"]
            == "queued"
        )
    monkeypatch.setenv("DOCUMENT_ARCHIVE", "supabase")
    monkeypatch.setattr(storage, "training", lambda: False)

    class Provider:
        def preflight(self):
            pass

        def put_verified(self, key, data, content_type):
            with connect() as connection:
                # HTTP starts only after the claim transaction committed.
                assert (
                    connection.execute(
                        "select state from document_archive_jobs where patient=%s", (patient.p,)
                    ).fetchone()["state"]
                    == "leased"
                )

    # Select this fixture ahead of the historical seeded documents.
    with connect() as connection:
        connection.execute("update document_archive_jobs set due=now()+interval '1 day'")
        connection.execute(
            "update document_archive_jobs set due=now() where patient=%s", (patient.p,)
        )
    storage.archive_pending(Provider(), limit=1)
    with connect() as connection:
        row = connection.execute(
            "select state,attempts,original_hash,preview_hash from document_archive_jobs where patient=%s",
            (patient.p,),
        ).fetchone()
        assert row["state"] == "complete" and row["attempts"] == 1
        assert row["preview_hash"] == hashlib.sha256(bytes(before)).hexdigest()
        assert PostgresDocuments().preview(connection, patient.p, 1) == bytes(before)


def test_document_archive_job_rolls_back_with_original(case):
    patient = case.new()
    with connect() as connection:
        with connection.transaction(force_rollback=True):
            PostgresDocuments().save(connection, patient.p, 2, case.tenant, (sample(), "test"))
            assert connection.execute(
                "select 1 from document_archive_jobs where patient=%s and version=2", (patient.p,)
            ).fetchone()
        assert not connection.execute(
            "select 1 from documents where patient=%s and version=2", (patient.p,)
        ).fetchone()
        assert not connection.execute(
            "select 1 from document_archive_jobs where patient=%s and version=2", (patient.p,)
        ).fetchone()


def test_document_archive_retry_reuses_immutable_keys(case, monkeypatch):
    patient = case.new()
    monkeypatch.setenv("DOCUMENT_ARCHIVE", "supabase")
    monkeypatch.setattr(storage, "training", lambda: False)
    calls = []

    class Provider:
        failed = False

        def preflight(self):
            pass

        def put_verified(self, key, data, content_type):
            calls.append(key)
            if not self.failed:
                self.failed = True
                raise storage.ArchiveError("Synthetic response lost")

    archive = Provider()
    with connect() as connection:
        connection.execute("update document_archive_jobs set due=now()+interval '1 day'")
        connection.execute(
            "update document_archive_jobs set due=now() where patient=%s", (patient.p,)
        )
    storage.archive_pending(archive, limit=1)
    with connect() as connection:
        assert connection.execute(
            "select state,attempts,lease from document_archive_jobs where patient=%s", (patient.p,)
        ).fetchone() == {"state": "retry", "attempts": 1, "lease": None}
        connection.execute(
            "update document_archive_jobs set due=now() where patient=%s", (patient.p,)
        )
    storage.archive_pending(archive, limit=1)
    assert calls[0] == calls[1]
    with connect() as connection:
        assert connection.execute(
            "select state,attempts from document_archive_jobs where patient=%s", (patient.p,)
        ).fetchone() == {"state": "complete", "attempts": 2}
