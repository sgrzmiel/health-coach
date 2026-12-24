// Tiny i18n: the Polish string is the key, i18n.en.ts holds English. The language is fixed for the
// page's lifetime (switching reloads), so t() is safe in module-level constants.
import { EN } from "./i18n.en";

export type Lang = "pl" | "en";
export const LANG: Lang = localStorage.getItem("lang") === "en" ? "en" : "pl";
export const LOCALE = LANG === "en" ? "en-GB" : "pl-PL";

/** localStorage for the app, cookie for plain links (PDF) that cannot send X-Lang. */
const remember = (lang: Lang) => {
  localStorage.setItem("lang", lang);
  document.cookie = `lang=${lang}; path=/; max-age=31536000; SameSite=Lax`;
};
remember(LANG);
document.documentElement.lang = LANG;

export const setLang = (lang: Lang) => {
  if (lang === LANG) return;
  remember(lang);
  location.reload();
};

type Vars = Record<string, string | number>;
const fill = (s: string, vars?: Vars) => (vars ? s.replace(/\{(\w+)\}/g, (m, k) => String(vars[k] ?? m)) : s);
// "##context" tells apart equal Polish strings and is never shown.
const lookup = (key: string) => (LANG === "en" ? EN[key] : undefined) ?? key.split("##")[0];

export const t = (key: string, vars?: Vars) => fill(lookup(key), vars);

const rules = new Intl.PluralRules(LOCALE);
/** Key "one|few|many" in Polish, "one|other" in English; {n} is the count. */
export function plural(n: number, key: string, vars?: Vars) {
  const forms = lookup(key).split("|");
  const category = rules.select(n);
  const i = category === "one" ? 0 : LANG === "en" ? 1 : category === "few" ? 1 : 2;
  return fill(forms[Math.min(i, forms.length - 1)], { n, ...vars });
}
