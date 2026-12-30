// Dev-only synthetic backend (npm run dev:mock). Never bundled in production.
// Scenarios: ?mock=fresh (default) | stale | empty | login
import type * as T from "./api";
import { iso } from "./format";
import { createGymMock } from "./mockGym";
import { createPerfMock } from "./mockPerf";

const params = new URLSearchParams(location.search);
const fromUrl = params.get("mock");
if (fromUrl) sessionStorage.setItem("hc.mock", fromUrl);
const scenario = sessionStorage.getItem("hc.mock") ?? "fresh";
const empty = scenario === "empty";
const gap = scenario === "stale" ? 26 : 0;
let authed = scenario !== "login";

const keys: T.KeyItem[] = ([
  ["ANTHROPIC_API_KEY", "ai", true], ["DEEPSEEK_API_KEY", "ai", true], ["GARMIN_EMAIL", "garmin", false], ["GARMIN_PASSWORD", "garmin", true],
  ["FITATU_EMAIL", "fitatu", false], ["FITATU_PASSWORD", "fitatu", true], ["WITHINGS_CLIENT_ID", "withings", false], ["WITHINGS_CLIENT_SECRET", "withings", true],
  ["GOOGLE_CLIENT_ID", "login", false], ["GOOGLE_CLIENT_SECRET", "login", true], ["APPLE_CLIENT_ID", "login", false], ["APPLE_TEAM_ID", "login", false],
  ["APPLE_KEY_ID", "login", false], ["APPLE_PRIVATE_KEY", "login", true], ["ALLOWED_EMAILS", "login", false],
] as const).map(([key, group, secret]) => ({ key, group, secret, set: false, value: null, preview: null }));

const day = (offset: number) => {
  const d = new Date();
  d.setDate(d.getDate() - offset);
  return iso(d);
};
let seed = 11;
const rnd = () => ((seed = (seed * 48271) % 2147483647) / 2147483647);
const r1 = (v: number) => Math.round(v * 10) / 10;

let trend = 90.4;
const weights: T.WeightPoint[] = [];
for (let i = 180; i >= 0; i--) {
  const kg = i < gap || rnd() < 0.25 ? null : r1(89.8 - (180 - i) * 0.038 + Math.sin(i / 9) * 0.5 + (rnd() - 0.5) * 0.9);
  if (kg != null) trend = trend * 0.85 + kg * 0.15;
  weights.push({ date: day(i), kg, trend_kg: r1(trend), fat_pct: kg == null ? null : r1(22 - (180 - i) * 0.015), muscle_kg: kg == null ? null : r1(64 + rnd()) });
}
const energy: T.EnergyDay[] = [];
for (let i = 89; i >= 0; i--) {
  const miss = i < gap || rnd() < 0.08;
  const partial = !miss && rnd() < 0.08;
  const eaten = miss ? null : Math.round(partial ? 500 + rnd() * 250 : 1750 + rnd() * 800);
  const burn = i < gap ? null : Math.round(2350 + rnd() * 700);
  energy.push({ date: day(i), eaten, burn, deficit: eaten && burn ? burn - eaten : null, protein_g: eaten ? Math.round(partial ? 30 : 95 + rnd() * 55) : null, complete: !miss && !partial });
}
energy[energy.length - 1].complete = false;

const series = (base: number, spread: number, digits = 0) =>
  Array.from({ length: 60 }, (_, k) => {
    const i = 59 - k;
    const v = base + (rnd() - 0.5) * spread + Math.sin(k / 6) * spread * 0.2;
    return { date: day(i + gap), value: rnd() < 0.05 ? null : Number(v.toFixed(digits)) };
  });
const metric = (key: T.HealthMetric["key"], label: string, unit: string, base: number, spread: number, status: T.Tone, note: string, digits = 0): T.HealthMetric => {
  const points = empty ? [] : series(base, spread, digits);
  const known = points.filter((p) => p.value != null);
  const last = known[known.length - 1];
  return { key, label, unit, latest: last?.value ?? null, latest_date: last?.date ?? null, avg_7d: empty ? null : base, baseline_28d: empty ? null : r1(base * 0.98), status: empty ? "neutral" : status, note: empty ? "Brak danych." : note, points };
};
const metrics: T.HealthMetric[] = [
  metric("sleep_hours", "Sen", "h", 7.0, 1.8, "neutral", "Blisko Twojej normy z 28 dni.", 1),
  metric("sleep_score", "Jakość snu", "pkt", 76, 20, "good", "Lepiej niż zwykle w ostatnim tygodniu."),
  metric("hrv", "HRV", "ms", 44, 14, "good", "Powyżej linii bazowej."),
  metric("resting_hr", "Tętno spoczynkowe", "ud./min", 54, 6, "neutral", "Stabilne."),
  metric("stress", "Stres", "pkt", 33, 18, "warn", "Nieco wyższy niż zwykle. Lżejszy wieczór pomoże."),
  metric("steps", "Kroki", "", 10400, 6000, "good", "Poranne spacery robią robotę."),
  metric("vo2max", "VO2max", "ml/kg/min", 46, 1.5, "neutral", "Bez zmian w ostatnich tygodniach."),
];

let meals: T.Meal[] = empty || gap ? [] : [
  { id: 1, date: day(0), time: "08:10", name: "Skyr pitny z otrębami", kcal: 285, protein_g: 25, carbs_g: 34, fat_g: 3, confidence: "high", origin: "favorite" },
  { id: 2, date: day(0), time: "13:20", name: "Kurczak z batatami i surówką", kcal: 520, protein_g: 42, carbs_g: 55, fat_g: 12, confidence: "medium", origin: "chat" },
  { id: 3, date: day(0), time: "16:45", name: "Kawa z mlekiem", kcal: 70, protein_g: 4, carbs_g: 6, fat_g: 3, confidence: "low", origin: "manual" },
];
let nextId = 100;
let burnOverride: number | null = null;
let goals: T.Goals = { goal_weight_kg: 80, goal_date: "", deficit_kcal: 400, protein_target_g: 120, height_cm: 175, birth_year: 1990, mode: "normal" };
let llm: T.Settings["llm"] = { provider: "auto", anthropic_model: "claude-sonnet", deepseek_model: "deepseek-chat", ollama_model: "llama3.1:8b", available: { anthropic: true, deepseek: false, ollama: true } };
let memory: T.MemoryItem[] = empty ? [] : [
  { id: 1, category: "preference", text: "Krótkie, konkretne odpowiedzi bez zachwytów.", updated_at: day(3) },
  { id: 2, category: "equipment", text: "Domowa siłownia: rack, ławka, hantle, wyciąg. Trenażer na zimę.", updated_at: day(20) },
  { id: 3, category: "health", text: "Po infekcji wracać do treningów stopniowo.", updated_at: day(50) },
];
let messages: T.Message[] = empty ? [] : [
  { id: 1, role: "user", text: "wleciał kurczak z batatami i surówką", created_at: `${day(gap)}T13:20:00`, meals: [], model: null, has_image: false },
  { id: 2, role: "assistant", text: "Zapisane. Porcja oszacowana na oko, więc traktuj ±15%.\n\nBiałko idzie dobrze — do celu brakuje jednej solidnej porcji, np. skyr wieczorem.", created_at: `${day(gap)}T13:20:05`, meals: meals[1] ? [meals[1]] : [], model: "claude-sonnet", has_image: false },
];
let workouts: T.Workout[] = empty ? [] : [4, 8, 12].map((o, k) => {
  const sets = ["Przysiad bułgarski", "Wyciskanie", "RDL"].flatMap((exercise, e) => [0, 1, 2].map((i) => ({ exercise, set_idx: i, reps: 8 + i, weight_kg: [12, 40, 45][e] - k * 2 })));
  return { id: 10 + k, date: day(o + gap), duration_min: 52 - k * 3, rpe: 7, notes: "", sets, volume_kg: sets.reduce((s, x) => s + x.reps * x.weight_kg, 0) };
});

function todayData(): T.Today {
  const eaten = meals.length ? meals.reduce((s, m) => s + m.kcal, 0) : null;
  const protein = meals.length ? meals.reduce((s, m) => s + m.protein_g, 0) : null;
  const burn = empty || gap ? null : burnOverride ?? 2760;
  const deficit = goals.mode === "normal" ? Number(goals.deficit_kcal) : 0;
  const known = weights.filter((w) => w.kg != null);
  const last = known[known.length - 1];
  const budget = burn == null ? null : burn - deficit;
  return {
    date: day(0), mode: goals.mode,
    weight: empty ? { latest_kg: null, latest_date: null, trend_kg: null, change_7d_kg: null, change_30d_kg: null }
      : { latest_kg: last.kg, latest_date: last.date, trend_kg: last.trend_kg, change_7d_kg: gap ? null : -0.3, change_30d_kg: gap ? null : -1.2 },
    goal: { weight_kg: Number(goals.goal_weight_kg), date: goals.goal_date || null, remaining_kg: empty ? null : r1(last.trend_kg! - Number(goals.goal_weight_kg)), eta_date: empty || gap ? null : day(-84), pace_kg_per_week: empty || gap ? null : -0.34 },
    energy: {
      eaten_kcal: eaten, source: eaten == null ? null : "app", protein_g: protein, carbs_g: eaten == null ? null : 95, fat_g: eaten == null ? null : 18,
      predicted_burn_kcal: burn, burn_low: burn == null ? null : burn - 180, burn_high: burn == null ? null : burn + 190,
      burn_so_far_kcal: burn == null ? null : 1840, burn_override_kcal: burnOverride, burn_as_of: null, burn_resting_kcal: null, budget_kcal: budget,
      remaining_kcal: budget == null ? null : budget - (eaten ?? 0), protein_target_g: Number(goals.protein_target_g),
      protein_remaining_g: protein == null ? null : Math.max(0, Number(goals.protein_target_g) - protein),
    },
    readiness: empty || gap
      ? { score: null, verdict: "unknown", title: "Za mało świeżych danych", reasons: [gap ? "Ostatnie dane z zegarka są sprzed 26 dni." : "Połącz źródła i zsynchronizuj."], data_date: gap ? day(gap) : null }
      : goals.mode === "sick"
        ? { score: 20, verdict: "rest", title: "Dziś odpuść", reasons: ["Tryb choroby: bez treningu."], data_date: day(0) }
        : { score: 78, verdict: "go", title: "Można mocniej", reasons: ["HRV powyżej normy", "Sen 7,2 h", "Wczoraj lekki dzień"], data_date: day(0) },
    daily: empty || gap ? { steps: null, sleep_hours: null, sleep_score: null, hrv: null, resting_hr: null, stress: null, body_battery: null }
      : { steps: 7420, sleep_hours: 7.2, sleep_score: 81, hrv: 47, resting_hr: 53, stress: null, body_battery: 64 },
    insight: empty ? { title: "Zacznij od synchronizacji", body: "Gdy pojawią się pomiary, pokażę trend i budżet.", tone: "neutral" }
      : gap ? { title: "Dane są nieaktualne", body: "Ostatnie pomiary są sprzed 26 dni. Zsynchronizuj albo wpisz dzisiejszą wagę — bez tego nie liczę bilansu.", tone: "warn" }
        : { title: "Trend w dół, spokojnie", body: "Waga z trendu spada ok. 0,3 kg na tydzień. Dziś zostaje miejsce na normalną kolację — dołóż białko.", tone: "good" },
    freshness: (["garmin", "withings", "fitatu"] as const).map((source) => ({ source, last_date: empty ? null : day(gap), days_old: empty ? null : gap, connected: !empty })),
  };
}

const gym = createGymMock(empty, gap);
const performanceMock = createPerfMock(empty, gap);

export async function mockRequest(method: string, path: string, body?: unknown): Promise<{ status: number; data: unknown }> {
  await new Promise((r) => setTimeout(r, path.endsWith("/chat") && method === "POST" ? 1200 : path.endsWith("/sync") ? 900 : 120));
  const ok = (data: unknown = { ok: true }) => ({ status: 200, data: structuredClone(data) });
  const url = new URL(path, location.origin);
  const p = url.pathname.replace("/api/v2", "");
  const b = (body ?? {}) as Record<string, any>;
  const id = Number(p.split("/").pop());

  if (p === "/api/auth/status") return ok({ authenticated: authed, mode: "password", password: true, providers: ["google", "apple"], email: authed ? "demo@example.com" : null });
  if (p === "/api/auth/login") {
    if (b.password !== "demo") return { status: 401, data: { detail: "bad password" } };
    authed = true;
    return ok();
  }
  if (p === "/api/auth/logout") { authed = false; return ok(); }
  if (!authed) return { status: 401, data: { detail: "Wymagane logowanie" } };
  if (p === "/keys") {
    for (const [key, value] of Object.entries((b.updates ?? {}) as Record<string, string>)) {
      const item = keys.find((k) => k.key === key)!;
      Object.assign(item, { set: !!value, value: item.secret || !value ? null : value, preview: item.secret && value ? value.slice(-4) : null });
    }
    return ok({ owner: true, items: keys });
  }
  if (p === "/api/garmin/status") return ok({ status: "idle", logged_in: false });
  if (p === "/api/garmin/login") return ok({ status: "mfa_pending", needs_mfa: true });
  if (p === "/api/garmin/mfa") return ok({ status: "success" });
  if (p === "/api/fitatu/status" || p === "/api/withings/status") return ok({ connected: false });

  const handled = gym(method, url, p, b) ?? performanceMock(method, url, p, b);
  if (handled) return handled;
  if (p === "/today") return ok(todayData());
  if (p === "/today/burn") { burnOverride = b.kcal; return ok(); }
  if (p === "/weight" && method === "POST") { const w = weights.find((x) => x.date === b.date); if (w) w.kg = b.kg; return ok(); }
  if (p === "/weight") {
    const points = empty ? [] : weights.slice(-Number(url.searchParams.get("days") ?? 180));
    const kgs = points.flatMap((x) => (x.kg == null ? [] : [x.kg]));
    return ok({ points, stats: { min_kg: kgs.length ? Math.min(...kgs) : null, max_kg: kgs.length ? Math.max(...kgs) : null, change_kg: kgs.length ? r1(kgs[kgs.length - 1] - kgs[0]) : null, rate_kg_per_week: empty ? null : -0.27, bmi: empty ? null : 24.8, tdee_kcal: empty ? null : 2680, avg_intake_kcal: empty ? null : 2150 } });
  }
  if (p === "/energy") return ok({ days: empty ? [] : energy.slice(-Number(url.searchParams.get("days") ?? 30)), avg_deficit: empty ? null : 470, avg_protein_g: empty ? null : 121 });
  if (p === "/health") return ok({ metrics });
  if (p === "/goals") { if (method === "PUT") goals = { ...goals, ...b }; return ok(goals); }
  if (p === "/sync") return ok({ results: [{ source: "garmin", ok: true, message: "Pobrano 14 dni" }, { source: "withings", ok: true, message: "2 nowe pomiary" }, { source: "fitatu", ok: false, message: "Sesja wygasła — zaloguj ponownie" }] });
  if (p === "/push/settings") return ok({ auto: (b as { auto?: boolean } | undefined)?.auto ?? true });
  if (p === "/workout/send") return ok({ status: "sent", message: "Wysłano do Garmina. Zsynchronizuj zegarek.", skipped: [] });
  if (p === "/settings") { if (method === "PUT") llm = { ...llm, ...b }; return ok({ llm }); }
  if (p === "/chat" && method === "GET") return ok({ messages });
  if (p === "/chat") {
    const message: T.Message = { id: nextId++, role: "user", text: b.text, created_at: new Date().toISOString(), meals: [], model: null, has_image: !!b.image };
    const food = !!b.image || /zjad|wleci|skyr|obiad|kolacj|pizz/i.test(b.text);
    const meal: T.Meal = { id: nextId++, date: day(0), time: new Date().toTimeString().slice(0, 5), name: b.image ? "Danie ze zdjęcia" : b.text.slice(0, 40), kcal: 430, protein_g: 31, carbs_g: 40, fat_g: 14, confidence: "low", origin: "chat" };
    if (food) meals.push(meal);
    const reply: T.Message = { id: nextId++, role: "assistant", text: food ? "Dopisałem do dzisiejszego dnia. To szacunek — popraw, jeśli znasz gramaturę." : "To odpowiedź przykładowa z trybu demo. Na podstawie danych: dziś możesz trenować normalnie.", created_at: new Date().toISOString(), meals: food ? [meal] : [], model: "claude-sonnet", has_image: false };
    messages.push(message, reply);
    return ok({ message, reply });
  }
  if (p === "/meals/favorites") return ok({ items: empty ? [] : [
    { time: null, name: "Skyr pitny", kcal: 210, protein_g: 23, carbs_g: 26, fat_g: 1, confidence: "high", origin: "favorite" },
    { time: null, name: "Serek grani 200 g", kcal: 190, protein_g: 23, carbs_g: 6, fat_g: 8, confidence: "high", origin: "favorite" },
    { time: null, name: "Pizza margherita", kcal: 875, protein_g: 34, carbs_g: 110, fat_g: 30, confidence: "medium", origin: "favorite" },
  ] });
  if (p === "/meals" && method === "GET") {
    const list = meals.filter((m) => m.date === url.searchParams.get("date"));
    const sum = (k: "kcal" | "protein_g") => list.reduce((s, m) => s + m[k], 0);
    return ok({ meals: list, total: { kcal: sum("kcal"), protein_g: sum("protein_g"), carbs_g: null, fat_g: null } });
  }
  if (p === "/meals") { meals.push({ ...(b as T.MealDraft), id: nextId++ }); return ok(); }
  if (p.startsWith("/meals/")) { meals = method === "DELETE" ? meals.filter((m) => m.id !== id) : meals.map((m) => (m.id === id ? { ...m, ...b } : m)); return ok(); }
  if (p === "/memory" && method === "GET") return ok({ items: memory });
  if (p === "/memory") { memory.push({ id: nextId++, category: b.category, text: b.text, updated_at: day(0) }); return ok(); }
  if (p.startsWith("/memory/")) { memory = method === "DELETE" ? memory.filter((m) => m.id !== id) : memory.map((m) => (m.id === id ? { ...m, ...b } : m)); return ok(); }
  if (p === "/readiness") return ok(todayData().readiness);
  if (p.startsWith("/reviews")) return ok({ items: [] });
  if (p === "/activities") return ok({ items: empty ? [] : [0, 1, 2, 4, 5].map((o, k) => ({ id: k, date: day(o + gap), start_time: null, sport: ["walking", "indoor_cycling", "walking", "strength_training", "cycling"][k], name: ["Spacer z psem", "Trenażer Z2", "Spacer z psem", "Siłownia FBW", "Gravel po Morasku"][k], duration_min: [62, 55, 70, 52, 95][k], distance_km: [6.1, 24, 6.8, null, 36][k], calories: [340, 520, 390, 410, 880][k], avg_hr: [118, 134, 121, 116, 141][k], max_hr: [152, 150, 161, 158, 172][k], elevation_m: [90, null, 95, null, 310][k], load: [45, 80, 50, 70, 160][k], zones: k === 3 ? null : [{ zone: 1, seconds: 900 }, { zone: 2, seconds: 1800 }, { zone: 3, seconds: 600 }, { zone: 4, seconds: 240 }, { zone: 5, seconds: 30 }], hr_drift_pct: k === 1 ? 3.2 : null })) });
  if (p === "/training/week") {
    const monday = (new Date().getDay() + 6) % 7;
    const days = Array.from({ length: 7 }, (_, i) => {
      const off = monday - i;
      const on = !empty && !gap && off >= 0 && i !== 2;
      return { date: day(off), activities: on ? 1 : 0, minutes: on ? [62, 115, 0, 55, 70, 95, 40][i] : 0, load: on ? 60 : 0, strength: on && (i === 1 || i === 4) };
    });
    return ok({ week_start: days[0].date, days, minutes_total: days.reduce((s, d) => s + d.minutes, 0), z2_minutes: empty || gap ? 0 : 96, strength_sessions: days.filter((d) => d.strength).length, target: { strength: 2, cardio: 3 } });
  }
  if (p === "/workouts" && method === "GET") return ok({ items: workouts });
  if (p === "/workouts") { workouts.unshift({ ...(b as T.Workout), id: nextId++, volume_kg: (b.sets as T.WorkoutSet[]).reduce((s, x) => s + (x.reps ?? 0) * (x.weight_kg ?? 0), 0) }); return ok(); }
  if (p.startsWith("/workouts/")) { workouts = workouts.filter((w) => w.id !== id); return ok(); }
  return { status: 404, data: { detail: "Nie znaleziono" } };
}
