import { t } from "../i18n";
import { useState } from "react";
import { api, type Target, type TargetInput, type TargetMetric, type TargetStatus } from "../api";
import { ProgressRing, TimeChart } from "../charts";
import { inputNum, num, parseNum, shortDate, todayIso } from "../format";
import { Card, ConfirmButton, Empty, errorText, Field, Icon, Loading, Segmented, Sheet, useLoad } from "../ui";

const PACE: Record<Target["pace"], { mark: string; word: string }> = {
  ahead: { mark: "↗", word: t("Przed planem") }, on: { mark: "✓", word: t("Zgodnie z planem") },
  behind: { mark: "!", word: t("Poniżej tempa") }, unknown: { mark: "?", word: t("Tempo nieznane") },
};
const STATUS_LABEL: Record<TargetStatus, string> = { active: t("Aktywne"), paused: t("Wstrzymane"), done: t("Zrobione"), archived: t("Archiwum") };

const value = (v: number | null | undefined, unit: string) => (v == null ? "–" : `${num(Math.round(v * 10) / 10)}${unit === "%" ? "%" : ""}`);
const unitLabel = (unit: string) => (unit === "%" ? "" : unit === "kroki" || unit === "steps" ? t("kroków") : unit);
const percent = (p: number | null) => (p == null ? "–" : `${Math.round(Math.max(0, Math.min(1, p)) * 100)}%`);
const Pace = ({ pace }: { pace: Target["pace"] }) => <span className={`pace ${pace}`}><i>{PACE[pace].mark}</i>{PACE[pace].word}</span>;

/** Active goals as small rings on "Dziś". */
export function GoalStrip({ items }: { items: Target[] | null }) {
  const active = (items ?? []).filter((g) => g.status === "active").sort((a, b) => Number(b.primary) - Number(a.primary));
  if (!active.length) return null;
  return (
    <div>
      <div className="section-title" style={{ marginBottom: 8 }}><h2>{t("Cele")}</h2><a className="link" href="#/cele">{t("Wszystkie")}<Icon name="chevron" size={14} /></a></div>
      <div className="goal-strip">
        {active.slice(0, 6).map((g) => (
          <a key={g.id} href="#/cele" className={`card tap g-${g.kind}`}>
            <ProgressRing value={g.progress} color="var(--c)" size={56} label={g.title}>{percent(g.progress)}</ProgressRing>
            <b>{g.title}</b>
            <small>{value(g.current_value, g.unit)} → {value(g.target_value, g.unit)} {unitLabel(g.unit)}</small>
          </a>
        ))}
      </div>
    </div>
  );
}

export default function Goals() {
  const targets = useLoad(api.targets);
  const [status, setStatus] = useState<TargetStatus>("active");
  const [open, setOpen] = useState<number | null>(null);
  const [edit, setEdit] = useState<Target | "new" | "weight" | null>(null);
  const items = targets.data?.items ?? [];
  const shown = items.filter((g) => g.status === status).sort((a, b) => Number(b.primary) - Number(a.primary));
  const selected = items.find((g) => g.id === open) ?? null;

  return (
    <div className="page">
      <header className="top">
        <div><p className="kicker">{t("Dokąd idziesz")}</p><h1>{t("Cele")}</h1></div>
        <button type="button" className="btn primary small" onClick={() => setEdit("new")}><Icon name="plus" size={15} />{t("Nowy cel")}</button>
      </header>
      <div className="seg-row">
        <Segmented label={t("Status")} className="tight" value={status} onChange={setStatus} options={(Object.keys(STATUS_LABEL) as TargetStatus[]).map((s) => ({ value: s, label: STATUS_LABEL[s] }))} />
      </div>

      {!targets.data ? <Loading error={targets.error} retry={targets.reload} /> : (
        <div className="cols">
          {status === "active" && !items.some((g) => g.primary) && (
            <Card title={t("Waga docelowa")}>
              <Empty icon="trend" action={<button type="button" className="btn small tinted" onClick={() => setEdit("weight")}>{t("Ustaw")}</button>}>{t("Nie masz jeszcze celu wagowego.")}</Empty>
            </Card>
          )}
          {shown.map((g) => <GoalCard key={g.id} goal={g} onOpen={() => setOpen(g.id)} />)}
          {!shown.length && (status !== "active" || items.some((g) => g.primary)) && (
            <Card><Empty icon="target">{status === "active" ? t("Brak aktywnych celów.") : t("Nic w sekcji „{section}”.", { section: STATUS_LABEL[status] })}</Empty></Card>
          )}
        </div>
      )}

      {selected && !edit && <GoalDetail goal={selected} onClose={() => setOpen(null)} onEdit={() => setEdit(selected)} onChanged={targets.reload} />}
      {edit === "weight" && <WeightGoalSheet onClose={() => setEdit(null)} onSaved={targets.reload} />}
      {edit && edit !== "weight" && <GoalForm goal={edit === "new" ? null : edit} onClose={() => setEdit(null)} onSaved={targets.reload} />}
    </div>
  );
}

function GoalCard({ goal: g, onOpen }: { goal: Target; onOpen: () => void }) {
  return (
    <button type="button" className={`card goal tap g-${g.kind} ${g.primary ? "primary" : ""}`} onClick={onOpen}>
      <span className="goal-main">
        <ProgressRing value={g.progress} color="var(--c)" size={g.primary ? 104 : 76} stroke={g.primary ? 11 : 8} label={g.title}>
          <span style={{ fontSize: g.primary ? 22 : 16 }}>{percent(g.progress)}</span>
        </ProgressRing>
        <span className="grow" style={{ display: "block" }}>
          {g.primary && <span className="kicker">{t("Cel główny")}</span>}
          <h2>{g.title}</h2>
          <span className="values" style={{ display: "block" }}>{value(g.current_value, g.unit)}<small> {t("z {x}", { x: value(g.target_value, g.unit) })} {unitLabel(g.unit)}</small></span>
          <span className="goal-meta">
            <Pace pace={g.pace} />
            {g.deadline && <span>{t("do {date}", { date: shortDate(g.deadline) })}</span>}
          </span>
        </span>
      </span>
    </button>
  );
}

function GoalDetail({ goal: g, onClose, onEdit, onChanged }: { goal: Target; onClose: () => void; onEdit: () => void; onChanged: () => Promise<unknown> | unknown }) {
  const [error, setError] = useState<string | null>(null);
  const [manual, setManual] = useState("");
  const act = async (fn: () => Promise<unknown>, close = false) => {
    setError(null);
    try { await fn(); await onChanged(); if (close) onClose(); } catch (e) { setError(errorText(e)); }
  };
  const set = (status: TargetStatus) => act(() => api.editTarget(g.id, { status }), true);
  const history = g.history.filter((p) => p.value != null);

  return (
    <Sheet title={g.title} onClose={onClose}>
      <div className={`goal-main g-${g.kind}`}>
        <ProgressRing value={g.progress} color="var(--c)" size={96} stroke={10} label={g.title}><span style={{ fontSize: 20 }}>{percent(g.progress)}</span></ProgressRing>
        <div className="grow goal">
          <p className="values">{value(g.current_value, g.unit)}<small> {t("z {x}", { x: value(g.target_value, g.unit) })} {unitLabel(g.unit)}</small></p>
          <div className="goal-meta"><Pace pace={g.pace} />{g.status !== "active" && <span className="tag">{STATUS_LABEL[g.status]}</span>}</div>
        </div>
      </div>
      <dl className={`stats g-${g.kind}`} style={{ marginTop: 0 }}>
        <div><dt>{t("Start {date}", { date: shortDate(g.start_date) })}</dt><dd>{value(g.start_value, g.unit)}</dd></div>
        <div><dt>{t("Potrzebne tempo")}</dt><dd>{g.required_per_week == null ? "–" : <>{value(g.required_per_week, g.unit)} <small>{t("/tydz.")}</small></>}</dd></div>
        <div><dt>{t("Termin")}</dt><dd>{g.deadline ? shortDate(g.deadline) : t("bez")}</dd></div>
      </dl>
      {history.length ? (
        <div className={`g-${g.kind}`}>
          <TimeChart label={t("Historia: {name}", { name: g.title })} fitRef height={170} dates={history.map((p) => p.date)}
            refLine={{ value: g.target_value, label: t("cel {x}", { x: value(g.target_value, g.unit) }) }}
            series={[{ name: t("Wartość"), color: "var(--c)", kind: "line", area: true, values: history.map((p) => p.value), format: (v) => `${value(v, g.unit)} ${unitLabel(g.unit)}` }]} />
        </div>
      ) : <Empty icon="trend">{t("Historia pojawi się po pierwszych pomiarach.")}</Empty>}
      {g.note && <p className="muted">{g.note}</p>}
      {g.metric === "manual" && (
        <form className="inline-add" onSubmit={(e) => { e.preventDefault(); const n = parseNum(manual); if (n != null) void act(() => api.editTarget(g.id, { current_value: n })).then(() => setManual("")); }}>
          <input inputMode="decimal" value={manual} onChange={(e) => setManual(e.target.value)} placeholder={`${t("Nowa wartość")} ${unitLabel(g.unit)}`} aria-label={t("Nowa wartość")} />
          <button className="btn primary" disabled={parseNum(manual) == null}>{t("Zapisz")}</button>
        </form>
      )}
      {error && <p className="note" role="alert">{error}</p>}
      <button type="button" className="btn primary block" onClick={onEdit}><Icon name="edit" size={17} />{t("Edytuj")}</button>
      <div className="row2">
        {g.status === "active"
          ? <button type="button" className="btn" onClick={() => set("paused")}><Icon name="pause" size={16} />{t("Wstrzymaj")}</button>
          : <button type="button" className="btn" onClick={() => set("active")}><Icon name="play" size={16} />{t("Wznów")}</button>}
        {g.status !== "done"
          ? <button type="button" className="btn" onClick={() => set("done")}><Icon name="check" size={16} />{t("Zrobione")}</button>
          : <button type="button" className="btn" onClick={() => set("archived")}><Icon name="archive" size={16} />{t("Archiwizuj")}</button>}
      </div>
      {g.status !== "archived" && g.status !== "done" && <button type="button" className="btn quiet block" onClick={() => set("archived")}>{t("Przenieś do archiwum")}</button>}
      {!g.primary && <ConfirmButton className="btn quiet block danger" label={t("Usuń cel")} confirm={t("Stuknij jeszcze raz, aby usunąć")} onConfirm={() => act(() => api.deleteTarget(g.id), true)} />}
    </Sheet>
  );
}

function WeightGoalSheet({ onClose, onSaved }: { onClose: () => void; onSaved: () => Promise<unknown> | unknown }) {
  const [kg, setKg] = useState("");
  const [date, setDate] = useState("");
  const [error, setError] = useState<string | null>(null);
  return (
    <Sheet title={t("Waga docelowa")} onClose={onClose}>
      <form className="form" onSubmit={(e) => {
        e.preventDefault();
        const n = parseNum(kg);
        if (n == null || n < 40 || n > 200) return setError(t("Podaj wagę od 40 do 200 kg."));
        api.saveGoals({ goal_weight_kg: n, goal_date: date }).then(() => { void onSaved(); onClose(); }, (err) => setError(errorText(err)));
      }}>
        <Field label={t("Waga docelowa (kg)")}><input className="huge" inputMode="decimal" value={kg} onChange={(e) => setKg(e.target.value)} autoFocus /></Field>
        <Field label={t("Termin (opcjonalnie)")}><input type="date" min={todayIso()} value={date} onChange={(e) => setDate(e.target.value)} /></Field>
        {error && <p className="note" role="alert">{error}</p>}
        <button className="btn primary block">{t("Zapisz")}</button>
      </form>
    </Sheet>
  );
}

function GoalForm({ goal, onClose, onSaved }: { goal: Target | null; onClose: () => void; onSaved: () => Promise<unknown> | unknown }) {
  const metrics = useLoad(api.targetMetrics);
  const [metric, setMetric] = useState(goal?.metric ?? "");
  const [title, setTitle] = useState(goal?.title ?? "");
  const [target, setTarget] = useState(goal ? inputNum(goal.target_value) : "");
  const [start, setStart] = useState(inputNum(goal?.start_value));
  const [unit, setUnit] = useState(goal?.unit ?? "");
  const [deadline, setDeadline] = useState(goal?.deadline ?? "");
  const [note, setNote] = useState(goal?.note ?? "");
  const [query, setQuery] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const info: TargetMetric | undefined = metrics.data?.items.find((m) => m.key === metric);
  const manual = metric === "manual";

  const save = async (e: React.FormEvent) => {
    e.preventDefault();
    const goalValue = parseNum(target);
    if (goalValue == null || goalValue < 0) return setError(t("Podaj wartość docelową."));
    const body: TargetInput = { target_value: goalValue, deadline: deadline || null, note: note.trim() };
    if (title.trim()) body.title = title.trim();
    const s = parseNum(start);
    if (s != null && s !== goal?.start_value) body.start_value = s;
    if (manual) body.unit = unit.trim();
    if (!goal) {
      body.metric = metric;
      if (manual && s != null) body.current_value = s;
    }
    setBusy(true); setError(null);
    try {
      if (goal) await api.editTarget(goal.id, body);
      else await api.addTarget(body);
      await onSaved(); onClose();
    } catch (err) { setError(errorText(err)); setBusy(false); }
  };

  // Step 1 of a new goal: choose what to measure.
  if (!goal && !metric) {
    const list = (metrics.data?.items ?? []).filter((m) => m.label.toLowerCase().includes(query.toLowerCase()));
    return (
      <Sheet title={t("Co chcesz poprawić?")} onClose={onClose}>
        {!metrics.data ? <Loading error={metrics.error} retry={metrics.reload} /> : (
          <>
            <div className="search"><Icon name="search" size={18} /><input value={query} onChange={(e) => setQuery(e.target.value)} placeholder={t("Szukaj, np. przysiad, kroki")} aria-label={t("Szukaj wskaźnika")} /></div>
            <ul className="list">
              {list.map((m) => (
                <li key={m.key}>
                  <button type="button" onClick={() => setMetric(m.key)}>
                    <span className="grow"><b>{m.label}</b><small>{m.current == null ? t("brak aktualnej wartości") : `${t("teraz {x}", { x: value(m.current, m.unit) })} ${unitLabel(m.unit)}`}</small></span>
                    <Icon name="chevron" size={14} />
                  </button>
                </li>
              ))}
              {!list.length && <li><p className="muted">{t("Nic nie pasuje.")}</p></li>}
            </ul>
          </>
        )}
      </Sheet>
    );
  }

  const u = manual ? unit : unitLabel(info?.unit ?? goal?.unit ?? "");
  return (
    <Sheet title={goal ? t("Edytuj cel") : t("Nowy cel")} onClose={onClose}>
      <form className="form" onSubmit={save}>
        {!goal && (
          <button type="button" className="chip" onClick={() => setMetric("")}><Icon name="back" size={14} />{info?.label}</button>
        )}
        {info && !manual && <p className="muted">{t("Teraz: {x}", { x: `${value(info.current, info.unit)} ${unitLabel(info.unit)}` })}. {info.direction === "up" ? t("Lepiej znaczy więcej.") : t("Lepiej znaczy mniej.")}</p>}
        <Field label={`${t("Wartość docelowa")}${u ? ` (${u})` : ""}`}><input className="huge" inputMode="decimal" value={target} onChange={(e) => setTarget(e.target.value)} autoFocus /></Field>
        <Field label={t("Nazwa (opcjonalnie)")}><input value={title} onChange={(e) => setTitle(e.target.value)} placeholder={info?.label ?? t("Nazwa celu")} /></Field>
        {(manual || goal) && (
          <div className="row2">
            <Field label={t("Wartość startowa")}><input inputMode="decimal" value={start} onChange={(e) => setStart(e.target.value)} placeholder={t("automatycznie")} /></Field>
            {manual && <Field label={t("Jednostka")}><input value={unit} onChange={(e) => setUnit(e.target.value)} placeholder={t("np. cm")} /></Field>}
          </div>
        )}
        <Field label={t("Termin (opcjonalnie)")}><input type="date" value={deadline} onChange={(e) => setDeadline(e.target.value)} /></Field>
        {deadline && <button type="button" className="btn quiet small" onClick={() => setDeadline("")}>{t("Usuń termin")}</button>}
        <Field label={t("Notatka")}><textarea rows={2} value={note} onChange={(e) => setNote(e.target.value)} /></Field>
        {error && <p className="note" role="alert">{error}</p>}
        <button className="btn primary block" disabled={busy || !target.trim()}>{goal ? t("Zapisz") : t("Dodaj cel")}</button>
      </form>
    </Sheet>
  );
}
