"""Build a scrubbed test fixture from a Home Assistant .storage folder.

Usage:
    python scripts/build_fixture.py <path to .storage> <output json>

Reads the device, entity and area registries plus the config entries, and
writes one JSON file that is safe to publish: no device ids, identifiers,
MAC addresses, serial numbers, IP addresses, coordinates or people's names.

Scrubbing changes device names, so the script classifies the raw and the
scrubbed devices and refuses to write the fixture if any device would land
in a different category. Nothing raw is written to disk.
"""
from __future__ import annotations

import importlib.util
import json
import re
import sys
from pathlib import Path
from types import SimpleNamespace

REPO = Path(__file__).resolve().parent.parent
CLASSIFIER = REPO / "custom_components" / "device_atlas" / "classifier.py"


def load_classifier():
    """Import classifier.py by path, without importing the HA integration."""
    spec = importlib.util.spec_from_file_location("device_atlas_classifier", CLASSIFIER)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # dataclasses look the module up while it loads
    spec.loader.exec_module(module)
    return module


SCRUBS = [
    # MAC addresses
    (re.compile(r"\b[0-9A-Fa-f]{2}(:[0-9A-Fa-f]{2}){5}\b"), "00:00:00:00:00:00"),
    # coordinates such as "(GPS: 12.3456,-65.4321)"
    (re.compile(r"-?\d{1,3}\.\d{3,},\s*-?\d{1,3}\.\d{3,}"), "0.0000,0.0000"),
    # IPv4 with dots or underscores, optional /mask
    (re.compile(r"\b\d{1,3}([._])\d{1,3}\1\d{1,3}\1\d{1,3}(/\d{1,2})?\b"), "192.0.2.1"),
    # possessive first names: "Alex's Room", "Alex’s iPhone"
    (re.compile(r"\b[A-Z][a-z]+(['’]s)\b"), r"Person\1"),
    # long hex runs (beacon ids, serials)
    (re.compile(r"\b[0-9A-Fa-f]{12,}\b"), "HEXID"),
    (re.compile(r"\bS[0-9a-f]{16}C\b"), "SHEXIDC"),
    # short hex suffixes that are part of a MAC ("Thing 78BD", "Repeater-268F", "dial 55abe4")
    (re.compile(r"(?<=[ \-])(?=[0-9A-Fa-f]*\d)(?=[0-9A-Fa-f]*[A-Fa-f])[0-9A-Fa-f]{4,6}\b"), "XXXX"),
]


# The first three rules (MAC, coordinates, IP) are applied to every text field.
ADDRESS_RULES = 3


def scrub(text, rules=None):
    if not text:
        return text
    for pattern, replacement in SCRUBS[:rules]:
        text = pattern.sub(replacement, text)
    return text


def main(storage: Path, out: Path) -> int:
    def data(name):
        return json.loads((storage / name).read_text(encoding="utf-8"))["data"]

    devices = data("core.device_registry")["devices"]
    entities = data("core.entity_registry")["entities"]
    areas = {a["id"]: a["name"] for a in data("core.area_registry")["areas"]}
    entry_domain = {e["entry_id"]: e["domain"] for e in data("core.config_entries")["entries"]}

    by_device: dict[str, list[dict]] = {}
    for ent in entities:
        if ent.get("device_id"):
            by_device.setdefault(ent["device_id"], []).append(ent)

    key = {d["id"]: f"d{i:03d}" for i, d in enumerate(devices, start=1)}

    raw, clean = [], []
    for d in devices:
        ents = by_device.get(d["id"], [])
        common = {
            "id": key[d["id"]],
            "has_identifiers": bool(d.get("identifiers")),
            "entry_type": d.get("entry_type"),
            "disabled": bool(d.get("disabled_by")),
            "integration": entry_domain.get(d.get("primary_config_entry")),
            "integrations": sorted({entry_domain[c] for c in (d.get("config_entries") or [d.get("config_entry_id"), d.get("primary_config_entry")]) if c in entry_domain}),
            "connection_types": sorted({c[0] for c in d.get("connections", [])}),
            "via_device": key.get(d.get("via_device_id")),
            "has_configuration_url": bool(d.get("configuration_url")),
            "entities": sorted(
                [
                    {
                        "domain": e["entity_id"].split(".", 1)[0],
                        "device_class": e.get("device_class") or e.get("original_device_class"),
                        "entity_category": e.get("entity_category"),
                        "disabled": bool(e.get("disabled_by")),
                    }
                    for e in ents
                ],
                key=lambda e: (e["domain"], e["device_class"] or "", e["entity_category"] or ""),
            ),
        }
        text_fields = {
            "name_by_user": d.get("name_by_user"),
            "name": d.get("name"),
            "manufacturer": d.get("manufacturer"),
            "model": d.get("model"),
            "model_id": d.get("model_id"),
            "area": areas.get(d.get("area_id")),
        }
        raw.append({**common, **text_fields})
        # Models and makers are public product data: they only lose addresses.
        clean.append({**common, **{k: (scrub(v) if k in ("name_by_user", "name", "area") else scrub(v, ADDRESS_RULES)) for k, v in text_fields.items()}})

    classifier = load_classifier()
    patterns = classifier.load_patterns()

    def decide(rows):
        result = {}
        for row in rows:
            dev = SimpleNamespace(identifiers=row["has_identifiers"], connections=row["connection_types"], **row)
            if not dev.identifiers and not dev.connections:
                result[row["id"]] = "(not identifiable)"
                continue
            decision = classifier.classify(dev, row["entities"], row["integrations"], patterns)
            result[row["id"]] = decision.category or "(software)"
        return result

    before, after = decide(raw), decide(clean)
    changed = [k for k in before if before[k] != after[k]]
    if changed:
        print(f"REFUSING to write: scrubbing changed the category of {len(changed)} device(s): {changed}")
        return 1

    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(
        json.dumps({"note": "Scrubbed snapshot of a real Home Assistant device registry. See scripts/build_fixture.py.", "devices": clean}, indent=1, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    counts: dict[str, int] = {}
    for value in after.values():
        counts[value] = counts.get(value, 0) + 1
    print(f"wrote {out} with {len(clean)} devices")
    for name, count in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])):
        print(f"{count:4d}  {name}")
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 3:
        print(__doc__)
        sys.exit(2)
    sys.exit(main(Path(sys.argv[1]), Path(sys.argv[2])))
