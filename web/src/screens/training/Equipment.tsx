import { t } from "../../i18n";
import { useState } from "react";
import { api, type EquipmentItem } from "../../api";
import { Card, ConfirmButton, Empty, errorText, Field, Icon, Loading, Sheet, useLoad } from "../../ui";
import { EQUIPMENT_KIND } from "./labels";

export default function Equipment() {
  const list = useLoad(api.equipment);
  const [sheet, setSheet] = useState<EquipmentItem | "new" | null>(null);
  if (!list.data) return <Loading error={list.error} retry={list.reload} />;
  return (
    <div className="stack" style={{ maxWidth: 640 }}>
      <Card title={t("Twoja siłownia")} action={<button type="button" className="btn small tinted" onClick={() => setSheet("new")}><Icon name="plus" size={15} />{t("Dodaj")}</button>}>
        {!list.data.items.length ? <Empty icon="train">{t("Dodaj sprzęt, który masz. Od tego zależą dostępne ćwiczenia.")}</Empty> : (
          <ul className="list">
            {list.data.items.map((e) => (
              <li key={e.id}>
                <button type="button" onClick={() => setSheet(e)}>
                  <span className="badge-icon" style={{ "--c": "var(--c-strength)" } as React.CSSProperties}><Icon name="train" size={16} /></span>
                  <span className="grow"><b>{e.name}</b><small>{[EQUIPMENT_KIND[e.kind] ?? e.kind, e.detail].filter(Boolean).join(" · ")}</small></span>
                  <Icon name="chevron" size={14} />
                </button>
              </li>
            ))}
          </ul>
        )}
      </Card>
      <p className="muted tiny center">{t("Ćwiczenia bez wymaganego sprzętu są oznaczone jako niedostępne i nie trafiają do wariantów.")}</p>
      {sheet && <EquipmentSheet item={sheet === "new" ? null : sheet} onClose={() => setSheet(null)} onSaved={list.reload} />}
    </div>
  );
}

function EquipmentSheet({ item, onClose, onSaved }: { item: EquipmentItem | null; onClose: () => void; onSaved: () => Promise<unknown> }) {
  const [name, setName] = useState(item?.name ?? "");
  const [kind, setKind] = useState(item?.kind ?? "dumbbell");
  const [detail, setDetail] = useState(item?.detail ?? "");
  const [error, setError] = useState<string | null>(null);
  const run = async (fn: () => Promise<unknown>) => {
    try { await fn(); await onSaved(); onClose(); } catch (e) { setError(errorText(e)); }
  };
  const kinds = item && !(item.kind in EQUIPMENT_KIND) ? { ...EQUIPMENT_KIND, [item.kind]: item.kind } : EQUIPMENT_KIND;
  return (
    <Sheet title={item ? t("Edytuj sprzęt") : t("Nowy sprzęt")} onClose={onClose}>
      <form className="form" onSubmit={(e) => {
        e.preventDefault();
        const body = { name: name.trim(), kind, detail: detail.trim() };
        if (body.name) void run(() => (item ? api.editEquipment(item.id, body) : api.addEquipment(body)));
      }}>
        <Field label={t("Nazwa")}><input value={name} onChange={(e) => setName(e.target.value)} placeholder={t("np. Kettlebell 16 kg")} /></Field>
        <Field label={t("Rodzaj")}><select value={kind} onChange={(e) => setKind(e.target.value)}>{Object.entries(kinds).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></Field>
        <Field label={t("Szczegóły (opcjonalnie)")}><input value={detail} onChange={(e) => setDetail(e.target.value)} placeholder={t("np. 4×5 kg, 2×10 kg")} /></Field>
        {error && <p className="note" role="alert">{error}</p>}
        <button className="btn primary block" disabled={!name.trim()}>{t("Zapisz")}</button>
        {item && <ConfirmButton className="btn quiet block danger" label={t("Usuń")} confirm={t("Stuknij jeszcze raz, aby usunąć")} onConfirm={() => run(() => api.deleteEquipment(item.id))} />}
      </form>
    </Sheet>
  );
}
