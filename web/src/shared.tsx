import { t } from "./i18n";
// Pieces used by several screens: verdict/mode labels, sync, chosen workout variant, meal editor.
import { useState } from "react";
import { api, type Focus, type Meal, type MealDraft, type SyncResult, type Verdict } from "./api";
import { dec, inputNum, int, parseNum, todayIso } from "./format";
import { ConfirmButton, errorText, Field, Icon, Sheet, useLoad, type IconName } from "./ui";

export const VERDICT: Record<Verdict, { color: string; word: string; icon: IconName }> = {
  go: { color: "var(--v-go)", word: t("Mocno"), icon: "up" },
  easy: { color: "var(--v-easy)", word: t("Lżej"), icon: "minus" },
  rest: { color: "var(--v-rest)", word: t("Odpuść"), icon: "moon" },
  unknown: { color: "var(--v-unknown)", word: t("Brak danych"), icon: "info" },
};
export const MODE_NAME = { normal: t("Normalny"), sick: t("Choroba"), travel: t("Delegacja"), break: t("Przerwa") } as const;
export const SOURCE_NAME: Record<string, string> = { garmin: "Garmin", withings: "Withings", fitatu: "Fitatu", app: t("w aplikacji") };

// The workout variant picked for today survives tab switches, and expires at midnight.
const FOCUS_KEY = "hc.focus";
export function readFocus(): Focus {
  try {
    const v = JSON.parse(sessionStorage.getItem(FOCUS_KEY) ?? "null");
    return v?.date === todayIso() ? v.focus : "full";
  } catch { return "full"; }
}
export const storeFocus = (focus: Focus) => sessionStorage.setItem(FOCUS_KEY, JSON.stringify({ date: todayIso(), focus }));

export function FocusChips({ options, value, onChange }: { options: { key: Focus; label: string }[]; value: Focus; onChange: (f: Focus) => void }) {
  return (
    <div className="variant-chips" role="radiogroup" aria-label={t("Wariant treningu na dziś")}>
      {options.map((o) => (
        <button key={o.key} type="button" role="radio" aria-checked={o.key === value} className="chip" onClick={() => onChange(o.key)}>{o.label}</button>
      ))}
    </div>
  );
}

export function useSync(onDone: () => void) {
  const [busy, setBusy] = useState(false);
  const [results, setResults] = useState<SyncResult[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const run = async () => {
    setBusy(true); setError(null); setResults(null);
    try { setResults((await api.sync()).results); onDone(); }
    catch (e) { setError(errorText(e)); }
    finally { setBusy(false); }
  };
  return { busy, results, error, run };
}

export function SyncResults({ sync }: { sync: ReturnType<typeof useSync> }) {
  const { results, error } = sync;
  return (
    <div aria-live="polite">
      {error && <p className="note">{error}</p>}
      {results && (
        <ul className="sync-results">
          {results.map((r) => <li key={r.source} className={r.ok ? "ok" : "fail"}><b>{r.ok ? "✓" : "!"} {SOURCE_NAME[r.source] ?? r.source}</b> {r.message}</li>)}
          {!results.length && <li>{t("Brak połączonych źródeł.")}</li>}
        </ul>
      )}
    </div>
  );
}

export function SyncButton({ onDone, className = "btn primary" }: { onDone: () => void; className?: string }) {
  const sync = useSync(onDone);
  return (
    <div className="sync">
      <button type="button" className={`${className} ${sync.busy ? "spinning" : ""}`} onClick={sync.run} disabled={sync.busy}><Icon name="sync" size={17} />{sync.busy ? t("Synchronizuję…") : t("Synchronizuj")}</button>
      <SyncResults sync={sync} />
    </div>
  );
}

/** Add (meal = undefined) or edit a meal. */
export function MealSheet({ meal, onClose, onSaved }: { meal?: Meal; onClose: () => void; onSaved: () => void }) {
  const favorites = useLoad(api.favorites);
  const [f, setF] = useState({
    name: meal?.name ?? "", kcal: inputNum(meal?.kcal), protein: inputNum(meal?.protein_g), carbs: inputNum(meal?.carbs_g), fat: inputNum(meal?.fat_g),
    date: meal?.date ?? todayIso(), time: meal ? meal.time ?? "" : new Date().toTimeString().slice(0, 5),
  });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const set = (k: keyof typeof f) => (e: React.ChangeEvent<HTMLInputElement>) => setF({ ...f, [k]: e.target.value });

  const run = async (action: () => Promise<unknown>) => {
    setBusy(true); setError(null);
    try { await action(); onSaved(); onClose(); }
    catch (e) { setError(errorText(e)); setBusy(false); }
  };
  const submit = (e: React.FormEvent) => {
    e.preventDefault();
    const kcal = parseNum(f.kcal);
    if (!f.name.trim() || kcal == null || kcal < 0) return setError(t("Podaj nazwę i kalorie."));
    const draft: MealDraft = {
      date: f.date, time: f.time || null, name: f.name.trim(), kcal, protein_g: parseNum(f.protein) ?? 0,
      carbs_g: parseNum(f.carbs), fat_g: parseNum(f.fat), confidence: meal ? meal.confidence : "medium", origin: meal?.origin ?? "manual",
    };
    void run(() => (meal ? api.editMeal(meal.id, draft) : api.addMeal(draft)));
  };

  return (
    <Sheet title={meal ? t("Edytuj posiłek") : t("Dodaj posiłek")} onClose={onClose}>
      {!meal && !!favorites.data?.items.length && (
        <div className="chips scroll" aria-label={t("Ulubione")}>
          {favorites.data.items.map((fav) => (
            <button key={fav.name} type="button" className="chip" disabled={busy}
              onClick={() => run(() => api.addMeal({ ...fav, date: f.date, time: f.time || null, origin: "favorite" }))}>
              <Icon name="plus" size={14} />{fav.name}<small>{int(fav.kcal)}{" "}{t("kcal · B")}{" "}{dec(fav.protein_g)}</small>
            </button>
          ))}
        </div>
      )}
      <form onSubmit={submit} className="form">
        <Field label={t("Co?")}><input value={f.name} onChange={set("name")} placeholder={t("np. skyr z owocami")} /></Field>
        <div className="row2">
          <Field label={t("Kalorie (kcal)")}><input inputMode="decimal" value={f.kcal} onChange={set("kcal")} /></Field>
          <Field label={t("Białko (g)")}><input inputMode="decimal" value={f.protein} onChange={set("protein")} /></Field>
          <Field label={t("Węgle (g)")}><input inputMode="decimal" value={f.carbs} onChange={set("carbs")} placeholder={t("nieznane")} /></Field>
          <Field label={t("Tłuszcz (g)")}><input inputMode="decimal" value={f.fat} onChange={set("fat")} placeholder={t("nieznany")} /></Field>
          <Field label={t("Data")}><input type="date" value={f.date} onChange={set("date")} /></Field>
          <Field label={t("Godzina")}><input type="time" value={f.time} onChange={set("time")} /></Field>
        </div>
        {error && <p className="note" role="alert">{error}</p>}
        <button className="btn primary block" disabled={busy}>{meal ? t("Zapisz") : t("Dodaj")}</button>
        {meal && <ConfirmButton className="btn quiet block danger" label={t("Usuń posiłek")} confirm={t("Stuknij jeszcze raz, aby usunąć")} onConfirm={() => run(() => api.deleteMeal(meal.id))} />}
      </form>
    </Sheet>
  );
}
