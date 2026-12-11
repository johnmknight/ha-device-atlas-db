"""Finding a device's manual with an AI provider, and checking what it says.

Pure Python (no Home Assistant imports). The network and the AI call are
handed in by the caller, so every rule here can be tested with fakes.

An AI task in Home Assistant uses no tools: the model answers from memory
and can invent an address that looks right. So nothing it says is trusted.
An address is kept only when all of this holds:

  * it is a plain public http(s) address (no login in it, no private host);
  * every hop of any redirect is public too;
  * it answers with a PDF or a web page;
  * the device's model number appears in the address or in what came back.

Only the manufacturer and the model ever leave the house, and only when the
user asks for a search.
"""
from __future__ import annotations

from datetime import datetime, timedelta
import ipaddress
import re
from typing import Any, Awaitable, Callable
from urllib.parse import urljoin, urlsplit

MAX_URL_LENGTH = 2000
MAX_REDIRECTS = 3
READ_LIMIT = 512 * 1024
CACHE_DAYS = 30
MIN_MODEL_LENGTH = 4

TASK_NAME = "Device Atlas manual lookup"

# What the AI is asked to return. Home Assistant turns this into a schema.
STRUCTURE = {
    "url": {
        "description": "Direct address of the official user manual, a PDF if possible. Empty if you are not sure.",
        "selector": {"text": {}},
    },
    "confident": {
        "description": "True only if you are confident this exact address exists on the manufacturer's own site.",
        "required": True,
        "selector": {"boolean": {}},
    },
}

FOUND = "found"
CACHED = "cached"
NOT_FOUND = "not_found"
SKIPPED = "skipped"
ERROR = "error"


def _norm(text: Any) -> str:
    """Lowercase letters and digits only, for comparing model numbers."""
    return re.sub(r"[^a-z0-9]", "", str(text or "").lower())


def searchable_model(model: Any) -> str | None:
    """The model in comparable form, or None when it is too vague to check.

    "MFC-L2760DW" can be recognised on a page. "smart", "FOSS" or "5" cannot,
    and without that check an invented address would pass.
    """
    norm = _norm(model)
    if len(norm) < MIN_MODEL_LENGTH or not any(ch.isdigit() for ch in norm) or not any(ch.isalpha() for ch in norm):
        return None
    return norm


def cache_key(manufacturer: Any, model: Any) -> str | None:
    """Identical devices share one search."""
    norm = searchable_model(model)
    return f"{_norm(manufacturer)}|{norm}" if norm else None


def build_instructions(manufacturer: Any, model: Any) -> str:
    """The whole message to the AI. Maker and model only, nothing about the home."""
    maker = str(manufacturer or "").strip() or "unknown manufacturer"
    return (
        f"Find the official user manual for this product. Manufacturer: {maker}. Model: {str(model).strip()}. "
        "Answer with the direct address of the manual on the manufacturer's own website, a PDF if one exists. "
        "Do not answer with a shop, a marketplace, a search engine or a manual-collection site. "
        "If you are not sure the address exists, leave it empty and set confident to false. Never guess."
    )


def check_url_shape(url: Any) -> str:
    """Return the address if it is a plain http(s) address, else raise ValueError."""
    if not isinstance(url, str):
        raise ValueError("An address must be text")
    text = url.strip()
    if not text or len(text) > MAX_URL_LENGTH:
        raise ValueError("The address is empty or too long")
    if any(ch.isspace() or ord(ch) < 32 for ch in text):
        raise ValueError("The address contains spaces or control characters")
    try:
        parts = urlsplit(text)
        host = parts.hostname
        parts.port  # raises on a bad port
    except ValueError as err:
        raise ValueError("The address is not valid") from err
    if parts.scheme not in ("http", "https"):
        raise ValueError("Only http and https addresses are allowed")
    if not host:
        raise ValueError("The address has no host")
    if parts.username is not None or parts.password is not None:
        raise ValueError("The address must not contain a login")
    return text


def is_public_ip(address: Any) -> bool:
    """True for an address on the open internet: not private, loopback, link-local or reserved."""
    try:
        return ipaddress.ip_address(str(address)).is_global
    except ValueError:
        return False


def parse_answer(data: Any) -> str | None:
    """The address from the AI's answer, or None when it declined or the answer is unusable."""
    if not isinstance(data, dict) or data.get("confident") is not True:
        return None
    try:
        return check_url_shape(data.get("url"))
    except ValueError:
        return None


def mentions_model(model_norm: str, url: str, body: bytes) -> bool:
    """Does the address or the content name this model?"""
    if model_norm in _norm(url):
        return True
    return model_norm in _norm(body[:READ_LIMIT].decode("latin-1", "ignore"))


def content_kind(content_type: Any, body: bytes) -> str | None:
    """"pdf", "page", or None for anything else."""
    if body[:5] == b"%PDF-":
        return "pdf"
    kind = str(content_type or "").split(";")[0].strip().lower()
    if kind in ("text/html", "application/xhtml+xml"):
        return "page"
    return None


Fetch = Callable[[str], Awaitable[tuple[int, dict[str, str], bytes]]]
Resolve = Callable[[str], Awaitable[list[str]]]


async def verify_url(url: str, model: Any, fetch: Fetch, resolve: Resolve) -> tuple[str, str]:
    """Check an address end to end. Returns (final address, "pdf" or "page").

    fetch(url) must not follow redirects itself and returns
    (status, headers with lowercase names, first bytes of the body).
    resolve(host) returns every IP address the host has.
    Raises ValueError with the reason when the address is not acceptable.
    """
    model_norm = searchable_model(model)
    if not model_norm:
        raise ValueError("The model is too vague to check an address against")

    current = check_url_shape(url)
    for _hop in range(MAX_REDIRECTS + 1):
        host = urlsplit(current).hostname or ""
        addresses = await resolve(host)
        if not addresses or not all(is_public_ip(address) for address in addresses):
            raise ValueError("The address does not point to a public site")

        status, headers, body = await fetch(current)
        if status in (301, 302, 303, 307, 308):
            target = headers.get("location")
            if not target:
                raise ValueError("The site redirected without saying where")
            current = check_url_shape(urljoin(current, target))
            continue
        if status != 200:
            raise ValueError(f"The site answered {status}")

        kind = content_kind(headers.get("content-type"), body)
        if not kind:
            raise ValueError("The address is neither a PDF nor a web page")
        if not mentions_model(model_norm, current, body):
            raise ValueError("The page does not mention this model")
        return current, kind
    raise ValueError("Too many redirects")


# --- remembering results ---------------------------------------------------------

def cache_get(cache: dict[str, Any], key: str, now: datetime) -> dict[str, Any] | None:
    """A remembered result that is still fresh, or None."""
    entry = cache.get(key)
    if not isinstance(entry, dict):
        return None
    try:
        checked = datetime.fromisoformat(entry["checked"])
    except (KeyError, TypeError, ValueError):
        return None
    if now - checked > timedelta(days=CACHE_DAYS):
        return None
    return entry


def cache_put(cache: dict[str, Any], key: str, url: str | None, kind: str | None, now: datetime) -> None:
    """Remember a result. A miss is remembered too, so it is not asked again for a month."""
    cache[key] = {"url": url, "kind": kind, "checked": now.isoformat()}


def clean_cache(stored: Any) -> dict[str, Any]:
    """Keep only well-formed cache entries."""
    result: dict[str, Any] = {}
    if not isinstance(stored, dict):
        return result
    for key, entry in stored.items():
        if not isinstance(key, str) or not isinstance(entry, dict) or not isinstance(entry.get("checked"), str):
            continue
        url = entry.get("url")
        if url is not None:
            try:
                url = check_url_shape(url)
            except ValueError:
                continue
        result[key] = {"url": url, "kind": entry.get("kind") if entry.get("kind") in ("pdf", "page") else None, "checked": entry["checked"]}
    return result
