"""Evidence ingestion: validate, hash (SHA-256, FIPS 180-4) and preserve originals.

The original bytes are written once, never modified, and stored under a random
name (the user-supplied name is kept only as metadata), so a crafted file name can
never choose where data lands (SR7, SR8).
"""
from __future__ import annotations

import codecs
import hashlib
import os
import re
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

CHUNK = 1024 * 1024

ALLOWED_TYPES: dict[str, set[str]] = {
    ".csv": {"text/csv", "application/csv", "application/vnd.ms-excel", "text/plain"},
    ".json": {"application/json", "text/json", "text/plain"},
    ".jpg": {"image/jpeg", "image/jpg"},
    ".jpeg": {"image/jpeg", "image/jpg"},
}


class UploadRejected(Exception):
    def __init__(self, status_code: int, message: str):
        super().__init__(message)
        self.status_code = status_code
        self.message = message


@dataclass(frozen=True)
class Ingested:
    storage_uri: str
    sha256: str
    size: int
    display_name: str


def display_name(raw: str | None) -> str:
    """Metadata-only file name: basename, no control characters, bounded length."""
    name = os.path.basename((raw or "").replace("\\", "/"))
    name = re.sub(r"[\x00-\x1f\x7f]", "", name).strip()
    return name[:255] or "unnamed"


def _sniff(ext: str, head: bytes) -> None:
    """Cheap content check so a mislabeled or corrupted file is refused early."""
    if ext in {".jpg", ".jpeg"}:
        if not head.startswith(b"\xff\xd8\xff"):
            raise UploadRejected(400, "File content is not a valid JPG image")
        return
    if b"\x00" in head:
        raise UploadRejected(400, "File content is not valid text")
    decoder = codecs.getincrementaldecoder("utf-8")()
    try:
        text = decoder.decode(head, final=False)
    except UnicodeDecodeError:
        raise UploadRejected(400, "File must be UTF-8 text")
    if ext == ".json":
        stripped = text.lstrip("﻿").lstrip()
        if not stripped or stripped[0] not in "{[":
            raise UploadRejected(400, "File content is not valid JSON")


def ingest(
    fileobj: BinaryIO,
    filename: str | None,
    content_type: str | None,
    evidence_dir: Path,
    case_id: int,
    max_bytes: int,
) -> Ingested:
    name = display_name(filename)
    ext = Path(name).suffix.lower()
    if ext not in ALLOWED_TYPES:
        raise UploadRejected(400, "Unsupported file type. Allowed: CSV, JSON, JPG")
    mime = (content_type or "").split(";")[0].strip().lower()
    if mime and mime not in ALLOWED_TYPES[ext]:
        raise UploadRejected(400, "File type does not match its extension")

    incoming = evidence_dir / ".incoming"
    incoming.mkdir(parents=True, exist_ok=True)
    tmp_path = incoming / f"{uuid.uuid4().hex}.part"

    digest = hashlib.sha256()
    size = 0
    try:
        with open(tmp_path, "wb") as out:
            first = True
            while True:
                chunk = fileobj.read(CHUNK)
                if not chunk:
                    break
                if first:
                    _sniff(ext, chunk[:8192])
                    first = False
                size += len(chunk)
                if size > max_bytes:
                    raise UploadRejected(413, "File exceeds the size limit")
                digest.update(chunk)
                out.write(chunk)
        if size == 0:
            raise UploadRejected(400, "File is empty")

        case_dir = evidence_dir / str(case_id)
        case_dir.mkdir(parents=True, exist_ok=True)
        final_name = f"{uuid.uuid4().hex}{ext}"
        os.replace(tmp_path, case_dir / final_name)
        os.chmod(case_dir / final_name, 0o440)  # preserved original: read-only
    except BaseException:
        tmp_path.unlink(missing_ok=True)
        raise
    return Ingested(f"{case_id}/{final_name}", digest.hexdigest(), size, name)


def resolve(evidence_dir: Path, storage_uri: str) -> Path:
    """Map a stored URI to a path, refusing anything outside the evidence directory."""
    root = evidence_dir.resolve()
    path = (root / storage_uri).resolve()
    if root != path and root not in path.parents:
        raise ValueError("storage path escapes the evidence directory")
    return path


def sha256_of(path: Path) -> str | None:
    """Re-hash a stored file; None if it is missing."""
    try:
        digest = hashlib.sha256()
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(CHUNK), b""):
                digest.update(chunk)
        return digest.hexdigest()
    except FileNotFoundError:
        return None
