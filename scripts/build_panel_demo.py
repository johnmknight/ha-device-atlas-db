"""Build demo data for the panel and card test pages.

Usage:  python scripts/build_panel_demo.py

Writes tests/panel/demo.json: the same shape the device_atlas/list WebSocket
command returns. It reads tests/panel/sample_registry.json (made-up devices),
or a local fixture built by scripts/build_fixture.py when one exists. Neither
holds addresses or states, so plausible ones are made up here (documentation
address range, fixed seed) to exercise every column of the panel.
"""
from __future__ import annotations

import importlib
import json
import random
import sys
import types
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace as NS

REPO = Path(__file__).resolve().parent.parent
pkg = types.ModuleType("device_atlas_demo")
pkg.__path__ = [str(REPO / "custom_components" / "device_atlas")]
sys.modules["device_atlas_demo"] = pkg
classifier = importlib.import_module("device_atlas_demo.classifier")
inventory = importlib.import_module("device_atlas_demo.inventory")
const = importlib.import_module("device_atlas_demo.const")

local_fixtures = sorted((REPO / "tests" / "fixtures").glob("registry_*.json"))
SOURCE = local_fixtures[-1] if local_fixtures else REPO / "tests" / "panel" / "sample_registry.json"
rows = json.loads(SOURCE.read_text(encoding="utf-8"))["devices"]
rng = random.Random(7)
now = datetime(2026, 12, 11, 15, 0, tzinfo=timezone.utc)

devices, entities, states, areas, entries = [], [], {}, {}, {}
for n, row in enumerate(rows, start=1):
    for domain in row["integrations"]:
        entries.setdefault(domain, NS(domain=domain, data={}))
    area_id = row["area"].lower().replace(" ", "_") if row["area"] else None
    if area_id:
        areas[area_id] = row["area"]
    has_mac = "mac" in row["connection_types"] or "bluetooth" in row["connection_types"]
    network = row["integration"] in ("esphome", "wled", "brother", "ipp", "roku", "upnp")
    devices.append(NS(
        id=row["id"], name=row["name"], name_by_user=row["name_by_user"], manufacturer=row["manufacturer"], model=row["model"],
        model_id=row["model_id"], sw_version=f"{rng.randint(1, 9)}.{rng.randint(0, 20)}.{rng.randint(0, 9)}" if rng.random() < 0.5 else None,
        hw_version=None, area_id=area_id, identifiers={("demo", row["id"])} if row["has_identifiers"] else set(),
        connections={("mac", f"02:00:00:00:{n // 256:02x}:{n % 256:02x}")} if has_mac else set(),
        config_entry_id=row["integration"], via_device_id=row["via_device"],
        configuration_url=f"http://192.0.2.{n}" if network else None,
        created_at=now - timedelta(days=rng.randint(5, 700)), disabled_by=None, entry_type=row["entry_type"],
    ))
    offline = rng.random() < 0.25
    for index, ent in enumerate(row["entities"]):
        entity_id = f'{ent["domain"]}.{row["id"]}_{index}'
        entities.append(NS(entity_id=entity_id, device_id=row["id"], disabled_by="user" if ent["disabled"] else None,
                           device_class=ent["device_class"], original_device_class=None, entity_category=ent["entity_category"]))
        if ent["disabled"]:
            continue
        value = "unavailable" if offline else "on"
        attributes = {}
        if ent["domain"] == "sensor" and ent["device_class"] == "battery":
            value, attributes = ("unavailable" if offline else str(rng.choice([8, 17, 34, 52, 71, 88, 100]))), {"device_class": "battery"}
        if ent["domain"] == "sensor" and ent["device_class"] == "signal_strength":
            value, attributes = ("unavailable" if offline else str(rng.randint(-88, -42))), {"device_class": "signal_strength", "unit_of_measurement": "dBm"}
        states[entity_id] = NS(state=value, attributes=attributes, last_updated=now - timedelta(minutes=rng.choice([0, 1, 4, 30, 180, 2000, 9000])))

patterns = classifier.load_patterns()
local = {"overrides": {}, "patterns": []}
records = inventory.build_inventory(devices, entities, states, areas, entries, patterns, local)
payload = {
    "devices": records, "categories": classifier.category_names(patterns), "icons": const.CATEGORY_ICONS,
    "local": local, "stats": inventory.stats(records), "age": 0.0, "offline_ignored": list(inventory.OFFLINE_IGNORED), "ai_available": True,
}
out = REPO / "tests" / "panel" / "demo.json"
out.write_text(json.dumps(payload, indent=1) + "\n", encoding="utf-8")
print("wrote", out.name, "from", SOURCE.name, payload["stats"])
