import { t } from "../i18n";
import { useState } from "react";
import { api, type Movement as Data, type MovementPeriod } from "../api";
import { TimeChart } from "../charts";
import { dec, int, shortDate, signed } from "../format";
import { Card, Empty, Loading, Segmented, useLoad } from "../ui";

type Unit = "steps" | "km";

export default function Movement() {
  const [period, setPeriod] = useState<MovementPeriod>("week");
  const [offset, setOffset] = useState(0);
  const [unit, setUnit] = useState<Unit>("steps");
  const { data, error, reload } = useLoad(() => api.movement(period, offset), [period, offset]);

  return (
    <div className="page">
      <header className="top">
        <div>
          <p className="kicker"><a href="#/dzis">{t("Dziś")}</a></p>
          <h1>{t("Kroki i dystans")}</h1>
        </div>
      </header>
      <Segmented label={t("Okres")} value={period} onChange={(p) => { setPeriod(p); setOffset(0); }}
        options={[{ value: "week", label: t("Tydzień") }, { value: "month", label: t("Miesiąc") }, { value: "year", label: t("Rok") }]} />
      {!data ? <Loading error={error} retry={reload} /> : (
        <>
          <div className="move-nav">
            <button type="button" className="icon-btn" disabled={!data.has_older} onClick={() => setOffset(offset + 1)} aria-label={t("Poprzedni okres")}>‹</button>
            <b>{periodName(data)}</b>
            <button type="button" className="icon-btn" disabled={offset === 0} onClick={() => setOffset(offset - 1)} aria-label={t("Następny okres")}>›</button>
          </div>
          {data.total.days === 0 ? <Card><Empty icon="train">{t("Brak danych w tym okresie")}</Empty></Card> : <Summary data={data} unit={unit} setUnit={setUnit} />}
        </>
      )}
    </div>
  );
}

function periodName(d: Data) {
  if (d.period === "year") return d.start.slice(0, 4);
  if (d.period === "month") return `${d.start.slice(5, 7)}.${d.start.slice(0, 4)}`;
  return `${shortDate(d.start)} – ${shortDate(d.end)}`;
}

function Summary({ data, unit, setUnit }: { data: Data; unit: Unit; setUnit: (u: Unit) => void }) {
  const { total, previous } = data;
  const diff = total.avg_steps != null && previous.avg_steps ? Math.round((total.avg_steps / previous.avg_steps - 1) * 100) : null;
  return (
    <>
      <Card>
        <div className="move-totals">
          <div><p className="big">{int(total.steps)}</p><p className="muted">{t("kroków")}</p></div>
          <div><p className="big">{total.km != null && total.km >= 1000 ? int(total.km) : dec(total.km)}<small>km</small></p><p className="muted">{t("z całego dnia")}</p></div>
        </div>
        <p className="muted">{t("Średnio {n} kroków dziennie", { n: int(total.avg_steps) })}
          {diff != null && ` · ${t("{x}% do poprzedniego okresu", { x: signed(diff, int) })}`}</p>
        {total.best && <p className="muted tiny">{t("Najlepszy dzień: {date}, {n} kroków", { date: shortDate(total.best.date), n: int(total.best.steps) })}</p>}
      </Card>
      <Card>
        <Segmented label={t("Jednostka")} value={unit} onChange={setUnit}
          options={[{ value: "steps", label: t("Kroki") }, { value: "km", label: "km" }]} />
        <TimeChart label={unit === "km" ? "km" : t("Kroki")} zero dates={data.bars.map((b) => b.date)}
          series={[{ name: unit === "km" ? "km" : t("Kroki"), color: "var(--c-move)", kind: "bar", format: unit === "km" ? dec : int, values: data.bars.map((b) => b[unit]) }]} />
        {data.period === "year" && <p className="muted tiny">{t("Słupek to suma z miesiąca.")}</p>}
      </Card>
      {data.activities.length > 0 && (
        <Card title={t("Zapisane aktywności")}>
          <ul className="list">
            {data.activities.map((a) => (
              <li key={a.key}>
                <div className="move-row"><span className="grow"><b>{a.label}</b><small>{a.count}× · {int(a.minutes)} min</small></span><em>{dec(a.km)} km</em></div>
              </li>
            ))}
          </ul>
          {data.activities_since && data.activities_since > data.start && (
            <p className="muted tiny">{t("Aktywności mam od {date}.", { date: shortDate(data.activities_since) })}</p>
          )}
        </Card>
      )}
    </>
  );
}
