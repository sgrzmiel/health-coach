"""Doctor report: one self-contained, print-ready A4 HTML page. Contract: docs/ARCHITECTURE.md "doctor report".

Facts only: no diagnosis, no interpretation, no app scores. Lab flags come solely from the range the lab printed.
"""

from __future__ import annotations

import re
from datetime import date, timedelta
from html import escape
from typing import Optional

from fastapi import APIRouter
from fastapi.responses import HTMLResponse

from .. import db
from . import core, energy as en, i18n, labs
from .i18n import dec, t, tr

router = APIRouter()

_WEARABLE_DAYS = 90
_WEIGHT_DAYS = 180
_RECENT_LAB_DAYS = 730
_RECENT_EXAM_DAYS = 1100
_MEDICATION = re.compile(r"recept|\blek(i|u|ów|iem|ami)?\b|tabletk|\bmg\b|dawk|magnez|suplement(y|ów)? (na|bier)", re.I)

_SPORTS = {
    "walking": ("Marsz", "Walking"), "running": ("Bieg", "Running"), "cycling": ("Rower", "Cycling"),
    "road_biking": ("Rower szosowy", "Road cycling"), "gravel_cycling": ("Rower gravel", "Gravel cycling"),
    "indoor_cycling": ("Rower stacjonarny / trenażer", "Indoor cycling"), "hiking": ("Wędrówka", "Hiking"),
    "strength_training": ("Trening siłowy", "Strength training"), "mountain_biking": ("Rower MTB", "Mountain biking"),
    "lap_swimming": ("Pływanie", "Swimming"),
}


def _today() -> date:
    return date.today()


def _d(value) -> str:
    """A stored ISO date as DD.MM.YYYY (PL) or D Mon YYYY (EN)."""
    try:
        day = value if isinstance(value, date) else date.fromisoformat(str(value)[:10])
    except ValueError:
        return escape(str(value))
    return i18n.short_date(day, year=True)


def _n(value: Optional[float], digits: int = 0) -> str:
    if value is None:
        return "—"
    return dec(f"{value:.{digits}f}")


def _int(value: Optional[float]) -> str:
    return "—" if value is None else f"{int(round(value)):,}".replace(",", " " if not i18n.is_en() else ",")


def _avg(values: list) -> Optional[float]:
    return sum(values) / len(values) if values else None


def _source(text: str, dates: list) -> str:
    if dates:
        lo, hi = min(dates)[:10], max(dates)[:10]
        span = _d(lo) if lo == hi else f"{_d(lo)} – {_d(hi)}"
    else:
        span = tr("brak danych", "no data")
    return f'<p class="src">{tr("Źródło", "Source")}: {text} · {tr("zakres", "range")}: {span}</p>'


# ---------------------------------------------------------------- charts

def _ticks(lo: float, hi: float) -> list[float]:
    span = max(hi - lo, 1e-9)
    for step in (0.5, 1, 2, 5, 10, 20, 50, 100, 500, 1000, 2000, 5000, 10000):
        if span / step <= 4:
            break
    first = int(lo // step) * step
    out = [first + i * step for i in range(10)]
    return [v for v in out if lo - 1e-9 <= v <= hi + 1e-9]


def _chart(series: list[dict], start: date, end: date, width: int = 700, height: int = 150,
           label: str = "", zero: bool = False) -> str:
    """series: [{points: [(date, value)], kind: "line"|"dots"|"ring"|"bars", color}]. A line breaks on gaps > 3 days."""
    values = [v for s in series for _, v in s["points"]]
    if not values:
        return f'<p class="missing">{tr("Brak danych do wykresu.", "No data to chart.")}</p>'
    lo, hi = (0 if zero else min(values)), max(values)
    pad = (hi - lo) * 0.08 or 1
    lo, hi = (0 if zero else lo - pad), hi + pad
    left, right, top, bottom = 38, 8, 8, 18
    w, h = width - left - right, height - top - bottom
    total = max((end - start).days, 1)

    def x(day: date) -> float:
        return left + w * (day - start).days / total

    def y(v: float) -> float:
        return top + h * (hi - v) / (hi - lo)

    out = [f'<svg viewBox="0 0 {width} {height}" role="img" aria-label="{escape(label)}">']
    for v in _ticks(lo, hi):
        out.append(f'<line x1="{left}" x2="{width - right}" y1="{y(v):.1f}" y2="{y(v):.1f}" class="grid"/>'
                   f'<text x="{left - 6}" y="{y(v) + 3:.1f}" text-anchor="end">{_n(v, 0 if v == int(v) else 1)}</text>')
    for i in range(5):
        day = start + timedelta(days=round(total * i / 4))
        anchor = "start" if i == 0 else "end" if i == 4 else "middle"
        out.append(f'<text x="{x(day):.1f}" y="{height - 4}" text-anchor="{anchor}">{i18n.short_date(day)}</text>')
    for s in series:
        color, pts = s.get("color", "#1d4f91"), sorted(s["points"])
        if s["kind"] == "line":
            path, previous = "", None
            for day, v in pts:
                move = previous is None or (day - previous).days > 3
                path += f"{'M' if move else 'L'}{x(day):.1f} {y(v):.1f}"
                previous = day
            out.append(f'<path d="{path}" fill="none" stroke="{color}" stroke-width="1.6" '
                       'stroke-linejoin="round" stroke-linecap="round"/>')
        elif s["kind"] == "bars":
            bw = max(w / (total / 7 + 1) - 6, 4)
            for day, v in pts:
                out.append(f'<rect x="{x(day) - bw / 2:.1f}" y="{y(v):.1f}" width="{bw:.1f}" '
                           f'height="{max(y(lo) - y(v), 0):.1f}" rx="2" fill="{color}"/>')
        else:
            fill = "#fff" if s["kind"] == "ring" else color
            radius = s.get("r", 3.2)
            out += [f'<circle cx="{x(day):.1f}" cy="{y(v):.1f}" r="{radius}" fill="{fill}" stroke="{color}" '
                    'stroke-width="1.4"/>' for day, v in pts]
    out.append("</svg>")
    return "".join(out)


# ---------------------------------------------------------------- data

def _bp() -> list[dict]:
    rows = db._qa("SELECT date, time, sys, dia, pulse, source, note FROM blood_pressure WHERE date <= ? "
                  "ORDER BY date, COALESCE(time, ''), id", (_today().isoformat(),))
    return [dict(r) for r in rows]


def _bp_source(source: str) -> str:
    return {"manual": tr("wpis ręczny", "manual entry"), "withings": "Withings",
            "import": tr("import", "import")}.get(source, escape(source))


def _lab_series() -> list[list]:
    return list(labs._by_code().values())


def _flagged() -> list:
    """Tests whose latest result is outside the lab's printed range, newest first."""
    out = [rows[-1] for rows in _lab_series() if rows[-1]["flag"] in ("low", "high")]
    return sorted(out, key=lambda r: (r["date"], r["name"]), reverse=True)


def _documents() -> list[dict]:
    return [dict(r) for r in db._qa("SELECT date, name, lab, description, conclusion FROM lab_documents "
                                    "ORDER BY date DESC, name")]


def _conclusion(text: str) -> str:
    text = (text or "").strip()
    return "" if re.fullmatch(r"(j\.?\s?w\.?)?", text, re.I) else text


def _reflow(text: str) -> str:
    """Join lines that the source PDF wrapped mid-sentence; tables and lists keep their breaks."""
    out: list[str] = []
    previous = ""
    for line in (text or "").replace("\r", "").split("\n"):
        line = line.rstrip()
        wrapped = out and line and previous and (
            (line[0].islower() and previous[-1] not in ".:;") or (len(previous) >= 80 and previous[-1] not in ".:"))
        if wrapped and not line.startswith("- "):
            out[-1] += " " + line.lstrip()
        elif line or (out and out[-1]):
            out.append(line)
        previous = line
    lines = [line for line in out if line]
    while lines and lines[-1].strip(" :").lower() in ("wnioski", "komentarz", "rozpoznania"):
        lines.pop()
    return "\n".join(lines).strip()


_CLINICAL = re.compile(r"infekc|gorącz|gorączk|uraz|kontuz|złama|operac|zabieg|alerg|uczul", re.IGNORECASE)


def _notes() -> tuple[list[dict], list[dict]]:
    """(medication mentions, other health notes) from the app's memory. Nothing here is verified."""
    rows = [dict(r) for r in db._qa(
        "SELECT category, text, updated_at FROM memory_items WHERE category IN ('health', 'preference', 'profile') "
        "ORDER BY updated_at DESC, id DESC")]
    meds = [r for r in rows if r["category"] == "health" and _MEDICATION.search(r["text"])]
    # Coach memory also holds private things (stress, therapies, habits). A doctor's printout gets only
    # notes about acute illness, injury, surgery or allergy; everything else is the patient's to say.
    return meds, [r for r in rows if r["category"] == "health" and r not in meds and _CLINICAL.search(r["text"])]


# ---------------------------------------------------------------- fragments

def _flag_mark(flag: Optional[str]) -> str:
    if flag == "high":
        return f'<span class="mark" title="{tr("powyżej zakresu", "above range")}">▲</span>'
    if flag == "low":
        return f'<span class="mark" title="{tr("poniżej zakresu", "below range")}">▼</span>'
    return ""


def _value(row, with_unit: bool = True) -> str:
    text = escape(row["value_text"]) + (f" {escape(row['unit'])}" if with_unit and row["unit"] else "")
    if row["flag"] in ("low", "high"):
        return f'<b class="out">{text} {_flag_mark(row["flag"])}</b>'
    return text


def _note_list(items: list[dict], empty: str) -> str:
    if not items:
        return f'<p class="missing">{empty}</p>'
    chip = tr("do potwierdzenia", "to be confirmed")
    return '<ul class="notes">' + "".join(
        f'<li>{escape(r["text"])} <span class="meta">{tr("notatka w aplikacji", "app note")}, '
        f'{_d(r["updated_at"])}</span> <span class="chip">{chip}</span></li>' for r in items) + "</ul>"


def _write_lines(count: int) -> str:
    return '<div class="line"></div>' * count


def _tile(label: str, value: str, sub: str) -> str:
    return f'<div class="tile"><span>{label}</span><strong>{value}</strong><small>{sub}</small></div>'


def _exam_anchor(index: int) -> str:
    return f"exam-{index}"


# ---------------------------------------------------------------- page 1

def _summary(today: date) -> str:
    goals = core._goals()
    weights = core._weight_rows(today)
    points = core._series(weights)
    height, birth = goals["height_cm"], goals["birth_year"]

    if points:
        trend = en.ewma(points)
        change = en.trend_change(points, trend, 90)
        weight = f'{_n(points[-1][1], 1)} kg'
        weight_sub = _d(points[-1][0])
        if change is not None:
            weight_sub += f' · {tr("trend 90 dni", "90-day trend")}: {"+" if change > 0 else ""}{_n(change, 1)} kg'
        bmi = _n(points[-1][1] / (height / 100) ** 2, 1)
    else:
        weight, weight_sub, bmi = "—", tr("brak pomiarów", "no weigh-ins"), "—"

    readings = _bp()
    recent = [r for r in readings if r["date"] > (today - timedelta(days=30)).isoformat()]
    window, days = recent, 30
    if len(recent) < 3:
        window, days = [r for r in readings if r["date"] > (today - timedelta(days=180)).isoformat()], 180
    if window:
        avg = labs._average(window)
        bp_value = f'{avg["sys"]}/{avg["dia"]}<em> mmHg</em>'
        count = len(window)
        bp_sub = tr(f"średnia z {days} dni, pomiarów: {count}", f"{days}-day average, readings: {count}")
    else:
        bp_value, bp_sub = "—", tr("brak pomiarów z 180 dni", "no readings in 180 days")

    out = ['<section class="summary">']
    out.append(
        f'<header class="head"><div><p class="kicker">{tr("Podsumowanie dla lekarza", "Summary for the doctor")}</p>'
        f'<h1>{tr("Zdrowie pacjenta", "Patient health record")}</h1></div>'
        f'<p class="made">{tr("Sporządzono", "Prepared")} {_d(today)}<br>'
        f'{tr("z danych prywatnej aplikacji pacjenta", "from the patient’s own health app")}'
        f'{tr("", "<br>Notes, test names and exam reports are in Polish, as recorded.")}</p></header>')
    out.append(f'<div class="ident"><label class="wide">{tr("Imię i nazwisko", "Name")}<i></i></label>'
               f'<label>{tr("Data urodzenia", "Date of birth")}<i></i></label>'
               f'<label class="short">{tr("Płeć", "Sex")}<i></i></label></div>')
    out.append('<div class="tiles">'
               + _tile(tr("Wiek", "Age"), tr(f"ok. {today.year - birth}", f"~{today.year - birth}"),
                       tr(f"rocznik {birth}", f"born {birth}"))
               + _tile(tr("Wzrost", "Height"), f"{height}<em> cm</em>", tr("podany przez pacjenta", "self-reported"))
               + _tile(tr("Masa ciała", "Weight"), weight.replace(" kg", "<em> kg</em>"), weight_sub)
               + _tile("BMI", bmi, tr("wyliczone z wagi i wzrostu", "computed from weight and height"))
               + _tile(tr("Ciśnienie w domu", "Home blood pressure"), bp_value, bp_sub)
               + "</div>")
    if len(recent) < 12:
        total = len(readings)
        out.append('<p class="warn">' + tr(
            f"Pomiarów ciśnienia jest mało (z 30 dni: {len(recent)}, łącznie: {total}). "
            "Średnia nie zastępuje serii pomiarów domowych.",
            f"Few blood pressure readings (last 30 days: {len(recent)}, in total: {total}). "
            "The average does not replace a structured home series.") + "</p>")

    meds, notes = _notes()
    out.append('<div class="two"><div>')
    out.append(f'<h2>{tr("Leki i suplementy", "Medicines and supplements")}</h2>')
    out.append(_note_list(meds, tr("Brak zapisanej listy leków.", "No medicine list on record.")))
    out.append(_write_lines(2))
    out.append('</div><div>')
    out.append(f'<h2>{tr("Notatki zdrowotne", "Health notes")}</h2>')
    out.append(_note_list(notes, tr("Brak notatek.", "No notes.")))
    out.append("</div></div>")

    # out-of-range lab values
    flagged = _flagged()
    since = (today - timedelta(days=_RECENT_LAB_DAYS)).isoformat()
    new, old = [r for r in flagged if r["date"] >= since], [r for r in flagged if r["date"] < since]
    out.append(f'<h2>{tr("Wyniki poza zakresem laboratorium", "Results outside the laboratory range")}'
               f'<span>{tr("ostatni wynik każdego badania", "latest result of each test")}</span></h2>')
    if not flagged:
        out.append(f'<p class="missing">{tr("Brak.", "None.")}</p>')
    if new:
        out.append(f'<table class="flags"><thead><tr><th>{tr("Badanie", "Test")}</th><th>{tr("Wynik", "Result")}</th>'
                   f'<th>{tr("Zakres z wydruku", "Printed range")}</th><th>{tr("Data", "Date")}</th></tr></thead><tbody>')
        out += [f'<tr><td>{escape(r["name"])}</td><td>{_value(r)}</td><td>{escape(r["ref_text"] or "—")}</td>'
                f'<td>{_d(r["date"])}</td></tr>' for r in new]
        out.append("</tbody></table>")
    if old:
        out.append(f'<p class="older"><b>{tr("Starsze niż 2 lata", "Older than 2 years")}:</b> ' + "; ".join(
            f'{escape(r["name"])} {_value(r)} ({_d(r["date"])})' for r in old) + "</p>")

    # exams
    docs = _documents()
    since = (today - timedelta(days=_RECENT_EXAM_DAYS)).isoformat()
    recent_docs = [d for d in docs if d["date"] >= since]
    concluded = [d for d in recent_docs if _conclusion(d["conclusion"])]
    others = [d for d in recent_docs if d not in concluded]
    out.append(f'<h2>{tr("Badania obrazowe i czynnościowe", "Imaging and functional tests")}'
               f'<span>{tr("ostatnie 3 lata, wnioski przepisane z opisów", "last 3 years, conclusions as written")}</span></h2>')
    if not recent_docs:
        out.append(f'<p class="missing">{tr("Brak.", "None.")}</p>')
    for d in concluded:
        text = " · ".join(line.strip(" -") for line in d["conclusion"].splitlines() if line.strip(" -"))
        out.append(f'<p class="exam-line"><b>{escape(d["name"])}</b> <span class="meta">{_d(d["date"])}</span><br>'
                   f'{escape(text)}</p>')
    if others:
        out.append(f'<p class="older"><b>{tr("Bez osobnego wniosku (pełny opis dalej)", "No separate conclusion (full text further on)")}:</b> '
                   + "; ".join(f'{escape(d["name"])} ({_d(d["date"])})' for d in others) + "</p>")

    out.append(f'<div class="ask"><h2>{tr("Pytania i objawy, które chcę omówić", "Questions and symptoms to discuss")}</h2>'
               + _write_lines(5)
               + f'<div class="ident"><label class="wide">{tr("Uczulenia", "Allergies")}<i></i></label>'
               f'<label>{tr("Palenie / alkohol", "Smoking / alcohol")}<i></i></label></div>'
               f'<div class="ident"><label class="wide">{tr("Choroby przewlekłe i w rodzinie", "Chronic and family conditions")}<i></i></label></div></div>')
    out.append(f'<p class="meta more">{tr("Dalej: ciśnienie, masa ciała, pełne opisy badań, wszystkie wyniki laboratoryjne (także w zakresie) z zakresami i historią, dane z zegarka.", "Further on: blood pressure, weight, full exam reports, all laboratory results (including those in range) with ranges and history, wearable data.")}</p>')
    out.append("</section>")
    return "".join(out)


# ---------------------------------------------------------------- detail sections

def _bp_section(today: date) -> str:
    rows = _bp()
    out = [f'<section class="page-break"><h2 class="big">{tr("Ciśnienie tętnicze", "Blood pressure")}</h2>']
    sources = ", ".join(sorted({_bp_source(r["source"]) for r in rows})) or "—"
    out.append(_source(tr(f"pomiary domowe ({sources})", f"home readings ({sources})"), [r["date"] for r in rows]))
    if not rows:
        out.append(f'<p class="missing">{tr("Brak pomiarów.", "No readings.")}</p></section>')
        return "".join(out)
    cells = []
    for days, name in ((30, tr("30 dni", "30 days")), (180, tr("180 dni", "180 days")), (None, tr("wszystkie", "all"))):
        sel = rows if days is None else [r for r in rows if r["date"] > (today - timedelta(days=days)).isoformat()]
        avg = labs._average(sel)
        value = f'{avg["sys"]}/{avg["dia"]}' if avg else "—"
        pulse = avg["pulse"] if avg and avg["pulse"] is not None else "—"
        span = (f'{min(r["sys"] for r in sel)}–{max(r["sys"] for r in sel)} / '
                f'{min(r["dia"] for r in sel)}–{max(r["dia"] for r in sel)}') if sel else "—"
        cells.append(f"<tr><td>{name}</td><td>{len(sel)}</td><td><b>{value}</b></td><td>{span}</td><td>{pulse}</td></tr>")
    out.append(f'<table><thead><tr><th>{tr("Okres", "Period")}</th><th>{tr("Liczba", "Count")}</th>'
               f'<th>{tr("Średnia", "Average")} mmHg</th><th>{tr("Zakres SYS / DIA", "Range SYS / DIA")}</th>'
               f'<th>{tr("Średni puls", "Average pulse")}</th></tr></thead><tbody>{"".join(cells)}</tbody></table>')
    start = date.fromisoformat(rows[0]["date"])
    out.append(f'<p class="legend"><i class="dot"></i>{tr("skurczowe", "systolic")} <i class="ring"></i>'
               f'{tr("rozkurczowe", "diastolic")}</p>')
    out.append(_chart([
        {"kind": "dots", "points": [(date.fromisoformat(r["date"]), r["sys"]) for r in rows]},
        {"kind": "ring", "points": [(date.fromisoformat(r["date"]), r["dia"]) for r in rows]},
    ], start, max(today, start), label=tr("Ciśnienie w czasie", "Blood pressure over time")))
    out.append(f'<table><thead><tr><th>{tr("Data", "Date")}</th><th>{tr("Godz.", "Time")}</th><th>SYS</th><th>DIA</th>'
               f'<th>{tr("Puls", "Pulse")}</th><th>{tr("Źródło", "Source")}</th><th>{tr("Uwagi", "Note")}</th></tr></thead><tbody>')
    out += [f'<tr><td>{_d(r["date"])}</td><td>{escape(r["time"] or "—")}</td><td>{r["sys"]}</td><td>{r["dia"]}</td>'
            f'<td>{r["pulse"] if r["pulse"] is not None else "—"}</td><td>{_bp_source(r["source"])}</td>'
            f'<td>{escape(r["note"] or "")}</td></tr>' for r in reversed(rows)]
    out.append("</tbody></table></section>")
    return "".join(out)


def _weight_section(today: date) -> str:
    rows = core._weight_rows(today)
    points = core._series(rows)
    out = [f'<section><h2 class="big">{tr("Masa ciała", "Body weight")}</h2>']
    window = []
    if points:
        start = points[-1][0] - timedelta(days=_WEIGHT_DAYS - 1)
        trend = en.ewma(points)
        window = [(r, p, s) for r, p, s in zip(rows, points, trend) if p[0] >= start]
    out.append(_source(tr("waga Withings i wpisy ręczne", "Withings scale and manual entries"),
                       [r["date"] for r, _, _ in window]))
    if not window:
        out.append(f'<p class="missing">{tr("Brak pomiarów.", "No weigh-ins.")}</p></section>')
        return "".join(out)
    out.append(f'<p class="legend"><i class="dot grey"></i>{tr("pomiar", "weigh-in")} <i class="bar"></i>'
               f'{tr("trend (średnia wygładzona)", "trend (smoothed average)")}</p>')
    out.append(_chart([
        {"kind": "dots", "color": "#9aa3ae", "r": 1.8, "points": [p for _, p, _ in window]},
        {"kind": "line", "points": [(p[0], s) for _, p, s in window]},
    ], window[0][1][0], window[-1][1][0], label=tr("Masa ciała w czasie", "Body weight over time")))
    months: dict[str, list] = {}
    for r, _, _ in window:
        months.setdefault(r["date"][:7], []).append(r)
    out.append(f'<table><thead><tr><th>{tr("Miesiąc", "Month")}</th><th>{tr("Ważenia", "Weigh-ins")}</th>'
               f'<th>{tr("Średnia kg", "Average kg")}</th><th>Min–max kg</th>'
               f'<th>{tr("Tłuszcz % (waga BIA, szacunek)", "Body fat % (BIA scale, estimate)")}</th></tr></thead><tbody>')
    for month, items in sorted(months.items()):
        kg = [float(r["kg"]) for r in items]
        fat = [r["fat_pct"] for r in items if r["fat_pct"] is not None]
        out.append(f"<tr><td>{month[5:]}.{month[:4]}</td><td>{len(items)}</td><td>{_n(_avg(kg), 1)}</td>"
                   f"<td>{_n(min(kg), 1)}–{_n(max(kg), 1)}</td><td>{_n(_avg(fat), 1)}</td></tr>")
    out.append("</tbody></table></section>")
    return "".join(out)


def _exam_section() -> str:
    docs = _documents()
    out = [f'<section class="page-break"><h2 class="big">{tr("Badania obrazowe i czynnościowe – pełne opisy", "Imaging and functional tests – full reports")}</h2>']
    labs_named = ", ".join(sorted({escape(d["lab"]) for d in docs if d["lab"]})) or "—"
    out.append(_source(tr(f"opisy przepisane z plików PDF ({labs_named}); oryginały do wglądu",
                          f"text transcribed from PDF reports ({labs_named}), in the original language; originals available"),
                       [d["date"] for d in docs]))
    if not docs:
        out.append(f'<p class="missing">{tr("Brak opisów.", "No reports.")}</p>')
    for d in docs:
        body = _reflow(d["description"])
        conclusion = _reflow(_conclusion(d["conclusion"]))
        if conclusion and " ".join(conclusion.split()) in " ".join(body.split()):
            conclusion_html = ""  # already part of the report text
        else:
            conclusion_html = f'<p class="concl"><b>{tr("Wniosek", "Conclusion")}:</b> {escape(conclusion)}</p>' if conclusion else ""
        out.append(f'<article><h3>{escape(d["name"])} <span class="meta">{_d(d["date"])} · {escape(d["lab"])}</span></h3>'
                   f'<p class="report">{escape(body) or "—"}</p>{conclusion_html}</article>')
    out.append("</section>")
    return "".join(out)


def _lab_table(title: str, body: str, keep: bool) -> str:
    cols = "".join(f'<col class="c{i}">' for i in range(1, 5))
    return (f'<table class="lab{" small" if keep else ""}"><colgroup>{cols}</colgroup>'
            f'<thead><tr class="group"><th colspan="4">{escape(title)}</th></tr><tr><th>{tr("Badanie", "Test")}</th>'
            f'<th>{tr("Ostatni wynik", "Latest result")}</th><th>{tr("Zakres", "Range")}</th>'
            f'<th>{tr("Wcześniejsze wyniki", "Earlier results")}</th></tr></thead><tbody>{body}</tbody></table>')


def _lab_row(rows: list) -> str:
    last = rows[-1]
    history = "".join(f'<span class="h">{_value(r, r["unit"] != last["unit"])} <small>{_d(r["date"])}</small></span>'
                      for r in reversed(rows[:-1]))
    return (f'<tr><td>{escape(last["name"])}</td><td>{_value(last)} <small>{_d(last["date"])}</small></td>'
            f'<td>{escape(last["ref_text"] or "—")}</td><td>{history or "—"}</td></tr>')


def _lab_section() -> str:
    # "Result in graphical form" rows are placeholders in the printout, not results.
    series = [rows for rows in _lab_series() if not rows[-1]["code"].startswith("wynik_badania_w_postaci")]
    every = [r for rows in series for r in rows]
    out = [f'<section><h2 class="big">{tr("Wszystkie wyniki laboratoryjne", "All laboratory results")}</h2>']
    names = ", ".join(sorted({escape(r["lab"]) for r in every if r["lab"]})) or "—"
    out.append(_source(tr(f"wydruki z laboratoriów ({names})", f"laboratory printouts ({names}), test names as printed"),
                       [r["date"] for r in every]))
    if not series:
        out.append(f'<p class="missing">{tr("Brak wyników.", "No results.")}</p></section>')
        return "".join(out)
    out.append('<p class="hint">' + tr(
        "▲ / ▼ – powyżej / poniżej zakresu wydrukowanego przy danym wyniku. „—” w kolumnie zakresu: laboratorium "
        "nie podało zakresu lub nie ma go w danych; takie wyniki nie są oznaczane.",
        "▲ / ▼ – above / below the range printed with that result. “—” in the range column: no range was printed "
        "or recorded; such results are not flagged.") + "</p>")
    groups: dict[str, list] = {}
    for rows in series:
        groups.setdefault(rows[-1]["grp"] or labs.OTHER, []).append(rows)
    order = [labs.MORPH, labs.LIPIDS, labs.SUGAR, labs.THYROID, labs.LIVER, labs.KIDNEY, labs.IRON,
             labs.VITAMINS, labs.INFLAMMATION, labs.URINE]
    rank = {g: i for i, g in enumerate(order)}
    ordered = sorted(groups, key=lambda g: (rank.get(g, len(order) + (g == labs.OTHER)), g))
    single = [g for g in ordered if g not in rank and len(groups[g]) <= 2]
    for group in ordered:
        if group not in single:
            items = groups[group]
            out.append(_lab_table(t(group), "".join(_lab_row(rows) for rows in items), len(items) <= 12))
    if single:
        body = "".join(f'<tr class="subgroup"><th colspan="4">{escape(t(g))}</th></tr>'
                       + "".join(_lab_row(rows) for rows in groups[g]) for g in single)
        out.append(_lab_table(tr("Pozostałe badania (serologia i pojedyncze oznaczenia)",
                                 "Other tests (serology and single measurements)"), body, False))
    out.append("</section>")
    return "".join(out)


def _sport(key: str) -> str:
    pair = _SPORTS.get(key)
    return tr(*pair) if pair else escape(key.replace("_", " "))


def _wearable_section(today: date) -> str:
    out = [f'<section class="page-break"><h2 class="big">{tr("Zegarek i styl życia", "Wearable and lifestyle")}</h2>']
    out.append('<p class="warn">' + tr(
        "Dane z zegarka Garmin to szacunki urządzenia konsumenckiego, nie pomiary wyrobem medycznym.",
        "Garmin watch data are consumer-wearable estimates, not medical-device measurements.") + "</p>")
    since = (today - timedelta(days=_WEARABLE_DAYS - 1)).isoformat()
    rows = db._qa("SELECT date, resting_hr, hrv_avg, sleep_hours, steps FROM garmin_daily_stats "
                  "WHERE date BETWEEN ? AND ? ORDER BY date", (since, today.isoformat()))
    start = date.fromisoformat(since)
    out.append(_source(tr("Garmin, dane dzienne", "Garmin daily data"), [r["date"] for r in rows]))
    metrics = (
        ("resting_hr", tr("Tętno spoczynkowe", "Resting heart rate"), tr("uderzeń/min", "bpm"), 0),
        ("hrv_avg", tr("Zmienność rytmu serca (HRV, noc)", "Heart rate variability (HRV, overnight)"), "ms", 0),
        ("sleep_hours", tr("Sen", "Sleep"), tr("godz.", "h"), 1),
        ("steps", tr("Kroki", "Steps"), tr("kroków/dzień", "steps/day"), 0),
    )
    out.append('<div class="grid2">')
    for key, name, unit, digits in metrics:
        pts = [(date.fromisoformat(r["date"]), float(r[key])) for r in rows
               if r[key] is not None and r[key] > 0 and not (key == "steps" and r["date"] == today.isoformat())]
        values = [v for _, v in pts]
        fmt = _int if key == "steps" else (lambda v: _n(v, digits))
        stats = (f'{tr("średnia", "average")} <b>{fmt(_avg(values))}</b> {unit} · min {fmt(min(values))} · '
                 f'max {fmt(max(values))} · {tr("dni z danymi", "days with data")}: {len(values)}/{_WEARABLE_DAYS}'
                 ) if values else tr("brak danych", "no data")
        out.append(f'<div class="card"><h3>{name}</h3><p class="stat">{stats}</p>'
                   + _chart([{"kind": "line", "points": pts}], start, today, width=360, height=120, label=name,
                            zero=key == "steps") + "</div>")
    out.append("</div>")

    acts = db._qa("SELECT substr(start_time_local, 1, 10) d, sport, duration_s, distance_m, avg_hr "
                  "FROM garmin_activities WHERE substr(start_time_local, 1, 10) BETWEEN ? AND ? ORDER BY d",
                  (since, today.isoformat()))
    out.append(f'<div class="keep"><h3 class="sub">{tr("Aktywność i trening (90 dni)", "Activity and training (90 days)")}</h3>')
    out.append(_source(tr("Garmin, zapisane aktywności", "Garmin recorded activities"), [a["d"] for a in acts]))
    if acts:
        sports: dict[str, list] = {}
        weeks: dict[date, float] = {}
        for a in acts:
            sports.setdefault(a["sport"], []).append(a)
            day = date.fromisoformat(a["d"])
            week = day - timedelta(days=day.weekday())
            weeks[week] = weeks.get(week, 0) + (a["duration_s"] or 0) / 60
        out.append(f'<table><thead><tr><th>{tr("Rodzaj", "Type")}</th><th>{tr("Liczba", "Count")}</th>'
                   f'<th>{tr("Łącznie godz.", "Total hours")}</th><th>{tr("Dystans km", "Distance km")}</th>'
                   f'<th>{tr("Średnie tętno", "Average HR")}</th></tr></thead><tbody>')
        for sport, items in sorted(sports.items(), key=lambda kv: -len(kv[1])):
            km = sum(a["distance_m"] or 0 for a in items) / 1000
            hr = [a["avg_hr"] for a in items if a["avg_hr"]]
            out.append(f'<tr><td>{_sport(sport)}</td><td>{len(items)}</td>'
                       f'<td>{_n(sum(a["duration_s"] or 0 for a in items) / 3600, 1)}</td>'
                       f'<td>{_n(km, 0) if km else "—"}</td><td>{_n(_avg(hr))}</td></tr>')
        out.append("</tbody></table>")
        first = min(weeks)
        out.append(f'<p class="stat">{tr("Minuty aktywności na tydzień (tydzień od poniedziałku; skrajne mogą być niepełne)", "Activity minutes per week (from Monday; first and last may be partial)")}</p>')
        out.append(_chart([{"kind": "bars", "points": sorted(weeks.items())}], first - timedelta(days=4),
                          max(weeks) + timedelta(days=4), height=110, zero=True,
                          label=tr("Minuty na tydzień", "Minutes per week")))
    else:
        out.append(f'<p class="missing">{tr("Brak aktywności.", "No activities.")}</p>')
    out.append("</div>")

    manual = db._qa("SELECT date FROM gym_sessions WHERE date BETWEEN ? AND ?", (since, today.isoformat()))
    if manual:
        out.append(f'<p>{tr("Treningi siłowe zapisane w aplikacji", "Strength sessions logged in the app")}: {len(manual)}</p>')

    intake = {d: v for d, v in core._intake(start, today - timedelta(days=1)).items()
              if v["kcal"] >= en.MIN_COMPLETE_INTAKE}
    out.append(f'<div class="keep"><h3 class="sub">{tr("Dzienniczek żywienia (90 dni)", "Food diary (90 days)")}</h3>')
    out.append(_source(tr("Fitatu i aplikacja, deklaracje pacjenta", "Fitatu and the app, self-reported"),
                       [d.isoformat() for d in intake]))
    if intake:
        protein = [v["protein_g"] for v in intake.values() if v["protein_g"] is not None]
        out.append('<p>' + tr(
            f"Dni z wpisem uznanym za pełny (≥ {int(en.MIN_COMPLETE_INTAKE)} kcal; część może być niepełna): {len(intake)}/{_WEARABLE_DAYS}; średnio "
            f"{_int(_avg([v['kcal'] for v in intake.values()]))} kcal i {_n(_avg(protein))} g białka na dzień.",
            f"Days with an entry counted as complete (≥ {int(en.MIN_COMPLETE_INTAKE)} kcal; some may be partial): {len(intake)}/{_WEARABLE_DAYS}; on average "
            f"{_int(_avg([v['kcal'] for v in intake.values()]))} kcal and {_n(_avg(protein))} g protein per day.") + "</p>")
    else:
        out.append(f'<p class="missing">{tr("Brak wpisów.", "No entries.")}</p>')
    out.append("</div></section>")
    return "".join(out)


# ---------------------------------------------------------------- page

_CSS = """
:root { --ink:#14171c; --muted:#5d6672; --line:#d9dde3; --soft:#f4f6f8; --accent:#1d4f91; --flag:#a8201a; }
* { box-sizing: border-box; -webkit-print-color-adjust: exact; print-color-adjust: exact; }
html { -webkit-text-size-adjust: 100%; text-size-adjust: 100%; }
body { margin: 0; background: #e9ebee; color: var(--ink); font: 9.4pt/1.42 -apple-system, BlinkMacSystemFont, "Helvetica Neue", Arial, sans-serif; font-variant-numeric: tabular-nums; }
main { background: #fff; width: 210mm; margin: 0 auto 24px; padding: 13mm 14mm; box-shadow: 0 2px 24px rgba(0,0,0,.12); }
nav { position: sticky; top: 0; z-index: 2; display: flex; gap: 10px; justify-content: center; align-items: center; flex-wrap: wrap; padding: calc(10px + env(safe-area-inset-top)) 12px 10px; margin-bottom: 16px; background: rgba(255,255,255,.94); border-bottom: 1px solid var(--line); font-size: 14px; }
nav button, nav a { min-height: 44px; display: inline-flex; align-items: center; border-radius: 22px; padding: 0 20px; font: 600 15px/1 inherit; font-family: inherit; text-decoration: none; }
nav button { background: var(--accent); color: #fff; border: 0; cursor: pointer; }
nav a { color: var(--accent); }
nav small { width: 100%; text-align: center; color: var(--muted); font-size: 12px; }
h1 { font-size: 21pt; letter-spacing: -.02em; margin: 0; line-height: 1.1; }
h2 { font-size: 10.6pt; margin: 9px 0 4px; padding-bottom: 2px; border-bottom: 1.2px solid var(--ink); break-after: avoid; }
h2 span { font-weight: 400; font-size: 8pt; color: var(--muted); margin-left: 8px; }
h2.big { font-size: 15pt; margin: 0 0 4px; padding-bottom: 4px; letter-spacing: -.01em; }
h3 { font-size: 10pt; margin: 10px 0 3px; break-after: avoid; }
h3.sub { font-size: 11.5pt; margin-top: 14px; }
p { margin: 3px 0; }
section + section { margin-top: 18px; }
.head { display: flex; justify-content: space-between; align-items: flex-end; border-bottom: 2.5px solid var(--ink); padding-bottom: 7px; }
.kicker { text-transform: uppercase; letter-spacing: .09em; font-size: 7.6pt; font-weight: 700; color: var(--accent); margin: 0 0 3px; }
.made { text-align: right; color: var(--muted); font-size: 8pt; margin: 0; }
.ident { display: flex; gap: 14px; margin: 9px 0; }
.ident label { display: flex; flex: 1; align-items: flex-end; gap: 6px; font-size: 8pt; color: var(--muted); white-space: nowrap; }
.ident label.wide { flex: 2; } .ident label.short { flex: .5; }
.ident i { flex: 1; border-bottom: .8px solid #9aa3ae; }
.tiles { display: grid; grid-template-columns: .85fr .85fr 1.3fr .9fr 1.3fr; gap: 6px; }
.tile { background: var(--soft); border-radius: 7px; padding: 6px 9px; }
.tile span, .tile small { display: block; color: var(--muted); font-size: 7.4pt; line-height: 1.3; }
.tile strong { display: block; font-size: 17pt; letter-spacing: -.02em; line-height: 1.25; }
.tile em { font-style: normal; font-size: 8.5pt; font-weight: 500; color: var(--muted); letter-spacing: 0; }
.warn { border-left: 3px solid #c98a00; padding: 2px 8px; background: #fff8e6; font-size: 8.4pt; margin: 6px 0; }
.two { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; }
.notes { margin: 0; padding-left: 12px; font-size: 8.4pt; line-height: 1.35; }
.notes li { margin-bottom: 2px; }
.meta, .src, .hint, .stat { color: var(--muted); font-weight: 400; font-size: 8pt; }
.src { margin-bottom: 6px; }
.chip { display: inline-block; border: .8px solid #c98a00; color: #7a5300; border-radius: 8px; padding: 0 5px; font-size: 7pt; line-height: 1.45; }
.line { border-bottom: .8px solid #b9c0c9; height: 17px; }
.missing { color: var(--muted); font-style: italic; }
table { width: 100%; border-collapse: collapse; margin: 4px 0 8px; font-size: 8.6pt; }
th { text-align: left; font-weight: 600; color: var(--muted); font-size: 7.6pt; border-bottom: .8px solid #9aa3ae; padding: 2px 5px; vertical-align: bottom; }
td { padding: 2.2px 5px; border-bottom: .6px solid var(--line); vertical-align: top; }
thead { display: table-header-group; }
tr { break-inside: avoid; }
table.flags { font-size: 8.2pt; margin-bottom: 4px; } table.flags td { padding: 1.3px 5px; }
.out { color: var(--flag); } .mark { font-size: .82em; }
.older, .exam-line { font-size: 8.3pt; margin: 3px 0; }
.ask { break-inside: avoid; }
table.lab { table-layout: fixed; }
table.lab.small { break-inside: avoid; }
table.lab col.c1 { width: 23%; } table.lab col.c2 { width: 17%; } table.lab col.c3 { width: 13%; } table.lab col.c4 { width: 47%; }
table.lab td { overflow-wrap: anywhere; }
table.lab { font-size: 8.2pt; } table.lab td { padding: 1.5px 5px; }
table.lab small { color: var(--muted); font-size: 6.8pt; }
tr.subgroup { break-after: avoid; } tr.subgroup th { color: var(--ink); font-size: 8.4pt; padding-top: 6px; }
tr.group th { font-size: 10pt; color: var(--ink); border-bottom: 1.2px solid var(--ink); padding: 8px 0 2px; }
.h { display: inline-block; margin-right: 7px; white-space: nowrap; }
.more { margin-top: 8px; }
article { margin-bottom: 7px; }
article h3 { border-bottom: .6px solid var(--line); padding-bottom: 2px; }
.report { white-space: pre-line; overflow-wrap: anywhere; font-size: 8.3pt; line-height: 1.34; orphans: 3; widows: 3; }
.concl { white-space: pre-line; background: var(--soft); border-radius: 6px; padding: 5px 8px; break-inside: avoid; }
svg { display: block; width: 100%; height: auto; break-inside: avoid; margin: 2px 0 8px; }
svg text { font-size: 9px; fill: var(--muted); }
svg .grid { stroke: #e4e7eb; stroke-width: .8; }
.legend { font-size: 8pt; color: var(--muted); }
.legend i { display: inline-block; width: 7px; height: 7px; border-radius: 50%; margin: 0 4px 0 10px; border: 1.4px solid var(--accent); }
.legend i.dot { background: var(--accent); } .legend i.grey { background: #9aa3ae; border-color: #9aa3ae; }
.legend i.bar { width: 14px; height: 2px; border: 0; border-radius: 0; background: var(--accent); vertical-align: middle; }
.grid2 { display: grid; grid-template-columns: 1fr 1fr; gap: 4px 18px; }
.card, .keep { break-inside: avoid; }
.end { margin-top: 14px; border-top: .8px solid var(--line); padding-top: 5px; color: var(--muted); font-size: 7.8pt; }
@page { size: A4; margin: 12mm 13mm 14mm; @bottom-right { content: counter(page) " / " counter(pages); font: 8pt -apple-system, Arial, sans-serif; color: #5d6672; } }
@media print {
  body { background: #fff; }
  nav { display: none; }
  main { width: auto; margin: 0; padding: 0; box-shadow: none; }
  .page-break { break-before: page; margin-top: 0; }
}
@media screen {
  .page-break { border-top: 1px dashed var(--line); padding-top: 18px; }
}
@media screen and (max-width: 820px) {
  body { font-size: 14px; }
  main { width: 100%; padding: 16px 14px calc(24px + env(safe-area-inset-bottom)); box-shadow: none; margin: 0; }
  nav { margin: 0; }
  .head { flex-direction: column; align-items: flex-start; gap: 6px; } .made { text-align: left; }
  .tiles { grid-template-columns: 1fr 1fr; } .two, .grid2 { grid-template-columns: 1fr; }
  .ident { flex-direction: column; gap: 10px; }
  table { font-size: 12px; } th, .meta, .src, .stat, .hint, .notes, .older, .exam-line, .report, table.flags { font-size: 12px; }
  td, th { padding-left: 3px; padding-right: 3px; overflow-wrap: anywhere; }
  table.lab col.c1 { width: 28%; } table.lab col.c2 { width: 24%; } table.lab col.c3 { width: 20%; } table.lab col.c4 { width: 28%; }
  .h { white-space: normal; }
}
"""


def render() -> str:
    today = _today()
    title = tr("Raport dla lekarza", "Doctor report")
    end = tr("Zestawienie przygotowane przez pacjenta z własnej aplikacji. Nie jest dokumentacją medyczną i nie zawiera "
             "rozpoznań ani interpretacji. Oznaczenia wyników pochodzą wyłącznie z zakresów wydrukowanych przez laboratorium.",
             "Prepared by the patient from their own app. It is not a medical record and contains no diagnosis or "
             "interpretation. Result flags come only from the ranges printed by the laboratory.")
    return "".join([
        f'<!doctype html><html lang="{i18n.lang()}"><head><meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">',
        f"<title>{title} {today.isoformat()}</title><style>{_CSS}</style></head><body>",
        f'<nav><a href="/#/zdrowie">← {tr("Zdrowie", "Health")}</a>'
        f'<button type="button" onclick="window.print()">{tr("Zapisz PDF / Drukuj", "Save PDF / Print")}</button>'
        f'<small>{tr("Na iPhonie: w oknie drukowania rozsuń podgląd dwoma palcami i użyj „Udostępnij”, aby zapisać PDF.", "On iPhone: in the print sheet, pinch the preview open and use Share to save the PDF.")}</small></nav>',
        "<main>",
        _summary(today), _bp_section(today), _weight_section(today), _exam_section(), _lab_section(),
        _wearable_section(today),
        f'<p class="end">{end}</p></main></body></html>',
    ])


@router.get("/report/doctor", response_class=HTMLResponse)
def doctor_report() -> HTMLResponse:
    return HTMLResponse(render(), headers={"Cache-Control": "no-store"})
