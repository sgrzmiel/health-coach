"""Garmin names and how-to guides for exercises."""

import pytest
from fastapi import HTTPException
from garminconnect import exercises as garmin_exercises

from app.v2 import gymlab
from app.v2.catalog import CATALOG
from app.v2.garmin_names import GARMIN, lookup
from app.v2.guides import GUIDES


def test_every_catalog_exercise_has_a_valid_garmin_name():
    valid = {(e["category"], e["exercise"]) for e in garmin_exercises.EXERCISES}
    assert set(GARMIN) == set(CATALOG)
    for key, entry in GARMIN.items():
        assert (entry["category"], entry["name"]) in valid, key
        assert entry["pl"] and entry["en"], key


def test_every_catalog_exercise_has_a_guide():
    assert set(GUIDES) == set(CATALOG)
    for key, guide in GUIDES.items():
        assert guide["setup"], key
        assert 3 <= len(guide["steps"]) <= 5, key
        assert 1 <= len(guide["mistakes"]) <= 3, key


def test_unknown_custom_exercise_gets_no_garmin_name():
    assert lookup("moje_cwiczenie", "Moje ćwiczenie") is None
    assert lookup("old_key", aliases=["BARBELL_HIP_THRUST"]) == GARMIN["hip_thrust"]
    assert lookup("plank", aliases=["PLANK"]) == GARMIN["plank"]


def test_guide_and_index(monkeypatch):
    custom = {"key": "moje", "name": "Moje", "pattern": "core", "muscles": [], "equipment": [], "aliases": []}
    monkeypatch.setattr(gymlab, "library", lambda: {**CATALOG, "moje": custom})

    guide = gymlab.exercise_guide("bss")
    assert guide["garmin"]["name"] == "DUMBBELL_BULGARIAN_SPLIT_SQUAT"
    assert len(guide["images"]) == 2 and guide["images"][0].startswith("https://raw.githubusercontent.com/")
    assert gymlab.exercise_guide("cossack_squat")["images"] == []

    empty = gymlab.exercise_guide("moje")
    assert empty["garmin"] is None and empty["steps"] == []

    index = gymlab.garmin_index()
    assert index["names"]["przysiad bułgarski"] == "bss"
    assert "moje" not in index["items"]

    with pytest.raises(HTTPException):
        gymlab.exercise_guide("nie_ma")
