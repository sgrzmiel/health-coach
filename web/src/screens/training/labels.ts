import { t } from "../../i18n";
import type { PlanKind, PlanStatus } from "../../api";
import type { IconName } from "../../ui";

export const KIND: Record<PlanKind, { label: string; icon: IconName }> = {
  strength: { label: t("Siła"), icon: "train" },
  cardio: { label: t("Kondycja"), icon: "bike" },
  walk: { label: t("Spacer"), icon: "walk" },
  rest: { label: t("Wolne"), icon: "moon" },
};
export const PLAN_STATUS: Record<PlanStatus, string> = { done: t("Zrobione"), today: t("Dziś"), planned: t("Plan"), missed: t("Opuszczone") };

/** Movement patterns of the exercise library (app/v2/catalog.py). */
export const PATTERN: Record<string, string> = {
  squat: t("Przysiad"), lunge: t("Wykrok"), hinge: t("Zawias biodrowy"), calf: t("Łydki"),
  horizontal_push: t("Pchanie poziome"), vertical_push: t("Pchanie pionowe"),
  horizontal_pull: t("Przyciąganie poziome"), vertical_pull: t("Przyciąganie pionowe"),
  shoulders: t("Barki"), biceps: "Biceps", triceps: "Triceps", core: "Core", carry: t("Noszenie"), power: t("Moc"), other: t("Inne"),
};
export const EQUIPMENT_KIND: Record<string, string> = {
  rack: "Rack", bench: t("Ławka"), barbell: t("Sztanga"), ez_bar: t("Gryf łamany"), dumbbell: t("Hantle"), plates: t("Talerze"),
  kettlebell: "Kettlebell", cable: t("Wyciąg"), landmine: "Landmine", rings: t("Kółka"), straps: t("Paski"), bands: t("Gumy"),
  mat: t("Mata"), ball: "Slam ball", pullup_bar: t("Drążek"), bike: t("Trenażer / rower"), other: t("Inne"),
};
/** Cardio types accepted by PUT /plan/settings. */
export const CARDIO_TYPE: Record<string, string> = { indoor_bike: t("Trenażer"), bike: t("Rower"), run: t("Bieg") };
export const SPORT: Record<string, string> = { walking: t("Marsz"), running: t("Bieg"), cycling: t("Rower"), indoor_cycling: t("Trenażer"), strength_training: t("Siła"), hiking: t("Wędrówka") };
