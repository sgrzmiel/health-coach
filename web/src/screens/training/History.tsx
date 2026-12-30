import { t, plural } from "../../i18n";
import { useState } from "react";
import { api, type Activity, type Workout } from "../../api";
import { Meter } from "../../charts";
import { dec, duration, int, num, shortDate, todayIso, WEEKDAY } from "../../format";
import { Card, ConfirmButton, Empty, errorText, Icon, useLoad } from "../../ui";
import Reviews from "../../Reviews";
import { ExerciseInfo } from "./guide";
import { SPORT } from "./labels";

export default function History() {
  const week = useLoad(api.week);
  const history = useLoad(api.workouts);
  const activities = useLoad(() => api.activities(30));
  const [open, setOpen] = useState<number | null>(null);
  const [all, setAll] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const w = week.data;
  const maxMin = Math.max(30, ...(w?.days.map((d) => d.minutes ?? 0) ?? []));
  const cardio = w ? w.cardio_sessions ?? Math.max(0, w.days.reduce((a, d) => a + d.activities, 0) - (w.strength_sessions ?? 0)) : 0;
  const isWalk = (a: Activity) => /walk|hik/.test(a.sport);
  const training = activities.data?.items.filter((a) => !isWalk(a)) ?? [];
  const walks = activities.data?.items.filter(isWalk) ?? [];

  const remove = async (id: number) => {
    try { await api.deleteWorkout(id); await history.reload(); void week.reload(); }
    catch (e) { setError(errorText(e)); }
  };

  return (
    <div className="cols">
      <div className="col">
        {w && (
          <Card title={t("Treningi w tym tygodniu")}>
            <div className="week">
              {w.days.map((d, i) => (
                <div key={d.date} className={d.date === todayIso() ? "today" : ""} title={`${shortDate(d.date)}: ${duration(d.minutes)}`}>
                  <span className="bar"><i style={{ height: `${((d.minutes ?? 0) / maxMin) * 100}%` }} /></span>
                  <b aria-label={d.strength ? t("siła") : undefined}>{d.strength ? "●" : " "}</b>
                  <small>{WEEKDAY[i]}</small>
                </div>
              ))}
            </div>
            <div className="targets">
              <div><span>{t("Siła")}</span><b>{int(w.strength_sessions)} / {w.target.strength}</b><Meter label={t("Siła")} value={w.strength_sessions} max={w.target.strength} color="var(--c-strength)" /></div>
              <div><span>{t("Cardio")}</span><b>{cardio} / {w.target.cardio}</b><Meter label={t("Cardio")} value={cardio} max={w.target.cardio} color="var(--c-weight)" /></div>
            </div>
            <p className="muted foot">{t("{total} treningu, w tym {z2} w strefie 2. Kropka = dzień z siłą.", { total: duration(w.minutes_total), z2: duration(w.z2_minutes) })}
              {!!w.walk_minutes && ` ${t("Spacery osobno: {x}.", { x: duration(w.walk_minutes) })}`}</p>
          </Card>
        )}
        <Reviews days={30} />
        <Card title={t("Siłownia")}>
          {error && <p className="note">{error}</p>}
          {!history.data ? <p className="muted">{history.error ?? t("Wczytuję…")}</p> : !history.data.items.length ? <Empty icon="train">{t("Pierwszy zapisany trening pojawi się tutaj.")}</Empty> : (
            <ul className="list">
              {history.data.items.map((h: Workout) => (
                <li key={h.id}>
                  <button type="button" onClick={() => setOpen(open === h.id ? null : h.id)} aria-expanded={open === h.id}>
                    <span className="grow"><b>{shortDate(h.date)}</b><small>{plural(h.sets.length, "{n} seria|{n} serie|{n} serii")} · {duration(h.duration_min)}{h.rpe != null && ` · RPE ${h.rpe}`}</small></span>
                    <em>{int(h.volume_kg)} kg</em><Icon name={open === h.id ? "up" : "down"} size={14} />
                  </button>
                  {open === h.id && (
                    <div className="detail">
                      {[...new Set(h.sets.map((x) => x.exercise))].map((name) => (
                        <ExerciseInfo key={name} name={name} className="ex-logged">
                          <span><b>{name}</b> {h.sets.filter((x) => x.exercise === name).map((x) => `${x.weight_kg != null ? `${num(x.weight_kg)}×` : ""}${x.reps ?? "–"}`).join(", ")}</span>
                        </ExerciseInfo>
                      ))}
                      {h.notes && <p className="muted">{h.notes}</p>}
                      <ConfirmButton className="btn quiet small danger" label={t("Usuń trening")} onConfirm={() => remove(h.id)} />
                    </div>
                  )}
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>
      <div className="col">
        <Card title={t("Aktywności · 30 dni")}>
          {!activities.data ? <p className="muted">{activities.error ?? t("Wczytuję…")}</p> : !activities.data.items.length ? <Empty icon="bike">{t("Brak aktywności z zegarka w tym okresie.")}</Empty> : (
            <>
              <ul className="activities">{training.slice(0, all ? undefined : 7).map((a) => <ActivityRow key={a.id} a={a} />)}</ul>
              {training.length > 7 && <button type="button" className="btn quiet small" onClick={() => setAll(!all)}>{all ? t("Zwiń") : t("Pokaż wszystkie ({n})", { n: training.length })}</button>}
              {walks.length > 0 && <p className="muted foot">{t("Spacery: {n} · {x}", { n: walks.length, x: duration(walks.reduce((s, a) => s + (a.duration_min ?? 0), 0)) })}</p>}
            </>
          )}
        </Card>
      </div>
    </div>
  );
}

function ActivityRow({ a }: { a: Activity }) {
  const total = a.zones?.reduce((x, z) => x + z.seconds, 0) ?? 0;
  const meta = [duration(a.duration_min), a.distance_km != null && `${dec(a.distance_km)} km`, a.avg_hr != null && t("śr. {hr} bpm", { hr: int(a.avg_hr) }), a.calories != null && `${int(a.calories)} kcal`].filter(Boolean);
  return (
    <li>
      <div><b>{a.name || SPORT[a.sport] || a.sport}</b><small>{shortDate(a.date)}</small></div>
      <p className="muted">{meta.join(" · ")}</p>
      {total > 0 && (
        <div className="zones" role="img" aria-label={a.zones!.map((z) => `${t("strefa {zone}", { zone: z.zone })}: ${duration(z.seconds / 60)}`).join(", ")}>
          {a.zones!.map((z) => <i key={z.zone} className={`z${z.zone}`} style={{ flexGrow: z.seconds }} title={`Z${z.zone}: ${duration(z.seconds / 60)}`} />)}
        </div>
      )}
    </li>
  );
}
