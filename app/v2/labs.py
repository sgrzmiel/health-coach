"""Health records: blood pressure and lab results. Contract: docs/ARCHITECTURE.md "health records".

No diagnosis. Flags come only from the reference range printed by the lab.
"""

from __future__ import annotations

import re
import sqlite3
import unicodedata
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

import httpx
from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel

from .. import db, profiles, withings
from . import i18n, push
from .i18n import t, tr

router = APIRouter()


def _today() -> date:
    return date.today()


def _bad(message: str, status: int = 400) -> HTTPException:
    return HTTPException(status_code=status, detail=message)


def _check_date(value: str) -> str:
    try:
        return date.fromisoformat(value).isoformat()
    except (TypeError, ValueError):
        raise _bad(tr("Nieprawidłowa data (RRRR-MM-DD).", "Invalid date (YYYY-MM-DD)."))


def _check_time(value: Optional[str]) -> Optional[str]:
    if not value:
        return None
    try:
        return datetime.strptime(value, "%H:%M").strftime("%H:%M")
    except ValueError:
        raise _bad(tr("Nieprawidłowa godzina (GG:MM).", "Invalid time (HH:MM)."))


# ---------------------------------------------------------------- blood pressure

# ESC 2024 home blood pressure thresholds.
_HOME_HYPERTENSION = (135, 85)
_HOME_ELEVATED = (120, 70)
# Single reading that warrants prompt medical contact.
_VERY_HIGH = (180, 110)

_CATEGORIES = {
    "normal": ("W normie (pomiary domowe)", "good", "Średnia poniżej progów ESC. Mierz dalej regularnie."),
    "elevated": ("Podwyższone", "neutral",
                 "Mierz o stałych porach, w spoczynku. Omów wyniki z lekarzem przy najbliższej wizycie."),
    "hypertension": ("Powyżej progu nadciśnienia (pomiary domowe)", "warn",
                     "Średnia z pomiarów domowych jest wysoka. Omów ją z lekarzem."),
}


class BpIn(BaseModel):
    date: str
    time: Optional[str] = None
    sys: int
    dia: int
    pulse: Optional[int] = None
    note: str = ""


def _bp_valid(sys: int, dia: int, pulse: Optional[int]) -> bool:
    return 50 <= sys <= 300 and 30 <= dia <= 200 and sys > dia and (pulse is None or 25 <= pulse <= 250)


def _bp_rows(days: int) -> list[dict]:
    today = _today()
    since = (today - timedelta(days=max(days, 1) - 1)).isoformat()
    rows = db._qa(
        "SELECT id, date, time, sys, dia, pulse, source, note FROM blood_pressure "
        "WHERE date >= ? AND date <= ? ORDER BY date, COALESCE(time, ''), id",
        (since, today.isoformat()),
    )
    return [dict(r) for r in rows]


def _average(rows: list[dict]) -> Optional[dict]:
    if not rows:
        return None
    pulses = [r["pulse"] for r in rows if r["pulse"] is not None]
    return {
        "sys": round(sum(r["sys"] for r in rows) / len(rows)),
        "dia": round(sum(r["dia"] for r in rows) / len(rows)),
        "pulse": round(sum(pulses) / len(pulses)) if pulses else None,
    }


def _category(week: list[dict]) -> Optional[str]:
    if len(week) < 3:
        return None
    avg = _average(week)
    if avg["sys"] >= _HOME_HYPERTENSION[0] or avg["dia"] >= _HOME_HYPERTENSION[1]:
        return "hypertension"
    if avg["sys"] >= _HOME_ELEVATED[0] or avg["dia"] >= _HOME_ELEVATED[1]:
        return "elevated"
    return "normal"


@router.get("/bp")
def get_bp(days: int = 180) -> dict:
    week = _bp_rows(7)
    key = _category(week)
    category, advice = None, tr("Za mało pomiarów: potrzebne co najmniej 3 z ostatnich 7 dni.",
                                "Too few readings: at least 3 from the last 7 days are needed.")
    if key:
        label, tone, advice = _CATEGORIES[key]
        category, advice = {"key": key, "label": t(label), "tone": tone}, t(advice)
    if week and (week[-1]["sys"] >= _VERY_HIGH[0] or week[-1]["dia"] >= _VERY_HIGH[1]):
        advice = tr("Ostatni pomiar jest bardzo wysoki. Powtórz go po 5 minutach odpoczynku; jeśli się potwierdzi, "
                    "skontaktuj się pilnie z lekarzem (przy bólu w klatce, duszności lub zaburzeniach mowy: 112).",
                    "The latest reading is very high. Repeat it after 5 minutes of rest; if confirmed, contact a doctor "
                    "urgently (with chest pain, shortness of breath or speech problems call 112).")
    return {
        "readings": _bp_rows(days),
        "avg_7d": _average(week),
        "avg_30d": _average(_bp_rows(30)),
        "category": category,
        "advice": advice,
    }


@router.post("/bp")
def add_bp(body: BpIn) -> dict:
    day, time = _check_date(body.date), _check_time(body.time)
    if not _bp_valid(body.sys, body.dia, body.pulse):
        raise _bad(tr("Nieprawidłowe wartości ciśnienia lub pulsu.", "Invalid blood pressure or pulse values."))
    cur = db._q(
        "INSERT INTO blood_pressure (date, time, sys, dia, pulse, source, note) VALUES (?, ?, ?, ?, ?, 'manual', ?)",
        (day, time, body.sys, body.dia, body.pulse, body.note),
    )
    saved = dict(db._qone("SELECT * FROM blood_pressure WHERE id = ?", (cur.lastrowid,)))
    saved["garmin"] = push.push_bp(day, time, body.sys, body.dia, body.pulse, body.note)
    return saved


@router.delete("/bp/{reading_id}")
def delete_bp(reading_id: int) -> dict:
    if db._q("DELETE FROM blood_pressure WHERE id = ?", (reading_id,)).rowcount == 0:
        raise _bad(tr("Nie znaleziono pomiaru.", "Reading not found."), 404)
    return {"ok": True}


def sync_withings_bp(days: int = 180) -> dict:
    """Import Withings blood pressure (9 = diastolic, 10 = systolic, 11 = pulse). Idempotent."""
    access = withings._ensure_fresh_token()
    end = datetime.now(timezone.utc)
    params = {
        "action": "getmeas", "meastypes": "9,10,11", "category": 1,
        "startdate": int((end - timedelta(days=days)).timestamp()), "enddate": int(end.timestamp()),
    }
    groups: list[dict] = []
    offset = 0
    while True:
        data = {**params, "offset": offset} if offset else params
        payload = httpx.post(withings.MEASURE_URL, headers={"Authorization": f"Bearer {access}"},
                             data=data, timeout=60.0).json()
        if payload.get("status") != 0:
            raise RuntimeError(f"Withings getmeas failed: status {payload.get('status')}")
        body = payload.get("body", {})
        groups += body.get("measuregrps", [])
        next_offset = body.get("offset") or 0
        if not body.get("more") or next_offset <= offset:
            break
        offset = next_offset

    imported = skipped = 0
    for g in groups:
        values = {m.get("type"): withings._decode_measure(m) for m in g.get("measures", [])}
        if values.get(9) is None or values.get(10) is None:
            continue
        sys, dia = round(values[10]), round(values[9])
        pulse = round(values[11]) if values.get(11) is not None else None
        taken = datetime.fromtimestamp(g["date"])  # server local time
        key = (taken.date().isoformat(), taken.strftime("%H:%M"), sys, dia)
        if db._qone("SELECT 1 FROM blood_pressure WHERE source = 'withings' AND date = ? AND time = ? "
                    "AND sys = ? AND dia = ?", key):
            skipped += 1
            continue
        db._q("INSERT INTO blood_pressure (date, time, sys, dia, pulse, source) VALUES (?, ?, ?, ?, ?, 'withings')",
              (*key, pulse))
        imported += 1
    return {"imported": imported, "skipped": skipped}


@router.post("/bp/sync")
def sync_bp(days: int = 180) -> dict:
    if not withings.is_connected():
        raise _bad(tr("Withings nie jest połączony.", "Withings is not connected."))
    try:
        return sync_withings_bp(days)
    except (RuntimeError, ValueError, httpx.HTTPError):
        raise _bad(tr("Nie udało się pobrać ciśnienia z Withings.", "Could not fetch blood pressure from Withings."), 502)


# ---------------------------------------------------------------- lab names

def _norm(text: str) -> str:
    text = (text or "").lower().replace("ł", "l")
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c))
    text = text.replace("%", " pct ").replace("#", " abs ")
    return " ".join(re.findall(r"[a-z0-9]+", text))


MORPH, LIPIDS, SUGAR, THYROID, LIVER = "Morfologia", "Lipidogram", "Glukoza i insulina", "Tarczyca", "Wątroba"
KIDNEY, VITAMINS, IRON, INFLAMMATION, URINE, OTHER = (
    "Nerki i elektrolity", "Witaminy", "Gospodarka żelazem", "Stan zapalny", "Mocz", "Inne")

# (code, group, aliases). Aliases are matched exactly against the normalised name.
_TESTS = [
    ("wbc", MORPH, "wbc|leukocyty|krwinki biale"),
    ("rbc", MORPH, "rbc|erytrocyty|krwinki czerwone"),
    ("hgb", MORPH, "hgb|hb|hemoglobina"),
    ("hct", MORPH, "hct|ht|hematokryt"),
    ("mcv", MORPH, "mcv"),
    ("mch", MORPH, "mch"),
    ("mchc", MORPH, "mchc"),
    ("plt", MORPH, "plt|plytki krwi|trombocyty"),
    ("rdw_cv", MORPH, "rdw|rdw cv"),
    ("rdw_sd", MORPH, "rdw sd"),
    ("mpv", MORPH, "mpv"),
    ("pdw", MORPH, "pdw"),
    ("pct_plt", MORPH, "pct|plytkokryt"),
    ("p_lcr", MORPH, "p lcr"),
    ("neut", MORPH, "neut|neu|neutrofile|neutrocyty|granulocyty obojetnochlonne"),
    ("lymph", MORPH, "lymph|lym|limfocyty"),
    ("mono", MORPH, "mono|mon|monocyty"),
    ("eos", MORPH, "eos|eozynofile|eozynocyty|granulocyty kwasochlonne"),
    ("baso", MORPH, "baso|bas|bazofile|bazocyty|granulocyty zasadochlonne"),
    ("ig", MORPH, "ig|niedojrzale granulocyty"),
    ("nrbc", MORPH, "nrbc|erytroblasty"),
    ("esr", INFLAMMATION, "ob|esr|odczyn biernackiego|odczyn opadania krwinek czerwonych"),
    ("crp", INFLAMMATION, "crp|bialko c reaktywne|crp ilosciowo|bialko c reaktywne crp"),
    ("hs_crp", INFLAMMATION, "hs crp|crp hs|crp wysokoczule|crp o wysokiej czulosci"),
    ("chol_total", LIPIDS, "cholesterol|cholesterol calkowity|chol"),
    ("hdl", LIPIDS, "hdl|cholesterol hdl|hdl cholesterol"),
    ("ldl", LIPIDS, "ldl|cholesterol ldl|ldl cholesterol|cholesterol ldl wyliczony|cholesterol ldl wyliczany"
                    "|cholesterol ldl bezposredni"),
    ("non_hdl", LIPIDS, "non hdl|cholesterol non hdl|cholesterol nie hdl|nie hdl cholesterol"),
    ("tg", LIPIDS, "tg|triglicerydy|trojglicerydy"),
    ("apob", LIPIDS, "apob|apo b|apolipoproteina b"),
    ("lpa", LIPIDS, "lp a|lipoproteina a"),
    ("glucose", SUGAR, "glukoza|glukoza na czczo|glukoza w surowicy|glukoza w osoczu|glukoza w surowicy na czczo"),
    ("hba1c", SUGAR, "hba1c|hemoglobina glikowana|hemoglobina glikowana hba1c"),
    ("insulin", SUGAR, "insulina|insulina na czczo"),
    ("homa_ir", SUGAR, "homa ir|wskaznik homa ir"),
    ("tsh", THYROID, "tsh|tyreotropina|hormon tyreotropowy"),
    ("ft3", THYROID, "ft3|wolna trijodotyronina|trijodotyronina wolna"),
    ("ft4", THYROID, "ft4|wolna tyroksyna|tyroksyna wolna"),
    ("anti_tpo", THYROID, "anty tpo|anti tpo|atpo|przeciwciala anty tpo|przeciwciala przeciw peroksydazie tarczycowej"),
    ("anti_tg", THYROID, "anty tg|anti tg|atg|przeciwciala anty tg|przeciwciala przeciw tyreoglobulinie"),
    ("alt", LIVER, "alt|alat|gpt|aminotransferaza alaninowa|transaminaza alaninowa"),
    ("ast", LIVER, "ast|aspat|got|aminotransferaza asparaginianowa|transaminaza asparaginianowa"),
    ("ggtp", LIVER, "ggtp|ggt|gamma glutamylotranspeptydaza|gamma glutamylotransferaza"),
    ("alp", LIVER, "alp|fosfataza alkaliczna|fosfataza zasadowa"),
    ("bilirubin_total", LIVER, "bilirubina|bilirubina calkowita"),
    ("bilirubin_direct", LIVER, "bilirubina bezposrednia"),
    ("albumin", LIVER, "albumina"),
    ("protein_total", LIVER, "bialko calkowite"),
    ("creatinine", KIDNEY, "kreatynina"),
    ("egfr", KIDNEY, "egfr|gfr|szacunkowy wskaznik filtracji klebuszkowej"),
    ("urea", KIDNEY, "mocznik"),
    ("uric_acid", KIDNEY, "kwas moczowy"),
    ("sodium", KIDNEY, "sod|na"),
    ("potassium", KIDNEY, "potas|k"),
    ("chloride", KIDNEY, "chlorki|cl"),
    ("calcium", KIDNEY, "wapn|wapn calkowity|ca"),
    ("magnesium", KIDNEY, "magnez|mg"),
    ("phosphorus", KIDNEY, "fosfor|fosfor nieorganiczny"),
    ("vit_d", VITAMINS, "witamina d|witamina d3|witamina d 25 oh|witamina d3 25 oh|witamina d total|25 oh d|25 oh d3"
                        "|25 oh witamina d|25 oh vitamin d total|wit d3 metabolit 25 oh"),
    ("vit_b12", VITAMINS, "witamina b12|wit b12"),
    ("folate", VITAMINS, "kwas foliowy|foliany|witamina b9"),
    ("iron", IRON, "zelazo|fe"),
    ("ferritin", IRON, "ferrytyna"),
    ("transferrin", IRON, "transferyna"),
    ("tsat", IRON, "saturacja transferyny|wysycenie transferyny"),
    ("tibc", IRON, "tibc|calkowita zdolnosc wiazania zelaza"),
    ("uibc", IRON, "uibc|utajona zdolnosc wiazania zelaza"),
]
_ALIASES = {alias: (code, group) for code, group, names in _TESTS for alias in names.split("|")}
# Differential counts are reported both as absolute numbers and as percentages.
_DIFFERENTIAL = {"neut", "lymph", "mono", "eos", "baso", "ig", "nrbc"}
# Parenthetical qualifiers that make it a different measurement than the base name.
_DISTINCT = re.compile(r"mocz\b|moczu|dzm|dobow|obciazeni|\bpo\b|wolny|wolna|plyn|kal\b")


def _lookup(key: str) -> Optional[tuple[str, str, bool]]:
    """(code, group, is_percent) for a normalised name."""
    percent = False
    stripped = re.sub(r"\b(pct|abs)\b", "", key).strip() if key != "pct" else key
    if stripped != key:
        percent = "pct" in key.split()
        key = " ".join(stripped.split())
    hit = _ALIASES.get(key)
    return (hit[0], hit[1], percent) if hit else None


# The same test printed differently by another lab: normalised name -> name used for the series.
_SYNONYMS = {
    "eozynofile": "eos", "gran kwasochlonne": "eos",
    "niedojrzale granulocyty ig il": "ig abs", "niedojrzale granulocyty ig": "ig",
    "limfocyty reaktywne": "re lymp abs", "limfocyty syntetyzujace przeciwciala": "as lymp abs",
    "ziarnistosci neutrofili": "neut gi", "reaktywnosc neutrofili": "neut ri",
    "kinaza fosfokreatynowa": "ck", "aso": "aso ilosciowo", "rf": "rf ilosciowo", "d dimer": "d dimer ilosc",
    "ana 1": "ana 2", "toksokaroza toxocara canis igg": "toksokaroza igg", "wynik badania kalu": "helicobacter pylori w kale",
}
_GENERIC_ANTIBODY = re.compile(r"^przeciwciala w kl (igg|igm)$")


def _series_name(name: str, group: str) -> str:
    """Name used to build the series code; the printed name is stored unchanged."""
    key = _norm(name)
    generic = _GENERIC_ANTIBODY.match(key)
    if generic and group:  # "antibodies IgG" says nothing without the test it belongs to
        test = "EBV" if re.search(r"ebv|mononukleoza|epstein", _norm(group)) else group
        return f"{test} Ig{generic.group(1)[2].upper()}"
    suffix = " abs" if key.endswith(" abs") else " pct" if key.endswith(" pct") else ""
    bare = key[: len(key) - len(suffix)] if suffix else key
    if bare in _SYNONYMS:
        return _SYNONYMS[bare] + ("" if _SYNONYMS[bare].endswith(suffix) else suffix)
    return name


def normalise_name(name: str, unit: str = "", urine: bool = False) -> tuple[str, Optional[str]]:
    """Stable (code, group). Unknown names get a slug of the name and group None."""
    key = _norm(name)
    urine = urine or bool(re.search(r"\b(mocz|moczu|w moczu)\b", key))
    if urine:
        bare = re.sub(r"\b(w moczu|moczu|mocz|pasek)\b", "", key).strip()
        return "urine_" + ("_".join(bare.split()) or "test"), URINE

    hit = _lookup(key)
    match = re.match(r"^(.*?)\(([^()]*)\)(.*)$", name)
    if not hit and match:
        base, inner = _norm(match.group(1) + " " + match.group(3)), _norm(match.group(2))
        if not _DISTINCT.search(inner):
            by_base, by_inner = _lookup(base), _lookup(inner)
            if by_base and by_inner and by_base[0] != by_inner[0]:
                hit = None
            else:
                hit = by_base or by_inner
            if hit and inner in ("pct", "abs"):
                hit = (hit[0], hit[1], inner == "pct")
    if not hit:
        return "_".join(key.split()) or "unknown", None
    code, group, percent = hit
    if code in _DIFFERENTIAL and (percent or unit.strip() == "%"):
        code += "_pct"
    return code, group


def _is_urine_report(title: str) -> bool:
    if "," in (title or "") or ";" in (title or ""):
        return False  # combined order: blood and urine together; rely on the per-result group
    key = _norm(title)
    return key in ("mocz", "badanie moczu") or "ogolne moczu" in key or "mocz badanie ogolne" in key


# ---------------------------------------------------------------- values and ranges

_NUM = r"[-+]?\d+(?:\.\d+)?"
# Trailing unit or lab marker that may follow a number or a range.
_TAIL = r"(?:\s*(?:%|[a-zµμ]*/[a-zµμ0-9/^.²]+|fl|pg|[HL*↑↓]))*"


def _clean(text: str, unit: str = "") -> str:
    s = (text or "").replace("\xa0", " ").replace("\u202f", " ")
    if unit:
        s = s.replace(unit, " ")
    s = s.strip().strip("[]()").strip()
    s = re.sub(r"(?<=\d)[ ](?=\d{3}(?!\d))", "", s)  # thousands separator
    s = re.sub(r"(?<=\d)\.(?=\d{3},)", "", s)
    return re.sub(r"(?<=\d),(?=\d)", ".", s)


def parse_value(text: str, unit: str = "") -> tuple[Optional[float], Optional[str]]:
    """(number, comparator) where comparator is '<', '>' or None. Text results give (None, None)."""
    m = re.fullmatch(rf"(<=|>=|<|>|≤|≥)?\s*({_NUM}){_TAIL}", _clean(text, unit), re.IGNORECASE)
    if not m:
        return None, None
    op = m.group(1)
    return float(m.group(2)), None if not op else "<" if op[0] in "<≤" else ">"


def _bounds(ref_text: Optional[str], unit: str = "") -> tuple[Optional[float], Optional[float], bool, bool]:
    """(low, high, low_strict, high_strict). Anything ambiguous yields no bounds."""
    s = _clean(ref_text or "", unit).lower()
    m = re.fullmatch(rf"({_NUM}){_TAIL}\s*(?:-|–|—|÷|\.\.\.?)\s*({_NUM}){_TAIL}", s, re.IGNORECASE)
    if m:
        low, high = float(m.group(1)), float(m.group(2))
        return (low, high, False, False) if low <= high else (None, None, False, False)
    m = re.fullmatch(rf"(<=|≤|<|do|poniżej|ponizej)\s*({_NUM}){_TAIL}", s, re.IGNORECASE)
    if m:
        return None, float(m.group(2)), False, m.group(1) in ("<", "poniżej", "ponizej")
    m = re.fullmatch(rf"(>=|≥|>|od|powyżej|powyzej)\s*({_NUM}){_TAIL}", s, re.IGNORECASE)
    if m:
        return float(m.group(2)), None, m.group(1) in (">", "powyżej", "powyzej"), False
    return None, None, False, False


def parse_ref(ref_text: Optional[str], unit: str = "") -> tuple[Optional[float], Optional[float]]:
    return _bounds(ref_text, unit)[:2]


def flag_for(value_text: str, ref_text: Optional[str], unit: str = "") -> Optional[str]:
    """'low' | 'high' | 'normal' | None, strictly from the lab's printed range."""
    value, op = parse_value(value_text, unit)
    low, high, low_strict, high_strict = _bounds(ref_text, unit)
    if value is None:
        same = _norm(value_text) and _norm(value_text) == _norm(ref_text or "")
        return "normal" if same else None
    if low is None and high is None:
        return None
    if op == "<":  # the true value is somewhere below `value`
        if low is not None and value <= low:
            return "low"
        return "normal" if high is not None and value <= high and (low is None or low <= 0) else None
    if op == ">":
        if high is not None and value >= high:
            return "high"
        return "normal" if high is None and value >= low else None
    if low is not None and (value < low or (low_strict and value == low)):
        return "low"
    if high is not None and (value > high or (high_strict and value == high)):
        return "high"
    return "normal"


def _derived(value_text: str, ref_text: Optional[str], unit: str) -> dict:
    low, high = parse_ref(ref_text, unit)
    return {"value": parse_value(value_text, unit)[0], "ref_low": low, "ref_high": high,
            "flag": flag_for(value_text, ref_text, unit)}


# ---------------------------------------------------------------- lab API

class ResultIn(BaseModel):
    name: str
    value_text: str
    unit: Optional[str] = None
    ref_text: Optional[str] = None
    group: Optional[str] = None


class ReportIn(BaseModel):
    date: str
    title: str = ""
    lab: str = ""
    results: list[ResultIn]


class ImportIn(BaseModel):
    reports: list[ReportIn]


class ResultPatch(BaseModel):
    date: Optional[str] = None
    name: Optional[str] = None
    value_text: Optional[str] = None
    unit: Optional[str] = None
    ref_text: Optional[str] = None
    group: Optional[str] = None


@router.post("/labs/import")
def import_labs(body: ImportIn) -> dict:
    dates = [_check_date(r.date) for r in body.reports]  # validate all before writing
    imported = skipped = 0
    for day, report in zip(dates, body.reports):
        urine_report = _is_urine_report(report.title)
        for item in report.results:
            name, value_text = item.name.strip(), item.value_text.strip()
            if not name or not value_text:
                skipped += 1
                continue
            unit = (item.unit or "").strip()
            ref_text = (item.ref_text or "").strip() or None
            given = (item.group or "").strip()
            urine = urine_report or bool(re.search(r"\b(mocz|moczu)\b", _norm(given)))
            code, group = normalise_name(_series_name(name, given), unit, urine)
            if code == "urine_erytrocyty" and not unit and parse_value(value_text)[0] is None:
                code = "urine_krew"  # dipstick "erythrocytes" is the blood pad; sediment counts keep their name
            d = _derived(value_text, ref_text, unit)
            cur = db._q(
                "INSERT OR IGNORE INTO lab_results (date, report, lab, grp, code, name, value, value_text, unit, "
                "ref_low, ref_high, ref_text, flag) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (day, report.title, report.lab, group or i18n.canon(given, "lab_group") or OTHER, code, name, d["value"], value_text, unit,
                 d["ref_low"], d["ref_high"], ref_text, d["flag"]),
            )
            imported += cur.rowcount
            skipped += 1 - cur.rowcount
    return {"imported": imported, "skipped": skipped}


_ENTRY_KEYS = ("id", "date", "value", "value_text", "unit", "flag", "ref_low", "ref_high", "ref_text")


def _entry(row: sqlite3.Row) -> dict:
    return {k: row[k] for k in _ENTRY_KEYS}


def _by_code() -> dict[str, list[sqlite3.Row]]:
    series: dict[str, list[sqlite3.Row]] = {}
    for row in db._qa("SELECT * FROM lab_results ORDER BY date, id"):
        series.setdefault(row["code"], []).append(row)
    return series


def _points(rows: list[sqlite3.Row]) -> list[dict]:
    # Only values in the latest unit: mixed units would make a misleading chart.
    unit = rows[-1]["unit"]
    return [{"date": r["date"], "value": r["value"]} for r in rows if r["value"] is not None and r["unit"] == unit]


@router.get("/labs")
def get_labs() -> dict:
    groups: dict[str, list[dict]] = {}
    out_of_range = 0
    for code, rows in _by_code().items():
        last = rows[-1]
        out_of_range += last["flag"] in ("low", "high")
        groups.setdefault(last["grp"] or OTHER, []).append({
            "code": code, "name": last["name"], "unit": last["unit"], "latest": _entry(last),
            "previous": _entry(rows[-2]) if len(rows) > 1 else None, "points": _points(rows),
        })
    order = [MORPH, LIPIDS, SUGAR, THYROID, LIVER, KIDNEY, IRON, VITAMINS, INFLAMMATION, URINE]
    rank = {g: i for i, g in enumerate(order)}
    reports = db._qa("SELECT date, report AS title, lab, COUNT(*) AS count FROM lab_results "
                     "GROUP BY date, report, lab ORDER BY date DESC, report")
    return {
        "groups": [{"group": t(g), "items": groups[g]}
                   for g in sorted(groups, key=lambda g: (rank.get(g, len(order) + (g == OTHER)), g))],
        "reports": [dict(r) for r in reports],
        "out_of_range": out_of_range,
    }


# Imaging and functional exams: a written report instead of numbers. PDFs stay in the gitignored folder.
_PDF_DIRS = [Path(__file__).resolve().parents[2] / "docs" / "private" / d for d in ("luxmed-pdf", "diag-pdf")]


class DocumentIn(BaseModel):
    date: str
    name: str
    lab: str = ""
    description: str = ""
    conclusion: str = ""
    file: str = ""


class DocumentsIn(BaseModel):
    documents: list[DocumentIn]


def _pdf_path(name: str) -> Optional[Path]:
    base = Path(name or "").name  # never follow directories from stored data
    if not base.lower().endswith(".pdf"):
        return None
    dirs = _PDF_DIRS if profiles.is_owner() else [profiles.root() / "docs" / "private" / d.name for d in _PDF_DIRS]
    return next((d / base for d in dirs if (d / base).is_file()), None)


@router.get("/labs/documents")
def get_documents() -> dict:
    rows = db._qa("SELECT * FROM lab_documents ORDER BY date DESC, name")
    return {"items": [{**dict(r), "file": None, "has_file": _pdf_path(r["file"]) is not None} for r in rows]}


@router.post("/labs/documents/import")
def import_documents(body: DocumentsIn) -> dict:
    dates = [_check_date(d.date) for d in body.documents]
    imported = 0
    for day, d in zip(dates, body.documents):
        imported += db._q(
            "INSERT OR IGNORE INTO lab_documents (date, name, lab, description, conclusion, file) VALUES (?, ?, ?, ?, ?, ?)",
            (day, d.name.strip(), d.lab, d.description.strip(), d.conclusion.strip(), Path(d.file).name),
        ).rowcount
    return {"imported": imported, "skipped": len(dates) - imported}


@router.get("/labs/documents/{doc_id}/file")
def get_document_file(doc_id: int) -> FileResponse:
    row = db._qone("SELECT file FROM lab_documents WHERE id = ?", (doc_id,))
    path = _pdf_path(row["file"]) if row else None
    if not path:
        raise _bad(tr("Nie znaleziono pliku.", "File not found."), 404)
    return FileResponse(path, media_type="application/pdf", content_disposition_type="inline", filename=path.name)


@router.get("/labs/{code}")
def get_lab(code: str) -> dict:
    rows = _by_code().get(code)
    if not rows:
        raise _bad(tr("Nie znaleziono badania.", "Test not found."), 404)
    last = rows[-1]
    return {"code": code, "name": last["name"], "unit": last["unit"], "group": t(last["grp"] or OTHER),
            "history": [{**_entry(r), "report": r["report"], "lab": r["lab"]} for r in rows],
            "points": _points(rows)}


@router.patch("/labs/result/{result_id}")
def patch_result(result_id: int, body: ResultPatch) -> dict:
    row = db._qone("SELECT * FROM lab_results WHERE id = ?", (result_id,))
    if not row:
        raise _bad(tr("Nie znaleziono wyniku.", "Result not found."), 404)
    new = dict(row)
    changes = body.model_dump(exclude_unset=True)
    if "date" in changes:
        new["date"] = _check_date(changes["date"])
    for field in ("name", "value_text"):
        if field in changes:
            new[field] = (changes[field] or "").strip()
            if not new[field]:
                raise _bad(tr("Nazwa i wynik nie mogą być puste.", "Name and result cannot be empty."))
    if "unit" in changes:
        new["unit"] = (changes["unit"] or "").strip()
    if "ref_text" in changes:
        new["ref_text"] = (changes["ref_text"] or "").strip() or None
    if "group" in changes:
        new["grp"] = i18n.canon((changes["group"] or "").strip(), "lab_group") or OTHER
    if "name" in changes or "unit" in changes:
        urine = new["code"].startswith("urine_")
        new["code"], group = normalise_name(new["name"], new["unit"], urine)
        if group and "group" not in changes:
            new["grp"] = group
    new.update(_derived(new["value_text"], new["ref_text"], new["unit"]))
    columns = [c for c in new if c != "id"]
    try:
        db._q(f"UPDATE lab_results SET {', '.join(c + ' = ?' for c in columns)} WHERE id = ?",
              (*(new[c] for c in columns), result_id))
    except sqlite3.IntegrityError:
        raise _bad(tr("Wynik tego badania z tą datą już istnieje.", "A result of this test for this date already exists."), 409)
    return {**_entry(new), "code": new["code"], "name": new["name"], "group": t(new["grp"])}


@router.delete("/labs/result/{result_id}")
def delete_result(result_id: int) -> dict:
    if db._q("DELETE FROM lab_results WHERE id = ?", (result_id,)).rowcount == 0:
        raise _bad(tr("Nie znaleziono wyniku.", "Result not found."), 404)
    return {"ok": True}


# ---------------------------------------------------------------- coach context

def labs_context(limit: int = 15) -> str:
    """Short Polish summary of latest out-of-range lab values and blood pressure. Empty if there is no data."""
    lines: list[str] = []
    flagged = [rows[-1] for rows in _by_code().values() if rows[-1]["flag"] in ("low", "high")]
    flagged.sort(key=lambda r: r["date"], reverse=True)
    if flagged:
        lines.append("Wyniki poza zakresem laboratorium (ostatnie; omów z lekarzem, bez diagnozy):")
        for r in flagged[:limit]:
            side = "powyżej" if r["flag"] == "high" else "poniżej"
            value = f"{r['value_text']} {r['unit']}".strip()
            lines.append(f"- {r['name']}: {value}, {side} zakresu {r['ref_text']} ({r['date']})")
        if len(flagged) > limit:
            lines.append(f"- oraz {len(flagged) - limit} innych")
    docs = db._qa("SELECT date, name, conclusion FROM lab_documents ORDER BY date DESC LIMIT 8")
    if docs:
        lines.append("Ostatnie badania opisowe (wniosek przepisany z opisu lekarza):")
        for d in docs:
            conclusion = " ".join(d["conclusion"].split())[:200]
            lines.append(f"- {d['date']} {d['name']}" + (f": {conclusion}" if conclusion else ""))
    for days in (7, 30):
        rows = _bp_rows(days)
        if rows:
            avg = _average(rows)
            line = f"Ciśnienie, średnia {days} dni: {avg['sys']}/{avg['dia']} mmHg (pomiarów: {len(rows)})"
            key = _category(rows) if days == 7 else None
            lines.append(line + (f", {_CATEGORIES[key][0]}" if key else ""))
    return "\n".join(lines)
