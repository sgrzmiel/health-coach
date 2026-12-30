import { t, LOCALE } from "../../i18n";
import { useState } from "react";
import { api, type NextWorkout, type PlanDay, type PlanKind, type PlanSettings } from "../../api";
import { ProgressRing } from "../../charts";
import { longDate, mondayOf, parseDate, parseNum, shortDate, todayIso, WEEKDAY, weekdayShort } from "../../format";
import { errorText, Field, Fold, Icon, Loading, Segmented, Sheet, Stepper, useLoad } from "../../ui";
import type { Draft } from "./draft";
import { CARDIO_TYPE, KIND, PLAN_STATUS } from "./labels";
import TodayWorkout from "./TodayWorkout";

type Start = (w: NextWorkout | null) => void;
// 1 January 2024 was a Monday.
const LONG_WEEKDAY = Array.from({ length: 7 }, (_, i) => new Date(2024, 0, 1 + i).toLocaleDateString(LOCALE, { weekday: "long" }));

export default function Week({ draft, onStart }: { draft: Draft | null; onStart: Start }) {
  const [shift, setShift] = useState(0);
  const start = mondayOf(new Date(), shift);
  const plan = useLoad(() => api.plan(start), [start]);
  const [openDate, setOpenDate] = useState<string | null>(null);
  const [settings, setSettings] = useState(false);
  const p = plan.data?.week_start === start ? plan.data : null;
  const open = p?.days.find((d) => d.date === openDate) ?? null;
  const end = parseDate(start);
  end.setDate(end.getDate() + 6);

  const planned = shift === 0 ? p?.days.find((d) => d.date === todayIso()) : undefined;
  const strengthDay = planned?.kind === "strength" ? planned : null;
  const workoutFirst = !!strengthDay && strengthDay.status !== "done";
  const session = shift === 0 && (plan.data || plan.error) ? (
    <div key="today" className="wk-today"><TodayWorkout dayId={strengthDay?.day_id} draft={draft} onStart={onStart} /></div>
  ) : null;

  return (
    <div className="week-layout">
      {workoutFirst && session}
      <div key="week" className="wk-week">
        <div className="weeknav">
          <button type="button" className="icon-btn" aria-label={t("Poprzedni tydzień")} onClick={() => setShift(shift - 1)}><Icon name="back" size={18} /></button>
          <div>
            <b>{shift === 0 ? t("Ten tydzień") : shift === 1 ? t("Następny tydzień") : shift === -1 ? t("Poprzedni tydzień") : t("Tydzień")}</b>
            <small>{shortDate(start)} – {end.toLocaleDateString(LOCALE, { day: "numeric", month: "short" })}</small>
          </div>
          <button type="button" className="icon-btn" aria-label={t("Następny tydzień")} onClick={() => setShift(shift + 1)}><Icon name="chevron" size={18} /></button>
        </div>
        {!p ? <Loading error={plan.error} retry={plan.reload} /> : (
          <div className="card week-card">
            <div className="plan-summary">
              <ProgressRing value={p.summary.planned ? p.summary.done / p.summary.planned : null} color="var(--c-strength)" size={56} stroke={7} label={t("Zrobione treningi")}>
                {p.summary.done}/{p.summary.planned}
              </ProgressRing>
              <dl>
                <div><dt>{t("Siła")}</dt><dd>{p.summary.strength}<small>×</small></dd></div>
                <div><dt>{t("Kondycja")}</dt><dd>{p.summary.cardio}<small>×</small></dd></div>
                <div><dt>{t("Strefa 2")}</dt><dd>{p.summary.z2_min}<small> min</small></dd></div>
              </dl>
            </div>
            <div className="days">
              {p.days.map((d) => <DayRow key={d.date} d={d} onOpen={() => setOpenDate(d.date)} />)}
            </div>
          </div>
        )}
      </div>
      {!workoutFirst && session}
      <div key="more" className="wk-more">
        {p && !!p.rationale.length && (
          <Fold title={t("Dlaczego tak")}>
            <ul className="list">{p.rationale.map((r, i) => <li key={i} className="muted" style={{ padding: "8px 0" }}>{r}</li>)}</ul>
          </Fold>
        )}
        <button type="button" className="btn block" onClick={() => setSettings(true)}><Icon name="gear" size={18} />{t("Ustawienia planu")}</button>
      </div>
      {open && <DaySheet key={open.date} day={open} draft={draft} onStart={onStart} onClose={() => setOpenDate(null)} onSaved={plan.reload} />}
      {settings && <SettingsSheet onClose={() => setSettings(false)} onSaved={plan.reload} />}
    </div>
  );
}

function DayRow({ d, onOpen }: { d: PlanDay; onOpen: () => void }) {
  const today = d.date === todayIso();
  const meta = [d.duration_min ? `${d.duration_min} min` : null, d.zone && d.kind === "cardio" ? `Z${d.zone}` : null, d.actual ?? d.detail].filter(Boolean).join(" · ");
  // done and missed read as part of the meta line, so the title keeps the full row width
  const status = d.status === "done" || d.status === "missed" ? PLAN_STATUS[d.status] : d.overridden && d.status === "planned" ? t("Zmienione") : null;
  return (
    <button type="button" className={`day tap k-${d.kind} ${today ? "is-today" : ""} ${d.kind === "rest" ? "is-rest" : ""} ${d.status === "missed" ? "is-missed" : ""}`} onClick={onOpen}>
      <span className="day-date"><small>{weekdayShort(d.date)}</small><b>{parseDate(d.date).getDate()}</b></span>
      <span className="badge-icon"><Icon name={KIND[d.kind].icon} size={18} /></span>
      <span>
        <h3>{d.title}</h3>
        {(meta || status) && (
          <p className="day-meta">
            {status && <span className={`st ${d.status}`}>{d.status === "done" && <Icon name="check" size={12} />}{status}</span>}
            {meta}
          </p>
        )}
      </span>
      <span>
        {d.status === "today" ? <span className="state-tag today">{PLAN_STATUS.today}</span> : <Icon name="chevron" size={14} />}
      </span>
    </button>
  );
}

function DaySheet({ day, draft, onStart, onClose, onSaved }: { day: PlanDay; draft: Draft | null; onStart: Start; onClose: () => void; onSaved: () => Promise<unknown> }) {
  const [editing, setEditing] = useState(false);
  const [f, setF] = useState({ kind: day.kind, title: day.title, detail: day.detail, duration: day.duration_min ? String(day.duration_min) : "", zone: day.zone ?? 0, day_id: day.day_id ?? "" });
  const program = useLoad(api.program);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const run = async (fn: () => Promise<unknown>) => {
    setBusy(true); setError(null);
    try { await fn(); await onSaved(); onClose(); }
    catch (e) { setError(errorText(e)); setBusy(false); }
  };
  const start = async () => {
    if (draft) return onStart(null);
    setBusy(true); setError(null);
    try { onStart(await api.nextWorkout(day.day_id)); }
    catch (e) { setError(errorText(e)); setBusy(false); }
  };
  const setKind = (kind: PlanKind) => {
    // a title that only repeats the old kind follows the new one
    const auto = f.title === day.title || Object.values(KIND).some((k) => k.label === f.title) || !f.title.trim();
    setF({ ...f, kind, title: auto ? (kind === day.kind ? day.title : KIND[kind].label) : f.title });
  };

  return (
    <Sheet title={longDate(day.date).replace(/^./, (c) => c.toUpperCase())} onClose={onClose}>
      <div className={`today-plan k-${day.kind}`}>
        <div className="row">
          <span className="badge-icon big-icon"><Icon name={KIND[day.kind].icon} size={22} /></span>
          <div>
            <p className="kicker">{PLAN_STATUS[day.status]}{day.overridden ? t(" · zmienione ręcznie") : ""}</p>
            <h2>{day.title}</h2>
            <p className="muted">{[day.duration_min ? `${day.duration_min} min` : null, day.zone ? t("strefa {zone}", { zone: day.zone }) : null].filter(Boolean).join(" · ")}</p>
          </div>
        </div>
        {day.detail && <p>{day.detail}</p>}
        {day.actual && <p className="muted">{t("Wykonane: {x}", { x: day.actual })}</p>}
      </div>
      {day.kind === "strength" && day.status !== "done" && (
        <button type="button" className="btn primary block" disabled={busy} onClick={start}><Icon name="play" size={16} />{draft ? t("Wróć do treningu w toku") : t("Zacznij ten trening")}</button>
      )}
      {!editing ? (
        <button type="button" className="btn block" onClick={() => setEditing(true)}><Icon name="edit" size={17} />{t("Zmień plan na ten dzień")}</button>
      ) : (
        <form className="form" onSubmit={(e) => {
          e.preventDefault();
          if (!f.title.trim()) return setError(t("Podaj tytuł."));
          const minutes = parseNum(f.duration);
          void run(() => api.overrideDay({
            date: day.date, kind: f.kind, title: f.title.trim(), detail: f.detail.trim(),
            duration_min: minutes == null ? null : Math.round(minutes), zone: f.zone || null,
            day_id: f.kind === "strength" ? f.day_id || null : null,
          }));
        }}>
          <Segmented label={t("Rodzaj")} className="tight" value={f.kind} onChange={setKind} options={(Object.keys(KIND) as PlanKind[]).map((k) => ({ value: k, label: KIND[k].label }))} />
          {f.kind === "strength" && !!program.data?.days.length && (
            <Field label={t("Dzień programu")}>
              <select value={f.day_id} onChange={(e) => setF({ ...f, day_id: e.target.value })}>
                <option value="">{t("domyślny")}</option>
                {program.data.days.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
              </select>
            </Field>
          )}
          <Field label={t("Tytuł")}><input value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} /></Field>
          <Field label={t("Opis")}><textarea rows={2} value={f.detail} onChange={(e) => setF({ ...f, detail: e.target.value })} /></Field>
          <Field label={t("Czas (min)")}><input inputMode="numeric" value={f.duration} onChange={(e) => setF({ ...f, duration: e.target.value })} /></Field>
          {f.kind !== "rest" && f.kind !== "strength" && (
            <Stepper label={t("Strefa tętna")} value={f.zone} onChange={(zone) => setF({ ...f, zone })} max={5} format={(v) => (v ? `Z${v}` : t("brak"))} />
          )}
          <button className="btn primary block" disabled={busy}>{t("Zapisz zmianę")}</button>
        </form>
      )}
      {day.overridden && <button type="button" className="btn quiet block" disabled={busy} onClick={() => run(() => api.resetDay(day.date))}>{t("Przywróć plan automatyczny")}</button>}
      {error && <p className="note" role="alert">{error}</p>}
    </Sheet>
  );
}

function SettingsSheet({ onClose, onSaved }: { onClose: () => void; onSaved: () => Promise<unknown> }) {
  const loaded = useLoad(api.planSettings);
  const [form, setForm] = useState<PlanSettings | null>(null);
  const [error, setError] = useState<string | null>(null);
  const f = form ?? loaded.data;
  const toggle = <T,>(list: T[], v: T) => (list.includes(v) ? list.filter((x) => x !== v) : [...list, v]);

  return (
    <Sheet title={t("Ustawienia planu")} onClose={onClose}>
      {!f ? <Loading error={loaded.error} retry={loaded.reload} /> : (
        <form className="form" style={{ gap: 16 }} onSubmit={(e) => {
          e.preventDefault();
          api.savePlanSettings(f).then(async () => { await onSaved(); onClose(); }, (err) => setError(errorText(err)));
        }}>
          <Stepper label={t("Siła w tygodniu")} value={f.strength_per_week} max={4} onChange={(v) => setForm({ ...f, strength_per_week: v })} format={(v) => `${v}×`} />
          <Stepper label={t("Kondycja w tygodniu")} value={f.cardio_per_week} max={5} onChange={(v) => setForm({ ...f, cardio_per_week: v })} format={(v) => `${v}×`} />
          <div>
            <span className="field-label">{t("Preferowane dni siłowni")}</span>
            <div className="chips">
              {WEEKDAY.map((d, i) => <button key={d} type="button" className="chip" aria-pressed={f.strength_weekdays.includes(i)} onClick={() => setForm({ ...f, strength_weekdays: toggle(f.strength_weekdays, i).sort() })}>{d}</button>)}
            </div>
          </div>
          <Field label={t("Dzień długiej jazdy")}>
            <select value={f.long_weekday} onChange={(e) => setForm({ ...f, long_weekday: Number(e.target.value) })}>
              {LONG_WEEKDAY.map((d, i) => <option key={d} value={i}>{d}</option>)}
            </select>
          </Field>
          <div>
            <span className="field-label">{t("Rodzaje kondycji")}</span>
            <div className="chips">
              {Object.entries(CARDIO_TYPE).map(([k, label]) => <button key={k} type="button" className="chip" aria-pressed={f.cardio_types.includes(k)} onClick={() => setForm({ ...f, cardio_types: toggle(f.cardio_types, k) })}>{label}</button>)}
            </div>
          </div>
          {error && <p className="note" role="alert">{error}</p>}
          <button className="btn primary block">{t("Zapisz")}</button>
        </form>
      )}
    </Sheet>
  );
}
