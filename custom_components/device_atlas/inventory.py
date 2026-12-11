"""Device Atlas inventory builder.

Pure Python on purpose (no Home Assistant imports) so it can be tested with
plain objects. `build_inventory()` reads registry-shaped objects by attribute
name, which the real Home Assistant registry entries, states and config
entries all satisfy:

    device:  id, name, name_by_user, manufacturer, model, model_id, sw_version,
             hw_version, area_id, identifiers, connections, config_entries,
             primary_config_entry, via_device_id, configuration_url,
             created_at, disabled_by, entry_type
    entity:  entity_id, device_id, disabled_by, device_class,
             original_device_class, entity_category
    state:   state, attributes, last_updated
    entry:   domain, data
"""
from __future__ import annotations

import ipaddress
import re
from typing import Any, Iterable, Mapping
from urllib.parse import urlparse

from .classifier import UNMATCHED, classify

OFFLINE_STATES = {"unavailable", "unknown"}

# Integrations that only mirror something seen on the network or over
# Bluetooth. Such a device is hidden when a real device has the same MAC.
WEAK_INTEGRATIONS = {
    "bluetooth", "dhcp", "ibeacon", "network_scanner", "nmap_tracker", "ping",
    "private_ble_device", "upnp",
}

# How a device talks, by integration. Anything else falls back on the kind of
# address the registry holds for it.
PROTOCOL_BY_INTEGRATION = {
    "zha": "zigbee",
    "deconz": "zigbee",
    "zwave_js": "zwave",
    "matter": "matter",
    "thread": "thread",
    "bluetooth": "bluetooth",
    "ibeacon": "bluetooth",
    "private_ble_device": "bluetooth",
    "switchbot": "bluetooth",
    "esphome": "wifi",
    "wled": "wifi",
    "shelly": "wifi",
    "tasmota": "wifi",
    "mqtt": "mqtt",
}
PROTOCOL_BY_CONNECTION = {"zigbee": "zigbee", "bluetooth": "bluetooth", "mac": "network", "upnp": "network"}

# Things that leave the house are not faults. They still show as offline in
# the panel, but they are kept out of the "devices offline" sensor.
OFFLINE_IGNORED = ("mobile", "tracker")
LOW_BATTERY_PERCENT = 20

HOST_KEYS = ("host", "ip_address", "ip", "address", "url")
_MAC_RE = re.compile(r"^[0-9a-f]{2}(:[0-9a-f]{2}){5}$")


def valid_ip(value: Any) -> str | None:
    """Return the value as an IPv4 address string, or None."""
    if not isinstance(value, str):
        return None
    try:
        address = ipaddress.ip_address(value.strip())
    except ValueError:
        return None
    if address.version != 4 or address.is_loopback or address.is_unspecified:
        return None
    return str(address)


def ip_from_text(value: Any) -> str | None:
    """An IPv4 address given either bare or as the host of a URL."""
    direct = valid_ip(value)
    if direct or not isinstance(value, str) or "://" not in value:
        return direct
    try:
        return valid_ip(urlparse(value).hostname)
    except ValueError:
        return None


def norm_mac(value: Any) -> str | None:
    """Normalise a MAC address to aa:bb:cc:dd:ee:ff, or None."""
    if not isinstance(value, str):
        return None
    hexes = re.sub(r"[^0-9a-fA-F]", "", value).lower()
    if len(hexes) != 12:
        return None
    mac = ":".join(hexes[i:i + 2] for i in range(0, 12, 2))
    return mac if _MAC_RE.match(mac) else None


def _entry_ids(device: Any) -> list[str]:
    """Config entry ids of a device, across registry versions.

    Since Home Assistant 2026.8 a device belongs to exactly one config entry
    (`config_entry_id`). The older `config_entries` and `primary_config_entry`
    are deprecated there, and every read of them costs a slow deprecation
    check, so they are only touched on versions without `config_entry_id`.
    """
    if hasattr(device, "config_entry_id"):
        entry_id = device.config_entry_id
        return [entry_id] if entry_id else []

    ids = list(getattr(device, "config_entries", None) or [])
    primary = getattr(device, "primary_config_entry", None)
    if primary:
        if primary in ids:
            ids.remove(primary)
        ids.insert(0, primary)
    return ids


def _number(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _iso(value: Any) -> str | None:
    if value is None:
        return None
    return value.isoformat() if hasattr(value, "isoformat") else str(value)


def _device_ip(device: Any, domains_data: list[Mapping[str, Any]], states: list[tuple[str, Any]]) -> str | None:
    """Best known IPv4 address of a device.

    Order: the host in its config entry, an ip_address attribute, an IP sensor,
    then the host of its configuration URL.
    """
    for data in domains_data:
        for key in HOST_KEYS:
            found = ip_from_text(data.get(key))
            if found:
                return found
    for _entity_id, state in states:
        found = valid_ip((getattr(state, "attributes", None) or {}).get("ip_address"))
        if found:
            return found
    for entity_id, state in states:
        if entity_id.endswith(("_ip", "_ip_address")):
            found = valid_ip(getattr(state, "state", None))
            if found:
                return found
    return ip_from_text(getattr(device, "configuration_url", None))


def _device_mac(device: Any) -> str | None:
    for kind in ("mac", "bluetooth"):
        for connection in getattr(device, "connections", None) or ():
            if connection[0] == kind:
                mac = norm_mac(connection[1])
                if mac:
                    return mac
    return None


def _protocol(integrations: list[str], device: Any) -> str | None:
    for domain in integrations:
        if domain in PROTOCOL_BY_INTEGRATION:
            return PROTOCOL_BY_INTEGRATION[domain]
    kinds = [connection[0] for connection in getattr(device, "connections", None) or ()]
    for kind in ("zigbee", "bluetooth", "mac", "upnp"):
        if kind in kinds:
            return PROTOCOL_BY_CONNECTION[kind]
    return None


def _battery(states: list[tuple[str, Any]]) -> tuple[float | None, bool | None]:
    """(lowest battery percent, battery-low flag) from a device's entities."""
    levels: list[float] = []
    low: bool | None = None
    for entity_id, state in states:
        if (getattr(state, "attributes", None) or {}).get("device_class") != "battery":
            continue
        if entity_id.startswith("sensor."):
            level = _number(getattr(state, "state", None))
            if level is not None and 0 <= level <= 100:
                levels.append(level)
        elif entity_id.startswith("binary_sensor."):
            value = getattr(state, "state", None)
            if value in ("on", "off"):
                low = (low or False) or value == "on"
    return (min(levels) if levels else None), low


def _signal(states: list[tuple[str, Any]]) -> float | None:
    """Wi-Fi signal in dBm, if the device reports one."""
    for entity_id, state in states:
        attributes = getattr(state, "attributes", None) or {}
        if entity_id.startswith("sensor.") and attributes.get("device_class") == "signal_strength":
            value = _number(getattr(state, "state", None))
            if value is not None and str(attributes.get("unit_of_measurement", "dBm")).lower() == "dbm":
                return value
    return None


def build_inventory(
    devices: Iterable[Any],
    entities: Iterable[Any],
    states: Mapping[str, Any],
    areas: Mapping[str, str],
    entries: Mapping[str, Any],
    patterns: Mapping[str, Any],
    local: Mapping[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Build one record per device.

    Every enabled device is returned, including software entries (kind
    "software") and network mirrors (hidden True), so the caller decides what
    to show. Records are sorted by name.
    """
    entity_ids: dict[str, list[str]] = {}
    evidence: dict[str, list[Any]] = {}
    for entity in entities:
        device_id = getattr(entity, "device_id", None)
        if device_id and not getattr(entity, "disabled_by", None):
            entity_ids.setdefault(device_id, []).append(entity.entity_id)
            evidence.setdefault(device_id, []).append(entity)

    records: list[dict[str, Any]] = []
    for device in devices:
        if getattr(device, "disabled_by", None):
            continue
        # A device is real if the registry can identify it at all. Many
        # devices (ESPHome, Bluetooth) are known only by a MAC connection.
        if not getattr(device, "identifiers", None) and not getattr(device, "connections", None):
            continue

        entry_objs = [entries[i] for i in _entry_ids(device) if i in entries]
        integrations: list[str] = []
        for entry in entry_objs:
            if entry.domain not in integrations:
                integrations.append(entry.domain)

        device_states = [
            (entity_id, states[entity_id])
            for entity_id in sorted(entity_ids.get(device.id, []))
            if entity_id in states
        ]
        online: bool | None = None
        if device_states:
            online = any(getattr(state, "state", None) not in OFFLINE_STATES for _id, state in device_states)

        last_seen = None
        stamps = [getattr(state, "last_updated", None) for _id, state in device_states]
        stamps = [stamp for stamp in stamps if stamp is not None]
        if stamps:
            last_seen = _iso(max(stamps))

        battery, battery_low = _battery(device_states)
        decision = classify(device, evidence.get(device.id, ()), integrations, patterns, local)
        area_id = getattr(device, "area_id", None)

        records.append(
            {
                "id": device.id,
                "name": getattr(device, "name_by_user", None) or getattr(device, "name", None) or "",
                "kind": decision.kind,
                "category": decision.category,
                "matched_by": decision.matched_by,
                "matched_detail": decision.detail,
                "area_id": area_id,
                "area": areas.get(area_id) if area_id else None,
                "manufacturer": getattr(device, "manufacturer", None) or "",
                "model": getattr(device, "model", None) or "",
                "model_id": getattr(device, "model_id", None),
                "sw_version": getattr(device, "sw_version", None),
                "hw_version": getattr(device, "hw_version", None),
                "integration": integrations[0] if integrations else None,
                "integrations": integrations,
                "entry_type": _entry_type(device),
                "protocol": _protocol(integrations, device),
                "ip": _device_ip(device, [getattr(e, "data", None) or {} for e in entry_objs], device_states),
                "mac": _device_mac(device),
                "online": online,
                "battery": battery,
                "battery_low": battery_low,
                "signal": _signal(device_states),
                "last_seen": last_seen,
                "created_at": _iso(getattr(device, "created_at", None)),
                "via_device_id": getattr(device, "via_device_id", None),
                "entity_count": len(entity_ids.get(device.id, [])),
                "hidden": False,
                "mirror_of": None,
            }
        )

    _hide_mirrors(records)
    records.sort(key=lambda record: (record["name"].lower(), record["id"]))
    return records


def _entry_type(device: Any) -> str | None:
    value = getattr(device, "entry_type", None)
    if value is None:
        return None
    return getattr(value, "value", value)


def near_mac(a: str | None, b: str | None, span: int = 4) -> bool:
    """True when two MACs are the same adapter family: equal but for the last
    byte, which differs by at most `span`. An ESP32 uses its Wi-Fi MAC plus 2
    for Bluetooth, so the board and its Bluetooth scanner entry are near."""
    if not a or not b or a[:15] != b[:15]:
        return False
    return abs(int(a[15:], 16) - int(b[15:], 16)) <= span


def _hide_mirrors(records: list[dict[str, Any]]) -> None:
    """Hide network or Bluetooth mirror entries that duplicate a real device.

    A record whose integrations are all "weak" is hidden when another record
    that is not weak has the same MAC address, or a near one (see near_mac).
    """
    def weak(record: dict[str, Any]) -> bool:
        return bool(record["integrations"]) and all(d in WEAK_INTEGRATIONS for d in record["integrations"])

    real = [(record["mac"], record["id"]) for record in records if record["mac"] and not weak(record)]
    real_by_mac = dict(real)
    for record in records:
        if not record["mac"] or not weak(record):
            continue
        twin = real_by_mac.get(record["mac"])
        if twin is None:
            twin = next((device_id for mac, device_id in real if near_mac(mac, record["mac"])), None)
        if twin is not None:
            record["hidden"] = True
            record["mirror_of"] = twin


def visible_devices(records: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """The records that count as devices: not software, not a hidden mirror."""
    return [r for r in records if r["kind"] == "device" and not r["hidden"]]


def by_category(records: Iterable[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    """Visible devices grouped by category."""
    grouped: dict[str, list[dict[str, Any]]] = {}
    for record in visible_devices(records):
        grouped.setdefault(record["category"], []).append(record)
    return grouped


def stats(records: Iterable[dict[str, Any]]) -> dict[str, int]:
    """Headline numbers for the panel and the log."""
    records = list(records)
    shown = visible_devices(records)
    return {
        "total": len(records),
        "devices": len(shown),
        "software": sum(1 for r in records if r["kind"] == "software"),
        "hidden": sum(1 for r in records if r["hidden"]),
        "matched": sum(1 for r in shown if r["category"] != UNMATCHED),
        "unmatched": sum(1 for r in shown if r["category"] == UNMATCHED),
        "offline": sum(1 for r in shown if r["online"] is False),
    }

def offline_devices(records: Iterable[dict[str, Any]], ignored: Iterable[str] = OFFLINE_IGNORED) -> list[dict[str, Any]]:
    """Visible devices that are offline, leaving out the ignored categories."""
    skip = set(ignored)
    return [r for r in visible_devices(records) if r["online"] is False and r["category"] not in skip]


def low_battery(records: Iterable[dict[str, Any]], threshold: float = LOW_BATTERY_PERCENT) -> list[dict[str, Any]]:
    """Visible devices whose battery is at or under the threshold, or reports low. Weakest first."""
    low = [
        r for r in visible_devices(records)
        if (r["battery"] is not None and r["battery"] <= threshold) or r["battery_low"] is True
    ]
    return sorted(low, key=lambda r: (r["battery"] if r["battery"] is not None else -1, r["name"].lower()))