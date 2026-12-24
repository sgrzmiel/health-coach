import { t, LOCALE, plural } from "../../i18n";
import { useState } from "react";
import { api, type LabDocument, type LabItem, type Labs as LabsData } from "../../api";
import { TimeChart } from "../../charts";
import { num, parseDate, shortDate } from "../../format";
import { Card, Empty, Icon, Loading, Sheet, useLoad } from "../../ui";

export const LAB_ADVICE = t("Poza zakresem laboratorium: omów z lekarzem.");
// Lab history spans years, so the year matters.
const labDate = (s: string) => parseDate(s).toLocaleDateString(LOCALE, { day: "numeric", month: "short", year: "numeric" });
export const isOut = (x: LabItem) => x.latest.flag === "low" || x.latest.flag === "high";
const refText = (l: LabItem["latest"]) =>
  l.ref_text ?? (l.ref_low != null && l.ref_high != null ? `${num(l.ref_low)} – ${num(l.ref_high)}` : l.ref_high != null ? t("do {x}##range", { x: num(l.ref_high) }) : l.ref_low != null ? t("od {x}", { x: num(l.ref_low) }) : null);

function Flag({ flag }: { flag: LabItem["latest"]["flag"] }) {
  if (flag === "low") return <span className="tag warn">{t("↓ poniżej zakresu")}</span>;
  if (flag === "high") return <span className="tag warn">{t("↑ powyżej zakresu")}</span>;
  return null;
}

function Row({ x, onOpen }: { x: LabItem; onOpen: () => void }) {
  return (
    <li>
      <button type="button" onClick={onOpen}>
        <span className="grow">
          <b>{x.name}</b>
          <small>{labDate(x.latest.date)}{refText(x.latest) ? ` · ${t("zakres {x}", { x: refText(x.latest)! })}` : ""}</small>
          <Flag flag={x.latest.flag} />
        </span>
        <em className={isOut(x) ? "out" : ""}>{x.latest.value_text}<small>{x.unit ?? ""}</small></em>
        <Icon name="chevron" size={14} />
      </button>
    </li>
  );
}

export default function Labs() {
  const labs = useLoad(api.labs);
  if (!labs.data) return <Loading error={labs.error} retry={labs.reload} />;
  return <LabsView d={labs.data} />;
}

function LabsView({ d }: { d: LabsData }) {
  const [open, setOpen] = useState<LabItem | null>(null);
  const all = d.groups.flatMap((g) => g.items);
  const flagged = all.filter(isOut);
  if (!all.length) return <><Card><Empty icon="list">{t("Nie ma jeszcze wyników badań. Po imporcie z przychodni pojawią się tutaj.")}</Empty></Card><Documents /></>;

  return (
    <div className="cols">
      <div className="col">
        <Card title={t("Poza zakresem")} action={<span className={`pace ${d.out_of_range ? "behind" : "on"}`}>{d.out_of_range}</span>} className="out-card">
          {!flagged.length ? <Empty icon="check">{t("Wszystkie ostatnie wyniki mieszczą się w zakresach laboratorium.")}</Empty> : (
            <>
              <ul className="list">{flagged.map((x) => <Row key={x.code} x={x} onOpen={() => setOpen(x)} />)}</ul>
              <p className="muted tiny">{LAB_ADVICE}{" "}{t("To nie jest diagnoza.")}</p>
            </>
          )}
        </Card>
        <Documents />
        {!!d.reports.length && (
          <Card title={t("Badania")}>
            <ul className="list">
              {[...d.reports].sort((a, b) => b.date.localeCompare(a.date)).map((r) => (
                <li key={`${r.date}${r.title}${r.lab}`} className="kv"><span><b className="clamp2">{r.title || t("Badanie")}</b><small>{[labDate(r.date), r.lab].filter(Boolean).join(" · ")}</small></span><b>{plural(r.count, "{n} wyn.|{n} wyn.|{n} wyn.")}</b></li>
              ))}
            </ul>
          </Card>
        )}
      </div>
      <div className="col">
        {d.groups.map((g) => (
          <Card key={g.group} title={g.group} action={<span className="muted tiny">{g.items.length}</span>}>
            <ul className="list">{[...g.items].sort((a, b) => Number(isOut(b)) - Number(isOut(a))).map((x) => <Row key={x.code} x={x} onOpen={() => setOpen(x)} />)}</ul>
          </Card>
        ))}
      </div>
      {open && <Marker x={open} onClose={() => setOpen(null)} />}
    </div>
  );
}

function Marker({ x, onClose }: { x: LabItem; onClose: () => void }) {
  const l = x.latest;
  const points = [...x.points].filter((p) => p.value != null).sort((a, b) => a.date.localeCompare(b.date));
  return (
    <Sheet title={x.name} onClose={onClose}>
      <div className="weight-head">
        <p className="big">{l.value_text}<small>{x.unit ?? ""}</small></p>
        <Flag flag={l.flag} />
      </div>
      <dl className="stats" style={{ marginTop: 0 }}>
        <div><dt>{t("Data")}</dt><dd>{shortDate(l.date)} {l.date.slice(0, 4)}</dd></div>
        <div><dt>{t("Zakres lab.")}</dt><dd>{refText(l) ?? "–"}</dd></div>
        <div><dt>{t("Poprzednio")}</dt><dd>{x.previous?.value_text ?? "–"}</dd></div>
      </dl>
      {points.length ? (
        <TimeChart label={t("Historia: {name}", { name: x.name })} height={190} dates={points.map((p) => p.date)}
          refBand={l.ref_low != null || l.ref_high != null ? { low: l.ref_low, high: l.ref_high, label: t("zakres lab.") } : null}
          series={[{ name: x.name, color: "var(--c-ready)", kind: "line", marks: true, values: points.map((p) => p.value), format: (v) => `${num(v)} ${x.unit ?? ""}` }]} />
      ) : <Empty icon="info">{t("Wynik opisowy, bez wykresu.")}</Empty>}
      {points.length > 1 && (
        <p className="muted tiny">{t("Od {from} do {to}. Pasmo to zakres z ostatniego badania.", { from: labDate(points[0].date), to: labDate(points[points.length - 1].date) })}</p>
      )}
      {isOut(x) && <p className="note">{LAB_ADVICE}</p>}
    </Sheet>
  );
}

function Documents() {
  const docs = useLoad(api.labDocuments);
  const [open, setOpen] = useState<LabDocument | null>(null);
  if (!docs.data?.items.length) return null;
  return (
    <Card title={t("Badania obrazowe i opisowe")} action={<span className="muted tiny">{docs.data.items.length}</span>}>
      <ul className="list">
        {docs.data.items.map((x) => (
          <li key={x.id}>
            <button type="button" onClick={() => setOpen(x)}>
              <span className="grow"><b className="clamp2">{x.name}</b><small>{[labDate(x.date), x.lab].filter(Boolean).join(" · ")}</small></span>
              <Icon name="chevron" size={14} />
            </button>
          </li>
        ))}
      </ul>
      {open && (
        <Sheet title={open.name} onClose={() => setOpen(null)}>
          <p className="muted tiny">{[labDate(open.date), open.lab].filter(Boolean).join(" · ")}</p>
          {open.conclusion && <p className="note" style={{ whiteSpace: "pre-line" }}>{open.conclusion}</p>}
          <p style={{ whiteSpace: "pre-line" }}>{open.description}</p>
          {open.has_file && <p><a href={`/api/v2/labs/documents/${open.id}/file`} target="_blank" rel="noreferrer">{t("Otwórz PDF")}</a></p>}
          <p className="muted tiny">{t("Tekst przepisany z PDF; w razie wątpliwości sprawdź oryginał.")}</p>
        </Sheet>
      )}
    </Card>
  );
}
