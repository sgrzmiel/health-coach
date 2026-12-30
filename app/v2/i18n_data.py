"""Static Polish -> English strings, grouped by domain so they can be reversed safely. Data only."""

EXERCISES = {
    "Przysiad bułgarski": "Bulgarian split squat",
    "Przysiad goblet": "Goblet squat",
    "Przysiad ze sztangą na plecach": "Barbell back squat",
    "Przysiad przedni": "Front squat",
    "Przysiad z landmine": "Landmine squat",
    "Zakrok z hantlami": "Dumbbell reverse lunge",
    "Wejścia na ławkę": "Bench step-up",
    "Przysiad kozacki": "Cossack squat",
    "Martwy ciąg rumuński (RDL)": "Romanian deadlift (RDL)",
    "Martwy ciąg klasyczny": "Conventional deadlift",
    "RDL na jednej nodze": "Single-leg RDL",
    "Hip thrust ze sztangą": "Barbell hip thrust",
    "Kettlebell swing": "Kettlebell swing",
    "Uginanie nóg na kółkach": "Ring leg curl",
    "Wspięcia na palce stojąc": "Standing calf raise",
    "Wyciskanie leżąc": "Bench press",
    "Wyciskanie hantli leżąc": "Dumbbell bench press",
    "Wyciskanie hantli na skosie": "Incline dumbbell press",
    "Pompki na kółkach": "Ring push-up",
    "Pompki": "Push-up",
    "Rozpiętki z hantlami": "Dumbbell fly",
    "Wyciskanie hantli nad głowę siedząc": "Seated dumbbell shoulder press",
    "Wyciskanie sztangi stojąc (OHP)": "Standing barbell press (OHP)",
    "Wyciskanie landmine jednorącz": "One-arm landmine press",
    "Wiosłowanie (chwyt neutralny)": "Row (neutral grip)",
    "Wiosłowanie sztangą": "Barbell row",
    "Przyciąganie linki siedząc": "Seated cable row",
    "Wiosłowanie na kółkach": "Ring row",
    "Wiosłowanie landmine": "Landmine row",
    "Ściąganie drążka wyciągu": "Lat pulldown",
    "Ściąganie linki prostymi rękami": "Straight-arm pulldown",
    "Podciąganie na drążku": "Pull-up",
    "Face pull": "Face pull",
    "Wznosy bokiem": "Lateral raise",
    "Odwrotne rozpiętki": "Reverse fly",
    "Rozciąganie gumy przed klatką": "Band pull-apart",
    "Uginanie ramion (gryf EZ)": "EZ-bar curl",
    "Uginanie ramion z hantlami": "Dumbbell curl",
    "Uginanie młotkowe": "Hammer curl",
    "Wyprosty nad głową (gryf łamany)": "Overhead triceps extension (EZ bar)",
    "Prostowanie ramion na wyciągu": "Cable triceps pushdown",
    "Sit-up z obciążeniem": "Weighted sit-up",
    "Copenhagen plank": "Copenhagen plank",
    "Deska": "Plank",
    "Deska boczna": "Side plank",
    "Dead bug": "Dead bug",
    "Pallof press": "Pallof press",
    "Skłony boczne na wyciągu": "Cable side bend",
    "Unoszenie kolan w zwisie": "Hanging knee raise",
    "Suitcase / farmer carry": "Suitcase / farmer carry",
    "Medicine ball slam": "Medicine ball slam",
    # names used by the built-in default program
    "Wiosłowanie": "Row",
    "Martwy ciąg rumuński": "Romanian deadlift",
    "Brzuszki z obciążeniem": "Weighted crunch",
}

CUES = {
    "Zawsze pierwszy, na świeżo.": "Always first, while fresh.",
    "Łopatki na ławce, pauza u góry.": "Shoulder blades on the bench, pause at the top.",
    "Biodra cały czas w górze.": "Keep your hips up the whole time.",
    "Zacznij lekko, 2 powtórzenia w zapasie.": "Start light, 2 reps in reserve.",
    "Progresuj powoli.": "Progress slowly.",
    "Na stronę. Tułów nie może się obrócić.": "Per side. The torso must not rotate.",
    "W Garminie wybierz „Spacer farmera”.": "In Garmin pick \"Farmer's Walk\".",
}

MUSCLES = {
    "czworogłowe": "quads", "pośladki": "glutes", "core": "core", "przywodziciele": "adductors",
    "dwugłowe uda": "hamstrings", "plecy": "back", "łydki": "calves", "klatka": "chest", "triceps": "triceps",
    "barki": "shoulders", "biceps": "biceps", "najszerszy grzbietu": "lats", "tył barków": "rear delts",
    "rotatory": "rotator cuff", "przedramię": "forearms", "brzuch": "abs", "core antyrotacyjnie": "anti-rotation core",
    "skośne brzucha": "obliques", "chwyt": "grip", "całe ciało": "full body",
}

EQUIPMENT = {
    "ławka": "bench", "sztanga": "barbell", "gryf łamany": "EZ bar", "hantle": "dumbbells", "talerze": "plates",
    "wyciąg": "cable", "kółka": "rings", "paski": "straps", "gumy": "bands", "mata": "mat", "drążek": "pull-up bar",
    "trenażer": "indoor trainer",
}

# Names and details of the equipment rows seeded by app/db.py.
SEED_EQUIPMENT = {
    "Składany rack": "Folding rack",
    "Ławka regulowana/łamana": "Adjustable bench",
    "Gryf prosty": "Straight bar",
    "Gryf łamany": "EZ curl bar",
    "Krótkie gryfy do hantli": "Dumbbell handles",
    "Obciążenia": "Weight plates",
    "Wyciąg na talerze z linką": "Plate-loaded cable pulley",
    "Kółka gimnastyczne": "Gymnastic rings",
    "Paski do martwego ciągu": "Deadlift straps",
    "Gumy oporowe": "Resistance bands",
    "Mata": "Mat",
    "Trenażer rowerowy": "Indoor bike trainer",
    "2 kg każdy": "2 kg each",
}

UNITS = {"pkt": "pts", "x/tydz.": "x/wk", "min/tydz.": "min/wk", "kroki": "steps", "ud./min": "bpm",
         "odd./min": "br/min"}

LAB_GROUPS = {
    "Morfologia": "Blood count", "Lipidogram": "Lipid panel", "Glukoza i insulina": "Glucose and insulin",
    "Tarczyca": "Thyroid", "Wątroba": "Liver", "Nerki i elektrolity": "Kidneys and electrolytes",
    "Witaminy": "Vitamins", "Gospodarka żelazem": "Iron status", "Stan zapalny": "Inflammation",
    "Mocz": "Urine", "Inne": "Other",
}

# Goals seeded into the database.
TARGET_TEXT = {
    "Siłownia 2 razy w tygodniu": "Strength training twice a week",
    "150 minut w strefie 2 tygodniowo": "150 minutes in zone 2 per week",
    "Półmaraton (długoterminowo)": "Half marathon (long term)",
    "Liczy się rower i inne cardio; spacery nie.": "Cycling and other cardio count; walks do not.",
    "Bez terminu. Dystans budować stopniowo.": "No deadline. Build the distance gradually.",
}

# Fixed labels held in module-level tables.
LABELS = {
    "Sen": "Sleep", "Jakość snu": "Sleep quality", "HRV": "HRV", "Tętno spoczynkowe": "Resting heart rate",
    "Stres": "Stress", "Kroki": "Steps", "VO2max": "VO2max",
    # journal
    "Alkohol": "Alcohol", "Późny posiłek": "Late meal", "Kofeina po 14:00": "Caffeine after 2 pm",
    "Stres (1–5)": "Stress (1–5)", "Nastrój (1–5)": "Mood (1–5)", "Zakwasy (1–5)": "Muscle soreness (1–5)",
    "Choroba lub infekcja": "Illness or infection", "Dolegliwości jelitowe": "Gut trouble", "Magnez": "Magnesium",
    "Ekran przed snem": "Screen before bed", "Delegacja / podróż": "Business trip / travel",
    # monitor and recovery
    "HRV w nocy": "Overnight HRV", "Sen względem potrzeby": "Sleep vs need", "Oddech we śnie": "Sleep respiration",
    "SpO2 we śnie": "Sleep SpO2", "Temperatura skóry (odchylenie)": "Skin temperature (deviation)",
    "Stres (poprzedni dzień)": "Stress (previous day)",
    # goal metrics
    "Waga (trend)": "Weight (trend)", "Tkanka tłuszczowa": "Body fat",
    "Treningi siłowe w tygodniu": "Strength sessions per week",
    "Minuty w strefie 2 w tygodniu": "Zone 2 minutes per week", "Kroki (średnia 7 dni)": "Steps (7-day average)",
    "Sen (średnia 7 dni)": "Sleep (7-day average)",
    "Tętno spoczynkowe (średnia 7 dni)": "Resting heart rate (7-day average)",
    "Najdłuższy bieg (90 dni)": "Longest run (90 days)", "Wartość wpisywana ręcznie": "Manually entered value",
    # workout variants
    "Całe ciało": "Full body", "Bez nóg": "No legs", "Góra": "Upper body", "Nogi": "Legs", "Core": "Core",
    "Krótki (25 min)": "Short (25 min)", "Lekki": "Light",
    "Nogi odpoczywają: więcej wyciskania, przyciągania i core.": "Legs rest: more pressing, pulling and core.",
    "Klatka, plecy, barki i ramiona.": "Chest, back, shoulders and arms.",
    "Przysiad bułgarski na świeżo. Nie dzień przed mocną jazdą.":
        "Bulgarian split squat while fresh. Not the day before a hard ride.",
    "Ok. 20 minut: antyrotacja, zgięcie, bok tułowia i noszenie.":
        "About 20 minutes: anti-rotation, flexion, side of the trunk and carries.",
    "Ok. 25 minut: cztery główne wzorce. Wyciskanie i wiosło łącz na zmianę.":
        "About 25 minutes: the four main patterns. Alternate the press and the row.",
    "Po 2 serie, ok. 80% ciężaru, 3-4 powtórzenia w zapasie. Bez progresji.":
        "2 sets each, about 80% of the load, 3-4 reps in reserve. No progression.",
    # readiness titles
    "Możesz trenować mocno": "You can train hard", "Dziś lżej": "Go easier today", "Dziś odpuść": "Skip it today",
    "Brak aktualnych danych": "No current data",
    # blood pressure categories
    "W normie (pomiary domowe)": "Normal (home readings)", "Podwyższone": "Elevated",
    "Powyżej progu nadciśnienia (pomiary domowe)": "Above the hypertension threshold (home readings)",
    "Średnia poniżej progów ESC. Mierz dalej regularnie.":
        "Average below the ESC thresholds. Keep measuring regularly.",
    "Mierz o stałych porach, w spoczynku. Omów wyniki z lekarzem przy najbliższej wizycie.":
        "Measure at fixed times, at rest. Discuss the results with your doctor at your next visit.",
    "Średnia z pomiarów domowych jest wysoka. Omów ją z lekarzem.":
        "Your home average is high. Discuss it with your doctor.",
}

TABLES = {
    "exercise": EXERCISES, "cue": CUES, "muscle": MUSCLES, "equipment": EQUIPMENT, "seed_equipment": SEED_EQUIPMENT,
    "unit": UNITS, "lab_group": LAB_GROUPS, "target_text": TARGET_TEXT, "label": LABELS,
}
