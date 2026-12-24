"""Catalog key -> Garmin Connect exercise. Contract: {key: {"category": str, "name": str, "pl": str, "en": str}}.

`pl` is Garmin's official Polish translation (connect.garmin.com/web-translations/exercise_types),
`en` the name from the `garminconnect` catalogue. "approx": "1" means Garmin has no such exercise and this
is the closest one. Custom and unknown keys have no entry: use `lookup`, which returns None for them.
"""

from __future__ import annotations

from typing import Iterable, Optional

from .catalog import CATALOG
from .i18n import en_of


def _g(category: str, name: str, pl: str, en: str, approx: bool = False) -> dict[str, str]:
    entry = {"category": category, "name": name, "pl": pl, "en": en}
    return {**entry, "approx": "1"} if approx else entry


GARMIN: dict[str, dict[str, str]] = {
    "bss": _g("LUNGE", "DUMBBELL_BULGARIAN_SPLIT_SQUAT",
        "Przysiady bułgarskie z hantlami", "Dumbbell Bulgarian Split Squat"),
    "goblet_squat": _g("SQUAT", "GOBLET_SQUAT",
        "Goblet Squat", "Goblet Squat"),
    "back_squat": _g("SQUAT", "BARBELL_BACK_SQUAT",
        "Przysiady tylne ze sztangą", "Barbell Back Squat"),
    "front_squat": _g("SQUAT", "BARBELL_FRONT_SQUAT",
        "Przysiady przednie ze sztangą", "Barbell Front Squat"),
    "landmine_squat": _g("SQUAT", "GOBLET_SQUAT",
        "Goblet Squat", "Goblet Squat", True),
    "reverse_lunge": _g("LUNGE", "DUMBBELL_REVERSE_LUNGE",
        "Zakroki z hantlami", "Dumbbell Reverse Lunge"),
    "step_up": _g("SQUAT", "DUMBBELL_STEP_UP",
        "Wchodzenie na podwyższenie z hantlami", "Dumbbell Step-up"),
    "cossack_squat": _g("LUNGE", "WEIGHTED_SIDE_LUNGE",
        "Wypady boczne (z obciążeniem)", "Weighted Side Lunge", True),
    "rdl": _g("DEADLIFT", "ROMANIAN_DEADLIFT",
        "Rumuński martwy ciąg", "Romanian Deadlift"),
    "deadlift": _g("DEADLIFT", "BARBELL_DEADLIFT",
        "Martwy ciąg ze sztangą", "Barbell Deadlift"),
    "single_leg_rdl": _g("DEADLIFT", "SINGLE_LEG_ROMANIAN_DEADLIFT_WITH_DUMBBELL",
        "Rumuński martwy ciąg jednonóż z hantlami", "Single-leg Romanian Deadlift with Dumbbell"),
    "hip_thrust": _g("HIP_RAISE", "BARBELL_HIP_THRUST_WITH_BENCH",
        "Wyrzut biodrem ze sztangą w oparciu o ławkę", "Barbell Hip Thrust with Bench"),
    "kb_swing": _g("HIP_RAISE", "KETTLEBELL_SWING",
        "Wymachy odważnikiem", "Kettlebell Swing"),
    "ring_leg_curl": _g("SUSPENSION", "HAMSTRING_CURL",
        "Uginanie nóg na taśmach podwieszanych", "Suspension Hamstring Curl", True),
    "calf_raise": _g("CALF_RAISE", "STANDING_DUMBBELL_CALF_RAISE",
        "Wznosy łydek z hantlem stojąc", "Standing Dumbbell Calf Raise"),
    "bench_press": _g("BENCH_PRESS", "BARBELL_BENCH_PRESS",
        "Wyciskanie sztangi na ławce", "Barbell Bench Press"),
    "db_bench_press": _g("BENCH_PRESS", "DUMBBELL_BENCH_PRESS",
        "Wyciskanie hantli na ławce", "Dumbbell Bench Press"),
    "incline_db_press": _g("BENCH_PRESS", "INCLINE_DUMBBELL_BENCH_PRESS",
        "Wyciskanie hantli na ławce dodatniej", "Incline Dumbbell Bench Press"),
    "ring_push_up": _g("PUSH_UP", "RING_PUSH_UP",
        "Pompki na kółkach gimnastycznych", "Ring Push-up"),
    "push_up": _g("PUSH_UP", "PUSH_UP",
        "Pompki", "Push-up"),
    "db_fly": _g("FLYE", "DUMBBELL_FLYE",
        "Rozpiętki z hantlami", "Dumbbell Fly"),
    "db_shoulder_press": _g("SHOULDER_PRESS", "SEATED_DUMBBELL_SHOULDER_PRESS",
        "Wyciskanie hantli siedząc (żołnierskie)", "Seated Dumbbell Shoulder Press"),
    "ohp": _g("SHOULDER_PRESS", "OVERHEAD_BARBELL_PRESS",
        "Wyciskanie sztangi nad głowę", "Barbell Overhead Press"),
    "landmine_press": _g("SHOULDER_PRESS", "STANDING_LANDMINE_PRESS",
        "Wyciskanie półsztangi na stojąco", "Standing Landmine Press"),
    "row": _g("ROW", "DUMBBELL_ROW",
        "Wiosłowanie hantlami", "Dumbbell Row"),
    "barbell_row": _g("ROW", "BARBELL_ROW",
        "Wiosłowanie sztangą", "Barbell Row"),
    "cable_row": _g("ROW", "SEATED_CABLE_ROW",
        "Wiosłowanie z linką wyciągu dolnego siedząc", "Seated Cable Row"),
    "ring_row": _g("ROW", "RING_ROW",
        "Wiosłowanie na kółkach gimnastycznych", "Ring Row"),
    "landmine_row": _g("ROW", "T_BAR_ROW",
        "Wiosłowanie sztangą T-bar", "T-Bar Row", True),
    "lat_pulldown": _g("PULL_UP", "LAT_PULLDOWN",
        "Ściąganie drążka wyciągu", "Lat Pull-down"),
    "straight_arm_pulldown": _g("PULL_UP", "STRAIGHT_ARM_PULLDOWN",
        "Ściąganie drążka wyciągu z wyprostowanymi ramionami", "Straight-arm Pull-down"),
    "pull_up": _g("PULL_UP", "PULL_UP",
        "Podciąganie na drążku", "Pull-up"),
    "face_pull": _g("ROW", "FACE_PULL",
        "Przyciąganie do twarzy", "Face Pull"),
    "lateral_raise": _g("LATERAL_RAISE", "DUMBBELL_LATERAL_RAISE",
        "Wznosy wyprostowanych ramion z hantlami bokiem", "Dumbbell Lateral Raise"),
    "reverse_fly": _g("LATERAL_RAISE", "BENT_OVER_LATERAL_RAISE",
        "Wznosy wyprostowanych ramion bokiem w opadzie tułowia", "Bent-over Lateral Raise", True),
    "band_pull_apart": _g("BANDED_EXERCISES", "PULL_APART",
        "Rozciąganie gumy oporowej przed sobą", "Banded Pull Apart"),
    "curl": _g("CURL", "STANDING_EZ_BAR_BICEPS_CURL",
        "Uginanie ramion ze sztangą łamaną stojąc", "Standing EZ-Bar Biceps Curl"),
    "db_curl": _g("CURL", "STANDING_DUMBBELL_BICEPS_CURL",
        "Uginanie ramion z hantlami stojąc", "Standing Dumbbell Biceps Curl"),
    "hammer_curl": _g("CURL", "DUMBBELL_HAMMER_CURL",
        "Uginanie ramion z hantlami w chwycie młotkowym", "Dumbbell Hammer Curl"),
    "triceps": _g("TRICEPS_EXTENSION", "EZ_BAR_OVERHEAD_TRICEPS_EXTENSION",
        "Wyprost tricepsów ze sztangą łamaną nad głowę", "EZ-Bar Overhead Triceps Extension"),
    "pushdown": _g("TRICEPS_EXTENSION", "TRICEPS_PRESSDOWN",
        "Wyciskanie tricepsów z linką wyciągu górnego nachwytem", "Triceps Press-down"),
    "sit_up": _g("SIT_UP", "WEIGHTED_SIT_UP",
        "Brzuszki (z obciążeniem)", "Weighted Sit-up"),
    "copenhagen": _g("PLANK", "SIDE_PLANK_WITH_FEET_ON_BENCH",
        "Deska boczna ze stopami na ławce", "Side Plank with Feet on Bench", True),
    "plank": _g("PLANK", "PLANK",
        "Deska", "Plank"),
    "side_plank": _g("PLANK", "SIDE_PLANK",
        "Deska boczna", "Side Plank"),
    "dead_bug": _g("HIP_STABILITY", "DEAD_BUG",
        "Martwy robak", "Dead Bug"),
    "pallof_press": _g("CORE", "CABLE_CORE_PRESS",
        "Wyciskanie tułowia na wyciągu", "Cable Core Press", True),
    "side_bend": _g("CORE", "CABLE_SIDE_BEND",
        "Skłony boczne z linką wyciągu dolnego", "Cable Side Bend"),
    "hanging_knee_raise": _g("LEG_RAISE", "HANGING_KNEE_RAISE",
        "Wznosy kolan w zwisie na drążku", "Hanging Knee Raise"),
    "carry": _g("CARRY", "FARMERS_WALK",
        'Spacer farmera', "Farmer's Walk"),
    "ball_slam": _g("PLYO", "MEDICINE_BALL_SLAM",
        "Rzuty piłką lekarską o podłogę", "Medicine Ball Slam"),
}


def catalog_key(key: str, name: Optional[str] = None, aliases: Iterable[str] = ()) -> Optional[str]:
    """The catalogue exercise behind a program or custom entry: by key, then by name, then by alias."""
    if key in GARMIN:
        return key
    if name:
        wanted = name.casefold()
        for k, e in CATALOG.items():
            if wanted in (k, e["name"].casefold(), en_of(e["name"]).casefold()):
                return k
    wanted_aliases = {a.casefold() for a in (name, *aliases) if a}
    for k, e in CATALOG.items():
        if wanted_aliases & {a.casefold() for a in e["aliases"]}:
            return k
    return None


def lookup(key: str, name: Optional[str] = None, aliases: Iterable[str] = ()) -> Optional[dict[str, str]]:
    found = catalog_key(key, name, aliases)
    return GARMIN.get(found) if found else None
