"""Shared test helpers.

The integration package imports Home Assistant, which is not installed in the
test environment. The modules under test are pure Python, so they are loaded
by file path instead of through the package.
"""
from __future__ import annotations

import importlib
import sys
import types
from pathlib import Path
from types import SimpleNamespace

import pytest

REPO = Path(__file__).resolve().parent.parent
INTEGRATION = REPO / "custom_components" / "device_atlas"


PACKAGE = "device_atlas_under_test"


def _load(name: str):
    """Import one module of the integration as part of a stand-in package.

    The stand-in has the integration folder as its path but never runs the
    real __init__.py, so relative imports between the pure modules work.
    """
    if PACKAGE not in sys.modules:
        package = types.ModuleType(PACKAGE)
        package.__path__ = [str(INTEGRATION)]
        sys.modules[PACKAGE] = package
    return importlib.import_module(f"{PACKAGE}.{name}")


@pytest.fixture(scope="session")
def classifier():
    return _load("classifier")


@pytest.fixture(scope="session")
def inventory():
    return _load("inventory")


@pytest.fixture(scope="session")
def const():
    return _load("const")


@pytest.fixture(scope="session")
def patterns(classifier):
    """The pattern files that ship with the integration."""
    return classifier.load_patterns()


def as_device(row: dict) -> SimpleNamespace:
    """Turn a fixture row into something shaped like a registry device."""
    return SimpleNamespace(
        id=row["id"],
        identifiers={("fixture", row["id"])} if row["has_identifiers"] else set(),
        connections={(kind, row["id"]) for kind in row["connection_types"]},
        name_by_user=row["name_by_user"],
        name=row["name"],
        manufacturer=row["manufacturer"],
        model=row["model"],
        model_id=row["model_id"],
        entry_type=row["entry_type"],
    )


def make(name="", manufacturer="", model="", name_by_user=None, identifiers=True, id="x", connections=(), entry_type=None, model_id=None):
    """A hand-made device for the rule tests."""
    return SimpleNamespace(
        id=id,
        identifiers={("test", id)} if identifiers else set(),
        connections=set(connections),
        name_by_user=name_by_user,
        name=name,
        manufacturer=manufacturer,
        model=model,
        model_id=model_id,
        entry_type=entry_type,
    )


def simple_patterns(categories=None, maker=None, filters=None, strong=(), weak=(), integrations=None, software_integrations=()):
    """Build a patterns structure by hand, shaped like classifier.load_patterns().

    categories: {category: [pattern, ...]} become generic packs.
    maker:      {category: (manufacturer, [pattern, ...])} become manufacturer packs.
    """
    packs = [
        {"category": category, "manufacturer": "generic", "priority": 50, "patterns": list(pats), "file": "generic"}
        for category, pats in (categories or {}).items()
    ]
    packs += [
        {"category": category, "manufacturer": name, "priority": 60, "patterns": list(pats), "file": name}
        for category, (name, pats) in (maker or {}).items()
    ]
    packs.sort(key=lambda p: (-p["priority"], p["category"], p["file"]))
    names = {**{c: list(p) for c, p in (categories or {}).items()}}
    for category, (_name, pats) in (maker or {}).items():
        names.setdefault(category, []).extend(pats)
    return {
        "filters": dict(filters or {}),
        "categories": names,
        "packs": packs,
        "rules": {
            "entities": {"strong": list(strong), "weak": list(weak)},
            "integrations": dict(integrations or {}),
            "software_integrations": list(software_integrations),
        },
    }
