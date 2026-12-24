// Dev-only synthetic data for gym, weekly plan, goals and sleep. Imported only by mock.ts.
import type * as T from "./api";
import { iso, mondayOf, parseDate } from "./format";

type Reply = { status: number; data: unknown };
const day = (offset: number) => {
  const d = new Date();
  d.setDate(d.getDate() - offset);
  return iso(d);
};
let seed = 29;
const rnd = () => ((seed = (seed * 48271) % 2147483647) / 2147483647);
const r1 = (v: number) => Math.round(v * 10) / 10;

const mockGarmin: T.GarminName = { category: "LUNGE", name: "DUMBBELL_BULGARIAN_SPLIT_SQUAT", pl: "Przysiady bułgarskie z hantlami", en: "Dumbbell Bulgarian Split Squat" };

export function createGymMock(empty: boolean, gap: number) {
  let equipment: T.EquipmentItem[] = empty ? [] : [
    { id: 1, name: "Składany rack", kind: "rack", detail: "" },
    { id: 2, name: "Ławka regulowana", kind: "bench", detail: "" },
    { id: 3, name: "Sztanga prosta 10 kg", kind: "barbell", detail: "max ok. 90 kg" },
    { id: 4, name: "Krótkie gryfy do hantli", kind: "dumbbell", detail: "2 kg każdy" },
    { id: 5, name: "Obciążenia", kind: "plates", detail: "4×1,25, 4×2,5, 8×5, 4×10 kg" },
    { id: 6, name: "Wyciąg z linką", kind: "cable", detail: "" },
    { id: 7, name: "Trenażer", kind: "bike", detail: "" },
  ];

  const lib = (key: string, name: string, pattern: string, muscles: string[], equip: string[], o: Partial<T.LibraryExercise> = {}): T.LibraryExercise =>
    ({ key, name, pattern, muscles, equipment: equip, cue: null, available: true, in_program: false, last: null, best: null, ...o });
  const rec = (kg: number | null, reps: number, ago: number, e1rm: number | null) => ({
    last: { date: day(ago + gap), weight_kg: kg, reps }, best: { date: day(ago + gap + 7), weight_kg: kg, reps: reps + 1, e1rm_kg: e1rm },
  });
  const library: T.LibraryExercise[] = [
    lib("bss", "Przysiad bułgarski", "lunge", ["czworogłowe", "pośladki"], ["hantle", "ławka"], { in_program: true, cue: "Zawsze pierwszy, na świeżo.", ...rec(16, 10, 3, 21.9) }),
    lib("row", "Wiosłowanie (chwyt neutralny)", "horizontal_pull", ["plecy", "biceps"], ["hantle"], { in_program: true, ...rec(18, 11, 3, 25.2) }),
    lib("bench_press", "Wyciskanie leżąc", "horizontal_push", ["klatka", "triceps"], ["sztanga", "ławka"], { in_program: true, cue: "Łopatki ściągnięte.", ...rec(42.5, 8, 3, 54.3) }),
    lib("rdl", "Martwy ciąg rumuński (RDL)", "hinge", ["dwugłowe", "pośladki"], ["sztanga"], { in_program: true, ...rec(50, 9, 7, 65) }),
    lib("lateral_raise", "Wznosy bokiem", "shoulders", ["barki"], ["hantle"], { in_program: true, ...rec(7, 14, 7, 10.3) }),
    lib("sit_up", "Sit-up z obciążeniem", "core", ["brzuch"], ["mata"], { in_program: true, ...rec(10, 14, 7, null) }),
    lib("overhead_press", "Wyciskanie nad głowę", "vertical_push", ["barki", "triceps"], ["sztanga"]),
    lib("pulldown", "Ściąganie linki z góry", "vertical_pull", ["plecy"], ["wyciąg"], rec(30, 12, 12, 42)),
    lib("goblet_squat", "Przysiad goblet", "squat", ["czworogłowe"], ["kettlebell"]),
    lib("pullup", "Podciąganie na drążku", "vertical_pull", ["plecy", "biceps"], ["drążek"], { available: false }),
    lib("carry", "Suitcase carry", "carry", ["core", "chwyt"], ["hantle"]),
    lib("curl", "Uginanie ramion (gryf łamany)", "biceps", ["biceps"], ["gryf łamany"], { available: false }),
  ];

  const pe = (key: string, sets: number, reps: string, weight_kg: number | null, rest_s: number): T.ProgramExercise => {
    const x = library.find((e) => e.key === key)!;
    return { key, name: x.name, sets, reps, weight_kg, rest_s, cue: x.cue };
  };
  let program: T.ProgramDay[] = empty ? [] : [
    { id: "a", name: "Całe ciało A", exercises: [pe("bss", 3, "8-12", 16, 120), pe("bench_press", 3, "6-10", 42.5, 150), pe("row", 3, "8-12", 18, 90), pe("rdl", 3, "8-10", 50, 150), pe("sit_up", 3, "12-15", 10, 60)] },
    { id: "b", name: "Całe ciało B", exercises: [pe("bss", 3, "10-12", 16, 120), pe("pulldown", 3, "10-12", 30, 90), pe("overhead_press", 3, "6-10", 25, 120), pe("lateral_raise", 2, "12-20", 7, 60), pe("carry", 3, "30-40 m", 10, 90)] },
  ];

  const historyOf = (key: string): T.ExercisePoint[] => {
    const best = library.find((e) => e.key === key)?.best;
    if (!best) return [];
    const top = best.weight_kg ?? 0;
    return Array.from({ length: 9 }, (_, i) => {
      const w = top ? r1(top * (0.78 + i * 0.027)) : null;
      const reps = 8 + (i % 4);
      return { date: day(gap + (8 - i) * 8 + 3), top_weight_kg: w, reps, e1rm_kg: w ? r1(w * (1 + reps / 30)) : null, volume_kg: w ? Math.round(w * reps * 3) : null };
    });
  };

  // ---- weekly plan ----
  const overrides = new Map<string, T.PlanOverride>();
  let settings: T.PlanSettings = { strength_per_week: 2, cardio_per_week: 2, strength_weekdays: [0, 3], long_weekday: 5, cardio_types: ["indoor_bike", "bike"] };
  const TEMPLATE: [T.PlanKind, string, string, number | null, number | null, string | null][] = [
    ["strength", "Siłownia: Całe ciało A", "Przysiad bułgarski pierwszy. Zostaw 1-3 powtórzenia zapasu.", 50, null, "a"],
    ["cardio", "Trenażer: strefa 2", "Tętno 130-143, równo, da się rozmawiać.", 45, 2, null],
    ["walk", "Spacer z psem", "Spokojnie, baza tlenowa.", 60, 1, null],
    ["strength", "Siłownia: Całe ciało B", "Przysiad bułgarski pierwszy. Zostaw 1-3 powtórzenia zapasu.", 50, null, "b"],
    ["walk", "Spacer z psem", "Spokojnie, baza tlenowa.", 60, 1, null],
    ["cardio", "Trenażer: długa strefa 2", "Tętno 130-143, równo, da się rozmawiać.", 75, 2, null],
    ["rest", "Odpoczynek", "Wolne bez wyrzutów.", null, null, null],
  ];
  const plan = (start: string): T.Plan => {
    const today = iso(new Date());
    const base = parseDate(start);
    const days: T.PlanDay[] = TEMPLATE.map(([kind, title, detail, duration_min, zone, day_id], i) => {
      const date = iso(new Date(base.getFullYear(), base.getMonth(), base.getDate() + i));
      const o = overrides.get(date);
      const item = o ?? { date, kind, title, detail, duration_min, zone, day_id };
      const past = date < today;
      const done = past && !empty && !gap && i !== 2;
      const status: T.PlanStatus = done || (past && item.kind === "rest") ? "done" : date === today ? "today" : past ? "missed" : "planned";
      return { ...item, date, status, actual: done && item.kind !== "rest" ? `${item.kind === "strength" ? "Siłownia" : item.kind === "walk" ? "Spacer" : "Rower"} ${(item.duration_min ?? 40) + 3} min` : null, overridden: !!o };
    });
    const training = days.filter((d) => d.kind === "strength" || d.kind === "cardio");
    const active = days.filter((d) => d.status !== "missed");
    return {
      week_start: start, days,
      rationale: ["Siła co najmniej 48 h od siebie, bez ciężkich nóg w przeddzień długiej jazdy.", "Cardio 120 min w strefie 2; dokładamy małym krokiem.", "Codzienny spacer z psem to baza, niezależnie od treningów."],
      summary: { strength: active.filter((d) => d.kind === "strength").length, cardio: active.filter((d) => d.kind === "cardio").length, z2_min: active.reduce((s, d) => s + (d.kind === "cardio" ? d.duration_min ?? 0 : 0), 0), done: training.filter((d) => d.status === "done").length, planned: training.length },
    };
  };

  // ---- workout variants ----
  const FOCUS: { key: T.Focus; label: string; keys?: string[]; note?: string }[] = [
    { key: "full", label: "Całe ciało" },
    { key: "no_legs", label: "Bez nóg", keys: ["bench_press", "row", "overhead_press", "pulldown", "lateral_raise", "sit_up"], note: "Nogi odpoczywają: więcej wyciskania, przyciągania i core." },
    { key: "upper", label: "Góra", keys: ["bench_press", "pulldown", "overhead_press", "row", "lateral_raise"], note: "Klatka, plecy, barki i ramiona." },
    { key: "legs", label: "Nogi", keys: ["bss", "rdl", "goblet_squat"], note: "Przysiad bułgarski na świeżo. Nie dzień przed mocną jazdą." },
    { key: "core", label: "Core", keys: ["sit_up", "carry"], note: "Ok. 20 minut: antyrotacja, zgięcie, bok tułowia i noszenie." },
    { key: "short", label: "Krótki (25 min)", keys: ["bss", "bench_press", "row", "rdl"], note: "Ok. 25 minut: cztery główne wzorce." },
    { key: "light", label: "Lekki", keys: ["bss", "row", "bench_press", "sit_up"], note: "Po 2 serie, ok. 80% ciężaru. Bez progresji." },
  ];
  const nextWorkout = (dayId: string | null, focusKey: string): Reply => {
    const focus = FOCUS.find((f) => f.key === focusKey);
    if (!focus) return { status: 400, data: { detail: "Nieznany wariant" } };
    const d = program.find((p) => p.id === dayId) ?? program[0];
    const list = focus.keys ? focus.keys.map((k) => library.find((e) => e.key === k)!).map((x) => ({ key: x.key, name: x.name, sets: focus.key === "light" ? 2 : 3, reps: "8-12", weight_kg: x.last?.weight_kg ?? null, rest_s: focus.key === "short" ? 90 : 120, cue: x.cue })) : d?.exercises ?? [];
    const data: T.NextWorkout = {
      title: focus.keys ? focus.label : d?.name ?? "Trening", note: "Zostaw 2 powtórzenia w zapasie.",
      exercises: list.map((e) => ({ ...e, last: library.find((x) => x.key === e.key)?.last ?? null })),
      day_id: focus.keys ? null : d?.id ?? null, days: program.map((p) => ({ id: p.id, name: p.name })),
      focus: focus.key, focus_options: FOCUS.map(({ key, label }) => ({ key, label })), focus_note: focus.note ?? null,
    };
    return { status: 200, data: structuredClone(data) };
  };

  // ---- goals ----
  const metrics: T.TargetMetric[] = [
    { key: "weight_kg", label: "Waga (trend)", unit: "kg", direction: "down", current: 83.4 },
    { key: "fat_pct", label: "Tkanka tłuszczowa", unit: "%", direction: "down", current: 19.3 },
    { key: "strength_per_week", label: "Treningi siłowe w tygodniu", unit: "x/tydz.", direction: "up", current: 1.5 },
    { key: "z2_min_per_week", label: "Minuty w strefie 2 w tygodniu", unit: "min/tydz.", direction: "up", current: 96 },
    { key: "steps_avg", label: "Kroki (średnia 7 dni)", unit: "kroki", direction: "up", current: 9400 },
    { key: "sleep_hours_avg", label: "Sen (średnia 7 dni)", unit: "h", direction: "up", current: 6.9 },
    { key: "resting_hr", label: "Tętno spoczynkowe", unit: "bpm", direction: "down", current: 54 },
    { key: "vo2max", label: "VO2max", unit: "ml/kg/min", direction: "up", current: 46 },
    { key: "e1rm:bench_press", label: "Szacowany maks: Wyciskanie leżąc", unit: "kg", direction: "up", current: 54.3 },
    { key: "manual", label: "Wartość wpisywana ręcznie", unit: "", direction: "up", current: null },
  ];
  const trail = (from: number, to: number) => Array.from({ length: 10 }, (_, i) => ({ date: day(gap + (9 - i) * 7), value: r1(from + ((to - from) * i) / 9 + (i && i < 9 ? (rnd() - 0.5) * Math.abs(to - from) * 0.18 : 0)) }));
  const goal = (id: number, kind: T.TargetKind, title: string, metric: string, unit: string, start: number, current: number, target: number, o: Partial<T.Target> = {}): T.Target => ({
    id, kind, title, metric, unit, start_value: start, target_value: target, current_value: current,
    progress: Math.max(0, Math.min(1, (current - start) / (target - start || 1))), start_date: day(70), deadline: null, status: "active", pace: "on", required_per_week: null, note: "", primary: false, history: trail(start, current), ...o,
  });
  let targets: T.Target[] = empty ? [] : [
    goal(0, "weight", "Waga 80 kg", "weight_kg", "kg", 88, 83.4, 80, { primary: true, deadline: "2027-06-30", required_per_week: 0.5, pace: gap ? "unknown" : "behind" }),
    goal(1, "strength", "Wyciskanie 70 kg", "e1rm:bench_press", "kg", 45, 54.3, 70, { pace: "ahead", deadline: "2027-05-31", required_per_week: 0.7 }),
    goal(2, "habit", "10 000 kroków dziennie", "steps_avg", "kroki", 7000, 9400, 10000, { progress: 0.94 }),
    goal(3, "cardio", "150 minut w strefie 2", "z2_min_per_week", "min/tydz.", 40, 96, 150, { progress: 0.64, pace: "behind" }),
    goal(4, "custom", "Obwód pasa 88 cm", "manual", "cm", 96, 92, 88, { pace: "unknown", note: "Mierzone rano, na pępku.", status: "paused" }),
  ];
  let nextId = 500;

  // ---- sleep ----
  const clock = (min: number) => { const m = ((Math.round(min) % 1440) + 1440) % 1440; return `${String(Math.floor(m / 60)).padStart(2, "0")}:${String(m % 60).padStart(2, "0")}`; };
  const nights: T.Night[] = empty ? [] : Array.from({ length: 90 }, (_, k) => {
    const i = 89 - k;
    const hours = r1(6.9 + (rnd() - 0.5) * 2.4);
    const s = hours * 3600;
    const deep = Math.round(s * (0.15 + rnd() * 0.08)), rem = Math.round(s * (0.17 + rnd() * 0.09));
    const bed = 23 * 60 + 10 + (rnd() - 0.5) * 100;
    return { date: day(i + gap), hours, score: Math.round(55 + hours * 3 + rnd() * 16), deep_s: deep, rem_s: rem, light_s: Math.round(s - deep - rem), awake_s: Math.round(600 + rnd() * 2200), bed_time: clock(bed), wake_time: clock(bed + hours * 60 + 25), spo2: Math.round(94 + rnd() * 3), respiration: r1(13 + rnd() * 2), sleep_stress: Math.round(14 + rnd() * 18) };
  });
  const agg = (list: T.Night[]): T.SleepAgg | null => {
    if (!list.length) return null;
    const mean = (f: (n: T.Night) => number) => list.reduce((s, n) => s + f(n), 0) / list.length;
    return { hours: r1(mean((n) => n.hours!)), score: Math.round(mean((n) => n.score!)), deep_pct: Math.round(mean((n) => (n.deep_s! / (n.hours! * 3600)) * 100)), rem_pct: Math.round(mean((n) => (n.rem_s! / (n.hours! * 3600)) * 100)) };
  };
  const sleep = (days: number): T.SleepData => {
    const week = nights.slice(-7);
    return {
      last: nights[nights.length - 1] ?? null, avg_7d: agg(week), baseline_28d: agg(nights.slice(-28)),
      debt_h_7d: week.length ? r1(week.reduce((s, n) => s + Math.max(0, 7.5 - n.hours!), 0)) : null, need_h: 7.5,
      regularity: week.length ? { bed_std_min: 34, wake_std_min: 27, avg_bed: "23:14", avg_wake: "06:42" } : null,
      insights: week.length ? [
        { title: "Krócej niż potrzebujesz", body: "W ostatnim tygodniu spałeś średnio poniżej 7,5 h. Spróbuj kłaść się 20 minut wcześniej.", tone: "warn" },
        { title: "Po dniach z treningiem śpisz głębiej", body: "Głęboki sen po dniach z ruchem jest wyższy o ok. 9 minut.", tone: "good" },
      ] : [],
      nights: nights.slice(-days),
    };
  };

  return function handle(method: string, url: URL, p: string, b: Record<string, any>): Reply | null {
    const ok = (data: unknown = { ok: true }): Reply => ({ status: 200, data: structuredClone(data) });
    const last = p.split("/").pop()!;
    if (p === "/sleep") return ok(sleep(Number(url.searchParams.get("days") ?? 30)));
    if (p === "/plan") return ok(plan(url.searchParams.get("start") ?? mondayOf(new Date())));
    if (p === "/plan/day") {
      if (method === "DELETE") overrides.delete(url.searchParams.get("date")!);
      else overrides.set(b.date, b as T.PlanOverride);
      return ok();
    }
    if (p === "/plan/settings") { if (method === "PUT") settings = { ...settings, ...b }; return ok(settings); }
    if (p === "/workout/next") return nextWorkout(url.searchParams.get("day_id"), url.searchParams.get("focus") ?? "full");
    if (p === "/program") {
      if (method === "PUT") program = (b.days as T.ProgramDay[]).map((d, i) => ({ ...d, id: d.id || `d${nextId + i}`, exercises: d.exercises.map((e) => ({ ...e, rest_s: e.rest_s ?? 90 })) }));
      return ok({ days: program });
    }
    if (p === "/exercises") {
      if (method === "POST") library.push(lib(`x${nextId++}`, b.name, b.pattern, b.muscles, b.equipment, { cue: b.cue }));
      return ok({ items: library });
    }
    if (p === "/exercises/garmin") return ok({ items: { bss: mockGarmin }, names: Object.fromEntries(library.map((e) => [e.name.toLocaleLowerCase("pl"), e.key])) });
    if (p.startsWith("/exercises/") && last === "guide") {
      const e = library.find((x) => x.key === p.split("/")[2]);
      return ok({ key: e?.key, name: e?.name, garmin: e?.key === "bss" ? mockGarmin : null, muscles: e?.muscles ?? [], cue: e?.cue ?? null, setup: null, steps: [], mistakes: [], images: [] });
    }
    if (p.startsWith("/exercises/")) return ok({ points: empty ? [] : historyOf(decodeURIComponent(p.split("/")[2])) });
    if (p === "/equipment" && method === "GET") return ok({ items: equipment });
    if (p === "/equipment") { equipment.push({ ...(b as T.EquipmentDraft), id: nextId++ }); return ok(); }
    if (p.startsWith("/equipment/")) {
      equipment = method === "DELETE" ? equipment.filter((e) => e.id !== Number(last)) : equipment.map((e) => (e.id === Number(last) ? { ...e, ...b } : e));
      return ok();
    }
    if (p === "/targets/metrics") return ok({ items: empty ? metrics.map((m) => ({ ...m, current: null })) : metrics });
    if (p === "/targets" && method === "GET") return ok({ items: targets });
    if (p === "/targets") {
      const m = metrics.find((x) => x.key === b.metric)!;
      const start = b.start_value ?? m.current;
      targets.push(goal(nextId++, "custom", b.title || m.label, m.key, b.unit ?? m.unit, start ?? 0, start ?? 0, b.target_value, { start_value: start, current_value: start, progress: start == null ? null : 0, pace: "unknown", deadline: b.deadline, note: b.note, history: [], start_date: day(0) }));
      return ok();
    }
    if (p.startsWith("/targets/")) {
      targets = method === "DELETE" ? targets.filter((t) => t.id !== Number(last)) : targets.map((t) => (t.id === Number(last) ? { ...t, ...b } : t));
      return ok();
    }
    return null;
  };
}
