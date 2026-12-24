import { t } from "../../i18n";
import { useEffect, useState } from "react";
import type { NextWorkout } from "../../api";
import { Icon, Segmented } from "../../ui";
import { DRAFT_KEY, newDraft, readDraft, type Draft } from "./draft";
import Equipment from "./Equipment";
import Exercises from "./Exercises";
import History from "./History";
import Logger from "./Logger";
import Program from "./Program";
import Week from "./Week";

const SEGMENTS = [
  { value: "tydzien", label: t("Tydzień") },
  { value: "program", label: t("Program") },
  { value: "cwiczenia", label: t("Ćwiczenia") },
  { value: "sprzet", label: t("Sprzęt") },
  { value: "historia", label: t("Historia") },
];

export default function Training({ sub }: { sub: string }) {
  const [draft, setDraft] = useState<Draft | null>(readDraft);
  useEffect(() => {
    if (draft) localStorage.setItem(DRAFT_KEY, JSON.stringify(draft));
    else localStorage.removeItem(DRAFT_KEY);
  }, [draft]);
  const [logging, setLogging] = useState(false);
  const segment = SEGMENTS.some((s) => s.value === sub) ? sub : "tydzien";

  const start = (w: NextWorkout | null) => {
    setDraft(draft ?? newDraft(w));
    setLogging(true);
    window.scrollTo(0, 0);
  };

  if (draft && logging) return <Logger draft={draft} setDraft={setDraft} onBack={() => setLogging(false)} />;
  return (
    <div>
      <header className="top">
        <div><p className="kicker">{t("Siła i kondycja")}</p><h1>{t("Trening")}</h1></div>
        {draft && <button type="button" className="btn small primary" onClick={() => start(null)}><Icon name="play" size={13} />{t("W toku")}</button>}
      </header>
      <div className="seg-row">
        <Segmented label={t("Sekcja treningu")} className="tight" value={segment} onChange={(v) => { location.hash = v === "tydzien" ? "#/trening" : `#/trening/${v}`; }} options={SEGMENTS} />
      </div>
      <div className="page" key={segment}>
        {segment === "tydzien" && <Week draft={draft} onStart={start} />}
        {segment === "program" && <Program draft={draft} onStart={start} />}
        {segment === "cwiczenia" && <Exercises />}
        {segment === "sprzet" && <Equipment />}
        {segment === "historia" && <History />}
      </div>
    </div>
  );
}
