"""Notes, photos and documents the user attaches to a device.

Pure Python (no Home Assistant imports). This module owns the rules: what
may be stored, how much, under which name. Reading and writing the actual
files is the caller's job.

The data is one JSON-friendly dict:

    {"notes": {device_id: text},
     "files": {device_id: [record, ...]},
     "links": {device_id: [link, ...]},
     "manual_cache": {...}}          see manuals.py

    record = {"id", "name", "kind", "ext", "size", "added"}
    link   = {"id", "url", "title", "source", "added"}   source: "user" or "ai"

A file lives on disk at <device_id>/<id>.<ext>, relative to the attachment
folder. The name the user gave is kept only in the record, never used as a
path, so no upload can choose where it is written.
"""
from __future__ import annotations

import re
import uuid
from typing import Any, Iterable

from .manuals import check_url_shape, clean_cache

MAX_NOTE_LENGTH = 4000
MAX_FILES_PER_DEVICE = 20
MAX_PHOTO_BYTES = 12 * 1024 * 1024
MAX_DOC_BYTES = 25 * 1024 * 1024
MAX_NAME_LENGTH = 120
MAX_LINKS_PER_DEVICE = 10
LINK_SOURCES = ("user", "ai")

PHOTO = "photo"
DOC = "doc"

# Types a browser may show in place. Everything else is download only.
INLINE_TYPES = {
    "jpg": "image/jpeg",
    "png": "image/png",
    "webp": "image/webp",
    "gif": "image/gif",
    "pdf": "application/pdf",
}
PHOTO_EXTS = ("jpg", "png", "webp", "gif")

_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
_EXT_RE = re.compile(r"^[a-z0-9]{1,8}$")


def empty() -> dict[str, Any]:
    return {"notes": {}, "files": {}, "links": {}, "manual_cache": {}}


def valid_id(value: Any) -> bool:
    """Device and file ids become folder and file names, so they are strict."""
    return isinstance(value, str) and bool(_ID_RE.match(value))


def sniff(content: bytes) -> str | None:
    """The real type of a file from its first bytes, as an extension, or None."""
    if content[:3] == b"\xff\xd8\xff":
        return "jpg"
    if content[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if content[:6] in (b"GIF87a", b"GIF89a"):
        return "gif"
    if content[:4] == b"RIFF" and content[8:12] == b"WEBP":
        return "webp"
    if content[:5] == b"%PDF-":
        return "pdf"
    return None


def safe_name(name: Any) -> str:
    """A display name with no path parts and no control characters."""
    text = str(name or "").replace("\\", "/").split("/")[-1]
    text = "".join(ch for ch in text if ch.isprintable() and ch not in '<>:"|?*').strip(" .")
    return text[:MAX_NAME_LENGTH] or "file"


def _ext_of(name: str) -> str:
    ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    return ext if _EXT_RE.match(ext) else "bin"


def content_type(record: dict[str, Any]) -> tuple[str, bool]:
    """(MIME type, show inline) for serving a stored file.

    Only types in INLINE_TYPES are ever shown in the browser. Anything else,
    including HTML and SVG, is sent as a plain download so nothing in an
    uploaded file can run.
    """
    mime = INLINE_TYPES.get(record.get("ext"))
    if mime:
        return mime, True
    return "application/octet-stream", False


def relative_path(device_id: str, record: dict[str, Any]) -> str:
    """Where a file lives under the attachment folder."""
    if not valid_id(device_id) or not valid_id(record.get("id")) or not _EXT_RE.match(str(record.get("ext"))):
        raise ValueError("Bad file reference")
    return f"{device_id}/{record['id']}.{record['ext']}"


# --- notes --------------------------------------------------------------------

def set_note(data: dict[str, Any], device_id: str, text: Any) -> bool:
    """Set a device's note. An empty note removes it. True when it changed."""
    if not valid_id(device_id):
        raise ValueError("A device id is required")
    if text is None:
        text = ""
    if not isinstance(text, str):
        raise ValueError("A note must be text")
    text = text.replace("\r\n", "\n").strip()
    if len(text) > MAX_NOTE_LENGTH:
        raise ValueError(f"A note can be at most {MAX_NOTE_LENGTH} characters")
    notes = data.setdefault("notes", {})
    if not text:
        return notes.pop(device_id, None) is not None
    if notes.get(device_id) == text:
        return False
    notes[device_id] = text
    return True


# --- files --------------------------------------------------------------------

def plan_file(data: dict[str, Any], device_id: str, name: Any, content: bytes, added: str) -> dict[str, Any]:
    """Check an upload and describe how it would be stored.

    Changes nothing. The caller writes the bytes to relative_path() and then
    calls commit_file(), so a failed write leaves no record behind.
    """
    if not valid_id(device_id):
        raise ValueError("A device id is required")
    if not isinstance(content, (bytes, bytearray)) or not content:
        raise ValueError("The file is empty")
    if len(data.get("files", {}).get(device_id, [])) >= MAX_FILES_PER_DEVICE:
        raise ValueError(f"A device can have at most {MAX_FILES_PER_DEVICE} files")

    display = safe_name(name)
    real = sniff(bytes(content[:16]))
    if real in PHOTO_EXTS:
        kind, ext, limit = PHOTO, real, MAX_PHOTO_BYTES
    else:
        # A file only gets an inline type if its bytes say so: a text file
        # renamed to .pdf or .png is stored as a plain download.
        claimed = _ext_of(display)
        kind, limit = DOC, MAX_DOC_BYTES
        ext = real if real == "pdf" else ("bin" if claimed in INLINE_TYPES else claimed)
    if len(content) > limit:
        raise ValueError(f"The file is too large (limit {limit // (1024 * 1024)} MB)")

    return {"id": uuid.uuid4().hex, "name": display, "kind": kind, "ext": ext, "size": len(content), "added": added}


def commit_file(data: dict[str, Any], device_id: str, record: dict[str, Any]) -> None:
    data.setdefault("files", {}).setdefault(device_id, []).append(record)


def find_file(data: dict[str, Any], file_id: Any) -> tuple[str, dict[str, Any]] | None:
    """(device_id, record) for a file id, or None."""
    if not valid_id(file_id):
        return None
    for device_id, records in data.get("files", {}).items():
        for record in records:
            if record["id"] == file_id:
                return device_id, record
    return None


def remove_file(data: dict[str, Any], file_id: Any) -> tuple[str, dict[str, Any]] | None:
    """Forget a file. Returns (device_id, record) so the caller can delete it."""
    found = find_file(data, file_id)
    if not found:
        return None
    device_id, record = found
    records = data["files"][device_id]
    records.remove(record)
    if not records:
        del data["files"][device_id]
    return found


def files_of(data: dict[str, Any], device_id: str) -> list[dict[str, Any]]:
    return list(data.get("files", {}).get(device_id, []))


# --- links ----------------------------------------------------------------------

def add_link(data: dict[str, Any], device_id: str, url: Any, title: Any, source: str, added: str) -> dict[str, Any] | None:
    """Attach a web address (a manual, a product page) to a device.

    Returns the new link, or None when the device already has that address.
    """
    if not valid_id(device_id):
        raise ValueError("A device id is required")
    if source not in LINK_SOURCES:
        raise ValueError("Unknown link source")
    address = check_url_shape(url)
    links = data.setdefault("links", {}).setdefault(device_id, [])
    if any(link["url"] == address for link in links):
        return None
    if len(links) >= MAX_LINKS_PER_DEVICE:
        raise ValueError(f"A device can have at most {MAX_LINKS_PER_DEVICE} links")
    label = " ".join(str(title or "").split())[:MAX_NAME_LENGTH] or ("Manual" if source == "ai" else address)
    link = {"id": uuid.uuid4().hex, "url": address, "title": label, "source": source, "added": added}
    links.append(link)
    return link


def remove_link(data: dict[str, Any], link_id: Any) -> bool:
    if not valid_id(link_id):
        return False
    for device_id, links in list(data.get("links", {}).items()):
        for link in links:
            if link["id"] == link_id:
                links.remove(link)
                if not links:
                    del data["links"][device_id]
                return True
    return False


def links_of(data: dict[str, Any], device_id: str) -> list[dict[str, Any]]:
    return list(data.get("links", {}).get(device_id, []))


# --- loading and reporting ------------------------------------------------------

def clean(stored: Any) -> dict[str, Any]:
    """Make stored data safe to use. Anything malformed is dropped."""
    result = empty()
    if not isinstance(stored, dict):
        return result
    notes = stored.get("notes")
    if isinstance(notes, dict):
        for device_id, text in notes.items():
            if valid_id(device_id) and isinstance(text, str) and text.strip():
                result["notes"][device_id] = text[:MAX_NOTE_LENGTH]
    files = stored.get("files")
    if isinstance(files, dict):
        for device_id, records in files.items():
            if not valid_id(device_id) or not isinstance(records, list):
                continue
            good = [
                {"id": r["id"], "name": safe_name(r.get("name")), "kind": r["kind"], "ext": r["ext"],
                 "size": int(r.get("size") or 0), "added": str(r.get("added") or "")}
                for r in records
                if isinstance(r, dict) and valid_id(r.get("id")) and r.get("kind") in (PHOTO, DOC)
                and isinstance(r.get("ext"), str) and _EXT_RE.match(r["ext"])
            ]
            if good:
                result["files"][device_id] = good
    links = stored.get("links")
    if isinstance(links, dict):
        for device_id, items in links.items():
            if not valid_id(device_id) or not isinstance(items, list):
                continue
            good_links = []
            for item in items[:MAX_LINKS_PER_DEVICE]:
                if not isinstance(item, dict) or not valid_id(item.get("id")) or item.get("source") not in LINK_SOURCES:
                    continue
                try:
                    address = check_url_shape(item.get("url"))
                except ValueError:
                    continue
                good_links.append({"id": item["id"], "url": address, "title": str(item.get("title") or address)[:MAX_NAME_LENGTH],
                                   "source": item["source"], "added": str(item.get("added") or "")})
            if good_links:
                result["links"][device_id] = good_links
    result["manual_cache"] = clean_cache(stored.get("manual_cache"))
    return result


def annotate(records: Iterable[dict[str, Any]], data: dict[str, Any]) -> None:
    """Put note, photo count, document count and link count on each device record."""
    notes = data.get("notes", {})
    files = data.get("files", {})
    links = data.get("links", {})
    for record in records:
        own = files.get(record["id"], ())
        record["note"] = notes.get(record["id"])
        record["photos"] = sum(1 for f in own if f["kind"] == PHOTO)
        record["docs"] = sum(1 for f in own if f["kind"] == DOC)
        record["links"] = len(links.get(record["id"], ()))
