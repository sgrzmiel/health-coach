import { LOCALE, plural, t } from "./i18n";

const nf0 = new Intl.NumberFormat(LOCALE, { maximumFractionDigits: 0 });
const nf1 = new Intl.NumberFormat(LOCALE, { minimumFractionDigits: 1, maximumFractionDigits: 1 });
const nfAny = new Intl.NumberFormat(LOCALE, { maximumFractionDigits: 2 });

export const DASH = "–";
export const int = (v: number | null | undefined) => (v == null ? DASH : nf0.format(v));
export const dec = (v: number | null | undefined) => (v == null ? DASH : nf1.format(v));
export const num = (v: number | null | undefined) => (v == null ? DASH : nfAny.format(v));
export const signed = (v: number | null | undefined, f: (n: number) => string = dec) =>
  v == null ? DASH : `${v > 0 ? "+" : v < 0 ? "−" : ""}${f(Math.abs(v))}`;

export const iso = (d: Date) =>
  `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
export const todayIso = () => iso(new Date());
export const parseDate = (s: string) => {
  const [y, m, d] = s.slice(0, 10).split("-").map(Number);
  return new Date(y, m - 1, d);
};
export const shortDate = (s: string | null | undefined) =>
  s ? parseDate(s).toLocaleDateString(LOCALE, { day: "numeric", month: "short" }) : DASH;
export const longDate = (s: string) =>
  parseDate(s).toLocaleDateString(LOCALE, { weekday: "long", day: "numeric", month: "long" });
export const daysBetween = (a: string, b: string) =>
  Math.round((parseDate(b).getTime() - parseDate(a).getTime()) / 86400000);

export const ago = (days: number | null | undefined) => {
  if (days == null) return t("brak danych");
  if (days <= 0) return t("dzisiaj");
  if (days === 1) return t("wczoraj");
  return plural(days, "{n} dzień temu|{n} dni temu|{n} dni temu");
};
export const relDate = (s: string | null | undefined) => (s ? ago(daysBetween(s, todayIso())) : t("brak danych"));

export const duration = (min: number | null | undefined) => {
  if (min == null) return DASH;
  const m = Math.round(min);
  return m < 60 ? `${m} min` : `${Math.floor(m / 60)} h ${String(m % 60).padStart(2, "0")} min`;
};
/** A number as the text of an input, with the locale's decimal mark. */
export const inputNum = (v: number | null | undefined) => (v == null ? "" : LOCALE === "pl-PL" ? String(v).replace(".", ",") : String(v));
/** Accepts Polish decimal comma; empty or invalid input is null (unknown). */
export const parseNum = (s: string): number | null => {
  const t = s.trim().replace(/\s/g, "").replace(",", ".");
  if (!t) return null;
  const n = Number(t);
  return Number.isFinite(n) ? n : null;
};

/** Monday of the week containing `d`, shifted by whole weeks. */
export const mondayOf = (d: Date, shift = 0) => iso(new Date(d.getFullYear(), d.getMonth(), d.getDate() - ((d.getDay() + 6) % 7) + shift * 7));
export const WEEKDAY = [t("Pn"), t("Wt"), t("Śr"), t("Cz"), t("Pt"), t("So"), t("Nd")];
export const weekdayShort = (s: string) => WEEKDAY[(parseDate(s).getDay() + 6) % 7];
