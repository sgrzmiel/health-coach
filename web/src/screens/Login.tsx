import { t } from "../i18n";
import { useState } from "react";
import { api, ApiError, MOCK, type AuthStatus } from "../api";
import { errorText, LangSwitch } from "../ui";

const PROVIDER_LABEL = { google: t("Zaloguj przez Google"), apple: t("Zaloguj przez Apple") };

// Set by the server when an OAuth sign-in ends badly; read once and dropped from the address.
const AUTH_ERROR = (() => {
  const url = new URL(location.href);
  const code = url.searchParams.get("auth_error");
  if (!code) return null;
  url.searchParams.delete("auth_error");
  history.replaceState(null, "", url);
  return code === "not_allowed" ? t("To konto nie ma dostępu.") : t("Logowanie nie powiodło się. Spróbuj ponownie.");
})();

export default function Login({ auth, onDone }: { auth: AuthStatus; onDone: () => void }) {
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(AUTH_ERROR);
  const [busy, setBusy] = useState(false);
  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true); setError(null);
    try { await api.login(password); onDone(); }
    catch (err) { setError(err instanceof ApiError && err.status === 401 ? t("Nieprawidłowe hasło") : errorText(err)); }
    finally { setBusy(false); }
  };
  return (
    <main className="login">
      <img src="/icon-192.png" alt="" width="88" height="88" />
      <h1>Forma</h1>
      <p className="muted">{t("Trening, zdrowie i spokojny deficyt.")}</p>
      <div className="form">
        {error && <p className="note" role="alert">{error}</p>}
        {auth.providers.map((p) => <a key={p} className="btn primary block" href={`/api/auth/${p}/start?next=web`}>{PROVIDER_LABEL[p]}</a>)}
      </div>
      {auth.password && (
        <form className="form" onSubmit={submit}>
          <input type="password" autoComplete="current-password" placeholder={MOCK ? t("Hasło (demo)") : t("Hasło")} aria-label={t("Hasło")} value={password} onChange={(e) => setPassword(e.target.value)} />
          <button className="btn primary block" disabled={busy || !password}>{t("Zaloguj")}</button>
        </form>
      )}
      <LangSwitch />
    </main>
  );
}
