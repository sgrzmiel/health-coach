"""Today's workout variants: each is its own balanced session, built from owned equipment."""

from __future__ import annotations

import re

from .. import equipment
from .catalog import CATALOG
from .i18n import t

LEAD_KEYS = {"bss", "split_squat"}  # the owner's rule: Bulgarian split squat opens a leg session
LIGHT_LOAD = 0.8

# A slot is (candidate keys in order of preference, sets). The first doable candidate wins.
_BENCH = "bench_press db_bench_press ring_push_up push_up"
_ROW = "row cable_row ring_row"
_PRESS = "db_shoulder_press landmine_press ohp"
_PULLDOWN = "lat_pulldown straight_arm_pulldown pull_up ring_row"
_REAR = "face_pull reverse_fly band_pull_apart"
_CURL = "curl db_curl hammer_curl"
_TRICEPS = "triceps pushdown"

VARIANTS: dict[str, dict] = {
    "full": {"label": "Całe ciało"},
    "no_legs": {
        "label": "Bez nóg",
        "note": "Nogi odpoczywają: więcej wyciskania, przyciągania i core.",
        "slots": [(_BENCH, 3), (_ROW, 3), (_PRESS, 3), (_PULLDOWN, 3), (_REAR, 3), (_CURL, 2), (_TRICEPS, 2),
                  ("pallof_press dead_bug", 3), ("sit_up side_plank", 3)],
    },
    "upper": {
        "label": "Góra",
        "note": "Klatka, plecy, barki i ramiona.",
        "slots": [(_BENCH, 3), (_PULLDOWN, 3), (_PRESS, 3), (_ROW, 3), ("incline_db_press db_fly", 3),
                  (_REAR, 3), ("lateral_raise", 2), (_CURL, 3), (_TRICEPS, 3)],
    },
    "legs": {
        "label": "Nogi",
        "note": "Przysiad bułgarski na świeżo. Nie dzień przed mocną jazdą.",
        "slots": [("bss", 3), ("rdl single_leg_rdl", 3), ("hip_thrust kb_swing", 3),
                  ("goblet_squat step_up reverse_lunge", 2), ("ring_leg_curl single_leg_rdl", 2),
                  ("calf_raise", 3), ("copenhagen side_plank", 2)],
    },
    "core": {
        "label": "Core",
        "note": "Ok. 20 minut: antyrotacja, zgięcie, bok tułowia i noszenie.",
        "slots": [("pallof_press dead_bug", 3), ("sit_up dead_bug", 3), ("copenhagen side_plank", 2),
                  ("dead_bug plank", 2), ("side_bend side_plank", 2), ("carry", 3)],
    },
    "short": {
        "label": "Krótki (25 min)",
        "note": "Ok. 25 minut: cztery główne wzorce. Wyciskanie i wiosło łącz na zmianę.",
        "max_rest_s": 90,
        "slots": [("bss", 3), (_BENCH, 2), (_ROW, 2), ("rdl hip_thrust single_leg_rdl", 2)],
    },
    "light": {
        "label": "Lekki",
        "note": "Po 2 serie, ok. 80% ciężaru, 3-4 powtórzenia w zapasie. Bez progresji.",
        "max_rest_s": 90,
        "slots": [("bss", 2), (_ROW, 2), (_BENCH, 2), (_REAR, 2), ("dead_bug plank", 2),
                  ("pallof_press side_plank", 2)],
    },
}


def options() -> list[dict]:
    return [{"key": k, "label": t(v["label"])} for k, v in VARIANTS.items()]


def owned_tags() -> set[str]:
    tags: set[str] = set()
    for item in equipment.list_all():
        name = item["name"].casefold()
        if item["kind"] == "barbell" and ("łaman" in name or "curl bar" in name or re.search(r"\bez\b", name)):
            tags.add("ez_bar")
            continue
        tags.add(item["kind"])
        if "ball" in name or "piłk" in name:
            tags.add("ball")
        if ("drąż" in name and "podciąg" in name) or re.search(r"pull[- ]?up bar", name):
            tags.add("pullup_bar")
    return tags


def build(focus: str, program: dict, month: int) -> list[dict]:
    """Exercises for a variant. Program settings (load, cue, rest) win over the catalogue."""
    variant = VARIANTS[focus]
    entries: dict[str, dict] = {}
    for e in [e for d in program["days"] for e in d["exercises"]] + program["weekend_extras"]:
        entries.setdefault("bss" if e["key"] in LEAD_KEYS else e["key"], e)

    owned = owned_tags()
    chosen: dict[str, dict] = {}
    for candidates, sets in variant["slots"]:
        for key in candidates.split():
            own = entries.get(key)
            # The slam ball is not on the seeded equipment list: its place in the program proves it exists.
            doable = set(CATALOG[key]["equipment"]) - owned <= ({"ball"} if own else set())
            if key in chosen or not doable or month in (own or {}).get("skip_months", []):
                continue
            base = {k: v for k, v in CATALOG[key].items() if k not in ("pattern", "muscles", "equipment")}
            exercise = {**base, "weight_kg": None, **(own or {}), "sets": sets}
            if "max_rest_s" in variant:
                exercise["rest_s"] = min(exercise["rest_s"], variant["max_rest_s"])
            chosen[key] = exercise
            break
    return list(chosen.values())
