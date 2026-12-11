"""Device Atlas classification.

Pure Python on purpose: nothing here imports Home Assistant, so the function
that decides a device's category can be tested without a running instance.

`classify()` is the one function that decides. It works through the evidence
in a fixed order and stops at the first answer:

    1. override        the user set this device's category by hand
    2. local_pattern   a pattern the user added
    3. software        add-ons, plugins and services are not devices
    4. entity          what the device does (it has a camera, a lock, ...)
    5. maker_pattern   a manufacturer pack matched the maker or model
    6. integration     the integration only makes one kind of device
    7. entity_weak     a weaker hint from its entities (it has a light, ...)
    8. name_pattern    a generic pack matched its name, maker or model
    9. unmatched

Names come late because people name things after where they are or what
they sit next to: a camera called "Printer Cam" is still a camera.
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
import json
import logging
from pathlib import Path
import re
from typing import Any, Iterable, Mapping

_LOGGER = logging.getLogger(__name__)

DATA_DIR = Path(__file__).parent / "data"

UNMATCHED = "unmatched"
GENERIC = "generic"
DEFAULT_PRIORITY = 50

# Entity domains that say nothing about what kind of device this is.
NEUTRAL_DOMAINS = frozenset({"button", "number", "select", "text", "update"})


@dataclass(frozen=True)
class Decision:
    """What a device is and why.

    kind        "device" or "software"
    category    a category name, "unmatched", or None for software
    matched_by  which step decided (see the module docstring), or None
    detail      the pattern, entity or integration that matched
    """

    kind: str
    category: str | None
    matched_by: str | None = None
    detail: str | None = None


# --- loading ------------------------------------------------------------------

def _read_json(path: Path) -> Any:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def load_patterns(data_dir: Path | None = None) -> dict[str, Any]:
    """Load everything under data/.

    Returns:
      filters     {name: [pattern, ...]}
      categories  {category: [pattern, ...]}   every pattern of a category
      packs       [{category, manufacturer, priority, patterns}, ...]
                  sorted by priority (highest first), then category, then file
      rules       {"entities": {"strong": [...], "weak": [...]},
                   "integrations": {domain: category},
                   "software_integrations": [domain, ...]}
    """
    data_dir = Path(data_dir) if data_dir else DATA_DIR
    patterns: dict[str, Any] = {
        "filters": {},
        "categories": {},
        "packs": [],
        "rules": {"entities": {"strong": [], "weak": []}, "integrations": {}, "software_integrations": []},
    }

    if not data_dir.exists():
        _LOGGER.warning("Data directory not found: %s", data_dir)
        return patterns

    filters_dir = data_dir / "filters"
    if filters_dir.exists():
        for filter_file in sorted(filters_dir.glob("*.json")):
            try:
                patterns["filters"][filter_file.stem] = _read_json(filter_file).get("patterns", [])
            except Exception as err:  # noqa: BLE001 - a bad file must not stop the rest
                _LOGGER.error("Error loading filter %s: %s", filter_file, err)

    categories_dir = data_dir / "categories"
    if categories_dir.exists():
        for category_dir in sorted(categories_dir.iterdir()):
            if not category_dir.is_dir():
                continue
            merged: list[str] = []
            for pattern_file in sorted(category_dir.glob("*.json")):
                try:
                    data = _read_json(pattern_file)
                except Exception as err:  # noqa: BLE001
                    _LOGGER.error("Error loading pattern %s: %s", pattern_file, err)
                    continue
                pack_patterns = data.get("patterns", [])
                merged.extend(pack_patterns)
                patterns["packs"].append(
                    {
                        "category": category_dir.name,
                        "manufacturer": str(data.get("manufacturer") or pattern_file.stem).lower(),
                        "priority": data.get("priority", DEFAULT_PRIORITY),
                        "patterns": pack_patterns,
                        "file": pattern_file.stem,
                    }
                )
            patterns["categories"][category_dir.name] = merged
        patterns["packs"].sort(key=lambda p: (-p["priority"], p["category"], p["file"]))

    rules_dir = data_dir / "rules"
    try:
        if (rules_dir / "entities.json").exists():
            data = _read_json(rules_dir / "entities.json")
            patterns["rules"]["entities"] = {"strong": data.get("strong", []), "weak": data.get("weak", [])}
        if (rules_dir / "integrations.json").exists():
            data = _read_json(rules_dir / "integrations.json")
            patterns["rules"]["integrations"] = data.get("categories", {})
            patterns["rules"]["software_integrations"] = data.get("software", [])
    except Exception as err:  # noqa: BLE001
        _LOGGER.error("Error loading rules from %s: %s", rules_dir, err)

    return patterns


def category_names(patterns: Mapping[str, Any]) -> list[str]:
    """The categories that exist, taken from the pattern folders.

    The folders are the single source of truth, so every category a device can
    land in has a sensor.
    """
    return sorted(patterns.get("categories", {}))


# --- matching -----------------------------------------------------------------

@lru_cache(maxsize=4096)
def _matcher(pattern: str) -> re.Pattern[str]:
    """A pattern matches where a word starts: "led" hits "LED strip" and
    "leds" but not "Gledopto" or "sledge". It may run on into the word, so
    "mfc-" still hits "MFC-L2760DW"."""
    return re.compile(r"(?<![a-z0-9])" + re.escape(pattern.strip().lower()))


def matches(pattern: str, text: str) -> bool:
    """True when the pattern occurs in the text at the start of a word."""
    return bool(pattern and pattern.strip()) and _matcher(pattern).search(text) is not None


def search_text(device: Any) -> str:
    """Everything a generic pattern may match on: name, model, maker."""
    name = getattr(device, "name_by_user", None) or getattr(device, "name", None) or ""
    model = getattr(device, "model", None) or ""
    manufacturer = getattr(device, "manufacturer", None) or ""
    return f"{name} {model} {manufacturer}".lower()


def maker_text(device: Any) -> str:
    """What a manufacturer pack may match on: maker and model, never the name."""
    parts = (getattr(device, attr, None) or "" for attr in ("manufacturer", "model", "model_id"))
    return " ".join(str(part) for part in parts).lower()


def is_filtered(text: str, filters: Mapping[str, Iterable[str]]) -> str | None:
    """The filter pattern that marks this text as software, or None."""
    for filter_patterns in filters.values():
        for pattern in filter_patterns:
            if matches(pattern, text):
                return pattern
    return None


def _first_pack_match(packs: Iterable[Mapping[str, Any]], text: str) -> tuple[str, str] | None:
    for pack in packs:
        for pattern in pack["patterns"]:
            if matches(pattern, text):
                return pack["category"], pattern
    return None


# --- entity evidence ------------------------------------------------------------

def normalise_entities(entities: Iterable[Any]) -> list[tuple[str, str | None, str | None]]:
    """Reduce entities to (domain, device_class, entity_category) of the enabled ones.

    Accepts registry entries (entity_id, device_class, original_device_class,
    entity_category, disabled_by), dicts with the same meaning, or tuples that
    are already in the right shape.
    """
    result = []
    for entity in entities or ():
        if isinstance(entity, tuple):
            result.append(entity)
            continue
        get = entity.get if isinstance(entity, Mapping) else lambda key, default=None: getattr(entity, key, default)
        if get("disabled_by") or get("disabled"):
            continue
        domain = get("domain") or str(get("entity_id") or "").split(".", 1)[0]
        if not domain:
            continue
        device_class = get("device_class") or get("original_device_class")
        category = get("entity_category")
        result.append((domain, device_class, getattr(category, "value", category)))
    return result


def _entity_rule_match(rule: Mapping[str, Any], primary: list[tuple[str, str | None, str | None]]) -> str | None:
    """Does a rule fit the device's primary entities? Returns what matched."""
    for want in rule.get("any", ()):
        for domain, device_class, _category in primary:
            if domain == want["domain"] and ("device_class" not in want or device_class == want["device_class"]):
                return domain + (f":{want['device_class']}" if "device_class" in want else "")
    only = rule.get("only")
    if only:
        telling = [domain for domain, _dc, _cat in primary if domain not in NEUTRAL_DOMAINS]
        if telling and all(domain in only for domain in telling):
            return "only " + "/".join(sorted(set(telling)))
    return None


def _entity_evidence(rules: Iterable[Mapping[str, Any]], primary: list) -> tuple[str, str] | None:
    for rule in rules:
        hit = _entity_rule_match(rule, primary)
        if hit:
            return rule["category"], hit
    return None


# --- the decision -------------------------------------------------------------

def classify(
    device: Any,
    entities: Iterable[Any],
    integrations: Iterable[str],
    patterns: Mapping[str, Any],
    local: Mapping[str, Any] | None = None,
) -> Decision:
    """Decide what one device is. See the module docstring for the order."""
    local = local or {}
    rules = patterns.get("rules", {})
    packs = patterns.get("packs", [])
    integrations = list(integrations or ())
    full = search_text(device)

    override = (local.get("overrides") or {}).get(getattr(device, "id", None))
    if override:
        return Decision("device", override, "override")

    for local_pattern in local.get("patterns") or ():
        for pattern in local_pattern.get("patterns", ()):
            if matches(pattern, full):
                return Decision("device", local_pattern["category"], "local_pattern", pattern)

    entry_type = getattr(device, "entry_type", None)
    if getattr(entry_type, "value", entry_type) == "service":
        return Decision("software", None, "software", "service entry")
    software = set(rules.get("software_integrations", ()))
    for domain in integrations:
        if domain in software:
            return Decision("software", None, "software", f"integration {domain}")
    filtered = is_filtered(full, patterns.get("filters", {}))
    if filtered:
        return Decision("software", None, "software", f"filter {filtered}")

    # Entities marked diagnostic or config describe the device's plumbing
    # (an identify button, a status LED), not what the device is for.
    primary = [e for e in normalise_entities(entities) if not e[2]]
    entity_rules = rules.get("entities", {})

    hit = _entity_evidence(entity_rules.get("strong", ()), primary)
    if hit:
        return Decision("device", hit[0], "entity", hit[1])

    hit = _first_pack_match((p for p in packs if p["manufacturer"] != GENERIC), maker_text(device))
    if hit:
        return Decision("device", hit[0], "maker_pattern", hit[1])

    integration_map = rules.get("integrations", {})
    for domain in integrations:
        if domain in integration_map:
            return Decision("device", integration_map[domain], "integration", domain)

    hit = _entity_evidence(entity_rules.get("weak", ()), primary)
    if hit:
        return Decision("device", hit[0], "entity_weak", hit[1])

    hit = _first_pack_match((p for p in packs if p["manufacturer"] == GENERIC), full)
    if hit:
        return Decision("device", hit[0], "name_pattern", hit[1])

    return Decision("device", UNMATCHED)
