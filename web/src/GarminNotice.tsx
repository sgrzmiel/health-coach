import { useEffect, useState } from "react";
import { GARMIN_EVENT, type GarminPush } from "./api";

/** What happened on Garmin's side after a save; stays longer when something went wrong. */
export default function GarminNotice() {
  const [notice, setNotice] = useState<GarminPush | null>(null);
  useEffect(() => {
    const show = (e: Event) => setNotice((e as CustomEvent<GarminPush>).detail);
    addEventListener(GARMIN_EVENT, show);
    return () => removeEventListener(GARMIN_EVENT, show);
  }, []);
  useEffect(() => {
    if (!notice) return;
    const ok = (notice.status === "sent" || notice.status === "exists") && !notice.skipped.length;
    const t = setTimeout(() => setNotice(null), ok ? 4000 : 9000);
    return () => clearTimeout(t);
  }, [notice]);
  return (
    <div role="status" aria-live="polite">
      {notice && <button type="button" className="garmin-notice" onClick={() => setNotice(null)}>{notice.message}</button>}
    </div>
  );
}
