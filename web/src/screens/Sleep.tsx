import { t } from "../i18n";
import { useState } from "react";
import { api, type Night, type Performance, type SleepData } from "../api";
import { TimeChart } from "../charts";
import { dec, int, shortDate, signed } from "../format";
import { Card, Empty, Icon, Loading, Segmented, useLoad } from "../ui";
import { hoursText } from "./perf/parts";

// Order matters: bottom to top in the stacked bars.
const STAGES = [
  { key: "deep_s", name: t("Głęboki"), css: "deep" },
  { key: "light_s", name: t("Lekki"), css: "light" },
  { key: "rem_s", name: "REM", css: "rem" },
  { key: "awake_s", name: t("Czuwanie"), css: "awake" },
] as const;

const hm = (hours: number | null) => {
  if (hours == null) return null;
  const min = Math.round(hours * 60);
  return { h: Math.floor(min / 60), m: min % 60 };
};
const hmText = (hours: number | null) => {
  const t = hm(hours);
  return t ? (t.h ? `${t.h} h ${String(t.m).padStart(2, "0")} min` : `${t.m} min`) : "–";
};
const Hours = ({ hours }: { hours: number | null }) => {
  const t = hm(hours);
  return t ? <p className="big">{t.h}<small>h</small> {String(t.m).padStart(2, "0")}<small>min</small></p> : <p className="big">–</p>;
};
const stageTotal = (n: Night) => STAGES.reduce((a, s) => a + (n[s.key] ?? 0), 0);

function StageBar({ night }: { night: Night }) {
  const total = stageTotal(night);
  if (!total) return <div className="stagebar none" role="img" aria-label={t("Brak danych o fazach snu")} />;
  return (
    <div className="stagebar" role="img" aria-label={STAGES.map((s) => `${s.name}: ${hmText((night[s.key] ?? 0) / 3600)}`).join(", ")}>
      {STAGES.map((s) => !!night[s.key] && <i key={s.key} className={`s-${s.css}`} style={{ flexGrow: night[s.key]! }} />)}
    </div>
  );
}

const BedWake = ({ night }: { night: Night }) => (
  <div className="bedwake"><span>{t("Zasnąłem")}{" "}<b>{night.bed_time ?? "–"}</b></span><span>{t("Pobudka")}{" "}<b>{night.wake_time ?? "–"}</b></span></div>
);

/** Summary on "Dziś"; opens the full sleep view. */
export function SleepCard({ data, error }: { data: SleepData | null; error: string | null }) {
  if (!data) return error ? <Card title={t("Sen")}><Empty icon="moon">{error}</Empty></Card> : null;
  const n = data.last;
  if (!n) return <Card title={t("Sen")}><Empty icon="moon">{t("Brak danych o śnie z zegarka.")}</Empty></Card>;
  return (
    <a className="card sleep-card tap" href="#/sen">
      <span className="card-head">
        <h2><span className="badge-icon" style={{ "--c": "var(--c-sleep)" } as React.CSSProperties}><Icon name="moon" size={16} /></span>{t("Sen")}</h2>
        <span className="muted tiny">{t("noc na {date}", { date: shortDate(n.date) })}<Icon name="chevron" size={12} /></span>
      </span>
      <span className="sleep-top">
        <Hours hours={n.hours} />
        <span className="sleep-score"><b>{n.score ?? "–"}</b><small>{t("wynik snu")}</small></span>
      </span>
      <StageBar night={n} />
      <span className="legend">{STAGES.map((s) => <span key={s.key}><i className={`dot s-${s.css}`} />{s.name}</span>)}</span>
      <BedWake night={n} />
    </a>
  );
}

export default function Sleep() {
  const [days, setDays] = useState(14);
  const sleep = useLoad(() => api.sleep(days), [days]);
  const perf = useLoad(() => api.performance());
  const history = useLoad(() => api.performanceHistory(days), [days]);
  const d = sleep.data;

  return (
    <div className="page">
      <header className="top">
        <div>
          <a className="back" href="#/dzis"><Icon name="back" size={18} />{t("Dziś")}</a>
          <h1>{t("Sen")}</h1>
        </div>
      </header>
      <div className="seg-row">
        <Segmented label={t("Okres")} value={days} onChange={setDays} options={[{ value: 14, label: t("14 nocy") }, { value: 30, label: t("30 nocy") }, { value: 90, label: t("90 nocy") }]} />
      </div>
      {perf.data && <Coach s={perf.data.sleep} />}
      {!!history.data?.days.some((x) => x.sleep_pct != null) && (
        <Card title={t("Sen jako % potrzeby")} style={{ marginBottom: 14 }}>
          <TimeChart label={t("Sen jako procent potrzeby")} zero height={150} dates={history.data.days.map((x) => x.date)} refLine={{ value: 100, label: "100%" }}
            series={[{ name: t("Sen"), color: "var(--c-sleep)", kind: "bar", values: history.data.days.map((x) => x.sleep_pct), format: (v) => `${int(v)}%` }]} />
        </Card>
      )}
      {!d ? <Loading error={sleep.error} retry={sleep.reload} /> : !d.last ? (
        <Card><Empty icon="moon">{t("Brak danych o śnie. Zsynchronizuj zegarek na ekranie Dziś.")}</Empty></Card>
      ) : <Detail d={d} last={d.last} />}
    </div>
  );
}

/** Tonight: how much sleep is needed, why, and when to be in bed. */
function Coach({ s }: { s: Performance["sleep"] }) {
  if (s.need_h == null && !s.recommended_bedtime) return null;
  return (
    <section className="hero coach-sleep">
      <p className="kicker">{t("Plan na dzisiejszą noc")}</p>
      <div className="coach-times">
        <div><small>{t("W łóżku o")}</small><b>{s.recommended_bedtime ?? "–"}</b></div>
        <Icon name="chevron" size={18} />
        <div><small>{t("Pobudka")}</small><b>{s.wake_time ?? "–"}</b></div>
      </div>
      <ul>
        {s.need_parts.map((x) => <li key={x.label}><span>{x.label}</span><b>{hoursText(x.hours)}</b></li>)}
        <li className="sum"><span>{t("Potrzeba snu")}</span><b>{hoursText(s.need_h)}</b></li>
      </ul>
      {s.performance_pct != null && <p className="hero-foot">{t("Ostatnia noc: {slept}, czyli {pct}% potrzeby.", { slept: hoursText(s.slept_h), pct: int(s.performance_pct) })}</p>}
    </section>
  );
}

function Detail({ d, last }: { d: SleepData; last: Night }) {
  const nights = [...d.nights].sort((a, b) => a.date.localeCompare(b.date));
  const total = stageTotal(last);
  const reg = d.regularity;
  const debt = d.debt_h_7d;
  const extras = [
    last.spo2 != null && ["SpO₂", `${int(last.spo2)}%`],
    last.respiration != null && [t("Oddech"), `${dec(last.respiration)}/min`],
    last.sleep_stress != null && [t("Stres w śnie"), int(last.sleep_stress)],
  ].filter(Boolean) as [string, string][];

  return (
    <div className="cols">
      <div className="col">
        <Card title={`${t("Ostatnia noc")} · ${shortDate(last.date)}`}>
          <div className="sleep-top">
            <Hours hours={last.hours} />
            <span className="sleep-score"><b>{last.score ?? "–"}</b><small>{t("wynik snu")}</small></span>
          </div>
          <StageBar night={last} />
          {total > 0 && (
            <ul className="stage-list">
              {STAGES.map((s) => (
                <li key={s.key}><i className={`s-${s.css}`} /><span>{s.name}</span><b>{hmText((last[s.key] ?? 0) / 3600)}</b><span>{Math.round(((last[s.key] ?? 0) / total) * 100)}%</span></li>
              ))}
            </ul>
          )}
          <BedWake night={last} />
          {extras.length > 0 && <dl className="stats">{extras.map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>}
        </Card>

        <Card title={t("Dług snu · 7 dni")}>
          {debt == null ? <Empty icon="moon">{t("Za mało nocy, żeby policzyć.")}</Empty> : (
            <>
              <p className="big">{debt <= 0.05 ? "0" : dec(debt)}<small>{t("h poniżej potrzeby")}</small></p>
              <p className="muted">{t("Potrzeba: {h} h na noc.", { h: dec(d.need_h) })} {debt <= 0.05 ? t("Jesteś na bieżąco.") : t("Spokojniejsze dwa, trzy wieczory pomogą bardziej niż jedna długa noc.")}</p>
            </>
          )}
        </Card>

        {d.insights.map((x) => (
          <section key={x.title} className={`card insight tone-${x.tone}`}>
            <span className="badge-icon"><Icon name={x.tone === "warn" ? "warn" : x.tone === "good" ? "check" : "info"} size={17} /></span>
            <div><h3>{x.title}</h3><p>{x.body}</p></div>
          </section>
        ))}
      </div>

      <div className="col">
        <Nights nights={nights} need={d.need_h} />

        <Card title={t("Tydzień na tle 28 dni")}>
          <div className="compare">
            <span className="h">{t("Miara")}</span><span className="h">{t("7 dni")}</span><span className="h">{t("28 dni")}</span>
            <span>{t("Czas snu")}</span><b>{hmText(d.avg_7d?.hours ?? null)}</b><span className="base">{hmText(d.baseline_28d?.hours ?? null)}</span>
            <span>{t("Wynik")}</span><b>{int(d.avg_7d?.score)}</b><span className="base">{int(d.baseline_28d?.score)}</span>
            <span>{t("Głęboki")}</span><b>{d.avg_7d?.deep_pct == null ? "–" : `${int(d.avg_7d.deep_pct)}%`}</b><span className="base">{d.baseline_28d?.deep_pct == null ? "–" : `${int(d.baseline_28d.deep_pct)}%`}</span>
            <span>REM</span><b>{d.avg_7d?.rem_pct == null ? "–" : `${int(d.avg_7d.rem_pct)}%`}</b><span className="base">{d.baseline_28d?.rem_pct == null ? "–" : `${int(d.baseline_28d.rem_pct)}%`}</span>
          </div>
          {d.avg_7d && d.baseline_28d && (
            <p className="muted foot">{t("Różnica w czasie snu: {diff} min na noc.", { diff: signed((d.avg_7d.hours - d.baseline_28d.hours) * 60, (v) => String(Math.round(v))) })}</p>
          )}
        </Card>

        <Card title={t("Regularność")}>
          {!reg ? <Empty icon="timer">{t("Za mało nocy z godzinami zasypiania.")}</Empty> : (
            <dl className="stats" style={{ marginTop: 0, gridTemplateColumns: "1fr 1fr" }}>
              <div><dt>{t("Zwykle zasypiasz")}</dt><dd>{reg.avg_bed ?? "–"} <small>± {int(reg.bed_std_min)} min</small></dd></div>
              <div><dt>{t("Zwykle wstajesz")}</dt><dd>{reg.avg_wake ?? "–"} <small>± {int(reg.wake_std_min)} min</small></dd></div>
            </dl>
          )}
        </Card>
      </div>
    </div>
  );
}

/** Stacked stages per night on one hour axis; tap a night to read it. */
function Nights({ nights, need }: { nights: Night[]; need: number }) {
  const [picked, setPicked] = useState<number | null>(null);
  const [table, setTable] = useState(false);
  const barHours = (n: Night) => (stageTotal(n) ? stageTotal(n) / 3600 : n.hours ?? 0);
  const max = Math.ceil(Math.max(need + 1, ...nights.map(barHours)) / 2) * 2;
  const i = picked != null && picked < nights.length ? picked : nights.length - 1;
  const sel = nights[i];
  const pct = (h: number) => `${(h / max) * 100}%`;

  return (
    <Card title={t("Fazy snu po nocach")} action={<button type="button" className="btn quiet small" onClick={() => setTable(!table)}>{table ? t("Wykres") : t("Tabela")}</button>}>
      {!nights.length ? <Empty icon="moon">{t("Brak nocy w tym okresie.")}</Empty> : table ? (
        <div className="table-wrap"><table>
          <thead><tr><th>{t("Noc")}</th><th>{t("Sen")}</th><th>{t("Głęb.")}</th><th>REM</th><th>{t("Wynik")}</th></tr></thead>
          <tbody>{[...nights].reverse().map((n) => <tr key={n.date}><td>{shortDate(n.date)}</td><td>{dec(n.hours)}</td><td>{dec(n.deep_s == null ? null : n.deep_s / 3600)}</td><td>{dec(n.rem_s == null ? null : n.rem_s / 3600)}</td><td>{int(n.score)}</td></tr>)}</tbody>
        </table></div>
      ) : (
        <>
          <div className="legend">{STAGES.map((s) => <span key={s.key}><i className={`dot s-${s.css}`} />{s.name}</span>)}<span><i style={{ background: "var(--muted)" }} />{t("potrzeba {h} h", { h: dec(need) })}</span></div>
          <div className="nights">
            <div className="night-plot">
              {Array.from({ length: max / 2 + 1 }, (_, k) => k * 2).map((h) => <div key={h} className="night-grid" style={{ bottom: pct(h) }}><span>{h} h</span></div>)}
              <div className="night-grid need" style={{ bottom: pct(need) }} />
              <div className="night-bars" style={nights.length > 45 ? { gap: 1 } : undefined}>
                {nights.map((n, k) => {
                  const total = stageTotal(n);
                  return (
                    <button key={n.date} type="button" aria-pressed={k === i} aria-label={`${shortDate(n.date)}: ${hmText(n.hours)}`} onClick={() => setPicked(k)} onPointerEnter={(e) => { if (e.pointerType === "mouse") setPicked(k); }}>
                      <span style={{ height: pct(barHours(n)) }}>
                        {total ? STAGES.map((s) => !!n[s.key] && <i key={s.key} className={`s-${s.css}`} style={{ flexGrow: n[s.key]! }} />)
                          : <i style={{ flexGrow: 1, background: "var(--v-unknown)" }} />}
                      </span>
                    </button>
                  );
                })}
              </div>
            </div>
            <div className="night-axis"><span>{shortDate(nights[0].date)}</span><span>{shortDate(nights[nights.length - 1].date)}</span></div>
          </div>
          <p className="night-read" aria-live="polite">
            <b>{shortDate(sel.date)}</b> · {hmText(sel.hours)}{sel.score != null && ` · ${t("wynik {score}", { score: sel.score })}`} · {sel.bed_time ?? "–"} → {sel.wake_time ?? "–"}
            <br />{stageTotal(sel) ? STAGES.map((s) => `${s.name.toLowerCase()} ${hmText((sel[s.key] ?? 0) / 3600)}`).join(" · ") : t("bez podziału na fazy")}
          </p>
        </>
      )}
    </Card>
  );
}
