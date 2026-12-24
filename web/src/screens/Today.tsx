import { t as tr, plural } from "../i18n";
import { useState } from "react";
import { api, type BpData, type Meal, type MonitorItem, type Performance, type Plan, type Today as TodayData } from "../api";
import { BudgetBar, Meter, Sparkline } from "../charts";
import { ago, dec, int, longDate, num, parseNum, relDate, shortDate, signed, todayIso } from "../format";
import { FocusChips, MealSheet, MODE_NAME, readFocus, SOURCE_NAME, storeFocus, SyncResults, useSync, VERDICT } from "../shared";
import { Card, Empty, errorText, Field, Icon, Loading, Sheet, useLoad } from "../ui";
import { GoalStrip } from "./Goals";
import { Dials, hoursText, Journal, monitorCount } from "./perf/parts";
import { SleepCard } from "./Sleep";
import { BpEntry } from "./health/BloodPressure";
import { KIND } from "./training/labels";

export default function Today() {
  const today = useLoad(api.today);
  const meals = useLoad(() => api.meals(todayIso()));
  const weight = useLoad(() => api.weight(60));
  const plan = useLoad(() => api.plan());
  const targets = useLoad(api.targets);
  const sleep = useLoad(() => api.sleep(14));
  const perf = useLoad(() => api.performance());
  const bp = useLoad(() => api.bp(30));
  const [sheet, setSheet] = useState<"meal" | "burn" | "weight" | "bp" | Meal | null>(null);
  const reload = () => { void today.reload(); void meals.reload(); void weight.reload(); void plan.reload(); void targets.reload(); void sleep.reload(); void perf.reload(); void bp.reload(); };
  const t = today.data;

  const header = (date?: string) => (
    <header className="top">
      <div>
        <p className="kicker">{date ? longDate(date) : " "}</p>
        <h1>{tr("Dziś")}</h1>
      </div>
      <a className="icon-btn" href="#/ustawienia" aria-label={tr("Ustawienia")}><Icon name="gear" size={20} /></a>
    </header>
  );
  if (!t) return <>{header()}<Loading error={today.error} retry={reload} /></>;
  const e = t.energy;
  const over = e.remaining_kcal != null && e.remaining_kcal < 0;

  return (
    <div className="page">
      {header(t.date)}
      <Freshness items={t.freshness} onDone={reload} />
      {t.mode !== "normal" && <p style={{ marginBottom: 14 }}><a className="chip mode" href="#/ustawienia">{tr("Tryb: {mode}", { mode: MODE_NAME[t.mode] })}</a></p>}

      <div className="cols">
        <div className="col">
          <Hero t={t} p={perf.data} error={perf.error} />
          <BpShortcut data={bp.data} onAdd={() => setSheet("bp")} />
          <TodayPlan plan={plan.data} date={t.date} />

          <section className={`card insight tone-${t.insight.tone}`}>
            <span className="badge-icon"><Icon name={t.insight.tone === "warn" ? "warn" : t.insight.tone === "good" ? "check" : "info"} size={17} /></span>
            <div>
              <h2>{t.insight.title}</h2>
              <p>{t.insight.body}</p>
            </div>
          </section>

          <Journal />

          <Card title={tr("Bilans dnia")} action={<button type="button" className="btn small tinted" onClick={() => setSheet("meal")}><Icon name="plus" size={15} />{tr("Posiłek")}</button>}>
            {e.remaining_kcal != null ? (
              <p className="hero-num">{int(Math.abs(e.remaining_kcal))}<small>{over ? tr("kcal ponad budżet") : tr("kcal zostało")}</small></p>
            ) : (
              <>
                <p className="hero-num">{int(e.eaten_kcal)}<small>{e.eaten_kcal == null ? tr("brak wpisów o jedzeniu") : tr("kcal zjedzone")}</small></p>
                <p className="muted tiny">{tr("Bez prognozy wydatku nie liczę budżetu.")}</p>
              </>
            )}
            <BudgetBar eaten={e.eaten_kcal} budget={e.budget_kcal} burn={e.predicted_burn_kcal} low={e.burn_low} high={e.burn_high} />
            <div className="key3">
              <div><span className="lg"><i style={{ background: "var(--c-eaten)" }} />{tr("Zjedzone")}</span><b>{int(e.eaten_kcal)}</b><small>{e.source ? SOURCE_NAME[e.source] : tr("brak")}</small></div>
              <div><span className="lg"><i className="mark" />{tr("Budżet")}</span><b>{int(e.budget_kcal)}</b><small>{t.mode === "normal" ? tr("z deficytem") : tr("bez deficytu")}</small></div>
              <button type="button" className="tap" onClick={() => setSheet("burn")}>
                <span className="lg"><i className="hatch" />{tr("Prognoza")}</span><b>{int(e.predicted_burn_kcal)}</b>
                <small>{e.burn_override_kcal != null ? tr("ręczna · zmień") : e.burn_low != null ? `${int(e.burn_low)}–${int(e.burn_high)}` : tr("wpisz ręcznie")}</small>
              </button>
            </div>
            <div className="protein">
              <div><span>{tr("Białko")}</span><b>{int(e.protein_g)} <em>/ {int(e.protein_target_g)} g</em></b></div>
              <Meter value={e.protein_g} max={e.protein_target_g} color="var(--c-protein)" label={tr("Białko")} />
              <small>{e.protein_remaining_g == null ? tr("Brak danych o białku") : e.protein_remaining_g > 0 ? tr("Jeszcze {g} g", { g: int(e.protein_remaining_g) }) : tr("Cel zrobiony")}</small>
            </div>
          </Card>
        </div>

        <div className="col">
          <SleepCard data={sleep.data} error={sleep.error} />
          {perf.data && <MonitorLink items={perf.data.monitor} />}

          <Card title={tr("Posiłki")}>
            {meals.data?.meals.length ? (
              <ul className="list">
                {meals.data.meals.map((m) => (
                  <li key={m.id}>
                    <button type="button" onClick={() => setSheet(m)}>
                      <span className="grow"><b>{m.name}</b><small>{m.time ?? tr("bez godziny")} · {tr("B")} {int(m.protein_g)} g{m.confidence === "low" ? ` · ${tr("szacunek")}` : ""}</small></span>
                      <em>{int(m.kcal)} kcal</em><Icon name="chevron" size={14} />
                    </button>
                  </li>
                ))}
              </ul>
            ) : (
              <Empty icon="plus">{meals.error ?? (e.source === "fitatu" ? tr("Dzisiejsze posiłki są w Fitatu.") : tr("Nic jeszcze nie zapisane. Dodaj posiłek albo napisz do coacha."))}</Empty>
            )}
          </Card>

          <GoalStrip items={targets.data?.items ?? null} />

          <Card title={tr("Waga")} action={<button type="button" className="btn small tinted" onClick={() => setSheet("weight")}><Icon name="plus" size={15} />{tr("Pomiar")}</button>}>
            <div className="weight-head">
              <p className="big">{dec(t.weight.trend_kg)}<small>{tr("kg trend")}</small></p>
              <p className="muted">{tr("ostatnio {kg} kg", { kg: dec(t.weight.latest_kg) })}<br />{relDate(t.weight.latest_date)}</p>
            </div>
            <Sparkline values={weight.data?.points.map((p) => p.trend_kg) ?? []} color="var(--c-weight)" height={56} />
            <dl className="stats">
              <div><dt>{tr("7 dni")}</dt><dd>{signed(t.weight.change_7d_kg)} kg</dd></div>
              <div><dt>{tr("30 dni")}</dt><dd>{signed(t.weight.change_30d_kg)} kg</dd></div>
              <div><dt>{tr("Do celu {kg}", { kg: num(t.goal.weight_kg) })}</dt><dd>{dec(t.goal.remaining_kg)} kg</dd></div>
            </dl>
            <p className="muted foot">
              {t.goal.eta_date ? tr("Przy tym tempie ({pace} kg/tydz.) cel około {date}.", { pace: signed(t.goal.pace_kg_per_week, (n) => num(Math.round(n * 100) / 100)), date: shortDate(t.goal.eta_date) }) : tr("Za mało świeżych pomiarów, żeby przewidzieć termin.")}
            </p>
          </Card>
          <a className="card report-link tap" href="#/raport">
            <span className="badge-icon big-icon" style={{ "--c": "var(--c-sleep)" } as React.CSSProperties}><Icon name="list" size={20} /></span>
            <span><b>{tr("Raport tygodnia")}</b><small>{tr("Średnie, sukcesy i jeden cel na kolejny tydzień")}</small></span>
            <Icon name="chevron" size={16} />
          </a>
        </div>
      </div>

      {sheet === "meal" && <MealSheet onClose={() => setSheet(null)} onSaved={reload} />}
      {sheet && typeof sheet === "object" && <MealSheet meal={sheet} onClose={() => setSheet(null)} onSaved={reload} />}
      {sheet === "burn" && <NumberSheet title={tr("Prognoza wydatku")} label={tr("Całkowity wydatek dziś (kcal)")} initial={e.burn_override_kcal ?? e.predicted_burn_kcal}
        onClose={() => setSheet(null)} onSave={async (v) => { await api.setBurn(t.date, v); reload(); }}
        clear={e.burn_override_kcal != null ? tr("Wróć do prognozy automatycznej") : undefined} />}
      {sheet === "bp" && (
        <Sheet title={tr("Nowy pomiar")} onClose={() => setSheet(null)}>
          <p className="muted" style={{ marginBottom: 10 }}>{tr("Po 5 minutach spokojnego siedzenia, mankiet na wysokości serca.")}</p>
          <BpEntry onSaved={async () => { await bp.reload(); setSheet(null); }} />
        </Sheet>
      )}
      {sheet === "weight" && <NumberSheet title={tr("Dzisiejsza waga")} label={tr("Waga (kg), najlepiej rano na czczo")} initial={null}
        onClose={() => setSheet(null)} onSave={async (v) => { if (v != null) await api.addWeight(t.date, v); reload(); }} />}
    </div>
  );
}

/** One quiet line when data is fresh, one compact amber row when it is not. */
function Freshness({ items, onDone }: { items: TodayData["freshness"]; onDone: () => void }) {
  const sync = useSync(onDone);
  const connected = items.filter((f) => f.connected);
  const days = connected.map((f) => f.days_old ?? 999);
  const stale = !connected.length || days.some((d) => d > 1);
  const newest = Math.min(...days);
  const late = connected.filter((f) => (f.days_old ?? 999) > 1);
  const title = !connected.length ? tr("Źródła niepołączone")
    : newest > 1 ? (newest === 999 ? tr("Brak pobranych danych") : plural(newest, "Dane sprzed {n} dnia|Dane sprzed {n} dni|Dane sprzed {n} dni"))
    : tr("Nieaktualne: {sources}", { sources: late.map((f) => SOURCE_NAME[f.source]).join(", ") });
  const detail = items.map((f) => `${SOURCE_NAME[f.source]} ${f.connected ? ago(f.days_old) : tr("niepołączone")}`).join(" · ");
  return (
    <div className="sync-wrap">
      {stale ? (
        <div className="fresh stale">
          <Icon name="warn" size={20} />
          <span><b>{title}</b><small>{detail}</small></span>
          <button type="button" className={`btn small ${sync.busy ? "spinning" : ""}`} onClick={sync.run} disabled={sync.busy}><Icon name="sync" size={15} />{sync.busy ? tr("Trwa…") : tr("Synchronizuj")}</button>
        </div>
      ) : (
        <div className="fresh">
          <span><i className="dot" />{connected.map((f) => SOURCE_NAME[f.source]).join(", ")} · {ago(Math.max(...days))}</span>
          <button type="button" className={`btn small quiet ${sync.busy ? "spinning" : ""}`} onClick={sync.run} disabled={sync.busy}><Icon name="sync" size={15} />{sync.busy ? tr("Trwa…") : tr("Synchronizuj")}</button>
        </div>
      )}
      <SyncResults sync={sync} />
    </div>
  );
}

/** Recovery, strain and sleep, today's verdict and tonight's bedtime. */
function Hero({ t, p, error }: { t: TodayData; p: Performance | null; error: string | null }) {
  const r = t.readiness;
  const v = VERDICT[r.verdict];
  const unknown = p?.recovery.score == null && p?.strain.score == null && p?.sleep.performance_pct == null;
  const s = p?.sleep;
  return (
    <section className={`hero ${unknown ? "quiet" : ""}`} style={{ "--v": v.color } as React.CSSProperties}>
      <Dials p={p} />
      <div className="hero-verdict">
        {r.verdict !== "unknown" && <span className="verdict-pill"><Icon name={v.icon} size={14} />{v.word}</span>}
        <h2>{r.title}</h2>
        <p>{error ?? p?.recovery.summary ?? r.reasons.join(" · ")}</p>
      </div>
      {s?.recommended_bedtime && (
        <a className="bedtime tap" href="#/sen">
          <Icon name="moon" size={20} />
          <span><b>{tr("Dziś w łóżku o {time}", { time: s.recommended_bedtime })}</b><small>{tr("potrzeba {x}", { x: hoursText(s.need_h) })}{s.wake_time ? ` · ${tr("pobudka {time}", { time: s.wake_time })}` : ""}</small></span>
          <Icon name="chevron" size={14} />
        </a>
      )}
      {p?.data_date && p.data_date !== t.date && <p className="hero-foot">{tr("Dane z zegarka z {date}", { date: shortDate(p.data_date) })}</p>}
    </section>
  );
}

function MonitorLink({ items }: { items: MonitorItem[] }) {
  const c = monitorCount(items);
  if (!c.known) return null;
  const out = items.filter((m) => m.state === "above" || m.state === "below");
  return (
    <a className="card report-link tap" href="#/zdrowie">
      <span className="badge-icon big-icon" style={{ "--c": out.length ? "var(--v-easy)" : "var(--v-go)" } as React.CSSProperties}><Icon name="heart" size={20} /></span>
      <span><b>{tr("Monitor zdrowia: {in}/{known} w normie", { in: c.in, known: c.known })}</b><small>{out.length ? tr("Poza normą: {items}", { items: out.map((m) => m.label).join(", ") }) : tr("Wszystko w Twoim typowym zakresie")}</small></span>
      <Icon name="chevron" size={16} />
    </a>
  );
}

/** What the weekly plan says for today, with a quick way into a workout variant. */
function TodayPlan({ plan, date }: { plan: Plan | null; date: string }) {
  const next = useLoad(() => api.nextWorkout());
  const [focus, setFocus] = useState(readFocus);
  const day = plan?.days.find((d) => d.date === date);
  const options = next.data?.focus_options ?? [];
  if (!day && !options.length) return null;
  const pick = (f: typeof focus) => { storeFocus(f); setFocus(f); location.hash = "#/trening"; };
  const kind = KIND[day?.kind ?? "strength"];
  return (
    <section className={`card today-plan k-${day?.kind ?? "strength"}`}>
      <div className="row">
        <span className="badge-icon big-icon"><Icon name={kind.icon} size={22} /></span>
        <div>
          <p className="kicker">{day ? (day.status === "done" ? tr("Plan na dziś · zrobione") : tr("Plan na dziś")) : tr("Trening")}</p>
          <h2>{day?.title ?? next.data?.title}</h2>
          <p className="muted">{day ? [day.duration_min ? `${day.duration_min} min` : null, day.zone ? tr("strefa {zone}", { zone: day.zone }) : null].filter(Boolean).join(" · ") : tr("Siłownia")}</p>
        </div>
        <a className="btn small tinted" href="#/trening">{tr("Otwórz")}</a>
      </div>
      {day && (day.actual || day.detail) && <p className="muted detail">{day.actual ?? day.detail}</p>}
      {options.length > 0 && (
        <div>
          <p className="field-label">{tr("Siłownia dziś w wersji")}</p>
          <FocusChips options={options} value={focus} onChange={pick} />
        </div>
      )}
    </section>
  );
}

function BpShortcut({ data, onAdd }: { data: BpData | null; onAdd: () => void }) {
  const last = data ? [...data.readings].sort((a, b) => `${b.date}${b.time ?? ""}`.localeCompare(`${a.date}${a.time ?? ""}`))[0] : undefined;
  return (
    <button type="button" className="card report-link tap" onClick={onAdd} style={{ width: "100%", textAlign: "left" }}>
      <span className="badge-icon big-icon" style={{ "--c": "var(--c-strength)" } as React.CSSProperties}><Icon name="heart" size={20} /></span>
      <span><b>{tr("Zmierz ciśnienie")}</b><small>{last ? `${tr("Ostatni: {x}", { x: `${last.sys}/${last.dia}` })} · ${relDate(last.date)}` : tr("Brak pomiarów.")}</small></span>
      <Icon name="plus" size={18} />
    </button>
  );
}

function NumberSheet({ title, label, initial, onSave, onClose, clear }: {
  title: string; label: string; initial: number | null; onSave: (v: number | null) => Promise<void>; onClose: () => void; clear?: string;
}) {
  const [value, setValue] = useState(initial == null ? "" : String(initial));
  const [error, setError] = useState<string | null>(null);
  const save = async (v: number | null) => {
    try { await onSave(v); onClose(); } catch (e) { setError(errorText(e)); }
  };
  return (
    <Sheet title={title} onClose={onClose}>
      <form className="form" onSubmit={(e) => { e.preventDefault(); const n = parseNum(value); if (n == null || n <= 0) setError(tr("Wpisz liczbę.")); else void save(n); }}>
        <Field label={label}><input className="huge" inputMode="decimal" value={value} onChange={(e) => setValue(e.target.value)} autoFocus /></Field>
        {error && <p className="note" role="alert">{error}</p>}
        <button className="btn primary block">{tr("Zapisz")}</button>
        {clear && <button type="button" className="btn quiet block" onClick={() => save(null)}>{clear}</button>}
      </form>
    </Sheet>
  );
}
