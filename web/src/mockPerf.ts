// Dev-only synthetic data: recovery, strain, sleep coach, journal, weekly report, blood pressure, labs.
// Imported only by mock.ts.
import type * as T from "./api";
import { iso, parseDate } from "./format";

type Reply = { status: number; data: unknown };
const day = (offset: number) => {
  const d = new Date();
  d.setDate(d.getDate() - offset);
  return iso(d);
};
let seed = 53;
const rnd = () => ((seed = (seed * 48271) % 2147483647) / 2147483647);
const r1 = (v: number) => Math.round(v * 10) / 10;

export function createPerfMock(empty: boolean, gap: number) {
  const none = empty || gap > 0;
  const history: T.PerfDay[] = empty ? [] : Array.from({ length: 90 }, (_, k) => {
    const i = 89 - k;
    const miss = i < gap || rnd() < 0.05;
    return { date: day(i), recovery: miss ? null : Math.round(24 + rnd() * 72), strain: miss ? null : r1(5 + rnd() * 12), sleep_pct: miss ? null : Math.round(68 + rnd() * 34) };
  });

  const performance: T.Performance = {
    date: day(0), data_date: empty ? null : day(gap),
    recovery: none ? { score: null, band: null, parts: [], summary: "Brak świeżych danych z zegarka, więc nie liczę regeneracji." } : {
      score: 74, band: "green", summary: "HRV powyżej Twojej normy i spokojne tętno.",
      parts: [
        { key: "hrv", label: "HRV w nocy", value: 49, baseline: 44, unit: "ms", score: 86, weight: 0.45 },
        { key: "resting_hr", label: "Tętno spoczynkowe", value: 53, baseline: 54, unit: "ud./min", score: 71, weight: 0.25 },
        { key: "sleep", label: "Sen względem potrzeby", value: 91, baseline: 89, unit: "%", score: 68, weight: 0.2 },
        { key: "respiration", label: "Oddech we śnie", value: 14.2, baseline: 13.8, unit: "odd./min", score: 44, weight: 0.1 },
      ],
    },
    strain: none ? { score: null, target_low: null, target_high: null, parts: [], summary: "Brak świeżych danych o aktywności." } : {
      score: 8.4, target_low: 12, target_high: 15, summary: "Na razie spokojnie. Trening siłowy z planu zmieści się w celu.",
      parts: [{ label: "Aktywności (strefy tętna)", value: "55 min, 4 pkt obciążenia" }, { label: "Codzienny ruch (kroki)", value: "7420 kroków, 3 pkt obciążenia" }],
    },
    sleep: none ? { performance_pct: null, need_h: 7.5, need_parts: [{ label: "Podstawa", hours: 7.5 }], slept_h: null, recommended_bedtime: null, wake_time: null } : {
      performance_pct: 91, need_h: 7.9, slept_h: 7.2, recommended_bedtime: "22:35", wake_time: "06:45",
      need_parts: [{ label: "Podstawa", hours: 7.5 }, { label: "Zaległości z ostatnich nocy", hours: 0.3 }, { label: "Obciążenie dnia", hours: 0.1 }],
    },
    monitor: empty ? [] : [
      { key: "hrv", label: "HRV", value: none ? null : 49, unit: "ms", low: 38, high: 52, state: none ? "unknown" : "in" },
      { key: "resting_hr", label: "Tętno spoczynkowe", value: none ? null : 53, unit: "ud./min", low: 51, high: 57, state: none ? "unknown" : "in" },
      { key: "respiration", label: "Oddech we śnie", value: none ? null : 13.8, unit: "/min", low: 13, high: 15, state: none ? "unknown" : "in" },
      { key: "spo2", label: "SpO₂ we śnie", value: none ? null : 93, unit: "%", low: 94, high: 98, state: none ? "unknown" : "below" },
      { key: "stress", label: "Stres (poprzedni dzień)", value: none ? null : 41, unit: "pkt", low: 25, high: 38, state: none ? "unknown" : "above" },
    ],
  };

  const JOURNAL: Omit<T.JournalItem, "value">[] = [
    { key: "alcohol", label: "Alkohol", kind: "bool" }, { key: "late_meal", label: "Późny posiłek", kind: "bool" },
    { key: "caffeine_late", label: "Kofeina po 14:00", kind: "bool" }, { key: "stress", label: "Stres (1–5)", kind: "scale" },
    { key: "mood", label: "Nastrój (1–5)", kind: "scale" }, { key: "illness", label: "Choroba lub infekcja", kind: "bool" },
    { key: "magnesium", label: "Magnez", kind: "bool" }, { key: "screen_late", label: "Ekran przed snem", kind: "bool" },
  ];
  const entries = new Map<string, Record<string, number | null>>();
  if (!empty) entries.set(day(0), { alcohol: 0, late_meal: 1 });

  const avg = (list: (number | null)[]) => {
    const v = list.filter((x): x is number => x != null);
    return v.length ? r1(v.reduce((a, b) => a + b, 0) / v.length) : null;
  };
  const report = (end: string): T.WeeklyReport => {
    const e = parseDate(end);
    const start = iso(new Date(e.getFullYear(), e.getMonth(), e.getDate() - 6));
    const week = history.filter((d) => d.date >= start && d.date <= end);
    const has = week.some((d) => d.recovery != null);
    const whole = (v: number | null) => (v == null ? null : Math.round(v));
    return {
      start, end, recovery_avg: whole(avg(week.map((d) => d.recovery))), strain_avg: avg(week.map((d) => d.strain)), sleep_avg_h: has ? 7.1 : null,
      sleep_pct_avg: whole(avg(week.map((d) => d.sleep_pct))), weight_change_kg: has ? -0.4 : null, avg_deficit_kcal: has ? 460 : null, avg_protein_g: has ? 118 : null,
      strength_sessions: has ? 2 : null, z2_minutes: has ? 96 : null,
      wins: has ? ["Siłownia 2 razy w tygodniu.", "Trend wagi w dół o 0,4 kg.", "96 min w strefie 2."] : [],
      focus: has ? "Białko: średnio 118 g przy celu 130 g." : "Zsynchronizuj zegarek, żeby było co porównać.",
    };
  };

  // ---- blood pressure ----
  let bp: T.BpReading[] = empty ? [] : Array.from({ length: 22 }, (_, k) => ({
    id: k + 1, date: day(gap + (21 - k) * 1 + (k < 8 ? (8 - k) * 2 : 0)), time: k % 3 ? "07:15" : "21:40", sys: Math.round(124 + rnd() * 16 - k * 0.2), dia: Math.round(78 + rnd() * 11), pulse: Math.round(54 + rnd() * 12), source: k % 4 ? "manual" : "withings", note: "",
  }));
  let nextBp = 100;
  const bpData = (days: number): T.BpData => {
    const readings = bp.filter((r) => r.date >= day(days));
    const mean = (n: number): T.BpAverage | null => {
      const list = bp.filter((r) => r.date > day(n));
      if (list.length < 3) return null;
      const m = (f: (r: T.BpReading) => number) => Math.round(list.reduce((s, r) => s + f(r), 0) / list.length);
      return { sys: m((r) => r.sys), dia: m((r) => r.dia), pulse: m((r) => r.pulse ?? 60) };
    };
    const a = mean(7);
    const high = a && (a.sys >= 135 || a.dia >= 85);
    return {
      readings: [...readings].reverse(), avg_7d: a, avg_30d: mean(30),
      category: !a ? null : high ? { key: "high", label: "Powyżej progu domowego", tone: "warn" } : a.sys >= 120 || a.dia >= 70 ? { key: "elevated", label: "Podwyższone", tone: "neutral" } : { key: "normal", label: "W normie", tone: "good" },
      advice: !a ? "Zmierz rano i wieczorem przez kilka dni, wtedy policzę średnią." : high ? "Średnia z 7 dni jest powyżej progu dla pomiarów domowych. Warto omówić to z lekarzem." : "Mierz kilka razy w tygodniu o podobnych porach.",
    };
  };

  // ---- labs ----
  const dates = ["2024-11-18", "2025-10-06", "2026-09-14"];
  const item = (code: string, name: string, unit: string, values: number[], low: number | null, high: number | null, refText: string | null = null): T.LabItem => {
    const value = values[values.length - 1];
    const flag: T.LabFlag = high != null && value > high ? "high" : low != null && value < low ? "low" : "normal";
    const points = values.map((v, i) => ({ date: dates[dates.length - values.length + i], value: v }));
    const prev = points[points.length - 2];
    return { code, name, unit, latest: { date: points[points.length - 1].date, value, value_text: String(value).replace(".", ","), flag, ref_low: low, ref_high: high, ref_text: refText }, previous: prev ? { date: prev.date, value: prev.value, value_text: String(prev.value).replace(".", ",") } : null, points };
  };
  const groups: T.Labs["groups"] = empty ? [] : [
    { group: "Lipidogram", items: [item("chol", "Cholesterol całkowity", "mg/dl", [212, 205, 196], null, 190), item("ldl", "LDL", "mg/dl", [141, 133, 121], null, 115), item("hdl", "HDL", "mg/dl", [46, 49, 54], 40, null), item("tg", "Trójglicerydy", "mg/dl", [148, 120, 96], null, 150)] },
    { group: "Morfologia", items: [item("hgb", "Hemoglobina", "g/dl", [15.1, 14.8, 15.0], 13.5, 17.5), item("wbc", "Leukocyty", "tys./µl", [6.2, 5.8, 5.4], 4, 10), item("plt", "Płytki krwi", "tys./µl", [231, 248, 224], 150, 400)] },
    { group: "Inne", items: [item("glu", "Glukoza na czczo", "mg/dl", [97, 94, 91], 70, 99), item("vitd", "Witamina D3 25(OH)", "ng/ml", [19, 24, 27.5], 30, 80), item("tsh", "TSH", "µIU/ml", [1.9, 2.1], 0.27, 4.2)] },
  ];
  const flagged = groups.flatMap((g) => g.items).filter((x) => x.latest.flag !== "normal").length;

  return function handle(method: string, url: URL, p: string, b: Record<string, any>): Reply | null {
    const ok = (data: unknown = { ok: true }): Reply => ({ status: 200, data: structuredClone(data) });
    if (p === "/performance") return ok(performance);
    if (p === "/performance/history") return ok({ days: history.slice(-Number(url.searchParams.get("days") ?? 30)) });
    if (p === "/journal/insights") return ok({
      items: none ? [] : [
        { key: "alcohol", label: "Alkohol", effect_pct: -14, n_with: 7, n_without: 41, text: "Alkohol: po dniach z tym wpisem regeneracja była średnio o 14 pkt niższa." },
        { key: "magnesium", label: "Magnez", effect_pct: 6, n_with: 19, n_without: 29, text: "Magnez: po dniach z tym wpisem regeneracja była średnio o 6 pkt wyższa." },
        { key: "late_meal", label: "Późny posiłek", effect_pct: -5, n_with: 16, n_without: 32, text: "Późny posiłek: po dniach z tym wpisem regeneracja była średnio o 5 pkt niższa." },
      ],
      note: "To zbieżność w Twoich danych, nie dowód przyczyny.",
    });
    if (p === "/journal") {
      if (method === "PUT") { entries.set(b.date, { ...entries.get(b.date), ...b.values }); return ok(); }
      const date = url.searchParams.get("date") ?? day(0);
      return ok({ date, items: JOURNAL.map((x) => ({ ...x, value: entries.get(date)?.[x.key] ?? null })) });
    }
    if (p === "/report/weekly") return ok(report(url.searchParams.get("end") ?? day(0)));
    if (p === "/bp" && method === "GET") return ok(bpData(Number(url.searchParams.get("days") ?? 180)));
    if (p === "/bp") { bp.push({ ...(b as T.BpInput), id: nextBp++, time: b.time ?? null, pulse: b.pulse ?? null, note: b.note ?? "", source: "manual" }); return ok(); }
    if (p.startsWith("/bp/")) { bp = bp.filter((r) => r.id !== Number(p.split("/").pop())); return ok(); }
    if (p === "/labs/documents") return ok({ items: [] });
    if (p === "/labs") return ok({ groups, out_of_range: flagged, reports: empty ? [] : [{ date: dates[2], title: "Badania okresowe", lab: "Przychodnia (demo)", count: 10 }, { date: dates[1], title: "Profil podstawowy", lab: "Przychodnia (demo)", count: 9 }, { date: dates[0], title: "Morfologia i lipidogram", lab: "Przychodnia (demo)", count: 8 }] });
    return null;
  };
}
