"""Exercise library for the home gym. Data only."""

from __future__ import annotations

from typing import Optional

# Equipment tag -> Polish label shown in the API.
EQUIPMENT_LABELS = {
    "rack": "rack", "bench": "ławka", "barbell": "sztanga", "ez_bar": "gryf łamany",
    "dumbbell": "hantle", "plates": "talerze", "kettlebell": "kettlebell", "cable": "wyciąg",
    "landmine": "landmine", "rings": "kółka", "straps": "paski", "bands": "gumy", "mat": "mata",
    "ball": "slam ball", "pullup_bar": "drążek", "bike": "trenażer",
}

PATTERNS = ("squat", "lunge", "hinge", "calf", "horizontal_push", "vertical_push", "horizontal_pull",
            "vertical_pull", "shoulders", "biceps", "triceps", "core", "carry", "power")

# Rest between sets by movement pattern, seconds.
REST_BY_PATTERN = {
    "squat": 150, "lunge": 120, "hinge": 150, "horizontal_push": 150, "vertical_push": 120,
    "horizontal_pull": 90, "vertical_pull": 90, "carry": 90, "power": 90,
}
DEFAULT_REST_S = 60


def _e(key: str, name: str, pattern: str, muscles: str, equipment: str = "", sets: int = 3,
       reps: str = "8-12", rule: str = "reps_first", step: float = 2.5, aliases: str = "",
       cue: Optional[str] = None) -> dict:
    return {"key": key, "name": name, "pattern": pattern, "muscles": muscles.split(", "),
            "equipment": equipment.split(), "sets": sets, "reps": reps, "rule": rule, "step_kg": step,
            "aliases": aliases.split(), "cue": cue, "rest_s": REST_BY_PATTERN.get(pattern, DEFAULT_REST_S)}


_ALL = [
    # legs
    _e("bss", "Przysiad bułgarski", "lunge", "czworogłowe, pośladki", "dumbbell bench", reps="10-12", step=2,
       aliases="DUMBBELL_BULGARIAN_SPLIT_SQUAT BARBELL_BULGARIAN_SPLIT_SQUAT", cue="Zawsze pierwszy, na świeżo."),
    _e("goblet_squat", "Przysiad goblet", "squat", "czworogłowe, pośladki", "kettlebell",
       aliases="GOBLET_SQUAT"),
    _e("back_squat", "Przysiad ze sztangą na plecach", "squat", "czworogłowe, pośladki", "barbell plates rack",
       reps="6-10", aliases="BARBELL_BACK_SQUAT BARBELL_SQUAT"),
    _e("front_squat", "Przysiad przedni", "squat", "czworogłowe, core", "barbell plates rack", reps="6-10",
       aliases="BARBELL_FRONT_SQUAT"),
    _e("landmine_squat", "Przysiad z landmine", "squat", "czworogłowe, pośladki", "landmine plates barbell"),
    _e("reverse_lunge", "Zakrok z hantlami", "lunge", "czworogłowe, pośladki", "dumbbell",
       aliases="DUMBBELL_REVERSE_LUNGE REVERSE_LUNGE"),
    _e("step_up", "Wejścia na ławkę", "lunge", "czworogłowe, pośladki", "dumbbell bench",
       aliases="DUMBBELL_STEP_UP STEP_UP"),
    _e("cossack_squat", "Przysiad kozacki", "lunge", "przywodziciele, pośladki", "kettlebell", reps="6-10",
       aliases="COSSACK_SQUAT"),
    _e("rdl", "Martwy ciąg rumuński (RDL)", "hinge", "dwugłowe uda, pośladki", "barbell plates", reps="8-10",
       rule="load_step", aliases="ROMANIAN_DEADLIFT"),
    _e("deadlift", "Martwy ciąg klasyczny", "hinge", "pośladki, dwugłowe uda, plecy", "barbell plates",
       reps="5-8", rule="load_step", aliases="BARBELL_DEADLIFT DEADLIFT"),
    _e("single_leg_rdl", "RDL na jednej nodze", "hinge", "dwugłowe uda, pośladki", "dumbbell", step=2,
       aliases="SINGLE_LEG_ROMANIAN_DEADLIFT"),
    _e("hip_thrust", "Hip thrust ze sztangą", "hinge", "pośladki, dwugłowe uda", "barbell plates bench",
       rule="load_step", aliases="BARBELL_HIP_THRUST HIP_THRUST", cue="Łopatki na ławce, pauza u góry."),
    _e("kb_swing", "Kettlebell swing", "hinge", "pośladki, dwugłowe uda", "kettlebell", reps="12-20", rule="hold",
       aliases="KETTLEBELL_SWING"),
    _e("ring_leg_curl", "Uginanie nóg na kółkach", "hinge", "dwugłowe uda", "rings mat", reps="6-12", rule="hold",
       aliases="LEG_CURL", cue="Biodra cały czas w górze."),
    _e("calf_raise", "Wspięcia na palce stojąc", "calf", "łydki", "dumbbell", reps="15-20", rule="hold",
       aliases="CALF_RAISE STANDING_CALF_RAISE"),
    # push
    _e("bench_press", "Wyciskanie leżąc", "horizontal_push", "klatka, triceps", "barbell plates bench rack",
       reps="6-10", rule="reps_target", aliases="BENCH_PRESS"),
    _e("db_bench_press", "Wyciskanie hantli leżąc", "horizontal_push", "klatka, triceps", "dumbbell bench",
       step=2, aliases="DUMBBELL_BENCH_PRESS"),
    _e("incline_db_press", "Wyciskanie hantli na skosie", "horizontal_push", "klatka, barki", "dumbbell bench",
       step=2, aliases="INCLINE_DUMBBELL_BENCH_PRESS"),
    _e("ring_push_up", "Pompki na kółkach", "horizontal_push", "klatka, triceps, core", "rings", rule="hold",
       aliases="RING_PUSH_UP"),
    _e("push_up", "Pompki", "horizontal_push", "klatka, triceps", reps="10-20", rule="hold", aliases="PUSH_UP"),
    _e("db_fly", "Rozpiętki z hantlami", "horizontal_push", "klatka", "dumbbell bench", reps="10-15", rule="slow",
       step=2, aliases="DUMBBELL_FLYE"),
    _e("db_shoulder_press", "Wyciskanie hantli nad głowę siedząc", "vertical_push", "barki, triceps",
       "dumbbell bench", step=2, aliases="DUMBBELL_SHOULDER_PRESS SEATED_DUMBBELL_SHOULDER_PRESS",
       cue="Zacznij lekko, 2 powtórzenia w zapasie."),
    _e("ohp", "Wyciskanie sztangi stojąc (OHP)", "vertical_push", "barki, triceps, core", "barbell plates rack",
       reps="6-10", aliases="OVERHEAD_PRESS BARBELL_SHOULDER_PRESS"),
    _e("landmine_press", "Wyciskanie landmine jednorącz", "vertical_push", "barki, klatka", "landmine barbell plates",
       aliases="LANDMINE_PRESS"),
    # pull
    _e("row", "Wiosłowanie (chwyt neutralny)", "horizontal_pull", "plecy, biceps", "dumbbell", rule="slow", step=2,
       aliases="ROW DUMBBELL_ROW"),
    _e("barbell_row", "Wiosłowanie sztangą", "horizontal_pull", "plecy, biceps", "barbell plates", rule="slow",
       aliases="BARBELL_ROW"),
    _e("cable_row", "Przyciąganie linki siedząc", "horizontal_pull", "plecy, biceps", "cable", rule="slow",
       aliases="SEATED_CABLE_ROW CABLE_ROW"),
    _e("ring_row", "Wiosłowanie na kółkach", "horizontal_pull", "plecy, biceps", "rings", rule="hold",
       aliases="INVERTED_ROW RING_ROW"),
    _e("landmine_row", "Wiosłowanie landmine", "horizontal_pull", "plecy", "landmine barbell plates", rule="slow",
       aliases="LANDMINE_ROW T_BAR_ROW"),
    _e("lat_pulldown", "Ściąganie drążka wyciągu", "vertical_pull", "najszerszy grzbietu, biceps", "cable",
       reps="10-12", rule="slow", aliases="LAT_PULLDOWN"),
    _e("straight_arm_pulldown", "Ściąganie linki prostymi rękami", "vertical_pull", "najszerszy grzbietu", "cable",
       reps="10-15", rule="slow", aliases="STRAIGHT_ARM_PULLDOWN"),
    _e("pull_up", "Podciąganie na drążku", "vertical_pull", "plecy, biceps", "pullup_bar", reps="4-8",
       aliases="PULL_UP CHIN_UP"),
    # shoulders and arms
    _e("face_pull", "Face pull", "shoulders", "tył barków, rotatory", "cable", reps="12-15", rule="slow",
       aliases="FACE_PULL"),
    _e("lateral_raise", "Wznosy bokiem", "shoulders", "barki", "dumbbell", reps="12-15", rule="hold",
       aliases="LATERAL_RAISE"),
    _e("reverse_fly", "Odwrotne rozpiętki", "shoulders", "tył barków", "dumbbell", reps="12-15", rule="hold",
       aliases="REVERSE_FLYE DUMBBELL_REVERSE_FLY"),
    _e("band_pull_apart", "Rozciąganie gumy przed klatką", "shoulders", "tył barków", "bands", reps="15-20",
       rule="hold", aliases="BAND_PULL_APART"),
    _e("curl", "Uginanie ramion (gryf EZ)", "biceps", "biceps", "ez_bar plates", reps="10-12", rule="slow",
       aliases="STANDING_EZ_BAR_BICEPS_CURL WIDE_GRIP_EZ_BAR_BICEPS_CURL"),
    _e("db_curl", "Uginanie ramion z hantlami", "biceps", "biceps", "dumbbell", reps="10-12", rule="slow", step=2,
       aliases="DUMBBELL_BICEPS_CURL"),
    _e("hammer_curl", "Uginanie młotkowe", "biceps", "biceps, przedramię", "dumbbell", reps="10-12", rule="slow",
       step=2, aliases="HAMMER_CURL DUMBBELL_HAMMER_CURL"),
    _e("triceps", "Wyprosty nad głową (gryf łamany)", "triceps", "triceps", "ez_bar plates", reps="10-12",
       rule="slow", step=2, aliases="EZ_BAR_OVERHEAD_TRICEPS_EXTENSION TRICEPS_EXTENSION"),
    _e("pushdown", "Prostowanie ramion na wyciągu", "triceps", "triceps", "cable", reps="10-15", rule="slow",
       aliases="TRICEPS_PUSHDOWN CABLE_PUSHDOWN"),
    # core, carry, power
    _e("sit_up", "Sit-up z obciążeniem", "core", "brzuch", "plates mat", reps="12-15", rule="hold",
       aliases="WEIGHTED_SIT_UP"),
    _e("copenhagen", "Copenhagen plank", "core", "przywodziciele, core", "bench", sets=2, reps="15-30 s",
       rule="hold", aliases="SIDE_PLANK_WITH_FEET_ON_BENCH COPENHAGEN_PLANK", cue="Progresuj powoli."),
    _e("plank", "Deska", "core", "core", "mat", reps="30-60 s", rule="hold"),
    _e("side_plank", "Deska boczna", "core", "skośne brzucha", "mat", reps="20-45 s", rule="hold",
       aliases="SIDE_PLANK"),
    _e("dead_bug", "Dead bug", "core", "core", "mat", reps="8-12", rule="hold", aliases="DEAD_BUG"),
    _e("pallof_press", "Pallof press", "core", "core antyrotacyjnie", "cable", reps="10-12", rule="hold",
       aliases="PALLOF_PRESS", cue="Na stronę. Tułów nie może się obrócić."),
    _e("side_bend", "Skłony boczne na wyciągu", "core", "skośne brzucha", "cable", reps="10-12", rule="hold",
       aliases="CABLE_SIDE_BEND"),
    _e("hanging_knee_raise", "Unoszenie kolan w zwisie", "core", "brzuch", "rings", reps="8-12", rule="hold",
       aliases="HANGING_KNEE_RAISE"),
    _e("carry", "Suitcase / farmer carry", "carry", "core, chwyt", "plates", reps="30-40 m", rule="hold",
       aliases="PLANK FARMERS_CARRY SUITCASE_CARRY CARRY", cue="W Garminie wybierz „Spacer farmera”."),
    _e("ball_slam", "Medicine ball slam", "power", "całe ciało", "ball", reps="10", rule="hold",
       aliases="SLAM MEDICINE_BALL_SLAM BALL_SLAM"),
]

CATALOG = {e["key"]: e for e in _ALL}
