import { t } from "../i18n";
import { useEffect, useState } from "react";
import { api, type AuthStatus, type MemoryItem, type Mode, type Provider } from "../api";
import { ago, parseNum } from "../format";
import { clearProfileState } from "../session";
import { MODE_NAME, SOURCE_NAME, SyncButton } from "../shared";
import Connections from "./Connections";
import { Card, ConfirmButton, errorText, Fold, Field, Icon, Loading, Segmented, Sheet, useLoad, LangSwitch } from "../ui";

const CATEGORY: Record<string, string> = { profile: t("Profil"), goal: t("Cele"), health: t("Zdrowie"), preference: t("Preferencje"), equipment: t("Sprzęt"), decision: t("Decyzje"), event: t("Wydarzenia") };
const MODE_HINT: Record<Mode, string> = {
  normal: t("Budżet z deficytem i zwykłe zalecenia."), sick: t("Bez deficytu, bez mocnych treningów."),
  travel: t("Bez deficytu; brak wagi to nic złego."), break: t("Utrzymanie. Wrócisz, kiedy zechcesz."),
};
const NUMBERS = [
  ["deficit_kcal", t("Deficyt (kcal/dzień)"), 0, 1000],
  ["protein_target_g", t("Białko (g/dzień)"), 40, 300], ["height_cm", t("Wzrost (cm)"), 120, 230], ["birth_year", t("Rok urodzenia"), 1920, 2015],
] as const;

export default function Settings({ auth, onLogout }: { auth: AuthStatus; onLogout: () => void }) {
  const goals = useLoad(api.goals);
  const settings = useLoad(api.settings);
  const memory = useLoad(api.memory);
  const today = useLoad(api.today);
  const push = useLoad(api.pushSettings);
  const [form, setForm] = useState<Record<string, string> | null>(null);
  const [status, setStatus] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [item, setItem] = useState<MemoryItem | "new" | null>(null);

  useEffect(() => {
    const g = goals.data;
    if (g) setForm(Object.fromEntries(NUMBERS.map(([k]) => [k, String(g[k] ?? "")])));
  }, [goals.data]);

  const act = async (fn: () => Promise<unknown>) => {
    setError(null);
    try { await fn(); } catch (e) { setError(errorText(e)); }
  };

  const saveGoals = (e: React.FormEvent) => {
    e.preventDefault();
    if (!form) return;
    setStatus(null);
    const out: Record<string, number> = {};
    for (const [k, label, min, max] of NUMBERS) {
      const n = parseNum(form[k]);
      if (n == null || n < min || n > max) return setError(t("{label}: podaj wartość od {min} do {max}.", { label, min, max }));
      out[k] = n;
    }
    void act(async () => { await api.saveGoals(out); await goals.reload(); setStatus(t("Zapisane")); });
  };

  const llm = settings.data?.llm;
  const mode = goals.data?.mode;

  return (
    <div className="page">
      <header className="top">
        <div><a className="back" href="#/dzis"><Icon name="back" size={18} />{t("Dziś")}</a><h1>{t("Ustawienia")}</h1></div>
      </header>
      {error && <p className="note" role="alert">{error}</p>}
      <div className="cols">
        <div className="col">
          <Card title={t("Profil##account")}>
            <p>{auth.email ?? (auth.mode === "open" ? t("Bez logowania") : t("Zalogowano hasłem"))}</p>
            {auth.mode !== "open" && <button className="btn block" onClick={() => act(async () => { await api.logout(); clearProfileState(); onLogout(); })}>{t("Wyloguj")}</button>}
          </Card>
          <Card title={t("Tryb")}>
            {mode ? (
              <>
                <Segmented label={t("Tryb")} value={mode} onChange={(m) => act(async () => { await api.saveGoals({ mode: m }); await goals.reload(); })}
                  options={(Object.keys(MODE_NAME) as Mode[]).map((m) => ({ value: m, label: MODE_NAME[m] }))} />
                <p className="muted foot">{MODE_HINT[mode]}</p>
              </>
            ) : <Loading error={goals.error} retry={goals.reload} />}
          </Card>
          <Card title={t("Parametry")} action={<a className="link" href="#/cele">{t("Cele")}<Icon name="chevron" size={14} /></a>}>
            {form && (
              <form className="form" onSubmit={saveGoals}>
                <div className="row2">
                  {NUMBERS.map(([k, label]) => <Field key={k} label={label}><input inputMode="decimal" value={form[k]} onChange={(e) => { setStatus(null); setForm({ ...form, [k]: e.target.value }); }} /></Field>)}
                </div>
                <button className="btn primary block">{status ?? t("Zapisz")}</button>
                <p className="muted tiny center">{t("Wagę docelową i termin ustawisz w zakładce Cele.")}</p>
              </form>
            )}
          </Card>
          <Card title={t("Źródła danych")}>
            <ul className="sources">
              {today.data?.freshness.map((f) => (
                <li key={f.source}><b>{SOURCE_NAME[f.source]}</b><span className={f.connected && (f.days_old ?? 99) <= 1 ? "ok" : "old"}>{f.connected ? ago(f.days_old) : t("niepołączone")}</span></li>
              ))}
            </ul>
            <SyncButton onDone={today.reload} className="btn block" />
          </Card>
          <Card title={t("Wysyłanie do Garmina")}>
            {push.data ? (
              <Segmented label={t("Automatyczne wysyłanie")} value={push.data.auto ? "on" : "off"}
                onChange={(v) => act(async () => { await api.savePushSettings(v === "on"); await push.reload(); })}
                options={[{ value: "on", label: t("Automatycznie") }, { value: "off", label: t("Wyłączone") }]} />
            ) : <Loading error={push.error} retry={push.reload} />}
            <p className="muted foot">{t("Ręczne pomiary ciśnienia i wagi oraz zapisane treningi. Bez duplikatów; aktywności z zegarka nie są zmieniane.")}</p>
          </Card>
          <Card title="Język / Language">
            <LangSwitch />
          </Card>
        </div>
        <div className="col">
          <Connections onChange={() => { void settings.reload(); void today.reload(); }} />
          <Fold title={t("Model coacha")}>
            {llm ? (
              <div className="form">
                <Segmented<Provider> label={t("Dostawca")} value={llm.provider} onChange={(provider) => act(async () => { await api.saveSettings({ provider }); await settings.reload(); })}
                  options={[{ value: "auto", label: "Auto" }, ...(["anthropic", "deepseek", "ollama"] as const).map((p) => ({ value: p, label: { anthropic: "Claude", deepseek: "DeepSeek", ollama: t("Lokalny") }[p], disabled: !llm.available[p] }))]} />
                {llm.provider === "deepseek" && <p className="note">{t("DeepSeek to zewnętrzny dostawca: Twoje dane zdrowotne trafią na jego serwery.")}</p>}
                {!llm.available.deepseek && <p className="muted tiny">{t("DeepSeek: brak klucza. Dodaj go w „Klucze i połączenia”.")}</p>}
                {(["anthropic_model", "deepseek_model", "ollama_model"] as const).map((k) => (
                  <Field key={k + llm[k]} label={{ anthropic_model: t("Model Claude"), deepseek_model: t("Model DeepSeek"), ollama_model: t("Model lokalny (Ollama)") }[k]}>
                    <input defaultValue={llm[k]} autoCapitalize="off" spellCheck={false}
                      onBlur={(e) => { const v = e.target.value.trim(); if (v && v !== llm[k]) void act(async () => { await api.saveSettings({ [k]: v }); await settings.reload(); }); }} />
                  </Field>
                ))}
              </div>
            ) : <Loading error={settings.error} retry={settings.reload} />}
          </Fold>
          <Fold title={t("Co coach pamięta")} meta={memory.data?.items.length}>
            {!memory.data ? <p className="muted">{memory.error ?? t("Wczytuję…")}</p> : !memory.data.items.length ? <p className="muted">{t("Pusto. Dodaj fakty, które coach ma zawsze brać pod uwagę.")}</p> : (
              <ul className="list">
                {memory.data.items.map((m) => (
                  <li key={m.id}><button onClick={() => setItem(m)}><span className="grow"><small>{CATEGORY[m.category] ?? m.category}</small>{m.text}</span><Icon name="chevron" size={14} /></button></li>
                ))}
              </ul>
            )}
            <button type="button" className="btn block" style={{ marginTop: 8 }} onClick={() => setItem("new")}><Icon name="plus" size={16} />{t("Dodaj")}</button>
          </Fold>
        </div>
      </div>
      {item && <MemorySheet item={item === "new" ? null : item} onClose={() => setItem(null)} onSaved={memory.reload} />}
    </div>
  );
}

function MemorySheet({ item, onClose, onSaved }: { item: MemoryItem | null; onClose: () => void; onSaved: () => void }) {
  const [category, setCategory] = useState(item?.category ?? "preference");
  const [text, setText] = useState(item?.text ?? "");
  const [error, setError] = useState<string | null>(null);
  const run = async (fn: () => Promise<unknown>) => {
    try { await fn(); onSaved(); onClose(); } catch (e) { setError(errorText(e)); }
  };
  return (
    <Sheet title={item ? t("Edytuj wpis") : t("Nowy wpis")} onClose={onClose}>
      <form className="form" onSubmit={(e) => { e.preventDefault(); if (text.trim()) void run(() => (item ? api.editMemory(item.id, category, text.trim()) : api.addMemory(category, text.trim()))); }}>
        <Field label={t("Kategoria")}><select value={category} onChange={(e) => setCategory(e.target.value)}>{Object.entries(CATEGORY).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></Field>
        <Field label={t("Treść")}><textarea rows={4} value={text} onChange={(e) => setText(e.target.value)} /></Field>
        {error && <p className="note">{error}</p>}
        <button className="btn primary block" disabled={!text.trim()}>{t("Zapisz")}</button>
        {item && <ConfirmButton className="btn quiet block danger" label={t("Usuń")} confirm={t("Stuknij jeszcze raz, aby usunąć")} onConfirm={() => run(() => api.deleteMemory(item.id))} />}
      </form>
    </Sheet>
  );
}
