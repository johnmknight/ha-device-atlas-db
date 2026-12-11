"""The user's own classification data: per-device overrides and local patterns.

Pure Python (no Home Assistant imports). The data is one JSON-friendly dict:

    {"overrides": {device_id: category},
     "patterns":  [{"category": category, "patterns": [pattern, ...]}]}

Every function here changes that dict in place and returns True when it
changed something, so the caller knows whether to save. Bad input raises
ValueError with a message fit to show the user.
"""
from __future__ import annotations

from typing import Any, Iterable

MAX_PATTERN_LENGTH = 80
MIN_PATTERN_LENGTH = 2


def empty() -> dict[str, Any]:
    return {"overrides": {}, "patterns": []}


def clean(data: Any, categories: Iterable[str]) -> dict[str, Any]:
    """Make stored data safe to use: right shapes, known categories only.

    Anything that does not fit is dropped rather than raised, so a damaged or
    outdated store never stops the integration from loading.
    """
    known = set(categories)
    result = empty()
    if not isinstance(data, dict):
        return result

    overrides = data.get("overrides")
    if isinstance(overrides, dict):
        for device_id, category in overrides.items():
            if isinstance(device_id, str) and category in known:
                result["overrides"][device_id] = category

    patterns = data.get("patterns")
    if isinstance(patterns, list):
        for item in patterns:
            if not isinstance(item, dict) or item.get("category") not in known:
                continue
            for pattern in item.get("patterns") or ():
                try:
                    add_pattern(result, item["category"], pattern, known)
                except ValueError:
                    continue
    return result


def _check_category(category: Any, categories: Iterable[str]) -> str:
    if category not in set(categories):
        raise ValueError(f"Unknown category: {category}")
    return category


def normalise_pattern(pattern: Any) -> str:
    """Patterns are stored trimmed, lowercase, with single spaces."""
    if not isinstance(pattern, str):
        raise ValueError("A pattern must be text")
    text = " ".join(pattern.lower().split())
    if len(text) < MIN_PATTERN_LENGTH:
        raise ValueError(f"A pattern needs at least {MIN_PATTERN_LENGTH} characters")
    if len(text) > MAX_PATTERN_LENGTH:
        raise ValueError(f"A pattern can be at most {MAX_PATTERN_LENGTH} characters")
    return text


def set_override(local: dict[str, Any], device_id: str, category: str | None, categories: Iterable[str]) -> bool:
    """Pin a device to a category, or clear the pin with category None."""
    if not isinstance(device_id, str) or not device_id:
        raise ValueError("A device id is required")
    overrides = local.setdefault("overrides", {})
    if category is None:
        return overrides.pop(device_id, None) is not None
    _check_category(category, categories)
    if overrides.get(device_id) == category:
        return False
    overrides[device_id] = category
    return True


def add_pattern(local: dict[str, Any], category: str, pattern: str, categories: Iterable[str]) -> bool:
    """Add a local pattern. A pattern belongs to one category: adding it to
    another moves it."""
    _check_category(category, categories)
    text = normalise_pattern(pattern)
    groups = local.setdefault("patterns", [])

    target = next((group for group in groups if group["category"] == category), None)
    if target is not None and text in target["patterns"]:
        return False

    for group in groups:
        if text in group["patterns"]:
            group["patterns"].remove(text)
    if target is None:
        target = {"category": category, "patterns": []}
        groups.append(target)
    target["patterns"].append(text)
    groups[:] = [group for group in groups if group["patterns"]]
    return True


def remove_pattern(local: dict[str, Any], category: str, pattern: str) -> bool:
    """Remove a local pattern. Unknown patterns are not an error."""
    try:
        text = normalise_pattern(pattern)
    except ValueError:
        return False
    groups = local.setdefault("patterns", [])
    changed = False
    for group in groups:
        if group["category"] == category and text in group["patterns"]:
            group["patterns"].remove(text)
            changed = True
    groups[:] = [group for group in groups if group["patterns"]]
    return changed
