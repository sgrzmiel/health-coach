// "Keys & connections": the profile's own integration keys and the accounts connected with them.
import { useState } from "react";
import { api, type GarminStatus, type KeyItem, type KeysData } from "../api";
import { t } from "../i18n";
import { ConfirmButton, errorText, Field, Fold, Loading, useLoad } from "../ui";

const LABELS: Record<string, string> = {
  ANTHROPIC_API_KEY: t("Klucz Anthropic (Claude)"), DEEPSEEK_API_KEY: t("Klucz DeepSeek"),
  GARMIN_EMAIL: t("E-mail Garmin"), GARMIN_PASSWORD: t("Hasło Garmin"),
  FITATU_EMAIL: t("E-mail Fitatu"), FITATU_PASSWORD: t("Hasło Fitatu"),
  WITHINGS_CLIENT_ID: t("Withings Client ID"), WITHINGS_CLIENT_SECRET: t("Withings Client Secret"),
  GOOGLE_CLIENT_ID: t("Google Client ID"), GOOGLE_CLIENT_SECRET: t("Google Client Secret"),
  APPLE_CLIENT_ID: t("Apple Client ID (Services ID)"), APPLE_TEAM_ID: t("Apple Team ID"), APPLE_KEY_ID: t("Apple Key ID"),
  APPLE_PRIVATE_KEY: t("Klucz prywatny Apple (.p8)"), ALLOWED_EMAILS: t("Dozwolone adresy e-mail (po przecinku)"),
};

type Save = (key: string, value: string) => Promise<void>;

function KeyRow({ item, save }: { item: KeyItem; save: Save }) {
  const [text, setText] = useState(item.secret ? "" : item.value ?? "");
  const [busy, setBusy] = useState(false);
  const run = async (value: string) => {
    setBusy(true);
    try { await save(item.key, value); setText(item.secret ? "" : value); } catch { /* shown above the list */ } finally { setBusy(false); }
  };
  const label = LABELS[item.key] ?? item.key;
  const props = {
    value: text, autoComplete: "off", autoCapitalize: "off", spellCheck: false,
    placeholder: item.secret && item.set ? t("ustawiony {preview}", { preview: item.preview ? "…" + item.preview : "" }) : t("brak"),
    onChange: (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) => setText(e.target.value),
  };
  const changed = !!text.trim() && (item.secret || text.trim() !== item.value);
  return (
    <div className="form" style={{ gap: 6 }}>
      <Field label={label}>
        {item.key === "APPLE_PRIVATE_KEY"
          ? <textarea rows={3} {...props} style={{ WebkitTextSecurity: "disc" } as React.CSSProperties} />
          : <input type={item.secret ? "password" : "text"} {...props} autoComplete={item.secret ? "new-password" : "off"} />}
      </Field>
      {(changed || item.set) && (
        <div className="row2">
          {changed ? <button type="button" className="btn small" disabled={busy} onClick={() => void run(text.trim())}>{t("Zapisz")}</button> : <span />}
          {item.set && <ConfirmButton className="btn small quiet danger" label={t("Wyczyść")} onConfirm={() => void run("")} />}
        </div>
      )}
    </div>
  );
}

const GARMIN_PENDING = ["mfa_pending", "in_progress"];

function Garmin({ ready, onChange }: { ready: boolean; onChange: () => void }) {
  const status = useLoad(api.garminStatus);
  const [state, setState] = useState<GarminStatus | null>(null);
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const current = state ?? status.data;
  const connected = current?.status === "success" || !!current?.logged_in;
  const run = async (fn: () => Promise<GarminStatus>) => {
    setBusy(true); setError(null);
    try {
      const next = await fn();
      setState(next); setCode("");
      if (next.status === "error") setError(next.error ?? t("Nie udało się połączyć."));
      if (next.status === "success") onChange();
    } catch (e) { setError(errorText(e)); }
    finally { setBusy(false); }
  };
  return (
    <>
      <p className="muted tiny">{connected ? t("Połączone") : current && GARMIN_PENDING.includes(current.status) ? t("Logowanie w toku") : t("niepołączone")}</p>
      {current?.status === "mfa_pending" && (
        <form className="form" onSubmit={(e) => { e.preventDefault(); void run(() => api.garminMfa(code.trim())); }}>
          <Field label={t("Kod z e-maila lub SMS (MFA)")}><input inputMode="numeric" autoComplete="one-time-code" value={code} onChange={(e) => setCode(e.target.value)} /></Field>
          <button className="btn primary block" disabled={busy || !code.trim()}>{t("Potwierdź kod")}</button>
        </form>
      )}
      {current?.status === "in_progress" && <button type="button" className="btn block" disabled={busy} onClick={() => void run(api.garminStatus)}>{t("Sprawdź stan")}</button>}
      {error && <p className="note" role="alert">{error}</p>}
      <button type="button" className="btn block" disabled={busy || !ready} onClick={() => void run(api.garminLogin)}>{busy ? t("Łączę…") : connected ? t("Połącz ponownie") : t("Połącz Garmin")}</button>
      {!ready && <p className="muted tiny">{t("Najpierw zapisz e-mail i hasło.")}</p>}
    </>
  );
}

/** Fitatu and Withings: connected or not, with connect and disconnect. */
function Account({ status, connect, disconnect, ready, hint, name, onChange }: {
  status: () => Promise<{ connected: boolean }>; connect: (() => Promise<unknown>) | string; disconnect: () => Promise<unknown>;
  ready: boolean; hint: string; name: string; onChange: () => void;
}) {
  const state = useLoad(status);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const run = async (fn: () => Promise<unknown>) => {
    setBusy(true); setError(null);
    try { await fn(); await state.reload(); onChange(); } catch (e) { setError(errorText(e)); }
    finally { setBusy(false); }
  };
  const connected = !!state.data?.connected;
  const label = busy ? t("Łączę…") : connected ? t("Połącz ponownie") : t("Połącz {name}", { name });
  return (
    <>
      <p className="muted tiny">{state.data ? (connected ? t("Połączone") : t("niepołączone")) : state.error ?? t("Wczytuję…")}</p>
      {error && <p className="note" role="alert">{error}</p>}
      {typeof connect === "string"
        // a full-page redirect: the session cookie goes with it
        ? ready ? <a className="btn block" href={connect}>{label}</a> : <button type="button" className="btn block" disabled>{label}</button>
        : <button type="button" className="btn block" disabled={busy || !ready} onClick={() => void run(connect)}>{label}</button>}
      {!ready && <p className="muted tiny">{hint}</p>}
      {connected && <ConfirmButton className="btn quiet block danger" label={t("Rozłącz")} onConfirm={() => void run(disconnect)} />}
    </>
  );
}

export default function Connections({ onChange }: { onChange: () => void }) {
  const keys = useLoad(api.keys);
  const [saved, setSaved] = useState<KeysData | null>(null);
  const [error, setError] = useState<string | null>(null);
  const data = saved ?? keys.data;

  const save: Save = async (key, value) => {
    setError(null);
    try { setSaved(await api.saveKeys({ [key]: value })); onChange(); }
    catch (e) { setError(errorText(e)); throw e; }
  };
  const rows = (group: KeyItem["group"]) => data?.items.filter((i) => i.group === group).map((i) => <KeyRow key={i.key} item={i} save={save} />);
  const ready = (...names: string[]) => names.every((n) => data?.items.some((i) => i.key === n && i.set));

  return (
    <Fold title={t("Klucze i połączenia")}>
      {!data ? <Loading error={keys.error} retry={keys.reload} /> : (
        <div className="form">
          {error && <p className="note" role="alert">{error}</p>}
          <h3>Garmin</h3>
          {rows("garmin")}
          <Garmin ready={ready("GARMIN_EMAIL", "GARMIN_PASSWORD")} onChange={onChange} />
          <h3>Fitatu</h3>
          {rows("fitatu")}
          <Account name="Fitatu" status={api.fitatuStatus} connect={api.fitatuLogin} disconnect={api.fitatuDisconnect}
            ready={ready("FITATU_EMAIL", "FITATU_PASSWORD")} hint={t("Najpierw zapisz e-mail i hasło.")} onChange={onChange} />
          <h3>Withings</h3>
          <p className="muted tiny">{t("Adres przekierowania do zarejestrowania:")}</p>
          <code style={{ overflowWrap: "anywhere", userSelect: "all" }}>{`${location.origin}/api/withings/callback`}</code>
          {rows("withings")}
          <Account name="Withings" status={api.withingsStatus} connect="/api/withings/authorize" disconnect={api.withingsDisconnect}
            ready={ready("WITHINGS_CLIENT_ID", "WITHINGS_CLIENT_SECRET")} hint={t("Najpierw zapisz Client ID i Client Secret.")} onChange={onChange} />
          <h3>{t("Modele AI")}</h3>
          {rows("ai")}
          {data.owner && (
            <>
              <h3>{t("Logowanie (tylko właściciel)")}</h3>
              <p className="muted tiny">{t("Adresy przekierowań do zarejestrowania:")}</p>
              {["google", "apple"].map((p) => <code key={p} style={{ overflowWrap: "anywhere", userSelect: "all" }}>{`${location.origin}/api/auth/${p}/callback`}</code>)}
              {rows("login")}
            </>
          )}
        </div>
      )}
    </Fold>
  );
}
