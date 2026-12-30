// Typed client for /api/v2 (contract: docs/ARCHITECTURE.md). null always means "unknown".
import { LANG, t } from "./i18n";

export type Mode = "normal" | "sick" | "travel" | "break";
export type Source = "garmin" | "withings" | "fitatu";
export type Verdict = "go" | "easy" | "rest" | "unknown";
export type Tone = "good" | "neutral" | "warn";
type N = number | null;

export interface Readiness { score: N; verdict: Verdict; title: string; reasons: string[]; data_date: string | null }
export interface Freshness { source: Source; last_date: string | null; days_old: N; connected: boolean }

export interface Today {
  date: string;
  mode: Mode;
  weight: { latest_kg: N; latest_date: string | null; trend_kg: N; change_7d_kg: N; change_30d_kg: N };
  goal: { weight_kg: N; date: string | null; remaining_kg: N; eta_date: string | null; pace_kg_per_week: N };
  energy: {
    eaten_kcal: N; source: "app" | "fitatu" | null; protein_g: N; carbs_g: N; fat_g: N;
    predicted_burn_kcal: N; burn_low: N; burn_high: N; burn_so_far_kcal: N; burn_override_kcal: N; burn_as_of: string | null; burn_resting_kcal: N;
    budget_kcal: N; remaining_kcal: N; protein_target_g: number; protein_remaining_g: N;
  };
  readiness: Readiness;
  daily: { date?: string | null; steps: N; sleep_hours: N; sleep_score: N; hrv: N; resting_hr: N; stress: N; body_battery: N };
  insight: { title: string; body: string; tone: Tone };
  freshness: Freshness[];
}

export interface WeightPoint { date: string; kg: N; trend_kg: N; fat_pct: N; muscle_kg: N }
export interface WeightData {
  points: WeightPoint[];
  stats: { min_kg: N; max_kg: N; change_kg: N; rate_kg_per_week: N; bmi: N; tdee_kcal: N; avg_intake_kcal: N };
}
export interface EnergyDay { date: string; eaten: N; burn: N; deficit: N; protein_g: N; complete: boolean }
export interface EnergyData { days: EnergyDay[]; avg_deficit: N; avg_protein_g: N }

export interface HealthMetric {
  key: "sleep_hours" | "sleep_score" | "hrv" | "resting_hr" | "stress" | "steps" | "vo2max";
  label: string; unit: string; latest: N; latest_date: string | null; avg_7d: N; baseline_28d: N;
  status: Tone; note: string; points: { date: string; value: N }[];
}

export interface Meal {
  id: number; date: string; time: string | null; name: string; kcal: number; protein_g: number;
  carbs_g: N; fat_g: N; confidence: "low" | "medium" | "high"; origin: "chat" | "manual" | "favorite";
}
export type MealDraft = Omit<Meal, "id">;
export type Favorite = Omit<Meal, "id" | "date">;
export interface MealsDay { meals: Meal[]; total: { kcal: N; protein_g: N; carbs_g: N; fat_g: N } }

export interface Message {
  id: number; role: "user" | "assistant"; text: string; created_at: string;
  meals: Meal[]; model: string | null; has_image: boolean;
}
export interface ImagePayload { media_type: string; data_base64: string }

export interface MemoryItem { id: number; category: string; text: string; updated_at: string }

export interface Activity {
  id: number; date: string; start_time: string | null; sport: string; name: string; duration_min: N;
  distance_km: N; calories: N; avg_hr: N; max_hr: N; elevation_m: N; load: N;
  zones: { zone: number; seconds: number }[] | null; hr_drift_pct: N;
}
export interface Week {
  week_start: string;
  days: { date: string; activities: number; minutes: N; walk_minutes?: N; load: N; strength: boolean }[];
  minutes_total: N; z2_minutes: N; strength_sessions: N; walk_minutes?: N; cardio_sessions?: number;
  target: { strength: number; cardio: number };
}
export interface Exercise {
  key: string; name: string; sets: number; reps: string; weight_kg: N; rest_s?: N;
  last: { date: string; weight_kg: N; reps: number | string | null } | null; cue: string | null;
}
export interface NextWorkout {
  title: string; note: string; exercises: Exercise[];
  day_id?: string | null; days?: { id: string; name: string }[];
  focus?: Focus; focus_options?: { key: Focus; label: string }[]; focus_note?: string | null;
}
export type Focus = "full" | "no_legs" | "upper" | "legs" | "core" | "short" | "light";
export interface WorkoutSet { exercise: string; set_idx: number; reps: N; weight_kg: N }
export interface Workout { id: number; date: string; duration_min: N; rpe: N; notes: string; sets: WorkoutSet[]; volume_kg: N }

// ---- gym, weekly plan, goals (iteration 2) ----
export interface EquipmentItem { id: number; name: string; kind: string; detail: string }
export type EquipmentDraft = Omit<EquipmentItem, "id">;
export interface ProgramExercise {
  key: string; name: string; sets: number; reps: string; weight_kg: N; rest_s: N; cue: string | null;
}
export interface ProgramDay { id: string; name: string; exercises: ProgramExercise[] }
export interface LibraryExercise {
  key: string; name: string; pattern: string; muscles: string[]; equipment: string[]; cue: string | null;
  available: boolean; in_program: boolean;
  last: { date: string; weight_kg: N; reps: number | string | null } | null;
  best: { date: string; weight_kg: N; reps: number | string | null; e1rm_kg: N } | null;
}
export type NewExercise = Pick<LibraryExercise, "name" | "pattern" | "muscles" | "equipment" | "cue">;
export interface ExercisePoint { date: string; top_weight_kg: N; reps: N; e1rm_kg: N; volume_kg: N }

export type PlanKind = "strength" | "cardio" | "walk" | "rest";
export type PlanStatus = "done" | "today" | "planned" | "missed";
export interface PlanDay {
  date: string; kind: PlanKind; title: string; detail: string; duration_min: N; zone: N; day_id: string | null;
  status: PlanStatus; actual: string | null; overridden: boolean;
}
export interface Plan {
  week_start: string; days: PlanDay[]; rationale: string[];
  summary: { strength: number; cardio: number; z2_min: number; done: number; planned: number };
}
export type PlanOverride = Pick<PlanDay, "date" | "kind" | "title" | "detail" | "duration_min" | "zone" | "day_id">;
export interface PlanSettings {
  strength_per_week: number; cardio_per_week: number; strength_weekdays: number[]; long_weekday: number; cardio_types: string[];
}

export type TargetKind = "weight" | "strength" | "cardio" | "habit" | "custom";
export type TargetStatus = "active" | "paused" | "done" | "archived";
export type Pace = "ahead" | "on" | "behind" | "unknown";
export interface Target {
  id: number; kind: TargetKind; title: string; metric: string; unit: string;
  start_value: N; target_value: number; current_value: N; progress: N;
  start_date: string; deadline: string | null; status: TargetStatus; pace: Pace; required_per_week: N;
  note: string; primary: boolean; history: { date: string; value: N }[];
}
export interface TargetMetric { key: string; label: string; unit: string; direction: "up" | "down"; current: N }
export interface TargetInput {
  kind?: TargetKind; title?: string; metric?: string; unit?: string; start_value?: N; target_value?: number;
  current_value?: number; deadline?: string | null; status?: TargetStatus; note?: string;
}

// ---- sleep ----
export interface Night {
  date: string; hours: N; score: N; deep_s: N; light_s: N; rem_s: N; awake_s: N;
  bed_time: string | null; wake_time: string | null; spo2: N; respiration: N; sleep_stress: N;
}
export interface SleepAgg { hours: number; score: N; deep_pct: N; rem_pct: N }
export interface SleepData {
  last: Night | null; avg_7d: SleepAgg | null; baseline_28d: SleepAgg | null; debt_h_7d: N; need_h: number;
  regularity: { bed_std_min: N; wake_std_min: N; avg_bed: string | null; avg_wake: string | null } | null;
  insights: { title: string; body: string; tone: Tone }[]; nights: Night[];
}

// ---- performance: recovery, strain, sleep coach, health monitor, journal ----
export type Band = "green" | "yellow" | "red";
export interface RecoveryPart { key: string; label: string; value: N; baseline: N; unit: string; score: N; weight: N }
export interface MonitorItem { key: string; label: string; value: N; unit: string; low: N; high: N; state: "in" | "above" | "below" | "unknown" }
export interface Performance {
  date: string; data_date: string | null;
  recovery: { score: N; band: Band | null; parts: RecoveryPart[]; summary: string };
  strain: { score: N; target_low: N; target_high: N; parts: { label: string; value: number | string | null }[]; summary: string };
  sleep: { performance_pct: N; need_h: N; need_parts: { label: string; hours: number }[]; slept_h: N; recommended_bedtime: string | null; wake_time: string | null };
  monitor: MonitorItem[];
}
export interface PerfDay { date: string; recovery: N; strain: N; sleep_pct: N }
export interface JournalItem { key: string; label: string; kind: "bool" | "scale"; value: N }
export interface JournalInsight { key: string; label: string; effect_pct: N; n_with: number; n_without: number; text: string }
export interface WeeklyReport {
  start: string; end: string; recovery_avg: N; strain_avg: N; sleep_avg_h: N; sleep_pct_avg: N; weight_change_kg: N;
  avg_deficit_kcal: N; avg_protein_g: N; strength_sessions: N; z2_minutes: N; wins: string[]; focus: string | null;
}

// ---- health records: blood pressure and lab results ----
export interface BpReading { id: number; date: string; time: string | null; sys: number; dia: number; pulse: N; source: "manual" | "withings" | "import"; note: string | null }
export interface BpAverage { sys: number; dia: number; pulse: N }
export interface BpData {
  readings: BpReading[]; avg_7d: BpAverage | null; avg_30d: BpAverage | null;
  category: { key: string; label: string; tone: Tone } | null; advice: string | null;
}
export interface BpInput { date: string; time?: string; sys: number; dia: number; pulse?: number; note?: string }
export type LabFlag = "low" | "high" | "normal" | null;
export interface LabItem {
  code: string; name: string; unit: string | null;
  latest: { date: string; value: N; value_text: string; flag: LabFlag; ref_low: N; ref_high: N; ref_text: string | null };
  previous: { date: string; value: N; value_text: string } | null;
  points: { date: string; value: N }[];
}
export interface LabDocument { id: number; date: string; name: string; lab: string; description: string; conclusion: string; has_file: boolean }
export interface Labs {
  groups: { group: string; items: LabItem[] }[];
  reports: { date: string; title: string; lab: string; count: number }[];
  out_of_range: number;
}

export interface Goals {
  goal_weight_kg: number | string; goal_date: string; deficit_kcal: number | string;
  protein_target_g: number | string; height_cm: number | string; birth_year: number | string; mode: Mode;
}
export type Provider = "auto" | "anthropic" | "deepseek" | "ollama";
export interface Settings {
  llm: {
    provider: Provider; anthropic_model: string; deepseek_model: string; ollama_model: string;
    available: { anthropic: boolean; deepseek: boolean; ollama: boolean };
  };
}
export interface SyncResult { source: string; ok: boolean; message: string }

// ---- sending on to Garmin ----
export interface GarminPush { status: "sent" | "exists" | "skipped" | "off" | "error"; message: string; skipped: string[] }
export const GARMIN_EVENT = "hc:garmin";

// ---- how-to and Garmin names (app/v2/garmin_names.py) ----
export interface GarminName { category: string; name: string; pl: string; en: string; approx?: string }
export interface GarminIndex { items: Record<string, GarminName>; names: Record<string, string> }
export interface ExerciseGuide {
  key: string; name: string; garmin: GarminName | null; muscles: string[]; cue: string | null;
  setup: string | null; steps: string[]; mistakes: string[]; images: string[];
}

// ---- sign-in, per-profile keys and connections ----
export type AuthProvider = "google" | "apple";
export interface AuthStatus { authenticated: boolean; mode: "open" | "password" | "oauth"; password: boolean; providers: AuthProvider[]; email: string | null }
export type KeyGroup = "ai" | "garmin" | "fitatu" | "withings" | "login";
export interface KeyItem { key: string; group: KeyGroup; secret: boolean; set: boolean; value: string | null; preview: string | null }
export interface KeysData { owner: boolean; items: KeyItem[] }
export interface GarminStatus { status: "idle" | "in_progress" | "mfa_pending" | "success" | "error"; logged_in?: boolean; needs_mfa?: boolean; error?: string | null }

export class ApiError extends Error {
  constructor(public status: number, message: string) { super(message); }
}

let onUnauthorized: () => void = () => {};
export const setUnauthorizedHandler = (fn: () => void) => { onUnauthorized = fn; };

export const MOCK = import.meta.env.DEV && import.meta.env.VITE_MOCK === "1";

export type MovementPeriod = "week" | "month" | "year";
export type MovementSummary = { steps: number | null; km: number | null; avg_steps: number | null; days: number; best: { date: string; steps: number } | null };
export type Movement = {
  period: MovementPeriod; offset: number; start: string; end: string;
  today: { steps: number | null; km: number | null };
  total: MovementSummary; previous: MovementSummary;
  bars: { date: string; steps: number | null; km: number | null }[];
  activities: { key: string; label: string; count: number; km: number; minutes: number }[];
  has_older: boolean; activities_since: string | null;
};

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  let status: number;
  let data: unknown;
  if (MOCK) {
    const { mockRequest } = await import("./mock");
    ({ status, data } = await mockRequest(method, path, body));
  } else {
    let res: Response;
    try {
      res = await fetch(path, {
        method,
        credentials: "same-origin",
        headers: { "X-Lang": LANG, ...(body === undefined ? {} : { "Content-Type": "application/json" }) },
        body: body === undefined ? undefined : JSON.stringify(body),
      });
    } catch {
      throw new ApiError(0, t("Brak połączenia z serwerem. Sprawdź Wi-Fi."));
    }
    status = res.status;
    data = await res.json().catch(() => null);
  }
  if (status >= 400) {
    if (status === 401 && !path.startsWith("/api/auth/")) onUnauthorized();
    const detail = (data as { detail?: unknown } | null)?.detail;
    throw new ApiError(status, typeof detail === "string" ? detail : t("Błąd serwera ({status})", { status }));
  }
  // any save may report what happened on Garmin's side; GarminNotice shows it
  const garmin = (data as { garmin?: GarminPush } | null)?.garmin;
  if (garmin?.message) dispatchEvent(new CustomEvent(GARMIN_EVENT, { detail: garmin }));
  return data as T;
}

const v2 = <T>(method: string, path: string, body?: unknown) => request<T>(method, `/api/v2${path}`, body);

export const api = {
  authStatus: () => request<AuthStatus>("GET", "/api/auth/status"),
  login: (password: string) => request<{ ok: boolean }>("POST", "/api/auth/login", { password }),
  logout: () => request<{ ok: boolean }>("POST", "/api/auth/logout"),

  keys: () => v2<KeysData>("GET", "/keys"),
  saveKeys: (updates: Record<string, string>) => v2<KeysData>("PUT", "/keys", { updates }),
  garminStatus: () => request<GarminStatus>("GET", "/api/garmin/status"),
  // an empty body makes the server use the saved keys
  garminLogin: () => request<GarminStatus>("POST", "/api/garmin/login", {}),
  garminMfa: (code: string) => request<GarminStatus>("POST", "/api/garmin/mfa", { code }),
  fitatuStatus: () => request<{ connected: boolean }>("GET", "/api/fitatu/status"),
  fitatuLogin: () => request<{ ok: boolean }>("POST", "/api/fitatu/login", {}),
  fitatuDisconnect: () => request<{ ok: boolean }>("POST", "/api/fitatu/disconnect"),
  withingsStatus: () => request<{ connected: boolean }>("GET", "/api/withings/status"),
  withingsDisconnect: () => request<{ ok: boolean }>("POST", "/api/withings/disconnect"),

  today: () => v2<Today>("GET", "/today"),
  refreshToday: () => v2<{ refreshed: boolean }>("POST", "/today/refresh"),
  setBurn: (date: string, kcal: number | null) => v2("PUT", "/today/burn", { date, kcal }),
  weight: (days: number) => v2<WeightData>("GET", `/weight?days=${days}`),
  addWeight: (date: string, kg: number) => v2("POST", "/weight", { date, kg }),
  energy: (days: number) => v2<EnergyData>("GET", `/energy?days=${days}`),
  health: (days: number) => v2<{ metrics: HealthMetric[] }>("GET", `/health?days=${days}`),
  goals: () => v2<Goals | { goals: Goals }>("GET", "/goals").then((r) => ("goals" in r ? r.goals : r)),
  saveGoals: (g: Partial<Goals>) => v2("PUT", "/goals", g),
  sync: () => v2<{ results: SyncResult[] }>("POST", "/sync"),
  settings: () => v2<Settings>("GET", "/settings"),
  saveSettings: (s: Partial<Omit<Settings["llm"], "available">>) => v2("PUT", "/settings", s),

  chat: () => v2<{ messages: Message[] }>("GET", "/chat?limit=50"),
  send: (text: string, image?: ImagePayload) =>
    v2<{ message: Message; reply: Message }>("POST", "/chat", image ? { text, image } : { text }),
  meals: (date: string) => v2<MealsDay>("GET", `/meals?date=${date}`),
  addMeal: (m: MealDraft) => v2("POST", "/meals", m),
  editMeal: (id: number, m: Partial<MealDraft>) => v2("PATCH", `/meals/${id}`, m),
  deleteMeal: (id: number) => v2("DELETE", `/meals/${id}`),
  favorites: () => v2<{ items: Favorite[] }>("GET", "/meals/favorites"),
  memory: () => v2<{ items: MemoryItem[] }>("GET", "/memory"),
  addMemory: (category: string, text: string) => v2("POST", "/memory", { category, text }),
  editMemory: (id: number, category: string, text: string) => v2("PATCH", `/memory/${id}`, { category, text }),
  deleteMemory: (id: number) => v2("DELETE", `/memory/${id}`),

  readiness: () => v2<Readiness>("GET", "/readiness"),
  activities: (days: number) => v2<{ items: Activity[] }>("GET", `/activities?days=${days}`),
  week: () => v2<Week>("GET", "/training/week"),
  reviews: (days: number) => v2<{ items: Review[] }>("GET", `/reviews?days=${days}`),
  refreshReview: (key: string) => v2<Review>("POST", "/reviews", { key }),
  nextWorkout: (dayId?: string | null, focus: Focus = "full") => {
    const q = new URLSearchParams();
    if (dayId) q.set("day_id", dayId);
    if (focus !== "full") q.set("focus", focus);
    return v2<NextWorkout>("GET", `/workout/next${q.size ? `?${q}` : ""}`);
  },
  sendToWatch: (dayId?: string | null, focus: Focus = "full") =>
    v2<GarminPush>("POST", "/workout/send", { day_id: dayId ?? null, focus }),
  pushSettings: () => v2<{ auto: boolean }>("GET", "/push/settings"),
  savePushSettings: (auto: boolean) => v2<{ auto: boolean }>("PUT", "/push/settings", { auto }),
  bp: (days: number) => v2<BpData>("GET", `/bp?days=${days}`),
  addBp: (b: BpInput) => v2("POST", "/bp", b),
  deleteBp: (id: number) => v2("DELETE", `/bp/${id}`),
  labs: () => v2<Labs>("GET", "/labs"),
  labDocuments: () => v2<{ items: LabDocument[] }>("GET", "/labs/documents"),
  performance: (date?: string) => v2<Performance>("GET", `/performance${date ? `?date=${date}` : ""}`),
  performanceHistory: (days: number) => v2<{ days: PerfDay[] }>("GET", `/performance/history?days=${days}`),
  journal: (date: string) => v2<{ date: string; items: JournalItem[] }>("GET", `/journal?date=${date}`),
  saveJournal: (date: string, values: Record<string, number | null>) => v2("PUT", "/journal", { date, values }),
  journalInsights: () => v2<{ items: JournalInsight[]; note: string }>("GET", "/journal/insights"),
  weeklyReport: (end?: string) => v2<WeeklyReport>("GET", `/report/weekly${end ? `?end=${end}` : ""}`),
  sleep: (days: number) => v2<SleepData>("GET", `/sleep?days=${days}`),
  movement: (period: MovementPeriod, offset = 0) => v2<Movement>("GET", `/movement?period=${period}&offset=${offset}`),
  workouts: () => v2<{ items: Workout[] }>("GET", "/workouts?limit=20"),
  addWorkout: (w: Omit<Workout, "id" | "volume_kg">) => v2("POST", "/workouts", w),
  deleteWorkout: (id: number) => v2("DELETE", `/workouts/${id}`),

  equipment: () => v2<{ items: EquipmentItem[] }>("GET", "/equipment"),
  addEquipment: (e: EquipmentDraft) => v2("POST", "/equipment", e),
  editEquipment: (id: number, e: Partial<EquipmentDraft>) => v2("PATCH", `/equipment/${id}`, e),
  deleteEquipment: (id: number) => v2("DELETE", `/equipment/${id}`),
  program: () => v2<{ days: ProgramDay[] }>("GET", "/program"),
  saveProgram: (days: ProgramDay[]) => v2("PUT", "/program", { days }),
  exercises: () => v2<{ items: LibraryExercise[] }>("GET", "/exercises"),
  addExercise: (e: NewExercise) => v2("POST", "/exercises", e),
  exerciseHistory: (key: string) => v2<{ points: ExercisePoint[] }>("GET", `/exercises/${encodeURIComponent(key)}/history`),

  garminIndex: () => v2<GarminIndex>("GET", "/exercises/garmin"),
  exerciseGuide: (key: string) => v2<ExerciseGuide>("GET", `/exercises/${encodeURIComponent(key)}/guide`),

  plan: (start?: string) => v2<Plan>("GET", `/plan${start ? `?start=${start}` : ""}`),
  overrideDay: (d: PlanOverride) => v2("PUT", "/plan/day", d),
  resetDay: (date: string) => v2("DELETE", `/plan/day?date=${date}`),
  planSettings: () => v2<PlanSettings>("GET", "/plan/settings"),
  savePlanSettings: (s: PlanSettings) => v2("PUT", "/plan/settings", s),

  targets: () => v2<{ items: Target[] }>("GET", "/targets"),
  targetMetrics: () => v2<{ items: TargetMetric[] }>("GET", "/targets/metrics"),
  addTarget: (t: TargetInput) => v2("POST", "/targets", t),
  editTarget: (id: number, t: TargetInput) => v2("PATCH", `/targets/${id}`, t),
  deleteTarget: (id: number) => v2("DELETE", `/targets/${id}`),
};

export type Review = { key: string; date: string; sport: string; title: string; minutes: number; text: string | null; created_at: string | null };
