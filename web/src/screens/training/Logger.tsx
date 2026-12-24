import { t, plural } from "../../i18n";
import { useEffect, useRef, useState } from "react";
import { api } from "../../api";
import { ProgressRing } from "../../charts";
import { parseNum } from "../../format";
import { Card, ConfirmButton, errorText, Field, Icon } from "../../ui";
import type { Draft, DraftSet } from "./draft";
import { ExerciseInfo } from "./guide";

const DEFAULT_REST_S = 90;
const whole = (n: number | null) => (n == null ? null : Math.round(n));
const clock = (ms: number) => {
  const sec = Math.max(0, Math.round(ms / 1000));
  return `${Math.floor(sec / 60)}:${String(sec % 60).padStart(2, "0")}`;
};

function useNow() {
  const [now, setNow] = useState(Date.now);
  useEffect(() => { const t = setInterval(() => setNow(Date.now()), 500); return () => clearInterval(t); }, []);
  return now;
}

export default function Logger({ draft, setDraft, onBack }: { draft: Draft; setDraft: (d: Draft | null) => void; onBack: () => void }) {
  const now = useNow();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [added, setAdded] = useState("");
  const done = draft.exercises.flatMap((e) => e.sets).filter((x) => x.done).length;
  const total = draft.exercises.reduce((a, e) => a + e.sets.length, 0);

  const patchExercise = (i: number, sets: DraftSet[], extra: Partial<Draft> = {}) =>
    setDraft({ ...draft, ...extra, exercises: draft.exercises.map((e, k) => (k === i ? { ...e, sets } : e)) });
  const patchSet = (i: number, j: number, p: Partial<DraftSet>) => {
    const sets = draft.exercises[i].sets.map((x, k) => {
      if (k === j) return { ...x, ...p };
      // a corrected weight carries down to the later unfinished sets
      if (p.kg !== undefined && k > j && !x.done) return { ...x, kg: p.kg };
      return x;
    });
    const rest = draft.exercises[i].restS ?? DEFAULT_REST_S;
    patchExercise(i, sets, p.done && rest > 0 ? { restEnd: Date.now() + rest * 1000, restTotal: rest } : {});
  };

  const finish = async () => {
    const sets = draft.exercises.flatMap((e) => e.sets.filter((x) => x.done).map((x, set_idx) => ({ exercise: e.name, set_idx, reps: whole(parseNum(x.reps)), weight_kg: parseNum(x.kg) })));
    if (!sets.length) return setError(t("Odhacz przynajmniej jedną serię."));
    setBusy(true); setError(null);
    try {
      const minutes = parseNum(draft.duration) ?? Math.round((Date.now() - draft.startedAt) / 60000);
      // a stale draft would otherwise report a days-long workout
      await api.addWorkout({ date: draft.date, duration_min: minutes > 0 && minutes <= 240 ? Math.round(minutes) : null, rpe: draft.rpe, notes: draft.notes, sets });
      setDraft(null);
    } catch (e) { setError(errorText(e)); setBusy(false); }
  };

  const next = draft.exercises.find((e) => e.sets.some((x) => !x.done));

  return (
    <div className="logger">
      <div className="logger-bar">
        <button type="button" className="link" onClick={onBack}><Icon name="back" size={16} />{t("Wstecz")}</button>
        <div><b>{clock(now - draft.startedAt)}</b><small>{done}/{plural(total, "{n} serii|{n} serii|{n} serii##of")}</small></div>
        <span />
      </div>
      <div>
        <h1>{draft.title}</h1>
        {draft.focusLabel && <p style={{ marginTop: 6 }}><span className="tag in">{t("Wariant: {name}", { name: draft.focusLabel })}</span></p>}
      </div>
      {draft.exercises.map((ex, i) => (
        <Card key={ex.key}>
          <ExerciseInfo k={ex.key} name={ex.name} className="ex-title">
            <h2>{ex.name} <Icon name="info" size={17} /></h2>
          </ExerciseInfo>
          <p className="muted">{t("Cel {x}", { x: ex.target })} · {ex.last ? t("ostatnio {x}", { x: ex.last }) : t("pierwszy raz")}{ex.restS ? ` · ${t("przerwa {s} s", { s: ex.restS })}` : ""}</p>
          {ex.cue && <p className="cue">{ex.cue}</p>}
          <div className="sets">
            <span>#</span><span>kg</span><span>{t("powt.")}</span><span />
            {ex.sets.map((set, j) => (
              <div key={j} className={set.done ? "done" : ""}>
                <span>{j + 1}</span>
                <input inputMode="decimal" aria-label={t("{name}, seria {n}, kg", { name: ex.name, n: j + 1 })} value={set.kg} placeholder="–" onFocus={(e) => e.target.select()} onChange={(e) => patchSet(i, j, { kg: e.target.value })} />
                <input inputMode="numeric" aria-label={t("{name}, seria {n}, powtórzenia", { name: ex.name, n: j + 1 })} value={set.reps} placeholder="–" onFocus={(e) => e.target.select()} onChange={(e) => patchSet(i, j, { reps: e.target.value })} />
                <button type="button" className="tick" aria-pressed={set.done} aria-label={t("Seria {n} zrobiona", { n: j + 1 })} onClick={() => patchSet(i, j, { done: !set.done })}><Icon name="check" size={20} /></button>
              </div>
            ))}
          </div>
          <div className="row-actions">
            <button type="button" className="btn quiet small" onClick={() => patchExercise(i, [...ex.sets, { ...(ex.sets[ex.sets.length - 1] ?? { kg: "", reps: "" }), done: false }])}>{t("+ seria")}</button>
            {ex.sets.length > 0 && <button type="button" className="btn quiet small" onClick={() => patchExercise(i, ex.sets.slice(0, -1))}>{t("− seria")}</button>}
          </div>
        </Card>
      ))}
      <form className="inline-add" onSubmit={(e) => {
        e.preventDefault();
        const name = added.trim();
        if (!name) return;
        setDraft({ ...draft, exercises: [...draft.exercises, { key: `x${Date.now()}`, name, target: t("dowolnie"), cue: null, last: null, sets: [{ kg: "", reps: "", done: false }] }] });
        setAdded("");
      }}>
        <input value={added} onChange={(e) => setAdded(e.target.value)} placeholder={t("Dodaj ćwiczenie")} aria-label={t("Nazwa nowego ćwiczenia")} />
        <button className="btn">{t("Dodaj")}</button>
      </form>
      <Card title={t("Podsumowanie")}>
        <div className="form">
          <div>
            <span className="field-label">{t("Jak ciężko? (RPE)")}</span>
            <div className="rpe" role="radiogroup" aria-label="RPE">
              {[1, 2, 3, 4, 5, 6, 7, 8, 9, 10].map((n) => <button key={n} type="button" role="radio" aria-checked={draft.rpe === n} onClick={() => setDraft({ ...draft, rpe: draft.rpe === n ? null : n })}>{n}</button>)}
            </div>
          </div>
          <Field label={t("Czas (min), puste = ze stopera")}><input inputMode="numeric" value={draft.duration} onChange={(e) => setDraft({ ...draft, duration: e.target.value })} /></Field>
          <Field label={t("Notatka")}><textarea rows={2} value={draft.notes} onChange={(e) => setDraft({ ...draft, notes: e.target.value })} /></Field>
          {error && <p className="note" role="alert">{error}</p>}
          <button type="button" className="btn primary block" onClick={finish} disabled={busy}>{busy ? t("Zapisuję…") : t("Zakończ i zapisz")}</button>
          <ConfirmButton className="btn quiet block danger" label={t("Porzuć trening")} confirm={t("Stuknij jeszcze raz, aby porzucić")} onConfirm={() => setDraft(null)} />
        </div>
      </Card>
      <RestTimer draft={draft} now={now} setDraft={setDraft} next={next?.name ?? null} />
    </div>
  );
}

/** Floating countdown started by ticking a set; vibrates where the browser allows it. */
function RestTimer({ draft, now, setDraft, next }: { draft: Draft; now: number; setDraft: (d: Draft) => void; next: string | null }) {
  const end = draft.restEnd ?? null;
  const left = end == null ? 0 : end - now;
  const buzzed = useRef<number | null>(null);
  useEffect(() => {
    if (end != null && left <= 0 && left > -3000 && buzzed.current !== end) {
      buzzed.current = end;
      navigator.vibrate?.([180, 90, 180]);
    }
  }, [end, left]);
  if (end == null || left < -15000) return null;
  const over = left <= 0;
  const shift = (sec: number) => setDraft({ ...draft, restEnd: Math.max(now, end) + sec * 1000, restTotal: Math.max(15, (draft.restTotal ?? DEFAULT_REST_S) + sec) });
  return (
    <div className="restbar" role="timer" aria-label={t("Przerwa")}>
      <ProgressRing value={over ? 1 : left / 1000 / (draft.restTotal ?? DEFAULT_REST_S)} color={over ? "#4bdc86" : "#52a2ff"} size={54} stroke={5} label={t("Przerwa")}>
        {over ? <Icon name="check" size={20} /> : clock(left)}
      </ProgressRing>
      <div><b>{over ? t("Przerwa skończona") : t("Przerwa")}</b><small>{next ?? t("ostatnia seria za Tobą")}</small></div>
      {!over && <button type="button" className="btn small" onClick={() => shift(-15)} aria-label={t("Skróć o 15 sekund")}>−15</button>}
      <button type="button" className="btn small" onClick={() => shift(15)} aria-label={t("Wydłuż o 15 sekund")}>+15</button>
      <button type="button" className="btn small" onClick={() => setDraft({ ...draft, restEnd: null })}>{over ? "OK" : t("Pomiń")}</button>
    </div>
  );
}
