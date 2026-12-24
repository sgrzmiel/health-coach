import { t, LANG } from "../../i18n";
import { useState } from "react";
import { api, type LibraryExercise, type NextWorkout, type ProgramDay, type ProgramExercise } from "../../api";
import { inputNum, num, parseNum } from "../../format";
import { Card, ConfirmButton, Empty, errorText, Field, Icon, Loading, Sheet, Stepper, useLoad } from "../../ui";
import type { Draft } from "./draft";
import { ExerciseInfo, GarminLabel, GuideButton } from "./guide";
import { PATTERN } from "./labels";

const REST = [60, 90, 120, 150, 180];
const move = <T,>(list: T[], from: number, to: number) => {
  const out = [...list];
  out.splice(to, 0, out.splice(from, 1)[0]);
  return out;
};

export default function Program({ draft, onStart }: { draft: Draft | null; onStart: (w: NextWorkout | null) => void }) {
  const program = useLoad(api.program);
  const [edited, setEdited] = useState<ProgramDay[] | null>(null);
  const [index, setIndex] = useState(0);
  const [ordering, setOrdering] = useState(false);
  const [sheet, setSheet] = useState<number | "add" | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (!program.data) return <Loading error={program.error} retry={program.reload} />;
  const days = edited ?? program.data.days;
  const i = Math.min(index, Math.max(0, days.length - 1));
  const day = days[i] as ProgramDay | undefined;

  const change = (next: ProgramDay[]) => { setEdited(next); setError(null); };
  const patchDay = (patch: Partial<ProgramDay>) => change(days.map((d, k) => (k === i ? { ...d, ...patch } : d)));
  const addDay = () => {
    change([...days, { id: "", name: t("Dzień {letter}", { letter: String.fromCharCode(65 + days.length) }), exercises: [] }]);
    setIndex(days.length);
  };
  const save = async () => {
    setBusy(true); setError(null);
    try { await api.saveProgram(days); await program.reload(); setEdited(null); setOrdering(false); }
    catch (e) { setError(errorText(e)); }
    finally { setBusy(false); }
  };
  const start = async () => {
    if (draft) return onStart(null);
    setError(null);
    try { onStart(await api.nextWorkout(day!.id)); }
    catch (e) { setError(errorText(e)); }
  };

  return (
    <div className="stack" style={{ maxWidth: 640 }}>
      <div className="chips scroll" role="tablist" aria-label={t("Dni programu")}>
        {days.map((d, k) => <button key={d.id || k} type="button" role="tab" aria-selected={k === i} aria-pressed={k === i} className="chip" onClick={() => { setIndex(k); setOrdering(false); }}>{d.name || t("bez nazwy")}</button>)}
        {days.length < 7 && <button type="button" className="chip" onClick={addDay}><Icon name="plus" size={15} />{t("Dzień")}</button>}
      </div>

      {!day ? <Card><Empty icon="list">{t("Program jest pusty. Dodaj pierwszy dzień.")}</Empty></Card> : (
        <Card title={<input aria-label={t("Nazwa dnia")} value={day.name} onChange={(e) => patchDay({ name: e.target.value })} style={{ fontWeight: 700, fontSize: 18, background: "transparent", padding: 0, minHeight: 36 }} />}
          action={day.exercises.length > 1 && <button type="button" className="btn quiet small" onClick={() => setOrdering(!ordering)}>{ordering ? t("Gotowe") : t("Kolejność")}</button>}>
          <div>
            {day.exercises.map((e, k) => (
              <div key={e.key} className="ex-row">
                <span className="ex-num">{k + 1}</span>
                <button type="button" className="grow" onClick={() => setSheet(k)}>
                  <b>{e.name}</b>
                  <small>{e.sets} × {e.reps}{e.weight_kg != null && ` · ${num(e.weight_kg)} kg`}{e.rest_s != null && ` · ${t("przerwa {s} s", { s: e.rest_s })}`}</small>
                  <GarminLabel k={e.key} name={e.name} />
                </button>
                {!ordering && <GuideButton k={e.key} name={e.name} />}
                {ordering ? (
                  <span className="move">
                    <button type="button" className="icon-btn" style={{ width: 40, height: 40 }} disabled={k === 0} aria-label={t("{name} wyżej", { name: e.name })} onClick={() => patchDay({ exercises: move(day.exercises, k, k - 1) })}><Icon name="up" size={18} /></button>
                    <button type="button" className="icon-btn" style={{ width: 40, height: 40 }} disabled={k === day.exercises.length - 1} aria-label={t("{name} niżej", { name: e.name })} onClick={() => patchDay({ exercises: move(day.exercises, k, k + 1) })}><Icon name="down" size={18} /></button>
                  </span>
                ) : <Icon name="chevron" size={14} />}
              </div>
            ))}
            {!day.exercises.length && <Empty icon="train">{t("Ten dzień nie ma jeszcze ćwiczeń.")}</Empty>}
          </div>
          <div className="row2" style={{ marginTop: 12 }}>
            <button type="button" className="btn" onClick={() => setSheet("add")}><Icon name="plus" size={16} />{t("Ćwiczenie")}</button>
            <button type="button" className="btn tinted" disabled={!!edited || !day.id || !day.exercises.length} onClick={start}><Icon name="play" size={15} />{draft ? t("Wróć do treningu") : t("Trenuj")}</button>
          </div>
          {days.length > 1 && (
            <ConfirmButton className="btn quiet block danger small" label={t("Usuń ten dzień")} confirm={t("Stuknij jeszcze raz, aby usunąć dzień")} onConfirm={() => { change(days.filter((_, k) => k !== i)); setIndex(0); }} />
          )}
        </Card>
      )}

      {error && <p className="note" role="alert">{error}</p>}
      {edited && (
        <div className="savebar">
          <button type="button" className="btn" onClick={() => { setEdited(null); setError(null); setOrdering(false); }}>{t("Cofnij")}</button>
          <button type="button" className="btn primary" disabled={busy} onClick={save}>{busy ? t("Zapisuję…") : t("Zapisz program")}</button>
        </div>
      )}

      {day && typeof sheet === "number" && day.exercises[sheet] && (
        <ExerciseEditor exercise={day.exercises[sheet]} onClose={() => setSheet(null)}
          onSave={(e) => { patchDay({ exercises: day.exercises.map((x, k) => (k === sheet ? e : x)) }); setSheet(null); }}
          onRemove={() => { patchDay({ exercises: day.exercises.filter((_, k) => k !== sheet) }); setSheet(null); }} />
      )}
      {day && sheet === "add" && (
        <Picker taken={day.exercises.map((e) => e.key)} onClose={() => setSheet(null)} onPick={(x) => {
          patchDay({ exercises: [...day.exercises, { key: x.key, name: x.name, sets: 3, reps: "8-12", weight_kg: x.last?.weight_kg ?? null, rest_s: null, cue: x.cue }] });
          setSheet(null);
        }} />
      )}
    </div>
  );
}

function ExerciseEditor({ exercise, onClose, onSave, onRemove }: { exercise: ProgramExercise; onClose: () => void; onSave: (e: ProgramExercise) => void; onRemove: () => void }) {
  const [sets, setSets] = useState(exercise.sets);
  const [reps, setReps] = useState(exercise.reps);
  const [kg, setKg] = useState(inputNum(exercise.weight_kg));
  const [rest, setRest] = useState(exercise.rest_s);
  const [cue, setCue] = useState(exercise.cue ?? "");
  const [error, setError] = useState<string | null>(null);
  const bump = (by: number) => setKg(inputNum(Math.max(0, Math.round(((parseNum(kg) ?? 0) + by) * 100) / 100)));

  return (
    <Sheet title={exercise.name} onClose={onClose}>
      <ExerciseInfo k={exercise.key} name={exercise.name}><b>{t("Jak wykonać")}{" "}<Icon name="chevron" size={13} /></b></ExerciseInfo>
      <form className="form" style={{ gap: 14 }} onSubmit={(e) => {
        e.preventDefault();
        const w = parseNum(kg);
        if (!reps.trim()) return setError(t("Podaj powtórzenia, np. 8-12."));
        if (kg.trim() && (w == null || w < 0)) return setError(t("Ciężar musi być liczbą."));
        onSave({ ...exercise, sets, reps: reps.trim(), weight_kg: w, rest_s: rest, cue: cue.trim() || null });
      }}>
        <Stepper label={t("Serie")} value={sets} onChange={setSets} min={1} max={10} />
        <Field label={t("Powtórzenia (np. 8-12)")}><input value={reps} onChange={(e) => setReps(e.target.value)} /></Field>
        <div>
          <span className="field-label">{t("Ciężar (kg), puste = bez obciążenia")}</span>
          <div className="inline-add">
            <button type="button" className="btn" onClick={() => bump(-2.5)}>−{num(2.5)}</button>
            <input inputMode="decimal" aria-label={t("Ciężar w kg")} value={kg} onChange={(e) => setKg(e.target.value)} style={{ textAlign: "center", fontWeight: 700, background: "var(--fill)" }} />
            <button type="button" className="btn" onClick={() => bump(2.5)}>+{num(2.5)}</button>
          </div>
        </div>
        <div>
          <span className="field-label">{t("Przerwa między seriami")}</span>
          <div className="chips">
            {REST.map((r) => <button key={r} type="button" className="chip" aria-pressed={rest === r} onClick={() => setRest(r)}>{r} s</button>)}
          </div>
        </div>
        <Field label={t("Wskazówka techniczna")}><textarea rows={2} value={cue} onChange={(e) => setCue(e.target.value)} /></Field>
        {error && <p className="note" role="alert">{error}</p>}
        <button className="btn primary block">{t("Gotowe")}</button>
        <ConfirmButton className="btn quiet block danger" label={t("Usuń z dnia")} confirm={t("Stuknij jeszcze raz, aby usunąć")} onConfirm={onRemove} />
      </form>
    </Sheet>
  );
}

function Picker({ taken, onClose, onPick }: { taken: string[]; onClose: () => void; onPick: (e: LibraryExercise) => void }) {
  const library = useLoad(api.exercises);
  const [query, setQuery] = useState("");
  const q = query.toLowerCase();
  const list = (library.data?.items ?? [])
    .filter((e) => !taken.includes(e.key) && `${e.name} ${e.muscles.join(" ")} ${PATTERN[e.pattern] ?? e.pattern}`.toLowerCase().includes(q))
    .sort((a, b) => Number(b.available) - Number(a.available) || a.name.localeCompare(b.name, LANG));
  return (
    <Sheet title={t("Dodaj z biblioteki")} onClose={onClose}>
      <div className="search"><Icon name="search" size={18} /><input value={query} onChange={(e) => setQuery(e.target.value)} placeholder={t("Nazwa, mięsień, ruch")} aria-label={t("Szukaj ćwiczenia")} /></div>
      {!library.data ? <Loading error={library.error} retry={library.reload} /> : (
        <ul className="list">
          {list.map((e) => (
            <li key={e.key}>
              <button type="button" onClick={() => onPick(e)}>
                <span className="grow"><b>{e.name}</b><small>{PATTERN[e.pattern] ?? e.pattern}{e.muscles.length ? ` · ${e.muscles.join(", ")}` : ""}</small><GarminLabel k={e.key} name={e.name} /></span>
                {!e.available && <span className="tag warn">{t("brak sprzętu")}</span>}
                <Icon name="plus" size={16} />
              </button>
            </li>
          ))}
          {!list.length && <li><p className="muted" style={{ padding: "10px 0" }}>{t("Nic nie pasuje.")}</p></li>}
        </ul>
      )}
    </Sheet>
  );
}
