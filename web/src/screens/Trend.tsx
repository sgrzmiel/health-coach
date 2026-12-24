import { t } from "../i18n";
import { useState } from "react";
import { api, type EnergyDay, type HealthMetric } from "../api";
import { Legend, Sparkline, TimeChart } from "../charts";
import { dec, int, num, relDate, shortDate, signed } from "../format";
import { Card, Icon, Loading, Segmented, Sheet, useLoad } from "../ui";

const STATUS = { good: { mark: "↗", word: t("Dobrze") }, neutral: { mark: "→", word: t("W normie") }, warn: { mark: "!", word: t("Uwaga") } };

export default function Trend() {
  const [days, setDays] = useState(90);
  const [section, setSection] = useState<"body" | "health">("body");
  const weight = useLoad(() => api.weight(days), [days]);
  const energy = useLoad(() => api.energy(Math.min(days, 90)), [days]);
  const health = useLoad(() => api.health(days), [days]);
  const goals = useLoad(api.goals);
  const [table, setTable] = useState(false);
  const [open, setOpen] = useState<HealthMetric | null>(null);
  const reload = () => { void weight.reload(); void energy.reload(); void health.reload(); };

  const w = weight.data, en = energy.data;
  const weekly = days > 30;
  const bars = weekly ? byWeek(en?.days ?? []) : en?.days ?? [];
  const goalKg = goals.data ? Number(goals.data.goal_weight_kg) : null;
  const proteinTarget = goals.data ? Number(goals.data.protein_target_g) : null;

  return (
    <div>
      <div className="filters">
        <Segmented label={t("Dział")} value={section} onChange={setSection} options={[{ value: "body", label: t("Waga i energia") }, { value: "health", label: t("Z zegarka") }]} />
        <Segmented label={t("Okres")} value={days} onChange={setDays} options={[{ value: 30, label: t("30 dni") }, { value: 90, label: t("90 dni") }, { value: 180, label: t("180 dni") }]} />
      </div>

      {section === "body" ? (
        !w || !en ? <Loading error={weight.error ?? energy.error} retry={reload} /> : (
          <div className="cols">
            <div className="col">
              <Card title={t("Waga")} action={<button className="btn quiet small" onClick={() => setTable(!table)}>{table ? t("Wykres") : t("Tabela")}</button>}>
                <p className="big">{signed(w.stats.change_kg)}<small> {t("kg w {days} dni", { days })}</small></p>
                {table ? (
                  <div className="table-wrap"><table>
                    <thead><tr><th>{t("Data")}</th><th>{t("Waga")}</th><th>{t("Trend")}</th><th>{t("Tłuszcz %")}</th><th>{t("Mięśnie")}</th></tr></thead>
                    <tbody>{[...w.points].reverse().filter((p) => p.kg != null).map((p) => <tr key={p.date}><td>{shortDate(p.date)}</td><td>{dec(p.kg)}</td><td>{dec(p.trend_kg)}</td><td>{dec(p.fat_pct)}</td><td>{dec(p.muscle_kg)}</td></tr>)}</tbody>
                  </table></div>
                ) : (
                  <>
                    <Legend items={[{ name: t("Trend"), color: "var(--c-weight)" }, { name: t("Pomiar"), color: "var(--muted)", dot: true }]} />
                    <TimeChart label={t("Waga i trend")} dates={w.points.map((p) => p.date)} height={220}
                      refLine={goalKg ? { value: goalKg, label: t("cel {x}", { x: num(goalKg) }) } : null}
                      series={[
                        { name: t("Pomiar"), color: "var(--muted)", kind: "dot", values: w.points.map((p) => p.kg), format: (v) => `${dec(v)} kg` },
                        { name: t("Trend"), color: "var(--c-weight)", kind: "line", area: true, values: w.points.map((p) => p.trend_kg), format: (v) => `${dec(v)} kg` },
                      ]} />
                  </>
                )}
                <dl className="stats wrap">
                  <div><dt>{t("Tempo (4 tyg.)")}</dt><dd>{signed(w.stats.rate_kg_per_week, (n) => num(Math.round(n * 100) / 100))}<small> {t("kg/tydz.")}</small></dd></div>
                  <div><dt>{t("Min / maks")}</dt><dd>{dec(w.stats.min_kg)} / {dec(w.stats.max_kg)}</dd></div>
                  <div><dt>BMI</dt><dd>{dec(w.stats.bmi)}</dd></div>
                  <div><dt>{t("Twój TDEE")}</dt><dd>{int(w.stats.tdee_kcal)}<small> kcal</small></dd></div>
                  <div><dt>{t("Śr. spożycie")}</dt><dd>{int(w.stats.avg_intake_kcal)}<small> kcal</small></dd></div>
                </dl>
                <p className="muted foot">{t("Pojedynczy pomiar skacze (woda, sól, podróż). Patrz na linię trendu.")}</p>
              </Card>
            </div>
            <div className="col">
              <Card title={weekly ? t("Energia · średnie tygodniowe") : t("Energia")}>
                <p className="big">{en.avg_deficit == null ? "–" : int(Math.abs(en.avg_deficit))}<small> {en.avg_deficit != null && en.avg_deficit < 0 ? t("kcal śr. nadwyżki dziennie") : t("kcal śr. deficytu dziennie")}</small></p>
                <Legend items={[{ name: t("Zjedzone"), color: "var(--c-eaten)" }, { name: t("Spalone"), color: "var(--c-weight)" }]} />
                <TimeChart label={t("Kalorie zjedzone i spalone")} zero dates={bars.map((d) => d.date)} series={[
                  { name: t("Zjedzone"), color: "var(--c-eaten)", kind: "bar", values: bars.map((d) => d.eaten), faded: bars.map((d) => !d.complete), format: (v) => `${int(v)} kcal` },
                  { name: t("Spalone"), color: "var(--c-weight)", kind: "line", values: bars.map((d) => d.burn), format: (v) => `${int(v)} kcal` },
                ]} />
                <p className="muted foot">{weekly ? t("Tygodnie liczone tylko z pełnych dni.") : t("Blade słupki to niepełne dni — nie wchodzą do średnich.")}</p>
              </Card>
              <Card title={t("Białko")}>
                <p className="big">{int(en.avg_protein_g)}<small> {t("g średnio")}</small></p>
                <TimeChart label={t("Białko na dzień")} zero height={130} dates={bars.map((d) => d.date)}
                  refLine={proteinTarget ? { value: proteinTarget, label: t("cel {x}", { x: `${proteinTarget} g` }) } : null}
                  series={[{ name: t("Białko"), color: "var(--c-protein)", kind: "bar", values: bars.map((d) => d.protein_g), faded: bars.map((d) => !d.complete), format: (v) => `${int(v)} g` }]} />
              </Card>
            </div>
          </div>
        )
      ) : !health.data ? <Loading error={health.error} retry={reload} /> : (
        <>
          <div className="metric-grid">
            {health.data.metrics.map((m) => (
              <button key={m.key} className="card metric" onClick={() => setOpen(m)}>
                <span className="metric-head"><b>{m.label}</b><Icon name="chevron" size={14} /></span>
                <span className="big">{format(m, m.latest)}<small> {m.unit}</small></span>
                <span className={`status ${m.latest == null ? "neutral" : m.status}`}>{m.latest == null ? t("Brak danych") : <><i>{STATUS[m.status].mark}</i>{STATUS[m.status].word}</>}</span>
                <Sparkline values={m.points.slice(-30).map((p) => p.value)} color="var(--c-weight)" />
                <span className="metric-note">{m.note}</span>
                {m.latest_date && <span className="muted tiny">{relDate(m.latest_date)}</span>}
              </button>
            ))}
          </div>
          {!health.data.metrics.length && <Card><p className="muted">{t("Brak danych zdrowotnych. Zsynchronizuj zegarek.")}</p></Card>}
          <p className="muted foot center">{t("To obraz z zegarka i wagi, nie diagnoza lekarska.")}</p>
        </>
      )}

      {open && (
        <Sheet title={open.label} onClose={() => setOpen(null)}>
          <dl className="stats">
            <div><dt>{t("Ostatnio")}</dt><dd>{format(open, open.latest)}</dd></div>
            <div><dt>{t("Śr. 7 dni")}</dt><dd>{format(open, open.avg_7d)}</dd></div>
            <div><dt>{t("Norma 28 dni")}</dt><dd>{format(open, open.baseline_28d)}</dd></div>
          </dl>
          <TimeChart label={open.label} dates={open.points.map((p) => p.date)}
            refLine={open.baseline_28d != null ? { value: open.baseline_28d, label: t("norma") } : null}
            series={[{ name: open.label, color: "var(--c-weight)", kind: "line", values: open.points.map((p) => p.value), format: (v) => `${format(open, v)} ${open.unit}` }]} />
          <p>{open.note}</p>
        </Sheet>
      )}
    </div>
  );
}

/** Weekly means of complete days, so 90+ days stay readable on a phone. */
function byWeek(days: EnergyDay[]): EnergyDay[] {
  const out: EnergyDay[] = [];
  for (let end = days.length; end > 0; end -= 7) {
    const week = days.slice(Math.max(0, end - 7), end);
    const full = week.filter((d) => d.complete);
    const mean = (k: "eaten" | "burn" | "deficit" | "protein_g") => {
      const v = full.flatMap((d) => (d[k] == null ? [] : [d[k]]));
      return v.length ? Math.round(v.reduce((a, b) => a + b, 0) / v.length) : null;
    };
    out.unshift({ date: week[0].date, eaten: mean("eaten"), burn: mean("burn"), deficit: mean("deficit"), protein_g: mean("protein_g"), complete: true });
  }
  return out;
}

const format = (m: HealthMetric, v: number | null) => (m.key === "sleep_hours" || m.key === "vo2max" ? dec(v) : int(v));
