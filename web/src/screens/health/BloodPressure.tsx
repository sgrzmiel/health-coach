import { t } from "../../i18n";
import { useState } from "react";
import { api, type BpData } from "../../api";
import { Legend, TimeChart } from "../../charts";
import { int, parseNum, shortDate, todayIso } from "../../format";
import { Card, ConfirmButton, Empty, errorText, Field, Icon, Loading, Segmented, useLoad } from "../../ui";

const SOURCE = { manual: t("ręcznie"), withings: "Withings", import: "import" } as const;
const pair = (a: { sys: number; dia: number } | null) => (a ? `${int(a.sys)}/${int(a.dia)}` : "–");

/** 7-day average and its category, shared by the overview and the pressure screen. */
export function BpSummary({ d }: { d: BpData }) {
  const last = [...d.readings].sort((a, b) => `${b.date}${b.time ?? ""}`.localeCompare(`${a.date}${a.time ?? ""}`))[0];
  return (
    <>
      <div className="bp-head">
        <p className="big">{pair(d.avg_7d)}<small>mmHg</small></p>
        <div className="row">
          <span className="muted">{t("średnia z 7 dni")}</span>
          {d.category && <span className={`category tone-${d.category.tone}`}><Icon name={d.category.tone === "good" ? "check" : d.category.tone === "warn" ? "warn" : "info"} size={13} />{d.category.label}</span>}
        </div>
      </div>
      <p className="muted">
        {last ? `${t("Ostatni: {x}", { x: `${last.sys}/${last.dia}` })}${last.pulse != null ? `, ${t("puls {n}", { n: last.pulse })}` : ""} · ${shortDate(last.date)}` : t("Brak pomiarów.")}
      </p>
      {d.advice && <p className="muted" style={{ marginTop: 6 }}>{d.advice}</p>}
    </>
  );
}

export function BpEntry({ onSaved }: { onSaved: () => Promise<unknown> | unknown }) {
  const [f, setF] = useState({ sys: "", dia: "", pulse: "" });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);
  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    const sys = parseNum(f.sys), dia = parseNum(f.dia), pulse = parseNum(f.pulse);
    if (sys == null || dia == null || sys < 50 || sys > 300 || dia < 30 || dia > 200 || sys <= dia) return setError(t("Sprawdź wartości: skurczowe 50–300, rozkurczowe 30–200."));
    setBusy(true); setError(null);
    try {
      await api.addBp({ date: todayIso(), time: new Date().toTimeString().slice(0, 5), sys: Math.round(sys), dia: Math.round(dia), ...(pulse == null ? {} : { pulse: Math.round(pulse) }) });
      setF({ sys: "", dia: "", pulse: "" }); setSaved(true);
      await onSaved();
    } catch (err) { setError(errorText(err)); }
    finally { setBusy(false); }
  };
  const input = (k: keyof typeof f, label: string, placeholder: string) => (
    <Field label={label}><input inputMode="numeric" value={f[k]} placeholder={placeholder} onChange={(e) => { setSaved(false); setF({ ...f, [k]: e.target.value }); }} /></Field>
  );
  return (
    <form className="form bp-entry" onSubmit={submit}>
      <div className="row3">{input("sys", t("Skurczowe"), "120")}{input("dia", t("Rozkurczowe"), "80")}{input("pulse", t("Puls"), "60")}</div>
      {error && <p className="note" role="alert">{error}</p>}
      <button className="btn primary block" disabled={busy || !f.sys || !f.dia}>{busy ? t("Zapisuję…") : saved ? t("Zapisane ✓") : t("Zapisz pomiar")}</button>
    </form>
  );
}

export default function BloodPressure() {
  const [days, setDays] = useState(30);
  const bp = useLoad(() => api.bp(days), [days]);
  const [error, setError] = useState<string | null>(null);
  const d = bp.data;
  if (!d) return <Loading error={bp.error} retry={bp.reload} />;
  const ordered = [...d.readings].sort((a, b) => `${a.date}${a.time ?? ""}`.localeCompare(`${b.date}${b.time ?? ""}`));
  const remove = async (id: number) => {
    try { await api.deleteBp(id); await bp.reload(); }
    catch (e) { setError(errorText(e)); }
  };

  return (
    <div className="cols">
      <div className="col">
        <Card title={t("Ciśnienie")}>
          <BpSummary d={d} />
          <dl className="stats">
            <div><dt>{t("Śr. 30 dni")}</dt><dd>{pair(d.avg_30d)}</dd></div>
            <div><dt>{t("Puls 7 dni")}</dt><dd>{int(d.avg_7d?.pulse)}</dd></div>
            <div><dt>{t("Pomiarów")}</dt><dd>{d.readings.length}</dd></div>
          </dl>
        </Card>
        <Card title={t("Nowy pomiar")}>
          <p className="muted" style={{ marginBottom: 10 }}>{t("Po 5 minutach spokojnego siedzenia, mankiet na wysokości serca.")}</p>
          <BpEntry onSaved={bp.reload} />
        </Card>
      </div>
      <div className="col">
        <Card title={t("Historia")} action={<Segmented label={t("Okres w dniach")} className="mini" value={days} onChange={setDays} options={[{ value: 30, label: "30" }, { value: 90, label: "90" }, { value: 365, label: t("Rok") }]} />}>
          {!ordered.length ? <Empty icon="heart">{t("Brak pomiarów w tym okresie.")}</Empty> : (
            <>
              <Legend items={[{ name: t("Skurczowe"), color: "var(--c-ready)" }, { name: t("Rozkurczowe"), color: "var(--c-strength)" }]} />
              <TimeChart label={t("Ciśnienie skurczowe i rozkurczowe")} height={210} fitRef dates={ordered.map((r) => r.date)}
                refLines={[{ value: 135, label: "135" }, { value: 85, label: "85" }]}
                series={[
                  { name: t("Skurczowe"), color: "var(--c-ready)", kind: "line", marks: true, values: ordered.map((r) => r.sys), format: (v) => `${int(v)} mmHg` },
                  { name: t("Rozkurczowe"), color: "var(--c-strength)", kind: "line", marks: true, values: ordered.map((r) => r.dia), format: (v) => `${int(v)} mmHg` },
                ]} />
              <p className="muted tiny" style={{ marginTop: 8 }}>{t("Linie 135/85: próg dla pomiarów domowych (ESC).")}</p>
              {error && <p className="note">{error}</p>}
              <ul className="list bp-list">
                {[...ordered].reverse().slice(0, 12).map((r) => (
                  <li key={r.id} className="kv">
                    <span><b>{r.sys}/{r.dia}</b>{r.pulse != null && ` · ${t("puls {n}", { n: r.pulse })}`}<small>{shortDate(r.date)}{r.time ? `, ${r.time}` : ""} · {SOURCE[r.source] ?? r.source}{r.note ? ` · ${r.note}` : ""}</small></span>
                    <ConfirmButton className="btn quiet small danger" label={<Icon name="trash" size={16} />} confirm={t("Usuń?")} onConfirm={() => remove(r.id)} />
                  </li>
                ))}
              </ul>
            </>
          )}
        </Card>
      </div>
    </div>
  );
}
