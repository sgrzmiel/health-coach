import { t as tr, plural } from "../i18n";
import { useEffect, useState } from "react";
import { api, type BpData, type Meal, type Movement, type Performance, type Plan, type Today as TodayData } from "../api";
import { BudgetBar, Meter, Sparkline } from "../charts";
import { ago, dec, int, longDate, parseNum, relDate, shortDate, signed, todayIso } from "../format";
import { MealSheet, MODE_NAME, SOURCE_NAME, SyncResults, useSync, VERDICT } from "../shared";
import { errorText, Field, Icon, Loading, Sheet, useLoad, type IconName } from "../ui";
import { Dials, hoursText, Journal, monitorCount } from "./perf/parts";
import { BpEntry } from "./health/BloodPressure";
import { KIND } from "./training/labels";
import Reviews from "../Reviews";

type Open = "food" | "meal" | "burn" | "weight" | "bp" | "journal" | Meal | null;

/** "What should I do today and how am I doing" above the fold; everything else one tap away. */
export default function Today() {
  const today = useLoad(api.today);
  const meals = useLoad(() => api.meals(todayIso()));
  const weight = useLoad(() => api.weight(60));
  const plan = useLoad(() => api.plan());
  const targets = useLoad(api.targets);
  const sleep = useLoad(() => api.sleep(14));
  const perf = useLoad(() => api.performance());
  const bp = useLoad(() => api.bp(30));
  const journal = useLoad(() => api.journal(todayIso()));
  const move = useLoad(() => api.movement("week"));
  const [sheet, setSheet] = useState<Open>(null);
  const reload = () => { void move.reload(); void today.reload(); void meals.reload(); void weight.reload(); void plan.reload(); void targets.reload(); void sleep.reload(); void perf.reload(); void bp.reload(); };
  const sync = useSync(reload);
  // The watch data for today goes stale within hours: re-read just today when the screen opens.
  useEffect(() => {
    api.refreshToday().then((r) => { if (r.refreshed) { void today.reload(); void move.reload(); } }).catch(() => {});
  }, []); // eslint-disable-line react-hooks/exhaustive-deps
  const t = today.data;
  const fresh = freshness(t?.freshness ?? []);

  const header = (
    <header className="top">
      <div>
        <p className="kicker">{t ? longDate(t.date) : " "}</p>
        <h1>{tr("Dziś")}</h1>
      </div>
      <div className="top-actions">
        {t && (
          <button type="button" className={`icon-btn sync-btn ${fresh.stale ? "old" : ""} ${sync.busy ? "spinning" : ""}`} onClick={sync.run} disabled={sync.busy}
            aria-label={`${tr("Synchronizuj")}. ${fresh.detail}`} title={fresh.detail}>
            <Icon name="sync" size={20} />
          </button>
        )}
        <a className="icon-btn" href="#/ustawienia" aria-label={tr("Ustawienia")}><Icon name="gear" size={20} /></a>
      </div>
    </header>
  );
  if (!t) return <>{header}<Loading error={today.error} retry={reload} /></>;

  const e = t.energy;
  const insight = (
    <section className={`card insight tone-${t.insight.tone}`}>
      <span className="badge-icon"><Icon name={t.insight.tone === "warn" ? "warn" : t.insight.tone === "good" ? "check" : "info"} size={17} /></span>
      <div><h2>{t.insight.title}</h2><p>{t.insight.body}</p></div>
    </section>
  );
  const monitor = perf.data?.monitor ?? [];
  const vitals = monitorCount(monitor);
  const out = monitor.filter((m) => m.state === "above" || m.state === "below");

  return (
    <div className="page today">
      {header}
      {(fresh.stale || sync.results || sync.error) && (
        <div className="sync-wrap">
          {fresh.stale && (
            <div className="fresh stale">
              <Icon name="warn" size={20} />
              <span><b>{fresh.title}</b><small>{fresh.detail}</small></span>
              <button type="button" className={`btn small ${sync.busy ? "spinning" : ""}`} onClick={sync.run} disabled={sync.busy}><Icon name="sync" size={15} />{sync.busy ? tr("Trwa…") : tr("Synchronizuj")}</button>
            </div>
          )}
          <SyncResults sync={sync} />
        </div>
      )}
      {t.mode !== "normal" && <p style={{ marginBottom: 12 }}><a className="chip mode" href="#/ustawienia">{tr("Tryb: {mode}", { mode: MODE_NAME[t.mode] })}</a></p>}

      <div className="cols">
        <div className="col">
          <Hero t={t} p={perf.data} error={perf.error} />
          {t.insight.tone === "warn" && insight}
          {out.length > 0 && (
            <a className="card alert-row tap" href="#/zdrowie">
              <Icon name="warn" size={20} />
              <span><b>{tr("Monitor zdrowia: {in}/{known} w normie", { in: vitals.in, known: vitals.known })}</b><small>{tr("Poza normą: {items}", { items: out.map((m) => m.label).join(", ") })}</small></span>
              <Icon name="chevron" size={14} />
            </a>
          )}
          <TodayPlan plan={plan.data} date={t.date} />
          <Reviews days={2} />
          <Burn e={e} onOpen={() => setSheet("food")} />
          <Food e={e} onOpen={() => setSheet("food")} />
          <Walk data={move.data} />
          <QuickLog t={t} bp={bp.data} meals={meals.data?.meals.length ?? 0} onOpen={setSheet} />
        </div>

        <div className="col">
          <section className="card overview" aria-label={tr("Więcej o Tobie")}>
            <ul className="list">
              <Row href="#/zdrowie/trendy" icon="scale" color="var(--c-weight)" title={tr("Waga")}
                sub={t.goal.eta_date ? tr("cel ok. {date}", { date: shortDate(t.goal.eta_date) }) : t.weight.change_30d_kg != null ? tr("30 dni: {x} kg", { x: signed(t.weight.change_30d_kg) }) : relDate(t.weight.latest_date)}
                chart={weight.data && weight.data.points.filter((p) => p.trend_kg != null).length > 1 ? <Sparkline values={weight.data.points.map((p) => p.trend_kg)} color="var(--c-weight)" height={26} /> : undefined}
                value={t.weight.trend_kg == null ? undefined : `${dec(t.weight.trend_kg)} kg`} note={tr("trend")} />
              <Row href="#/sen" icon="moon" color="var(--c-sleep)" title={tr("Sen")}
                sub={perf.data?.sleep.recommended_bedtime ? tr("Dziś w łóżku o {time}", { time: perf.data.sleep.recommended_bedtime }) : tr("Fazy i regularność")}
                value={sleep.data?.last?.hours == null ? undefined : hoursText(sleep.data.last.hours)} note={sleep.data?.last ? shortDate(sleep.data.last.date) : undefined} />
              {vitals.known > 0 && !out.length && (
                <Row href="#/zdrowie" icon="heart" color="var(--v-go)" title={tr("Monitor zdrowia")} sub={tr("W Twojej normie")} value={`${vitals.in}/${vitals.known}`} />
              )}
              <GoalsRow items={targets.data?.items} />
              <Row onClick={() => setSheet("journal")} icon="edit" color="var(--c-habit)" title={tr("Dziennik")}
                sub={journal.data?.items.some((x) => x.value != null) ? tr("Uzupełnione: {n} z {all}", { n: journal.data.items.filter((x) => x.value != null).length, all: journal.data.items.length }) : tr("Jak minął dzień?")} />
              <Row href="#/raport" icon="list" color="var(--c-sleep)" title={tr("Raport tygodnia")} sub={tr("Sukcesy i jeden cel na dalej")} />
            </ul>
          </section>
          {t.insight.tone !== "warn" && insight}
        </div>
      </div>

      {sheet === "food" && (
        <Sheet title={tr("Bilans dnia")} onClose={() => setSheet(null)}>
          <FoodDetail t={t} meals={meals.data?.meals} error={meals.error} onOpen={setSheet} />
        </Sheet>
      )}
      {sheet === "meal" && <MealSheet onClose={() => setSheet(null)} onSaved={reload} />}
      {sheet && typeof sheet === "object" && <MealSheet meal={sheet} onClose={() => setSheet(null)} onSaved={reload} />}
      {sheet === "burn" && <NumberSheet title={tr("Prognoza wydatku")} label={tr("Całkowity wydatek dziś (kcal)")} initial={e.burn_override_kcal ?? e.predicted_burn_kcal}
        onClose={() => setSheet(null)} onSave={async (v) => { await api.setBurn(t.date, v); reload(); }}
        clear={e.burn_override_kcal != null ? tr("Wróć do prognozy automatycznej") : undefined} />}
      {sheet === "bp" && (
        <Sheet title={tr("Nowy pomiar")} onClose={() => setSheet(null)}>
          <p className="muted">{tr("Po 5 minutach spokojnego siedzenia, mankiet na wysokości serca.")}</p>
          <BpEntry onSaved={async () => { await bp.reload(); setSheet(null); }} />
        </Sheet>
      )}
      {sheet === "weight" && <NumberSheet title={tr("Dzisiejsza waga")} label={tr("Waga (kg), najlepiej rano na czczo")} initial={null}
        onClose={() => setSheet(null)} onSave={async (v) => { if (v != null) await api.addWeight(t.date, v); reload(); }} />}
      {sheet === "journal" && (
        <Sheet title={tr("Dziennik")} onClose={() => { setSheet(null); void journal.reload(); }}>
          <Journal />
        </Sheet>
      )}
    </div>
  );
}

/** Fresh data stays silent (the header button says when); only old data takes space. */
function freshness(items: TodayData["freshness"]) {
  const connected = items.filter((f) => f.connected);
  const days = connected.map((f) => f.days_old ?? 999);
  const stale = !connected.length || days.some((d) => d > 1);
  const newest = Math.min(...days);
  const late = connected.filter((f) => (f.days_old ?? 999) > 1);
  const title = !connected.length ? tr("Źródła niepołączone")
    : newest > 1 ? (newest === 999 ? tr("Brak pobranych danych") : plural(newest, "Dane sprzed {n} dnia|Dane sprzed {n} dni|Dane sprzed {n} dni"))
    : tr("Nieaktualne: {sources}", { sources: late.map((f) => SOURCE_NAME[f.source]).join(", ") });
  const detail = items.map((f) => `${SOURCE_NAME[f.source]} ${f.connected ? ago(f.days_old) : tr("niepołączone")}`).join(" · ");
  return { stale, title, detail };
}

/** The verdict first, then the scores that are actually known. */
function Hero({ t, p, error }: { t: TodayData; p: Performance | null; error: string | null }) {
  const r = t.readiness;
  const v = VERDICT[r.verdict];
  const known = p?.recovery.score != null || p?.strain.score != null || p?.sleep.performance_pct != null;
  return (
    <section className={`hero ${known ? "" : "quiet"}`} style={{ "--v": v.color } as React.CSSProperties}>
      <a className="hero-verdict tap" href="#/forma/regeneracja">
        {r.verdict !== "unknown" && <span className="verdict-pill"><Icon name={v.icon} size={14} />{v.word}</span>}
        <h2>{r.title}</h2>
      </a>
      {known ? <Dials p={p} /> : <p className="hero-why">{error ?? p?.recovery.summary ?? r.reasons.join(" · ")}</p>}
      {p?.data_date && p.data_date !== t.date && <p className="hero-foot">{tr("Dane z zegarka z {date}", { date: shortDate(p.data_date) })}</p>}
    </section>
  );
}

/** What the weekly plan says for today; the session itself is one tap away. */
function TodayPlan({ plan, date }: { plan: Plan | null; date: string }) {
  const day = plan?.days.find((d) => d.date === date);
  const kind = KIND[day?.kind ?? "strength"];
  const meta = day ? [day.duration_min ? `${day.duration_min} min` : null, day.zone ? tr("strefa {zone}", { zone: day.zone }) : null, day.actual ?? day.detail].filter(Boolean).join(" · ") : "";
  return (
    <a className={`card today-plan tap k-${day?.kind ?? "strength"}`} href="#/trening">
      <span className="badge-icon big-icon"><Icon name={kind.icon} size={22} /></span>
      <span className="grow">
        <span className="kicker">{day?.status === "done" ? tr("Plan na dziś · zrobione") : tr("Plan na dziś")}</span>
        <b>{day?.title ?? tr("Trening")}</b>
        {meta && <small>{meta}</small>}
      </span>
      {day?.kind === "strength" && day.status !== "done" ? <span className="btn small primary">{tr("Otwórz")}</span> : <Icon name="chevron" size={16} />}
    </a>
  );
}

/** Energy out: what the watch has counted and where the day should end. */
function Burn({ e, onOpen }: { e: TodayData["energy"]; onOpen: () => void }) {
  if (e.burn_so_far_kcal == null && e.predicted_burn_kcal == null) return null;
  // Same method as the watch; the budget below also expects the usual rest-of-day movement.
  const watch = e.burn_override_kcal == null ? e.burn_resting_kcal : null;
  return (
    <section className="card walk burn">
      <span>
        <p className="big">{int(e.burn_so_far_kcal)}</p>
        <p className="food-label">{e.burn_as_of ? tr("kcal spalone do {time}", { time: e.burn_as_of }) : tr("kcal spalone")}</p>
      </span>
      <span>
        <p className="big">{int(watch ?? e.predicted_burn_kcal)}</p>
        <p className="food-label">{e.burn_override_kcal != null ? tr("na cały dzień (ręcznie)") : watch != null ? tr("do północy, jak na zegarku") : tr("prognoza na cały dzień")}</p>
      </span>
      <Icon name="chevron" size={14} />
      {watch != null && e.predicted_burn_kcal != null && e.predicted_burn_kcal > watch && (
        <p className="burn-note">{tr("Ze zwykłym ruchem do wieczora ok. {n} kcal. Z tego liczę budżet.", { n: int(e.predicted_burn_kcal) })}</p>
      )}
      <button type="button" className="stretch" onClick={onOpen} aria-label={tr("Bilans dnia i posiłki")} />
    </section>
  );
}

/** Two numbers that matter for losing weight: energy left and protein. */
function Food({ e, onOpen }: { e: TodayData["energy"]; onOpen: () => void }) {
  const over = e.remaining_kcal != null && e.remaining_kcal < 0;
  return (
    <section className="card food">
      <div>
        <p className="big">{int(e.remaining_kcal != null ? Math.abs(e.remaining_kcal) : e.eaten_kcal)}</p>
        <p className="food-label">{e.remaining_kcal == null ? tr("kcal zjedzone") : over ? tr("kcal ponad budżet") : tr("kcal zostało")}</p>
        <Meter label={tr("Zjedzone")} value={e.eaten_kcal} max={e.budget_kcal ?? e.eaten_kcal ?? 1} color={over ? "var(--v-easy)" : "var(--c-eaten)"} />
      </div>
      <div>
        <p className="big">{int(e.protein_g)}<small>g</small></p>
        <p className="food-label">{tr("białka z {g} g", { g: int(e.protein_target_g) })}</p>
        <Meter label={tr("Białko")} value={e.protein_g} max={e.protein_target_g} color="var(--c-protein)" />
      </div>
      <Icon name="chevron" size={14} />
      <button type="button" className="stretch" onClick={onOpen} aria-label={tr("Bilans dnia i posiłki")} />
    </section>
  );
}

/** Steps and distance: today, and the week so far. */
function Walk({ data }: { data: Movement | null }) {
  if (!data) return null;
  return (
    <a className="card walk tap" href="#/ruch">
      <span>
        <p className="big">{int(data.today.steps)}</p>
        <p className="food-label">{tr("kroków dziś")}{data.today.km != null && ` · ${dec(data.today.km)} km`}</p>
      </span>
      <span>
        <p className="big">{dec(data.total.km)}<small>km</small></p>
        <p className="food-label">{tr("w tym tygodniu")}</p>
      </span>
      <Icon name="chevron" size={14} />
    </a>
  );
}

/** The three things entered by hand, always one tap from the top. */
function QuickLog({ t, bp, meals, onOpen }: { t: TodayData; bp: BpData | null; meals: number; onOpen: (s: Open) => void }) {
  const last = bp ? [...bp.readings].sort((a, b) => `${b.date}${b.time ?? ""}`.localeCompare(`${a.date}${a.time ?? ""}`))[0] : undefined;
  const items: { key: "bp" | "weight" | "meal"; icon: IconName; color: string; label: string; done: boolean; state: string }[] = [
    { key: "bp", icon: "heart", color: "var(--c-strength)", label: tr("Ciśnienie"), done: last?.date === t.date,
      state: !last ? tr("brak pomiarów") : last.date === t.date ? `${last.sys}/${last.dia}` : relDate(last.date) },
    { key: "weight", icon: "scale", color: "var(--c-weight)", label: tr("Waga"), done: t.weight.latest_date === t.date,
      state: t.weight.latest_date === t.date ? `${dec(t.weight.latest_kg)} kg` : relDate(t.weight.latest_date) },
    { key: "meal", icon: "meal", color: "var(--c-eaten)", label: tr("Posiłek"), done: meals > 0,
      state: meals > 0 ? plural(meals, "{n} dziś|{n} dziś|{n} dziś") : t.energy.source === "fitatu" ? tr("z Fitatu") : tr("dodaj") },
  ];
  return (
    <div className="quick" role="group" aria-label={tr("Szybkie dodawanie")}>
      {items.map((x) => (
        <button key={x.key} type="button" className="card tap" onClick={() => onOpen(x.key)} style={{ "--c": x.color } as React.CSSProperties}>
          <span className="quick-icons"><span className="badge-icon"><Icon name={x.icon} size={18} /></span><Icon name="plus" size={16} /></span>
          <b>{x.label}</b>
          <small>{x.done && <Icon name="check" size={11} />}{x.state}</small>
        </button>
      ))}
    </div>
  );
}

function Row({ href, onClick, icon, color, title, sub, chart, value, note }: {
  href?: string; onClick?: () => void; icon: IconName; color: string; title: string; sub: string; chart?: React.ReactNode; value?: string; note?: string;
}) {
  const body = (
    <>
      <span className="badge-icon" style={{ "--c": color } as React.CSSProperties}><Icon name={icon} size={17} /></span>
      <span className="grow"><b>{title}</b><small>{sub}</small></span>
      {chart && <span className="row-chart">{chart}</span>}
      {value && <em>{value}{note && <small>{note}</small>}</em>}
      <Icon name="chevron" size={14} />
    </>
  );
  return <li>{href ? <a href={href}>{body}</a> : <button type="button" onClick={onClick}>{body}</button>}</li>;
}

function GoalsRow({ items }: { items: { status: string; pace: string }[] | undefined }) {
  const active = items?.filter((g) => g.status === "active") ?? [];
  const behind = active.filter((g) => g.pace === "behind").length;
  return (
    <Row href="#/cele" icon="target" color="var(--c-move)" title={tr("Cele")}
      sub={behind ? plural(behind, "{n} poniżej tempa|{n} poniżej tempa|{n} poniżej tempa") : active.length ? plural(active.length, "{n} aktywny|{n} aktywne|{n} aktywnych") : tr("Ustaw pierwszy cel")} />
  );
}

/** Behind the food card: the forecast, the budget and today's meals. */
function FoodDetail({ t, meals, error, onOpen }: { t: TodayData; meals: Meal[] | undefined; error: string | null; onOpen: (s: Open) => void }) {
  const e = t.energy;
  const over = e.remaining_kcal != null && e.remaining_kcal < 0;
  return (
    <>
      <div>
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
          <button type="button" className="tap" onClick={() => onOpen("burn")}>
            <span className="lg"><i className="hatch" />{tr("Prognoza")}</span><b>{int(e.predicted_burn_kcal)}</b>
            <small>{e.burn_override_kcal != null ? tr("ręczna · zmień") : e.burn_low != null ? `${int(e.burn_low)}–${int(e.burn_high)}` : tr("wpisz ręcznie")}</small>
          </button>
        </div>
        <div className="protein">
          <div><span>{tr("Białko")}</span><b>{int(e.protein_g)} <em>/ {int(e.protein_target_g)} g</em></b></div>
          <Meter value={e.protein_g} max={e.protein_target_g} color="var(--c-protein)" label={tr("Białko")} />
          <small>{e.protein_remaining_g == null ? tr("Brak danych o białku") : e.protein_remaining_g > 0 ? tr("Jeszcze {g} g", { g: int(e.protein_remaining_g) }) : tr("Cel zrobiony")}</small>
        </div>
      </div>
      {meals?.length ? (
        <ul className="list">
          {meals.map((m) => (
            <li key={m.id}>
              <button type="button" onClick={() => onOpen(m)}>
                <span className="grow"><b>{m.name}</b><small>{m.time ?? tr("bez godziny")} · {tr("B")} {int(m.protein_g)} g{m.confidence === "low" ? ` · ${tr("szacunek")}` : ""}</small></span>
                <em>{int(m.kcal)} kcal</em><Icon name="chevron" size={14} />
              </button>
            </li>
          ))}
        </ul>
      ) : (
        <p className="muted">{error ?? (e.source === "fitatu" ? tr("Dzisiejsze posiłki są w Fitatu.") : tr("Nic jeszcze nie zapisane. Dodaj posiłek albo napisz do coacha."))}</p>
      )}
      <button type="button" className="btn primary block" onClick={() => onOpen("meal")}><Icon name="plus" size={16} />{tr("Dodaj posiłek")}</button>
    </>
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
