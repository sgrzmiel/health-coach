import { t, plural } from "../../i18n";
import { useState } from "react";
import { api } from "../../api";
import { TimeChart } from "../../charts";
import { dec, int, iso, shortDate, signed } from "../../format";
import { Card, Empty, Icon, Loading, useLoad } from "../../ui";
import { bandColor, bandOf, hoursText, Insights } from "./parts";

const shifted = (weeks: number) => { const d = new Date(); d.setDate(d.getDate() - weeks * 7); return iso(d); };

export default function Report() {
  const [back, setBack] = useState(0);
  const end = shifted(back);
  const report = useLoad(() => api.weeklyReport(back ? end : undefined), [end]);
  const history = useLoad(() => api.performanceHistory(56), []);
  const r = report.data && (!back || report.data.end === end) ? report.data : null;
  const days = r ? (history.data?.days ?? []).filter((d) => d.date >= r.start && d.date <= r.end) : [];

  const stats: [string, string, string][] = r ? [
    [t("Regeneracja"), int(r.recovery_avg), t("średnio na 100")],
    [t("Obciążenie"), r.strain_avg == null ? "–" : dec(r.strain_avg), t("średnio z 21")],
    [t("Sen"), r.sleep_avg_h == null ? "–" : hoursText(r.sleep_avg_h), r.sleep_pct_avg == null ? t("na noc") : t("{pct}% potrzeby", { pct: int(r.sleep_pct_avg) })],
    [t("Waga"), r.weight_change_kg == null ? "–" : `${signed(r.weight_change_kg)} kg`, t("zmiana trendu")],
    [t("Deficyt"), int(r.avg_deficit_kcal), t("kcal dziennie")],
    [t("Białko"), r.avg_protein_g == null ? "–" : `${int(r.avg_protein_g)} g`, t("dziennie")],
    [t("Siłownia"), r.strength_sessions == null ? "–" : `${r.strength_sessions}×`, t("treningi")],
    [t("Strefa 2"), r.z2_minutes == null ? "–" : `${int(r.z2_minutes)} min`, t("w tygodniu")],
  ] : [];

  return (
    <div className="page">
      <header className="top">
        <div><a className="back" href="#/dzis"><Icon name="back" size={18} />{t("Dziś")}</a><h1>{t("Raport tygodnia")}</h1></div>
      </header>
      <div className="weeknav seg-row">
        <button type="button" className="icon-btn" aria-label={t("Wcześniejszy tydzień")} onClick={() => setBack(back + 1)}><Icon name="back" size={18} /></button>
        <div>
          <b>{back === 0 ? t("Ostatnie 7 dni") : back === 1 ? t("Tydzień wcześniej") : plural(back, "{n} tydzień wstecz|{n} tygodnie wstecz|{n} tygodni wstecz")}</b>
          <small>{r ? `${shortDate(r.start)} – ${shortDate(r.end)}` : " "}</small>
        </div>
        <button type="button" className="icon-btn" aria-label={t("Późniejszy tydzień")} disabled={!back} onClick={() => setBack(back - 1)}><Icon name="chevron" size={18} /></button>
      </div>
      {!r ? <Loading error={report.error} retry={report.reload} /> : (
        <div className="cols">
          <div className="col">
            {r.focus && (
              <Card className="focus-card">
                <p className="kicker">{t("Na czym się skupić")}</p>
                <p className="focus-text">{r.focus}</p>
              </Card>
            )}
            <dl className="report-grid">
              {stats.filter(([, v]) => v !== "–").map(([k, v, sub]) => <div key={k} className="card"><dt>{k}</dt><dd>{v}</dd><small>{sub}</small></div>)}
            </dl>
          </div>
          <div className="col">
            <Card title={t("Co się udało")}>
              {!r.wins.length ? <Empty icon="check">{t("Za mało danych, żeby coś wyróżnić.")}</Empty> : (
                <ul className="wins">{r.wins.map((w) => <li key={w}><span className="badge-icon" style={{ "--c": "var(--v-go)" } as React.CSSProperties}><Icon name="check" size={15} /></span>{w}</li>)}</ul>
              )}
            </Card>
            {days.length > 0 && (
              <Card title={t("Regeneracja w tym tygodniu")}>
                <TimeChart label={t("Regeneracja w tygodniu")} zero height={130} dates={days.map((d) => d.date)} series={[
                  { name: t("Regeneracja"), color: "var(--v-unknown)", kind: "bar", values: days.map((d) => d.recovery), colors: days.map((d) => bandColor(bandOf(d.recovery))), format: (v) => int(v) },
                ]} />
              </Card>
            )}
            <Insights />
          </div>
        </div>
      )}
    </div>
  );
}
