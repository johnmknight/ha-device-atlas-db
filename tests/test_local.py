"""Tests for the user's own overrides and patterns."""
from __future__ import annotations

import pytest

CATS = ["camera", "lighting", "printer"]


@pytest.fixture(scope="session")
def local(request):
    from conftest import _load

    return _load("local")


def test_empty(local):
    assert local.empty() == {"overrides": {}, "patterns": []}


# --- overrides ------------------------------------------------------------------

def test_set_change_and_clear_override(local):
    data = local.empty()
    assert local.set_override(data, "d1", "camera", CATS) is True
    assert local.set_override(data, "d1", "camera", CATS) is False      # no change
    assert local.set_override(data, "d1", "printer", CATS) is True
    assert data["overrides"] == {"d1": "printer"}
    assert local.set_override(data, "d1", None, CATS) is True
    assert local.set_override(data, "d1", None, CATS) is False           # already clear
    assert data["overrides"] == {}


def test_override_rejects_unknown_category_and_empty_id(local):
    data = local.empty()
    with pytest.raises(ValueError, match="Unknown category"):
        local.set_override(data, "d1", "spaceship", CATS)
    with pytest.raises(ValueError, match="device id"):
        local.set_override(data, "", "camera", CATS)
    assert data == local.empty()


def test_unmatched_is_not_a_category_you_can_set(local):
    with pytest.raises(ValueError):
        local.set_override(local.empty(), "d1", "unmatched", CATS)


# --- patterns -------------------------------------------------------------------

def test_add_pattern_is_normalised(local):
    data = local.empty()
    assert local.add_pattern(data, "camera", "  Kiosk   Satellite ", CATS) is True
    assert data["patterns"] == [{"category": "camera", "patterns": ["kiosk satellite"]}]
    assert local.add_pattern(data, "camera", "KIOSK satellite", CATS) is False  # same pattern


def test_adding_a_pattern_to_another_category_moves_it(local):
    data = local.empty()
    local.add_pattern(data, "camera", "kiosk", CATS)
    local.add_pattern(data, "camera", "porch", CATS)
    assert local.add_pattern(data, "printer", "kiosk", CATS) is True
    assert data["patterns"] == [
        {"category": "camera", "patterns": ["porch"]},
        {"category": "printer", "patterns": ["kiosk"]},
    ]


def test_moving_the_last_pattern_removes_the_empty_group(local):
    data = local.empty()
    local.add_pattern(data, "camera", "kiosk", CATS)
    local.add_pattern(data, "printer", "kiosk", CATS)
    assert data["patterns"] == [{"category": "printer", "patterns": ["kiosk"]}]


@pytest.mark.parametrize("bad", ["", " ", "x", "y" * 81, None, 5, ["a"]])
def test_bad_patterns_are_rejected(local, bad):
    data = local.empty()
    with pytest.raises(ValueError):
        local.add_pattern(data, "camera", bad, CATS)
    assert data == local.empty()


def test_pattern_rejects_unknown_category(local):
    with pytest.raises(ValueError, match="Unknown category"):
        local.add_pattern(local.empty(), "spaceship", "kiosk", CATS)


def test_remove_pattern(local):
    data = local.empty()
    local.add_pattern(data, "camera", "kiosk", CATS)
    assert local.remove_pattern(data, "printer", "kiosk") is False    # wrong category
    assert local.remove_pattern(data, "camera", "nothing") is False
    assert local.remove_pattern(data, "camera", " KIOSK ") is True
    assert data["patterns"] == []
    assert local.remove_pattern(data, "camera", None) is False


# --- loading stored data --------------------------------------------------------

def test_clean_keeps_good_data(local):
    stored = {"overrides": {"d1": "camera"}, "patterns": [{"category": "printer", "patterns": ["Kiosk", "laser"]}]}
    assert local.clean(stored, CATS) == {
        "overrides": {"d1": "camera"},
        "patterns": [{"category": "printer", "patterns": ["kiosk", "laser"]}],
    }


@pytest.mark.parametrize("damaged", [None, [], "text", {"overrides": [], "patterns": {}}, {"patterns": [None, 3, {"category": "camera"}]}])
def test_clean_survives_damaged_data(local, damaged):
    assert local.clean(damaged, CATS) == local.empty()


def test_clean_drops_categories_that_no_longer_exist(local):
    stored = {
        "overrides": {"d1": "camera", "d2": "spaceship", 7: "camera"},
        "patterns": [{"category": "spaceship", "patterns": ["warp"]}, {"category": "camera", "patterns": ["x", "porch"]}],
    }
    assert local.clean(stored, CATS) == {
        "overrides": {"d1": "camera"},
        "patterns": [{"category": "camera", "patterns": ["porch"]}],
    }


# --- together with the classifier ------------------------------------------------

def test_local_data_drives_the_classifier(local, classifier, patterns):
    from conftest import make

    cats = classifier.category_names(patterns)
    data = local.empty()
    device = make(name="Kiosk Satellite", id="k1")
    assert classifier.classify(device, (), (), patterns, data).category == "unmatched"

    local.add_pattern(data, "display", "Kiosk Satellite", cats)
    assert classifier.classify(device, (), (), patterns, data).matched_by == "local_pattern"

    local.set_override(data, "k1", "speaker", cats)
    decision = classifier.classify(device, (), (), patterns, data)
    assert (decision.category, decision.matched_by) == ("speaker", "override")

    local.set_override(data, "k1", None, cats)
    local.remove_pattern(data, "display", "kiosk satellite")
    assert classifier.classify(device, (), (), patterns, data).category == "unmatched"
