import { t } from "../../i18n";
import { useState } from "react";
import { api, type PerfDay, type Performance, type RecoveryPart } from "../../api";
import { Dial, TimeChart } from "../../charts";
import { dec, int, num } from "../../format";
import { Card, Empty, Icon, Loading, Segmented, useLoad } from "../../ui";
import { BAND, bandColor, bandOf, Insights, STRAIN_MAX } from "./parts";

export type FormTab = "regeneracja" | "obciazenie";

/** Drill-down for recovery and strain: today's score, what it is made of, and its history. */
export default function Form({ tab }: { tab: FormTab }) {
  const perf = useLoad(() => api.performance());
  const [days, setDays] = useState(30);
  const history = useLoad(() => api.performanceHistory(days), [days]);
  const p = perf.data;

  return (
    <div className="page">
      <header className="top">
        <div><a className="back" href="#/dzis"><Icon name="back" size={18} />{t("Dziś")}</a><h1>{tab === "regeneracja" ? t("Regeneracja") : t("Obciążenie")}</h1></div>
      </header>
      <div className="seg-row">
        <Segmented label={t("Wynik")} value={tab} onChange={(v) => { location.hash = `#/forma/${v}`; }}
          options={[{ value: "regeneracja", label: t("Regeneracja") }, { value: "obciazenie", label: t("Obciążenie") }]} />
      </div>
      {!p ? <Loading error={perf.error} retry={perf.reload} /> : (
        <div className="cols" key={tab}>
          <div className="col">
            {tab === "regeneracja" ? <Recovery p={p} /> : <Strain p={p} />}
          </div>
          <div className="col">
            <History tab={tab} days={days} setDays={setDays} data={history.data?.days ?? null} error={history.error} retry={history.reload} />
            {tab === "regeneracja" && <Insights />}
          </div>
        </div>
      )}
    </div>
  );
}

function Recovery({ p }: { p: Performance }) {
  const r = p.recovery;
  return (
    <>
      <Card className="score-card">
        <Dial label={t("Regeneracja")} value={r.score} max={100} color={bandColor(r.band)} size={190} stroke={9}>
          <b>{int(r.score)}</b>
          {r.band && <em style={{ color: BAND[r.band].color }}><Icon name={BAND[r.band].icon} size={13} />{BAND[r.band].word}</em>}
        </Dial>
        <p>{r.summary}</p>
      </Card>
      <Card title={t("Z czego się składa")}>
        {!r.parts.length ? <Empty icon="info">{t("Brak składowych do pokazania.")}</Empty> : (
          <ul className="parts">{r.parts.map((x) => <Part key={x.key} x={x} />)}</ul>
        )}
        <p className="muted tiny" style={{ marginTop: 12 }}>{t("Waga to udział składowej w wyniku. Porównanie z Twoją własną normą.")}</p>
      </Card>
    </>
  );
}

function Part({ x }: { x: RecoveryPart }) {
  const color = bandColor(bandOf(x.score));
  const weight = x.weight == null ? null : Math.round(x.weight <= 1 ? x.weight * 100 : x.weight);
  return (
    <li>
      <div><b>{x.label}</b><span><strong>{num(x.value)}</strong> {x.unit}</span></div>
      <div className="meter"><i style={{ width: `${Math.max(0, Math.min(100, x.score ?? 0))}%`, background: color }} /></div>
      <div><small>{t("norma {x}", { x: num(x.baseline) })} {x.unit}</small><small>{x.score == null ? t("bez oceny") : `${int(x.score)}/100`}{weight != null && ` · ${t("waga {n}%", { n: weight })}`}</small></div>
    </li>
  );
}

function Strain({ p }: { p: Performance }) {
  const s = p.strain;
  const band = s.target_low != null && s.target_high != null ? [s.target_low, s.target_high] as [number, number] : null;
  return (
    <>
      <Card className="score-card">
        <Dial label={t("Obciążenie")} value={s.score} max={STRAIN_MAX} color="var(--c-ready)" size={190} stroke={9} band={band}>
          <b>{s.score == null ? "–" : dec(s.score)}</b>
          <em>{t("z {x}", { x: STRAIN_MAX })}</em>
        </Dial>
        {band && <span className="pace">{t("Cel na dziś: {low}–{high} (biały łuk)", { low: num(band[0]), high: num(band[1]) })}</span>}
        <p>{s.summary}</p>
      </Card>
      <Card title={t("Z czego się składa")}>
        {!s.parts.length ? <Empty icon="info">{t("Dziś nic jeszcze nie podniosło obciążenia.")}</Empty> : (
          <ul className="list">
            {s.parts.map((x) => <li key={x.label} className="kv"><span>{x.label}</span><b>{typeof x.value === "number" ? num(x.value) : x.value ?? "–"}</b></li>)}
          </ul>
        )}
      </Card>
    </>
  );
}

function History({ tab, days, setDays, data, error, retry }: {
  tab: FormTab; days: number; setDays: (d: number) => void; data: PerfDay[] | null; error: string | null; retry: () => void;
}) {
  const recovery = tab === "regeneracja";
  return (
    <Card title={t("Historia")} action={<Segmented label={t("Okres w dniach")} className="mini" value={days} onChange={setDays} options={[{ value: 14, label: "14" }, { value: 30, label: "30" }, { value: 90, label: t("90 dni") }]} />}>
      {!data ? <Loading error={error} retry={retry} /> : (
        <>
          <TimeChart label={recovery ? t("Regeneracja po dniach") : t("Obciążenie po dniach")} zero height={180} dates={data.map((d) => d.date)} series={[recovery
            ? { name: t("Regeneracja"), color: "var(--v-unknown)", kind: "bar", values: data.map((d) => d.recovery), colors: data.map((d) => bandColor(bandOf(d.recovery))), format: (v) => int(v) }
            : { name: t("Obciążenie"), color: "var(--c-ready)", kind: "bar", values: data.map((d) => d.strain), format: (v) => dec(v) }]} />
          {recovery && <div className="legend">{(["green", "yellow", "red"] as const).map((b) => <span key={b}><i className="dot" style={{ background: BAND[b].color }} />{BAND[b].word}{b === "green" ? " (67+)" : b === "yellow" ? " (34–66)" : ` (${t("do {x}##range", { x: 33 })})`}</span>)}</div>}
        </>
      )}
    </Card>
  );
}
