import { t } from "../../i18n";
import { useState } from "react";
import { api, type Focus, type NextWorkout } from "../../api";
import { num } from "../../format";
import { FocusChips, readFocus, storeFocus } from "../../shared";
import { Card, errorText, Icon, Loading, useLoad } from "../../ui";
import type { Draft } from "./draft";
import { ExerciseInfo } from "./guide";

/** The session for today: pick a variant, see the exercises, start logging. */
export default function TodayWorkout({ dayId, draft, onStart }: { dayId?: string | null; draft: Draft | null; onStart: (w: NextWorkout | null) => void }) {
  const [focus, setFocus] = useState<Focus>(readFocus);
  const [all, setAll] = useState(false);
  const next = useLoad(() => api.nextWorkout(dayId, focus), [dayId, focus]);
  const w = next.data;
  const stale = !!w && (w.focus ?? "full") !== focus;
  const pick = (f: Focus) => { storeFocus(f); setFocus(f); };
  const [sending, setSending] = useState(false);
  const [sendError, setSendError] = useState<string | null>(null);
  // the outcome itself is shown by GarminNotice
  const send = async () => {
    setSending(true); setSendError(null);
    try { await api.sendToWatch(w?.day_id, focus); }
    catch (e) { setSendError(errorText(e)); }
    finally { setSending(false); }
  };

  if (!w) {
    return (
      <>
        <Loading error={next.error} retry={next.reload} />
        {next.error && <button type="button" className="btn block" onClick={() => onStart(null)}>{draft ? t("Wróć do treningu") : t("Zacznij pusty trening")}</button>}
      </>
    );
  }
  const shown = all ? w.exercises : w.exercises.slice(0, 5);
  return (
    <Card title={t("Dzisiejszy trening")} className="today-workout">
      {!!w.focus_options?.length && <FocusChips options={w.focus_options} value={focus} onChange={pick} />}
      <div aria-busy={stale} style={{ opacity: stale ? 0.5 : 1, transition: "opacity .2s" }}>
        <h3 style={{ marginTop: 12 }}>{w.title}</h3>
        {w.focus_note && <p className="note" style={{ marginTop: 6 }}>{w.focus_note}</p>}
      </div>
      <button type="button" className="btn primary block" style={{ marginTop: 12 }} disabled={stale} onClick={() => onStart(w)}>
        <Icon name="play" size={16} />{draft ? t("Wróć do treningu w toku") : t("Zacznij trening")}
      </button>
      {draft && <p className="muted tiny center" style={{ marginTop: 8 }}>{t("W toku: {title}. Nowy wariant po zakończeniu lub porzuceniu.", { title: `${draft.title}${draft.focusLabel ? ` · ${draft.focusLabel}` : ""}` })}</p>}
      <div aria-busy={stale} style={{ opacity: stale ? 0.5 : 1, transition: "opacity .2s" }}>
        <div style={{ margin: "8px 0" }}>
          {shown.map((e, i) => (
            <div key={e.key} className="ex-row">
              <span className="ex-num">{i + 1}</span>
              <ExerciseInfo k={e.key} name={e.name} className="grow">
                <b>{e.name}</b>
                <small>{e.sets} × {e.reps}{e.weight_kg != null && ` · ${num(e.weight_kg)} kg`}{e.rest_s ? ` · ${t("przerwa {s} s", { s: e.rest_s })}` : ""}</small>
              </ExerciseInfo>
            </div>
          ))}
          {!w.exercises.length && <p className="muted">{t("Brak ćwiczeń w tym wariancie.")}</p>}
          {w.exercises.length > 5 && <button type="button" className="btn quiet small" onClick={() => setAll(!all)}>{all ? t("Zwiń") : t("Pokaż wszystkie ({n})", { n: w.exercises.length })}</button>}
        </div>
        {w.note && <details className="why"><summary>{t("Dlaczego tak")}<Icon name="down" size={14} /></summary><p className="muted">{w.note}</p></details>}
      </div>
      <button type="button" className="btn block" style={{ marginTop: 8 }} disabled={stale || sending || !w.exercises.length} onClick={send}>
        {sending ? t("Wysyłam…") : t("Wyślij na zegarek")}
      </button>
      {sendError && <p className="note" role="alert" style={{ marginTop: 8 }}>{sendError}</p>}
    </Card>
  );
}
