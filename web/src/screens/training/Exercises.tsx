import { t, LANG } from "../../i18n";
import { useState } from "react";
import { api, type LibraryExercise } from "../../api";
import { Legend, TimeChart } from "../../charts";
import { dec, int, num, shortDate } from "../../format";
import { Card, Empty, errorText, Field, Icon, Loading, Sheet, useLoad } from "../../ui";
import { forgetGarminIndex, GarminLabel, Guide } from "./guide";
import { PATTERN } from "./labels";

export default function Exercises() {
  const library = useLoad(api.exercises);
  const [query, setQuery] = useState("");
  const [pattern, setPattern] = useState<string | null>(null);
  const [open, setOpen] = useState<LibraryExercise | null>(null);
  const [adding, setAdding] = useState(false);
  if (!library.data) return <Loading error={library.error} retry={library.reload} />;

  const items = library.data.items;
  const patterns = Object.keys(PATTERN).filter((p) => items.some((e) => e.pattern === p));
  const q = query.toLowerCase();
  const list = items
    .filter((e) => (!pattern || e.pattern === pattern) && `${e.name} ${e.muscles.join(" ")}`.toLowerCase().includes(q))
    .sort((a, b) => Number(b.in_program) - Number(a.in_program) || Number(b.available) - Number(a.available) || a.name.localeCompare(b.name, LANG));
  const groups = [
    { title: t("W Twoim programie"), list: list.filter((e) => e.in_program) },
    { title: t("Pozostałe"), list: list.filter((e) => !e.in_program) },
  ].filter((g) => g.list.length);

  return (
    <div className="stack" style={{ maxWidth: 640 }}>
      <div className="search"><Icon name="search" size={18} /><input value={query} onChange={(e) => setQuery(e.target.value)} placeholder={t("Szukaj ćwiczenia lub mięśnia")} aria-label={t("Szukaj ćwiczenia")} /></div>
      <div className="chips scroll" aria-label={t("Wzorzec ruchu")}>
        <button type="button" className="chip" aria-pressed={!pattern} onClick={() => setPattern(null)}>{t("Wszystkie")}</button>
        {patterns.map((p) => <button key={p} type="button" className="chip" aria-pressed={pattern === p} onClick={() => setPattern(pattern === p ? null : p)}>{PATTERN[p]}</button>)}
      </div>
      {groups.map((g) => (
        <Card key={g.title} title={g.title} action={<span className="muted tiny">{g.list.length}</span>}>
          <ul className="list">
            {g.list.map((e) => (
              <li key={e.key}>
                <button type="button" onClick={() => setOpen(e)}>
                  <span className="grow">
                    <b>{e.name}</b>
                    <GarminLabel k={e.key} name={e.name} />
                    <small>{e.muscles.join(", ") || (PATTERN[e.pattern] ?? e.pattern)}</small>
                    {!e.available && <span className="tag warn">{t("brak sprzętu")}</span>}
                  </span>
                  {e.best?.e1rm_kg != null && <em>{dec(e.best.e1rm_kg)} kg<small>{t("szac. maks")}</small></em>}
                  <Icon name="chevron" size={14} />
                </button>
              </li>
            ))}
          </ul>
        </Card>
      ))}
      {!list.length && <Card><Empty icon="search">{t("Nic nie pasuje do wyszukiwania.")}</Empty></Card>}
      <button type="button" className="btn block" onClick={() => setAdding(true)}><Icon name="plus" size={16} />{t("Własne ćwiczenie")}</button>
      {open && <Detail exercise={open} onClose={() => setOpen(null)} />}
      {adding && <NewExercise onClose={() => setAdding(false)} onSaved={library.reload} />}
    </div>
  );
}

function Detail({ exercise: e, onClose }: { exercise: LibraryExercise; onClose: () => void }) {
  const history = useLoad(() => api.exerciseHistory(e.key), [e.key]);
  const [table, setTable] = useState(false);
  const points = history.data?.points ?? [];
  const weighted = points.some((p) => p.top_weight_kg != null);
  const set = (x: { weight_kg: number | null; reps: number | string | null }) => `${x.weight_kg != null ? `${num(x.weight_kg)} kg × ` : ""}${x.reps ?? "–"}`;

  return (
    <Sheet title={e.name} onClose={onClose}>
      <div className="chips">
        <span className="tag">{PATTERN[e.pattern] ?? e.pattern}</span>
        {e.muscles.map((m) => <span key={m} className="tag">{m}</span>)}
        {e.equipment.map((m) => <span key={m} className="tag in">{m}</span>)}
        {!e.available && <span className="tag warn">{t("brak sprzętu")}</span>}
      </div>
      <Guide k={e.key} />
      <dl className="stats" style={{ marginTop: 0 }}>
        <div><dt>{t("Rekord (seria)")}</dt><dd>{e.best ? set(e.best) : "–"}</dd>{e.best && <small className="muted tiny">{shortDate(e.best.date)}</small>}</div>
        <div><dt>{t("Szacowany maks")}</dt><dd>{dec(e.best?.e1rm_kg)} <small>kg</small></dd></div>
        <div><dt>{t("Ostatnio")}</dt><dd>{e.last ? set(e.last) : "–"}</dd>{e.last && <small className="muted tiny">{shortDate(e.last.date)}</small>}</div>
      </dl>
      {!history.data ? <Loading error={history.error} retry={history.reload} /> : !points.length ? <Empty icon="trend">{t("Wykres pojawi się po pierwszym zapisanym treningu.")}</Empty> : (
        <>
          <div className="card-head" style={{ marginBottom: 0 }}><h3>{t("Progres")}</h3><button type="button" className="btn quiet small" onClick={() => setTable(!table)}>{table ? t("Wykres") : t("Tabela")}</button></div>
          {table ? (
            <div className="table-wrap"><table>
              <thead><tr><th>{t("Data")}</th><th>{t("Ciężar")}</th><th>{t("Powt.")}</th><th>e1RM</th><th>{t("Objętość")}</th></tr></thead>
              <tbody>{[...points].reverse().map((p) => <tr key={p.date}><td>{shortDate(p.date)}</td><td>{num(p.top_weight_kg)}</td><td>{int(p.reps)}</td><td>{dec(p.e1rm_kg)}</td><td>{int(p.volume_kg)}</td></tr>)}</tbody>
            </table></div>
          ) : weighted ? (
            <div>
              <Legend items={[{ name: t("Szacowany maks (kg)"), color: "var(--c-strength)" }, { name: t("Ciężar roboczy (kg)"), color: "var(--c-weight)" }]} />
              <TimeChart label={t("Progres: {name}", { name: e.name })} height={180} dates={points.map((p) => p.date)} series={[
                { name: t("Maks"), color: "var(--c-strength)", kind: "line", marks: true, values: points.map((p) => p.e1rm_kg), format: (v) => `${dec(v)} kg` },
                { name: t("Ciężar"), color: "var(--c-weight)", kind: "line", marks: true, values: points.map((p) => p.top_weight_kg), format: (v) => `${num(v)} kg` },
              ]} />
            </div>
          ) : (
            <TimeChart label={t("Powtórzenia: {name}", { name: e.name })} zero height={160} dates={points.map((p) => p.date)}
              series={[{ name: t("Powtórzenia"), color: "var(--c-strength)", kind: "bar", values: points.map((p) => p.reps), format: (v) => int(v) }]} />
          )}
        </>
      )}
    </Sheet>
  );
}

const split = (s: string) => s.split(",").map((x) => x.trim()).filter(Boolean);

function NewExercise({ onClose, onSaved }: { onClose: () => void; onSaved: () => Promise<unknown> }) {
  const [f, setF] = useState({ name: "", pattern: "squat", muscles: "", equipment: "", cue: "" });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const set = (k: keyof typeof f) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>) => setF({ ...f, [k]: e.target.value });
  return (
    <Sheet title={t("Własne ćwiczenie")} onClose={onClose}>
      <form className="form" onSubmit={async (e) => {
        e.preventDefault();
        setBusy(true); setError(null);
        try {
          await api.addExercise({ name: f.name.trim(), pattern: f.pattern, muscles: split(f.muscles), equipment: split(f.equipment), cue: f.cue.trim() || null });
          forgetGarminIndex();
          await onSaved(); onClose();
        } catch (err) { setError(errorText(err)); setBusy(false); }
      }}>
        <Field label={t("Nazwa")}><input value={f.name} onChange={set("name")} autoFocus /></Field>
        <Field label={t("Wzorzec ruchu")}><select value={f.pattern} onChange={set("pattern")}>{Object.entries(PATTERN).filter(([k]) => k !== "other").map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></Field>
        <Field label={t("Mięśnie (po przecinku)")}><input value={f.muscles} onChange={set("muscles")} placeholder={t("np. plecy, biceps")} /></Field>
        <Field label={t("Sprzęt (po przecinku, puste = bez sprzętu)")}><input value={f.equipment} onChange={set("equipment")} placeholder={t("np. hantle, ławka")} /></Field>
        <Field label={t("Wskazówka (opcjonalnie)")}><textarea rows={2} value={f.cue} onChange={set("cue")} /></Field>
        {error && <p className="note" role="alert">{error}</p>}
        <button className="btn primary block" disabled={busy || !f.name.trim()}>{t("Dodaj ćwiczenie")}</button>
      </form>
    </Sheet>
  );
}
