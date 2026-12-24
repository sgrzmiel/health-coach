import { t } from "../i18n";
import { useState } from "react";
import { api, ApiError, MOCK } from "../api";
import { errorText, LangSwitch } from "../ui";

export default function Login({ onDone }: { onDone: () => void }) {
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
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
      <form className="form" onSubmit={submit}>
        <input type="password" autoComplete="current-password" placeholder={MOCK ? t("Hasło (demo)") : t("Hasło")} aria-label={t("Hasło")} value={password} onChange={(e) => setPassword(e.target.value)} />
        {error && <p className="note" role="alert">{error}</p>}
        <button className="btn primary block" disabled={busy || !password}>{t("Zaloguj")}</button>
      </form>
      <LangSwitch />
    </main>
  );
}
