import { t } from "../../i18n";
// Shared pieces of the performance views: scales, dials, health monitor, journal and its insights.
import { useState } from "react";
import { api, type Band, type JournalItem, type MonitorItem, type Performance } from "../../api";
import { Dial } from "../../charts";
import { dec, int, iso, num, todayIso } from "../../format";
import { Card, Empty, errorText, Icon, Loading, Segmented, useLoad, type IconName } from "../../ui";

export const STRAIN_MAX = 21;
export const BAND: Record<Band, { color: string; word: string; icon: IconName }> = {
  green: { color: "var(--r-green)", word: t("Wysoka"), icon: "up" },
  yellow: { color: "var(--r-yellow)", word: t("Średnia"), icon: "minus" },
  red: { color: "var(--r-red)", word: t("Niska"), icon: "down" },
};
export const bandColor = (band: Band | null) => (band ? BAND[band].color : "var(--v-unknown)");
export const bandOf = (score: number | null): Band | null => (score == null ? null : score >= 67 ? "green" : score >= 34 ? "yellow" : "red");
export const hoursText = (h: number | null | undefined) => {
  if (h == null) return "–";
  const min = Math.round(h * 60);
  return min < 60 ? `${min} min` : `${Math.floor(min / 60)} h ${String(min % 60).padStart(2, "0")} min`;
};

/** The three scores of the day, recovery in the middle. Each opens its detail. */
export function Dials({ p }: { p: Performance | null }) {
  const rec = p?.recovery, strain = p?.strain, sleep = p?.sleep;
  const band = strain?.target_low != null && strain.target_high != null ? [strain.target_low, strain.target_high] as [number, number] : null;
  // a score without data is left out instead of drawn as an empty ring
  return (
    <div className="dials">
      {sleep?.performance_pct != null && (
        <a className="tap" href="#/sen">
          <Dial label={t("Sen, procent potrzeby")} value={sleep.performance_pct} max={100} color="var(--c-sleep)" size={92}>
            <b>{int(sleep.performance_pct)}<i>%</i></b>
          </Dial>
          <span>{t("Sen")}<Icon name="chevron" size={11} /></span>
          <small>{sleep.slept_h == null ? "" : hoursText(sleep.slept_h)}</small>
        </a>
      )}
      {rec?.score != null && (
        <a className="tap main" href="#/forma/regeneracja">
          <Dial label={t("Regeneracja")} value={rec.score} max={100} color={bandColor(rec.band ?? null)} size={126} stroke={10}>
            <b>{int(rec.score)}</b>
            {rec.band && <em style={{ color: BAND[rec.band].color }}><Icon name={BAND[rec.band].icon} size={11} />{BAND[rec.band].word}</em>}
          </Dial>
          <span>{t("Regeneracja")}<Icon name="chevron" size={11} /></span>
          <small>{rec.parts.some((x) => x.score == null) ? t("ocena niepełna") : t("na 100")}</small>
        </a>
      )}
      {strain?.score != null && (
        <a className="tap" href="#/forma/obciazenie">
          <Dial label={t("Obciążenie")} value={strain.score} max={STRAIN_MAX} color="var(--c-ready)" size={92} band={band}>
            <b>{dec(strain.score)}</b>
          </Dial>
          <span>{t("Obciążenie")}<Icon name="chevron" size={11} /></span>
          <small>{band ? t("cel {x}", { x: `${num(band[0])}–${num(band[1])}` }) : t("bez celu")}</small>
        </a>
      )}
    </div>
  );
}

const STATE: Record<MonitorItem["state"], { word: string; icon: IconName }> = {
  in: { word: t("w normie"), icon: "check" }, above: { word: t("powyżej"), icon: "up" }, below: { word: t("poniżej"), icon: "down" }, unknown: { word: t("brak"), icon: "minus" },
};

export const monitorCount = (items: MonitorItem[]) => {
  const known = items.filter((m) => m.state !== "unknown");
  return { known: known.length, in: known.filter((m) => m.state === "in").length };
};

/** Vital signs against the owner's own usual range. */
export function Monitor({ items }: { items: MonitorItem[] }) {
  const c = monitorCount(items);
  const known = items.filter((m) => m.value != null);
  const missing = items.filter((m) => m.value == null);
  return (
    <Card title={t("Monitor zdrowia")} action={c.known ? <span className={`pace ${c.in === c.known ? "on" : "behind"}`}>{t("{in}/{known} w normie", { in: c.in, known: c.known })}</span> : undefined}>
      {!known.length ? <Empty icon="info">{t("Brak pomiarów do porównania.")}</Empty> : (
        <dl className="monitor">
          {known.map((m) => (
            <div key={m.key} className={m.state === "above" || m.state === "below" ? "out" : m.state}>
              <dt>{m.label}</dt>
              <dd>{num(m.value)}{m.unit && <small> {m.unit}</small>}</dd>
              <span><Icon name={STATE[m.state].icon} size={12} />{m.state === "unknown" ? t("bez normy") : STATE[m.state].word}</span>
              <p>{m.low != null && m.high != null ? t("norma {low} do {high}", { low: num(m.low), high: num(m.high) }) : t("norma w budowie")}</p>
            </div>
          ))}
        </dl>
      )}
      {!!known.length && !!missing.length && <p className="monitor-missing">{t("Bez nowego pomiaru: {items}.", { items: missing.map((m) => m.label).join(", ") })}</p>}
      <p className="muted tiny" style={{ marginTop: 10 }}>{t("Normy z Twoich własnych pomiarów. To nie jest diagnoza lekarska.")}</p>
    </Card>
  );
}

const yesterdayIso = () => { const d = new Date(); d.setDate(d.getDate() - 1); return iso(d); };

/** Quick daily journal: a chip cycles yes, no, unanswered. */
export function Journal() {
  const [when, setWhen] = useState<"today" | "yesterday">("today");
  const date = when === "today" ? todayIso() : yesterdayIso();
  const journal = useLoad(() => api.journal(date), [date]);
  const [local, setLocal] = useState<Record<string, number | null>>({});
  const [error, setError] = useState<string | null>(null);
  const data = journal.data?.date === date ? journal.data : null;
  const value = (x: JournalItem) => (`${date}:${x.key}` in local ? local[`${date}:${x.key}`] : x.value);
  const save = async (values: Record<string, number | null>) => {
    setError(null);
    setLocal((old) => ({ ...old, ...Object.fromEntries(Object.entries(values).map(([k, v]) => [`${date}:${k}`, v])) }));
    try { await api.saveJournal(date, values); }
    catch (e) { setError(errorText(e)); setLocal({}); void journal.reload(); }
  };
  const bools = data?.items.filter((x) => x.kind === "bool") ?? [];
  const scales = data?.items.filter((x) => x.kind === "scale") ?? [];
  const open = bools.filter((x) => value(x) == null);

  return (
    <div>
      <Segmented label={t("Dzień dziennika")} className="journal-when" value={when} onChange={setWhen} options={[{ value: "yesterday", label: t("Wczoraj") }, { value: "today", label: t("Dziś") }]} />
      {!data ? (journal.error ? <Empty icon="list">{journal.error}</Empty> : <p className="muted">{t("Wczytuję…")}</p>) : (
        <>
          <div className="chips">
            {bools.map((x) => {
              const v = value(x);
              return (
                <button key={x.key} type="button" className={`chip journal ${v === 1 ? "yes" : v === 0 ? "no" : ""}`}
                  aria-label={`${x.label}: ${v === 1 ? t("tak") : v === 0 ? t("nie") : t("bez odpowiedzi")}`}
                  onClick={() => save({ [x.key]: v == null ? 1 : v === 1 ? 0 : null })}>
                  {v != null && <Icon name={v === 1 ? "check" : "close"} size={13} />}{x.label}
                </button>
              );
            })}
          </div>
          {scales.map((x) => (
            <div key={x.key} className="scale-row">
              <span>{x.label.replace(/\s*\(1.5\)/, "")}</span>
              <div role="radiogroup" aria-label={x.label}>
                {[1, 2, 3, 4, 5].map((n) => <button key={n} type="button" role="radio" aria-checked={value(x) === n} onClick={() => save({ [x.key]: value(x) === n ? null : n })}>{n}</button>)}
              </div>
            </div>
          ))}
          <div className="journal-foot">
            <span className="muted tiny">{t("Stuknij: tak, drugi raz: nie.")}</span>
            {open.length > 0 && open.length < bools.length && <button type="button" className="btn quiet small" onClick={() => save(Object.fromEntries(open.map((x) => [x.key, 0])))}>{t("Pozostałe na nie")}</button>}
          </div>
          {error && <p className="note" role="alert">{error}</p>}
        </>
      )}
    </div>
  );
}

export function Insights() {
  const data = useLoad(api.journalInsights);
  return (
    <Card title={t("Co wpływa na regenerację")}>
      {!data.data ? <Loading error={data.error} retry={data.reload} /> : !data.data.items.length ? (
        <Empty icon="list">{t("Za mało wpisów w dzienniku. Potrzeba po co najmniej 5 dni z i bez.")}</Empty>
      ) : (
        <ul className="effects">
          {data.data.items.map((x) => (
            <li key={x.key}>
              <div><b>{x.label.replace(/\s*\(1.5\)/, "")}</b><small>{x.text}</small><small>{t("{with} dni z · {without} bez", { with: x.n_with, without: x.n_without })}</small></div>
              <em className={(x.effect_pct ?? 0) >= 0 ? "up" : "down"}>{x.effect_pct == null ? "–" : `${x.effect_pct > 0 ? "+" : x.effect_pct < 0 ? "−" : ""}${int(Math.abs(x.effect_pct))}`}<small>{t("pkt")}</small></em>
            </li>
          ))}
        </ul>
      )}
      {data.data?.note && <p className="muted tiny" style={{ marginTop: 8 }}>{data.data.note}</p>}
    </Card>
  );
}
