import { t } from "../../i18n";
// The in-progress workout: kept in localStorage so it survives reloads and tab switches.
import type { Focus, NextWorkout } from "../../api";
import { inputNum, num, shortDate, todayIso } from "../../format";

export interface DraftSet { kg: string; reps: string; done: boolean }
export interface DraftExercise { key: string; name: string; target: string; cue: string | null; last: string | null; sets: DraftSet[]; restS?: number | null }
export interface Draft {
  title: string; date: string; startedAt: number; exercises: DraftExercise[]; rpe: number | null; notes: string; duration: string;
  restEnd?: number | null; restTotal?: number; focus?: Focus; focusLabel?: string | null;
}

export const DRAFT_KEY = "hc.workoutDraft";
export const readDraft = (): Draft | null => {
  try { return JSON.parse(localStorage.getItem(DRAFT_KEY) ?? "null"); } catch { return null; }
};

export function newDraft(w: NextWorkout | null): Draft {
  const focus = w?.focus ?? "full";
  return {
    title: w?.title ?? t("Trening##session"), date: todayIso(), startedAt: Date.now(), restEnd: null, rpe: null, notes: "", duration: "",
    focus, focusLabel: focus === "full" ? null : w?.focus_options?.find((o) => o.key === focus)?.label ?? null,
    exercises: (w?.exercises ?? []).map((e) => ({
      key: e.key, name: e.name, target: `${e.sets} × ${e.reps}`, cue: e.cue, restS: e.rest_s,
      last: e.last ? `${e.last.weight_kg != null ? `${num(e.last.weight_kg)} kg × ` : ""}${e.last.reps ?? "–"} (${shortDate(e.last.date)})` : null,
      sets: Array.from({ length: e.sets }, () => ({ kg: inputNum(e.weight_kg), reps: String(parseInt(e.reps, 10) || ""), done: false })),
    })),
  };
}
