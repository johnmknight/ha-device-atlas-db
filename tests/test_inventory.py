"""Tests for build_inventory(), the function that produces every device record."""
from __future__ import annotations

from datetime import datetime, timezone
from types import SimpleNamespace as NS

import pytest

from conftest import simple_patterns

PATTERNS = simple_patterns(
    categories={"lighting": ["bulb"], "printer": ["laserjet"]},
    filters={"software": ["home assistant app"]},
    strong=[{"category": "camera", "any": [{"domain": "camera"}]}],
)


def device(id="d1", name="Thing", **kw):
    base = dict(
        id=id, name=name, name_by_user=None, manufacturer=None, model=None, model_id=None,
        sw_version=None, hw_version=None, area_id=None, identifiers={("x", id)}, connections=set(),
        config_entries=set(), primary_config_entry=None, via_device_id=None, configuration_url=None,
        created_at=None, disabled_by=None, entry_type=None,
    )
    base.update(kw)
    return NS(**base)


def entity(entity_id, device_id="d1", disabled_by=None, device_class=None, entity_category=None):
    return NS(entity_id=entity_id, device_id=device_id, disabled_by=disabled_by, device_class=device_class,
              original_device_class=None, entity_category=entity_category)


def state(value, last_updated=None, **attributes):
    return NS(state=value, attributes=attributes, last_updated=last_updated)


def entry(domain, **data):
    return NS(domain=domain, data=data)


def build(inventory, devices, entities=(), states=None, areas=None, entries=None, patterns=PATTERNS, local=None):
    return inventory.build_inventory(devices, entities, states or {}, areas or {}, entries or {}, patterns, local)


def one(inventory, dev, **kw):
    records = build(inventory, [dev], **kw)
    assert len(records) == 1
    return records[0]


# --- which devices are listed -------------------------------------------------

def test_device_known_only_by_a_mac_connection_is_listed(inventory):
    dev = device(identifiers=set(), connections={("mac", "AA:BB:CC:DD:EE:FF")})
    assert one(inventory, dev)["mac"] == "aa:bb:cc:dd:ee:ff"


def test_device_with_no_identifiers_and_no_connections_is_skipped(inventory):
    assert build(inventory, [device(identifiers=set())]) == []


def test_disabled_device_is_skipped(inventory):
    assert build(inventory, [device(disabled_by="user")]) == []


def test_records_are_sorted_by_name(inventory):
    records = build(inventory, [device("a", "zeta"), device("b", "Alpha"), device("c", "beta")])
    assert [r["name"] for r in records] == ["Alpha", "beta", "zeta"]


# --- classification -----------------------------------------------------------

def test_matched_device_gets_its_category(inventory):
    record = one(inventory, device(name="Smart Bulb"))
    assert (record["kind"], record["category"], record["matched_by"]) == ("device", "lighting", "name_pattern")


def test_unmatched_device(inventory):
    record = one(inventory, device(name="Mystery Box"))
    assert (record["kind"], record["category"]) == ("device", "unmatched")


def test_filtered_entry_is_software_not_a_device(inventory):
    record = one(inventory, device(name="Samba", model="Home Assistant App"))
    assert (record["kind"], record["category"]) == ("software", None)
    assert inventory.visible_devices([record]) == []


def test_local_pattern_wins(inventory):
    local = {"patterns": [{"category": "printer", "patterns": ["smart bulb"]}]}
    record = one(inventory, device(name="Smart Bulb"), local=local)
    assert (record["category"], record["matched_by"], record["matched_detail"]) == ("printer", "local_pattern", "smart bulb")


def test_override_wins(inventory):
    record = one(inventory, device(name="Smart Bulb"), local={"overrides": {"d1": "printer"}})
    assert (record["category"], record["matched_by"]) == ("printer", "override")


def test_entities_are_evidence(inventory):
    record = one(inventory, device(name="Printer Cam"), entities=[entity("camera.a")], states={})
    assert (record["category"], record["matched_by"], record["matched_detail"]) == ("camera", "entity", "camera")


def test_disabled_entity_is_not_evidence(inventory):
    record = one(inventory, device(name="Mystery"), entities=[entity("camera.a", disabled_by="user")])
    assert record["category"] == "unmatched"


def test_integration_is_passed_to_the_classifier(inventory):
    patterns = simple_patterns(integrations={"wled": "lighting"})
    record = one(inventory, device(config_entries={"e1"}), entries={"e1": entry("wled")}, patterns=patterns)
    assert (record["category"], record["matched_by"]) == ("lighting", "integration")


def test_name_by_user_is_the_name(inventory):
    assert one(inventory, device(name="raw", name_by_user="Desk Lamp"))["name"] == "Desk Lamp"


# --- area, integration, protocol ---------------------------------------------

def test_area_name_is_resolved(inventory):
    record = one(inventory, device(area_id="office"), areas={"office": "Office"})
    assert (record["area_id"], record["area"]) == ("office", "Office")


def test_no_area(inventory):
    record = one(inventory, device())
    assert (record["area_id"], record["area"]) == (None, None)


def test_integrations_from_config_entries(inventory):
    dev = device(config_entries={"e1"}, primary_config_entry="e1")
    record = one(inventory, dev, entries={"e1": entry("zha")})
    assert (record["integration"], record["integrations"], record["protocol"]) == ("zha", ["zha"], "zigbee")


def test_integration_from_single_config_entry_id(inventory):
    """Registry model since 2026.8: one config_entry_id per device."""
    dev = NS(**{**vars(device()), "config_entry_id": "e9"})
    assert one(inventory, dev, entries={"e9": entry("zwave_js")})["protocol"] == "zwave"


def test_new_registry_model_never_reads_the_deprecated_fields(inventory):
    """Reading config_entries or primary_config_entry on 2026.8+ is slow and deprecated."""
    class Device:
        def __init__(self):
            vars(self).update({k: v for k, v in vars(device()).items() if k not in ("config_entries", "primary_config_entry")})
            self.config_entry_id = "e9"

        @property
        def config_entries(self):
            raise AssertionError("deprecated field was read")

        primary_config_entry = config_entries

    assert one(inventory, Device(), entries={"e9": entry("zha")})["integrations"] == ["zha"]


def test_old_registry_model_puts_the_primary_entry_first(inventory):
    dev = device(config_entries=["e1", "e2"], primary_config_entry="e2")
    record = one(inventory, dev, entries={"e1": entry("mqtt"), "e2": entry("esphome")})
    assert (record["integration"], record["integrations"]) == ("esphome", ["esphome", "mqtt"])


@pytest.mark.parametrize(
    "connections, expected",
    [({("zigbee", "00:11")}, "zigbee"), ({("bluetooth", "AA:BB:CC:DD:EE:FF")}, "bluetooth"),
     ({("mac", "AA:BB:CC:DD:EE:FF")}, "network"), (set(), None)],
)
def test_protocol_falls_back_on_connection_type(inventory, connections, expected):
    assert one(inventory, device(connections=connections))["protocol"] == expected


# --- IP and MAC ---------------------------------------------------------------

def test_ip_from_config_entry_host(inventory):
    dev = device(config_entries={"e1"})
    assert one(inventory, dev, entries={"e1": entry("wled", host="192.0.2.25")})["ip"] == "192.0.2.25"


def test_ip_from_config_entry_url(inventory):
    dev = device(config_entries={"e1"})
    assert one(inventory, dev, entries={"e1": entry("dlna_dmr", url="http://192.0.2.201:2326/device.xml")})["ip"] == "192.0.2.201"


def test_hostname_in_config_entry_is_not_an_ip(inventory):
    dev = device(config_entries={"e1"})
    assert one(inventory, dev, entries={"e1": entry("matter", url="ws://core-matter-server:5580/ws")})["ip"] is None


def test_ip_from_state_attribute(inventory):
    record = one(inventory, device(), entities=[entity("light.a")], states={"light.a": state("on", ip_address="192.0.2.7")})
    assert record["ip"] == "192.0.2.7"


def test_ip_from_ip_sensor(inventory):
    record = one(inventory, device(), entities=[entity("sensor.thing_ip")], states={"sensor.thing_ip": state("192.0.2.8")})
    assert record["ip"] == "192.0.2.8"


def test_ip_from_configuration_url(inventory):
    assert one(inventory, device(configuration_url="http://192.0.2.9/"))["ip"] == "192.0.2.9"


def test_config_entry_host_beats_other_sources(inventory):
    dev = device(config_entries={"e1"}, configuration_url="http://192.0.2.9/")
    assert one(inventory, dev, entries={"e1": entry("esphome", host="192.0.2.1")})["ip"] == "192.0.2.1"


@pytest.mark.parametrize("bad", ["not-an-ip", "", "127.0.0.1", "0.0.0.0", "999.1.1.1", None, 5])
def test_invalid_ip_is_rejected(inventory, bad):
    assert inventory.valid_ip(bad) is None


@pytest.mark.parametrize("raw", ["AA:BB:CC:DD:EE:FF", "aa-bb-cc-dd-ee-ff", "aabbccddeeff"])
def test_mac_is_normalised(inventory, raw):
    assert inventory.norm_mac(raw) == "aa:bb:cc:dd:ee:ff"


@pytest.mark.parametrize("bad", ["aa:bb:cc", "zz:bb:cc:dd:ee:ff", None, 12])
def test_bad_mac_is_none(inventory, bad):
    assert inventory.norm_mac(bad) is None


# --- online, battery, signal, last seen ---------------------------------------

def test_online_when_any_entity_is_live(inventory):
    record = one(inventory, device(), entities=[entity("light.a"), entity("sensor.b")],
                 states={"light.a": state("unavailable"), "sensor.b": state("12")})
    assert record["online"] is True


def test_offline_when_every_entity_is_unavailable_or_unknown(inventory):
    record = one(inventory, device(), entities=[entity("light.a"), entity("sensor.b")],
                 states={"light.a": state("unavailable"), "sensor.b": state("unknown")})
    assert record["online"] is False


def test_online_is_unknown_without_entities(inventory):
    assert one(inventory, device())["online"] is None


def test_disabled_entities_do_not_count(inventory):
    record = one(inventory, device(), entities=[entity("light.a", disabled_by="user")], states={"light.a": state("on")})
    assert (record["online"], record["entity_count"]) == (None, 0)


def test_battery_is_the_lowest_level(inventory):
    record = one(inventory, device(), entities=[entity("sensor.b1"), entity("sensor.b2")],
                 states={"sensor.b1": state("80", device_class="battery"), "sensor.b2": state("15.5", device_class="battery")})
    assert record["battery"] == 15.5


def test_battery_ignores_other_sensors_and_bad_values(inventory):
    record = one(inventory, device(), entities=[entity("sensor.t"), entity("sensor.b")],
                 states={"sensor.t": state("5", device_class="temperature"), "sensor.b": state("unavailable", device_class="battery")})
    assert (record["battery"], record["battery_low"]) == (None, None)


def test_battery_low_binary_sensor(inventory):
    record = one(inventory, device(), entities=[entity("binary_sensor.b")],
                 states={"binary_sensor.b": state("on", device_class="battery")})
    assert record["battery_low"] is True


def test_signal_in_dbm(inventory):
    record = one(inventory, device(), entities=[entity("sensor.rssi")],
                 states={"sensor.rssi": state("-61", device_class="signal_strength", unit_of_measurement="dBm")})
    assert record["signal"] == -61.0


def test_signal_in_percent_is_not_dbm(inventory):
    record = one(inventory, device(), entities=[entity("sensor.rssi")],
                 states={"sensor.rssi": state("70", device_class="signal_strength", unit_of_measurement="%")})
    assert record["signal"] is None


def test_last_seen_is_the_newest_update(inventory):
    old = datetime(2026, 12, 1, tzinfo=timezone.utc)
    new = datetime(2026, 12, 11, 7, 53, tzinfo=timezone.utc)
    record = one(inventory, device(), entities=[entity("light.a"), entity("sensor.b")],
                 states={"light.a": state("on", last_updated=old), "sensor.b": state("1", last_updated=new)})
    assert record["last_seen"] == new.isoformat()


# --- mirrors and parents ------------------------------------------------------

def test_network_mirror_of_a_real_device_is_hidden(inventory):
    mac = {("mac", "AA:BB:CC:DD:EE:FF")}
    real = device("real", "Printer", connections=mac, config_entries={"e1"})
    mirror = device("mirror", "printer-lan", connections=mac, config_entries={"e2"})
    records = build(inventory, [real, mirror], entries={"e1": entry("brother"), "e2": entry("nmap_tracker")})
    by_id = {r["id"]: r for r in records}
    assert (by_id["mirror"]["hidden"], by_id["mirror"]["mirror_of"]) == (True, "real")
    assert by_id["real"]["hidden"] is False
    assert [r["id"] for r in inventory.visible_devices(records)] == ["real"]


def test_mirror_without_a_real_twin_stays(inventory):
    dev = device(connections={("mac", "AA:BB:CC:DD:EE:FF")}, config_entries={"e2"})
    assert one(inventory, dev, entries={"e2": entry("nmap_tracker")})["hidden"] is False


def test_two_real_devices_sharing_a_mac_both_stay(inventory):
    mac = {("mac", "AA:BB:CC:DD:EE:FF")}
    records = build(inventory, [device("a", connections=mac, config_entries={"e1"}), device("b", connections=mac, config_entries={"e2"})],
                    entries={"e1": entry("esphome"), "e2": entry("switchbot")})
    assert [r["hidden"] for r in records] == [False, False]


def test_parent_device_is_carried(inventory):
    assert one(inventory, device(via_device_id="hub1"))["via_device_id"] == "hub1"


# --- grouping and numbers -----------------------------------------------------

def test_by_category_and_stats(inventory):
    records = build(inventory, [
        device("a", "Smart Bulb"),
        device("b", "Mystery"),
        device("c", "Samba", model="Home Assistant App"),
        device("d", "Dead Bulb"),
    ], entities=[entity("light.d", "d")], states={"light.d": state("unavailable")})
    assert {k: [r["id"] for r in v] for k, v in inventory.by_category(records).items()} == {
        "lighting": ["d", "a"], "unmatched": ["b"],
    }
    assert inventory.stats(records) == {
        "total": 4, "devices": 3, "software": 1, "hidden": 0, "matched": 2, "unmatched": 1, "offline": 1,
    }


def test_record_is_json_serialisable(inventory):
    import json

    dev = device(created_at=datetime(2026, 1, 1, tzinfo=timezone.utc), entry_type=NS(value="service"))
    record = one(inventory, dev)
    assert json.loads(json.dumps(record))["created_at"] == "2026-01-01T00:00:00+00:00"
    assert record["entry_type"] == "service"


# --- near MAC -------------------------------------------------------------------

@pytest.mark.parametrize(
    "a, b, expected",
    [
        ("aa:bb:cc:dd:ee:10", "aa:bb:cc:dd:ee:12", True),   # ESP32 Wi-Fi MAC and its Bluetooth MAC
        ("aa:bb:cc:dd:ee:10", "aa:bb:cc:dd:ee:10", True),
        ("aa:bb:cc:dd:ee:10", "aa:bb:cc:dd:ee:15", False),  # too far apart
        ("aa:bb:cc:dd:ee:10", "aa:bb:cc:dd:ef:10", False),  # another device
        (None, "aa:bb:cc:dd:ee:10", False),
    ],
)
def test_near_mac(inventory, a, b, expected):
    assert inventory.near_mac(a, b) is expected


def test_bluetooth_scanner_entry_of_an_esp32_is_hidden(inventory):
    board = device("board", "Kitchen Proxy", connections={("mac", "AA:BB:CC:DD:EE:10")}, config_entries={"e1"})
    scanner = device("scanner", "Bluetooth Proxy", connections={("bluetooth", "AA:BB:CC:DD:EE:12")}, config_entries={"e2"})
    other = device("other", "Other Proxy", connections={("bluetooth", "AA:BB:CC:DD:EE:99")}, config_entries={"e2"})
    records = {r["id"]: r for r in build(inventory, [board, scanner, other], entries={"e1": entry("esphome"), "e2": entry("bluetooth")})}
    assert (records["scanner"]["hidden"], records["scanner"]["mirror_of"]) == (True, "board")
    assert records["other"]["hidden"] is False

# --- offline and low battery ------------------------------------------------------

def _problem_records(inventory):
    pats = simple_patterns(categories={"lighting": ["bulb"], "tracker": ["tag"], "mobile": ["phone"], "sensor": ["probe"]})
    devices = [device("a", "Dead Bulb"), device("b", "Live Bulb"), device("c", "Away Tag"), device("d", "Away Phone"),
               device("e", "Weak Probe"), device("f", "Flat Probe"), device("g", "Fine Probe"), device("h", "Low Flag Probe"),
               device("s", "Samba", entry_type="service")]
    entities = [entity("light.a", "a"), entity("light.b", "b"), entity("sensor.c", "c"), entity("sensor.d", "d"),
                entity("sensor.e", "e"), entity("sensor.f", "f"), entity("sensor.g", "g"), entity("binary_sensor.h", "h"), entity("sensor.s", "s")]
    states = {
        "light.a": state("unavailable"), "light.b": state("on"), "sensor.c": state("unavailable"), "sensor.d": state("unknown"),
        "sensor.e": state("20", device_class="battery"), "sensor.f": state("3", device_class="battery"),
        "sensor.g": state("21", device_class="battery"), "binary_sensor.h": state("on", device_class="battery"),
        "sensor.s": state("unavailable"),
    }
    return build(inventory, devices, entities=entities, states=states, patterns=pats)


def test_offline_devices_leave_out_phones_trackers_and_software(inventory):
    records = _problem_records(inventory)
    assert [r["name"] for r in inventory.offline_devices(records)] == ["Dead Bulb"]
    assert sorted(r["name"] for r in inventory.offline_devices(records, ignored=())) == ["Away Phone", "Away Tag", "Dead Bulb"]


def test_low_battery_is_at_or_under_the_threshold_weakest_first(inventory):
    records = _problem_records(inventory)
    assert [(r["name"], r["battery"]) for r in inventory.low_battery(records)] == [
        ("Low Flag Probe", None), ("Flat Probe", 3.0), ("Weak Probe", 20.0),
    ]
    assert [r["name"] for r in inventory.low_battery(records, threshold=5)] == ["Low Flag Probe", "Flat Probe"]


def test_hidden_mirrors_are_never_reported(inventory):
    mac = {("mac", "AA:BB:CC:DD:EE:FF")}
    real = device("real", "Printer", connections=mac, config_entries={"e1"})
    mirror = device("mirror", "printer-lan", connections=mac, config_entries={"e2"})
    records = build(inventory, [real, mirror], entities=[entity("sensor.m", "mirror")], states={"sensor.m": state("unavailable")},
                    entries={"e1": entry("brother"), "e2": entry("nmap_tracker")})
    assert inventory.offline_devices(records) == []
