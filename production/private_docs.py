"""Keep originals and display renditions inside the same private DB transaction."""

import hashlib
import io
from typing import Protocol

from PIL import Image


class Store(Protocol):
    def save(self, c, p, v, t, doc): ...
    def preview(self, c, p, v): ...


class PostgresDocuments:
    def save(self, c, p, v, t, doc):
        clean, text, *source = doc
        raw = source[0] if source else clean
        c.execute(
            """insert into documents(patient,version,image,extracted,original,source_hash,thread)
            values(%s,%s,%s,%s,%s,%s,%s)""",
            (p, v, clean, text, raw, hashlib.sha256(raw).hexdigest(), f"rx/{t}/{p}/{v}"),
        )
        c.execute(
            "insert into document_archive_jobs(tenant,patient,version) values(%s,%s,%s)",
            (t, p, v),
        )

    def preview(self, c, p, v):
        doc = c.execute(
            "select image from documents where patient=%s and version=%s", (p, v)
        ).fetchone()
        return bytes(doc["image"]) if doc else None


documents: Store = PostgresDocuments()


def render(data):
    # Run decoding in a disposable subprocess. Keep metadata off the display copy.
    with Image.open(io.BytesIO(data), formats=["PNG", "JPEG"]) as image:
        if image.width * image.height > 8_000_000 or getattr(image, "n_frames", 1) > 1:
            raise ValueError("Invalid dimensions")
        clean = image.convert("RGB")
        clean.info.clear()
        clean.save(__import__("sys").stdout.buffer, format="PNG")


if __name__ == "__main__":
    import sys

    render(sys.stdin.buffer.read(4000001))
