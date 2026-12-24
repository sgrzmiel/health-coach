import { t, LANG } from "../../i18n";
// Garmin names next to every exercise, and the how-to sheet opened by tapping one.
import { useEffect, useState } from "react";
import { api, type ExerciseGuide, type GarminIndex, type GarminName } from "../../api";
import { Icon, Loading, Sheet, useLoad } from "../../ui";

// One request shared by all rows; a failed one is retried on the next mount.
let cached: Promise<GarminIndex> | null = null;
const loadIndex = () => (cached ??= api.garminIndex().catch((e) => { cached = null; throw e; }));
/** Call after adding an exercise, so its name resolves. */
export const forgetGarminIndex = () => { cached = null; };

function useIndex() {
  const [index, setIndex] = useState<GarminIndex | null>(null);
  useEffect(() => {
    let live = true;
    loadIndex().then((i) => { if (live) setIndex(i); }, () => {});
    return () => { live = false; };
  }, []);
  return index;
}

/** Library key and Garmin name of an exercise known by key, by name or both. */
function useExercise(k: string | undefined, name: string | undefined) {
  const index = useIndex();
  if (!index) return { key: undefined, garmin: undefined };
  const known = k != null && (k in index.items || Object.values(index.names).includes(k));
  const key = known ? k : name ? index.names[name.toLocaleLowerCase("pl")] : undefined;
  return { key, garmin: key ? index.items[key] : undefined };
}

const Names = ({ g }: { g: GarminName }) => (
  <span className="garmin">
    {/* first line: the watch name in the app language */}
    <span className="garmin-pl">{g.approx ? "≈ " : ""}{LANG === "en" ? g.en : g.pl}</span>
    <span className="garmin-en">{LANG === "en" ? g.pl : g.en}</span>
  </span>
);

export function GarminLabel({ k, name }: { k?: string; name?: string }) {
  const { garmin } = useExercise(k, name);
  return garmin ? <Names g={garmin} /> : null;
}

/** Tappable exercise: shows `children` (default: the name) with the Garmin name, opens the how-to. */
export function ExerciseInfo({ k, name, className = "", children }: { k?: string; name: string; className?: string; children?: React.ReactNode }) {
  const { key, garmin } = useExercise(k, name);
  const [open, setOpen] = useState(false);
  const body = <>{children ?? <b>{name}</b>}{garmin && <Names g={garmin} />}</>;
  if (!key) return <div className={className}>{body}</div>;
  return (
    <>
      <button type="button" className={`ex-info ${className}`} aria-haspopup="dialog" onClick={() => setOpen(true)}>{body}</button>
      {open && <GuideSheet k={key} name={name} onClose={() => setOpen(false)} />}
    </>
  );
}

/** Small round button for rows whose main tap does something else. */
export function GuideButton({ k, name }: { k?: string; name: string }) {
  const { key } = useExercise(k, name);
  const [open, setOpen] = useState(false);
  if (!key) return null;
  return (
    <>
      <button type="button" className="icon-btn small" aria-label={t("{name}: jak wykonać", { name })} aria-haspopup="dialog" onClick={() => setOpen(true)}><Icon name="info" size={18} /></button>
      {open && <GuideSheet k={key} name={name} onClose={() => setOpen(false)} />}
    </>
  );
}

function GuideSheet({ k, name, onClose }: { k: string; name: string; onClose: () => void }) {
  return (
    <Sheet title={name} onClose={onClose}>
      <Guide k={k} />
    </Sheet>
  );
}

export function Guide({ k }: { k: string }) {
  const guide = useLoad(() => api.exerciseGuide(k), [k]);
  if (!guide.data) return <Loading error={guide.error} retry={guide.reload} />;
  return <GuideBody g={guide.data} />;
}

function GuideBody({ g }: { g: ExerciseGuide }) {
  const [broken, setBroken] = useState(false);
  return (
    <div className="howto">
      {g.images.length > 0 && (broken ? <p className="muted">{t("Zdjęcia niedostępne (brak internetu).")}</p> : (
        <div className="frames">
          {g.images.map((src, i) => (
            <figure key={src}>
              <img src={src} alt={`${g.name}: ${i ? t("pozycja końcowa") : t("pozycja początkowa")}`} referrerPolicy="no-referrer" onError={() => setBroken(true)} />
              <figcaption>{i + 1}</figcaption>
            </figure>
          ))}
        </div>
      ))}
      {g.garmin ? (
        <div className="garmin-box">
          <span className="field-label">{t("W zegarku Garmin")}{g.garmin.approx ? ` ${t("(najbliższe ćwiczenie, brak dokładnego)")}` : ""}</span>
          <Names g={g.garmin} />
        </div>
      ) : <p className="muted">{t("Brak przypisanej nazwy Garmina.")}</p>}
      {g.setup && <><h3>{t("Ustawienie")}</h3><p>{g.setup}</p></>}
      {g.steps.length > 0 && <><h3>{t("Wykonanie")}</h3><ol>{g.steps.map((s) => <li key={s}>{s}</li>)}</ol></>}
      {g.mistakes.length > 0 && <><h3>{t("Częste błędy")}</h3><ul>{g.mistakes.map((s) => <li key={s}>{s}</li>)}</ul></>}
      {!g.steps.length && <p className="muted">{t("Dla tego ćwiczenia nie ma jeszcze instrukcji.")}</p>}
      {g.cue && <p className="note">{g.cue}</p>}
      {g.muscles.length > 0 && <div className="chips">{g.muscles.map((m) => <span key={m} className="tag">{m}</span>)}</div>}
    </div>
  );
}
