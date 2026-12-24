// Fails on a t()/plural() key without English, on unused entries and on text that bypasses t().
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { parseSync } from "vite";

const root = fileURLToPath(new URL("../src", import.meta.url));
// Same in both languages, or deliberately bilingual.
const SAME = new Set(["Forma", "Garmin", "Withings", "Fitatu", "REM", "BMI", "RPE", "Coach", "Core", "Biceps", "Triceps",
  "Kettlebell", "Landmine", "Rack", "Slam ball", "Claude", "DeepSeek", "Auto", "OK", "PL", "EN", "SpO₂", "Enter",
  "Język / Language", "import", "kcal ·", "kg", "km", "g", "h", "min", "kcal", "mmHg", "e1RM", "Z", "s",
  "kroki", "trening", "#/trening", "#/trening/", "GET", "POST", "PUT", "PATCH", "DELETE", "Content-Type", "X-Lang"]);
const TEXT_ATTRS = ["aria-label", "placeholder", "alt", "title", "label", "confirm"];
const POLISH = /[ąćęłńóśźż]|(?<![\p{L}_-])(brak|bez|dni|dla|lub|oraz|nie|tak|jest|cel|seria|serii|trening|nocy|noc|na|od|do|tyg|kroki|zapisz|dodaj|wczoraj|dzisiaj|tydzie)(?![\p{L}_-])/iu;

const parse = (file) => {
  const { program, errors } = parseSync(file, fs.readFileSync(file, "utf8"));
  if (errors.length) throw new Error(`${file}: ${errors[0].message}`);
  return program;
};
const visit = (node, fn) => {
  if (Array.isArray(node)) return node.forEach((n) => visit(n, fn));
  if (!node || typeof node !== "object") return;
  if (node.type && fn(node) === false) return;
  Object.values(node).forEach((v) => visit(v, fn));
};

const en = new Set();
visit(parse(path.join(root, "i18n.en.ts")), (n) => { if (n.type === "Property" && n.key.type === "Literal") en.add(n.key.value); });

const used = new Set();
const problems = [];
// Mocks are dev-only and stay Polish.
const files = fs.readdirSync(root, { recursive: true }).filter((f) => /\.tsx?$/.test(f) && !/^(mock|i18n)/.test(f));
for (const f of files) {
  const report = (what, text) => problems.push(`${f}: ${what}: ${JSON.stringify(text)}`);
  const bare = (text) => /\p{L}/u.test(text) && !SAME.has(text);
  const check = (n) => {
    if (n.type === "ImportDeclaration") return false;
    if (n.type === "CallExpression" && ["t", "tr", "plural"].includes(n.callee.name)) {
      const i = n.callee.name === "plural" ? 1 : 0;
      const key = n.arguments[i];
      if (key?.type !== "Literal" || typeof key.value !== "string") report("key must be a string literal", n.callee.name);
      else { used.add(key.value); if (!en.has(key.value)) report("no English entry", key.value); }
      visit(n.arguments.filter((_, k) => k !== i), check);
      return false;
    }
    if (n.type === "JSXText" && bare(n.value.trim())) report("untranslated JSX text", n.value.trim());
    if (n.type === "JSXAttribute" && TEXT_ATTRS.includes(n.name.name) && n.value?.type === "Literal" && bare(n.value.value)) report("untranslated attribute", n.value.value);
    const text = n.type === "Literal" && typeof n.value === "string" ? n.value : n.type === "TemplateElement" ? n.value.cooked : null;
    if (text != null && bare(text.trim()) && (POLISH.test(text) || /^\p{Lu}\p{Ll}+[ .,!?…]/u.test(text))) report("hardcoded text", text);
  };
  visit(parse(path.join(root, f)), check);
}
for (const key of en) if (!used.has(key)) problems.push(`i18n.en.ts: unused entry: ${JSON.stringify(key)}`);

if (problems.length) {
  console.error(problems.join("\n"));
  process.exit(1);
}
console.log(`i18n ok: ${used.size} keys, ${files.length} files`);
