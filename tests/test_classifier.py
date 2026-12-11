"""Tests for classify(), the function that decides what a device is.

These pin the order of the steps and each kind of evidence on hand-made
devices, and check the shipped pattern and rule files.
"""
from __future__ import annotations

import pytest

from conftest import make, simple_patterns

# --- the order of the steps -----------------------------------------------------

ALL = simple_patterns(
    categories={"printer": ["printer"], "lighting": ["lamp"]},
    maker={"switch": ("acme", ["acme"])},
    filters={"software": ["add-on"]},
    strong=[{"category": "camera", "any": [{"domain": "camera"}]}],
    weak=[{"category": "lighting", "any": [{"domain": "light"}]}],
    integrations={"wled": "lighting"},
    software_integrations=["music_assistant"],
)


def run(classifier, device, entities=(), integrations=(), local=None, patterns=ALL):
    decision = classifier.classify(device, entities, integrations, patterns, local)
    return decision.category, decision.matched_by


def test_override_beats_everything(classifier):
    device = make(name="printer add-on", manufacturer="Acme", id="d1", entry_type="service")
    local = {"overrides": {"d1": "lighting"}, "patterns": [{"category": "printer", "patterns": ["printer"]}]}
    assert run(classifier, device, [("camera", None, None)], ["wled"], local) == ("lighting", "override")


def test_local_pattern_beats_software_and_entities(classifier):
    device = make(name="Desk add-on", entry_type="service")
    local = {"patterns": [{"category": "printer", "patterns": ["desk"]}]}
    assert run(classifier, device, [("camera", None, None)], local=local) == ("printer", "local_pattern")


def test_software_beats_entities(classifier):
    assert run(classifier, make(name="Thing", entry_type="service"), [("camera", None, None)]) == (None, "software")
    assert run(classifier, make(name="Thing"), [("camera", None, None)], ["music_assistant"]) == (None, "software")
    assert run(classifier, make(name="Thing add-on"), [("camera", None, None)]) == (None, "software")


def test_strong_entity_beats_maker_pattern(classifier):
    assert run(classifier, make(name="Thing", manufacturer="Acme"), [("camera", None, None)]) == ("camera", "entity")


def test_maker_pattern_beats_integration(classifier):
    assert run(classifier, make(name="Thing", manufacturer="Acme"), integrations=["wled"]) == ("switch", "maker_pattern")


def test_integration_beats_weak_entity_and_name(classifier):
    assert run(classifier, make(name="Office printer"), [("light", None, None)], ["wled"]) == ("lighting", "integration")


def test_weak_entity_beats_name(classifier):
    assert run(classifier, make(name="Office printer"), [("light", None, None)]) == ("lighting", "entity_weak")


def test_name_pattern_is_last(classifier):
    assert run(classifier, make(name="Office printer")) == ("printer", "name_pattern")


def test_nothing_matches(classifier):
    assert run(classifier, make(name="zzz")) == ("unmatched", None)


# --- pattern matching -----------------------------------------------------------

@pytest.mark.parametrize(
    "pattern, text, expected",
    [
        ("led", "led strip", True),
        ("led", "kitchen leds", True),
        ("led", "wled-gledopto", False),      # inside a word
        ("led", "sledgehammer", False),
        ("light", "hex light", True),
        ("light", "knight home tech", False),
        ("mfc-", "brother mfc-l2760dw", True),  # a prefix may run on into the word
        ("hl-l", "hl-l3280cdw", True),
        ("nest hub", "google nest hub", True),
        ("LaserJet", "hp laserjet m14", True),  # case
        ("", "anything", False),
        ("  ", "anything", False),
    ],
)
def test_patterns_match_at_the_start_of_a_word(classifier, pattern, text, expected):
    assert classifier.matches(pattern, text) is expected


def test_maker_pattern_never_looks_at_the_name(classifier):
    """A user can call a camera "Acme printer"; that must not trigger a maker pack."""
    assert run(classifier, make(name="Acme", name_by_user="Acme thing")) == ("unmatched", None)
    assert run(classifier, make(name="x", model="Acme 3000")) == ("switch", "maker_pattern")


def test_name_by_user_replaces_name_for_generic_patterns(classifier):
    assert run(classifier, make(name="office printer", name_by_user="Desk Lamp")) == ("lighting", "name_pattern")


def test_higher_priority_pack_wins(classifier):
    patterns = simple_patterns(categories={"alpha": ["widget"], "beta": ["widget"]})
    assert run(classifier, make(name="widget"), patterns=patterns) == ("alpha", "name_pattern")
    for pack in patterns["packs"]:
        pack["priority"] = 90 if pack["category"] == "beta" else 50
    patterns["packs"].sort(key=lambda p: (-p["priority"], p["category"], p["file"]))
    assert run(classifier, make(name="widget"), patterns=patterns) == ("beta", "name_pattern")


# --- entity evidence ------------------------------------------------------------

def test_diagnostic_and_config_entities_are_not_evidence(classifier):
    """A status LED marked diagnostic does not make a hub a light."""
    assert run(classifier, make(name="zzz"), [("light", None, "diagnostic"), ("camera", None, "config")]) == ("unmatched", None)


def test_disabled_entities_are_not_evidence(classifier):
    entities = [{"domain": "camera", "device_class": None, "entity_category": None, "disabled": True}]
    assert run(classifier, make(name="zzz"), entities) == ("unmatched", None)


def test_entities_can_be_registry_entries(classifier):
    from types import SimpleNamespace as NS

    entity = NS(entity_id="camera.porch", device_class=None, original_device_class=None, entity_category=None, disabled_by=None)
    assert run(classifier, make(name="zzz"), [entity]) == ("camera", "entity")


def test_device_class_rule_and_original_device_class(classifier):
    from types import SimpleNamespace as NS

    patterns = simple_patterns(strong=[{"category": "garage", "any": [{"domain": "cover", "device_class": "garage"}]}])
    blind = NS(entity_id="cover.a", device_class=None, original_device_class="blind", entity_category=None, disabled_by=None)
    door = NS(entity_id="cover.b", device_class=None, original_device_class="garage", entity_category=None, disabled_by=None)
    assert run(classifier, make(name="zzz"), [blind], patterns=patterns) == ("unmatched", None)
    assert run(classifier, make(name="zzz"), [door], patterns=patterns) == ("garage", "entity")


def test_only_rule_ignores_neutral_entities(classifier):
    patterns = simple_patterns(weak=[{"category": "sensor", "only": ["sensor", "binary_sensor"]}])
    sensors = [("sensor", "temperature", None), ("number", None, None), ("button", None, None)]
    assert run(classifier, make(name="zzz"), sensors, patterns=patterns) == ("sensor", "entity_weak")
    assert run(classifier, make(name="zzz"), sensors + [("switch", None, None)], patterns=patterns) == ("unmatched", None)
    assert run(classifier, make(name="zzz"), [("button", None, None)], patterns=patterns) == ("unmatched", None)


def test_first_entity_rule_wins(classifier, patterns):
    """A doorbell has a camera too; the doorbell rule comes first."""
    entities = [("camera", None, None), ("event", "doorbell", None)]
    assert run(classifier, make(name="zzz"), entities, patterns=patterns) == ("doorbell", "entity")


# --- shipped data ---------------------------------------------------------------

def test_every_category_folder_is_a_category(classifier, patterns):
    folders = sorted(p.name for p in (classifier.DATA_DIR / "categories").iterdir() if p.is_dir())
    assert classifier.category_names(patterns) == folders
    assert len(folders) == 21


def test_every_category_has_an_icon(classifier, const, patterns):
    missing = [c for c in classifier.category_names(patterns) + ["unmatched"] if c not in const.CATEGORY_ICONS]
    assert missing == []


def test_no_icon_without_a_category(classifier, const, patterns):
    extra = set(const.CATEGORY_ICONS) - set(classifier.category_names(patterns)) - {"unmatched"}
    assert extra == set()


def test_rules_only_name_real_categories(classifier, patterns):
    known = set(classifier.category_names(patterns))
    rules = patterns["rules"]
    used = {rule["category"] for tier in ("strong", "weak") for rule in rules["entities"][tier]}
    used |= set(rules["integrations"].values())
    assert used - known == set()


def test_an_integration_is_not_both_a_category_and_software(patterns):
    rules = patterns["rules"]
    assert set(rules["integrations"]) & set(rules["software_integrations"]) == set()


def test_packs_are_sorted_by_priority(patterns):
    priorities = [pack["priority"] for pack in patterns["packs"]]
    assert priorities == sorted(priorities, reverse=True)


def test_pattern_files_are_valid(classifier):
    import json

    for folder in ("categories", "filters"):
        for path in (classifier.DATA_DIR / folder).rglob("*.json"):
            data = json.loads(path.read_text(encoding="utf-8"))
            assert isinstance(data.get("patterns"), list) and data["patterns"], path
            assert all(isinstance(p, str) and p.strip() for p in data["patterns"]), path


def test_no_filter_pattern_can_swallow_a_room_name(classifier, patterns):
    """A filter once held " room" and removed every device named after a room."""
    for name in ["guest room", "living room proxy", "sunroom lamp", "master bedroom"]:
        assert classifier.is_filtered(name, patterns["filters"]) is None, name
