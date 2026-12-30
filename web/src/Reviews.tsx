import { useState } from "react";
import { api, type Review } from "./api";
import { shortDate, duration } from "./format";
import { t } from "./i18n";
import { Card, errorText, useLoad } from "./ui";

/** Stored workout assessments. A new one is asked for only by pressing the button. */
export default function Reviews({ days }: { days: number }) {
  const list = useLoad(() => api.reviews(days), [days]);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  if (!list.data?.items.length) return null;

  const ask = async (r: Review) => {
    setBusy(r.key);
    setError(null);
    try { await api.refreshReview(r.key); await list.reload(); }
    catch (e) { setError(errorText(e)); }
    finally { setBusy(null); }
  };

  return (
    <Card title={t("Ocena trenera")}>
      {error && <p className="note">{error}</p>}
      {list.data.items.map((r) => (
        <div key={r.key}>
          <p><b>{r.title}</b> <span className="muted">{shortDate(r.date)} · {duration(r.minutes)}</span></p>
          {r.text && <p style={{ whiteSpace: "pre-line" }}>{r.text}</p>}
          <button type="button" className="btn small" disabled={busy !== null} onClick={() => void ask(r)}>
            {busy === r.key ? t("Oceniam…") : r.text ? t("Oceń ponownie") : t("Oceń")}
          </button>
        </div>
      ))}
    </Card>
  );
}
