import { t } from "../../i18n";
import { useState } from "react";
import { api } from "../../api";
import { Card, Empty, Icon, Loading, Segmented, Sheet, useLoad } from "../../ui";
import { Monitor } from "../perf/parts";
import Trend from "../Trend";
import BloodPressure, { BpEntry, BpSummary } from "./BloodPressure";
import Labs, { isOut, LAB_ADVICE } from "./Labs";

const SEGMENTS = [
  { value: "przeglad", label: t("Przegląd") },
  { value: "cisnienie", label: t("Ciśnienie##tab") },
  { value: "badania", label: t("Badania") },
  { value: "trendy", label: t("Trendy") },
];

export default function Health({ sub }: { sub: string }) {
  const segment = SEGMENTS.some((s) => s.value === sub) ? sub : "przeglad";
  return (
    <div>
      <header className="top">
        <h1>{t("Zdrowie")}</h1>
        {/* Server-rendered page with its own print button; the lang cookie picks the language. */}
        <a className="btn tinted" href="/api/v2/report/doctor" target="_blank" rel="noreferrer">{t("Raport dla lekarza")}</a>
      </header>
      <div className="seg-row">
        <Segmented label={t("Sekcja zdrowia")} className="tight" value={segment} onChange={(v) => { location.hash = v === "przeglad" ? "#/zdrowie" : `#/zdrowie/${v}`; }} options={SEGMENTS} />
      </div>
      <div className="page" key={segment}>
        {segment === "przeglad" && <Overview />}
        {segment === "cisnienie" && <BloodPressure />}
        {segment === "badania" && <Labs />}
        {segment === "trendy" && <Trend />}
      </div>
    </div>
  );
}

const More = ({ to, label }: { to: string; label: string }) => <a className="link" href={to}>{label}<Icon name="chevron" size={14} /></a>;

function Overview() {
  const perf = useLoad(() => api.performance());
  const bp = useLoad(() => api.bp(30));
  const labs = useLoad(api.labs);
  const [adding, setAdding] = useState(false);
  const flagged = labs.data?.groups.flatMap((g) => g.items).filter(isOut) ?? [];
  const lastReport = labs.data?.reports.map((r) => r.date).sort().pop();

  return (
    <div className="cols">
      <div className="col">
        {perf.data ? <Monitor items={perf.data.monitor} /> : <Card title={t("Monitor zdrowia")}>{perf.error ? <Empty icon="info">{perf.error}</Empty> : <Loading error={null} retry={perf.reload} />}</Card>}
      </div>
      <div className="col">
        <Card title={t("Ciśnienie")} action={<More to="#/zdrowie/cisnienie" label={t("Historia")} />}>
          {bp.data ? (
            <>
              <BpSummary d={bp.data} />
              <button type="button" className="btn tinted block" style={{ marginTop: 12 }} onClick={() => setAdding(true)}><Icon name="plus" size={16} />{t("Nowy pomiar")}</button>
              {adding && (
                <Sheet title={t("Nowy pomiar")} onClose={() => setAdding(false)}>
                  <p className="muted">{t("Po 5 minutach spokojnego siedzenia, mankiet na wysokości serca.")}</p>
                  <BpEntry onSaved={async () => { await bp.reload(); setAdding(false); }} />
                </Sheet>
              )}
            </>
          ) : <Empty icon="heart">{bp.error ?? t("Wczytuję…")}</Empty>}
        </Card>
        <Card title={t("Badania")} action={<More to="#/zdrowie/badania" label={t("Wszystkie")} />}>
          {!labs.data ? <Empty icon="list">{labs.error ?? t("Wczytuję…")}</Empty> : !lastReport ? <Empty icon="list">{t("Nie ma jeszcze wyników badań.")}</Empty> : (
            <>
              <p className="big">{labs.data.out_of_range}<small>{t("poza zakresem laboratorium")}</small></p>
              <p className="muted">{flagged.length ? flagged.slice(0, 3).map((x) => x.name).join(", ") + (flagged.length > 3 ? ` ${t("i {n} inne", { n: flagged.length - 3 })}` : "") : t("Ostatnie wyniki w zakresach.")}</p>
              {flagged.length > 0 && <p className="muted tiny" style={{ marginTop: 6 }}>{LAB_ADVICE}</p>}
            </>
          )}
        </Card>
      </div>
    </div>
  );
}
