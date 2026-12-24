import { t } from "./i18n";
import { useCallback, useEffect, useState } from "react";
import { api, setUnauthorizedHandler } from "./api";
import GarminNotice from "./GarminNotice";
import Coach from "./screens/Coach";
import Goals from "./screens/Goals";
import Health from "./screens/health";
import Login from "./screens/Login";
import Form from "./screens/perf/Form";
import Report from "./screens/perf/Report";
import Settings from "./screens/Settings";
import Sleep from "./screens/Sleep";
import Today from "./screens/Today";
import Training from "./screens/training";
import { Icon, Loading, type IconName } from "./ui";

const TABS: { path: string; label: string; icon: IconName }[] = [
  { path: "dzis", label: t("Dziś"), icon: "today" },
  { path: "trening", label: t("Trening"), icon: "train" },
  { path: "zdrowie", label: t("Zdrowie"), icon: "heart" },
  { path: "cele", label: t("Cele"), icon: "target" },
  { path: "coach", label: "Coach", icon: "coach" },
];
// Screens reached from "Dziś" keep that tab highlighted.
const SUB = ["ustawienia", "sen", "forma", "raport"];
const readRoute = () => {
  let [page = "", sub = ""] = location.hash.replace("#/", "").split("/");
  if (page === "trend") [page, sub] = ["zdrowie", "trendy"];
  return { page: TABS.some((t) => t.path === page) || SUB.includes(page) ? page : "dzis", sub };
};

export default function App() {
  const [auth, setAuth] = useState<{ authenticated: boolean; mode: string } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [route, setRoute] = useState(readRoute);

  const check = useCallback(() => {
    setError(null);
    api.authStatus().then(setAuth, (e: Error) => setError(e.message));
  }, []);
  useEffect(() => {
    setUnauthorizedHandler(() => setAuth({ authenticated: false, mode: "password" }));
    check();
    let page = readRoute().page;
    const onHash = () => {
      const next = readRoute();
      // switching a segment inside a screen keeps the scroll position
      if (next.page !== page) window.scrollTo(0, 0);
      page = next.page;
      setRoute(next);
    };
    addEventListener("hashchange", onHash);
    return () => removeEventListener("hashchange", onHash);
  }, [check]);

  if (!auth) return <main><Loading error={error} retry={check} /></main>;
  if (!auth.authenticated) return <Login onDone={check} />;

  const { page, sub } = route;
  const active = SUB.includes(page) ? "dzis" : page;
  return (
    <>
      <main>
        {page === "dzis" && <Today />}
        {page === "zdrowie" && <Health sub={sub} />}
        {page === "coach" && <Coach />}
        {page === "trening" && <Training sub={sub} />}
        {page === "cele" && <Goals />}
        {page === "sen" && <Sleep />}
        {page === "forma" && <Form tab={sub === "obciazenie" ? "obciazenie" : "regeneracja"} />}
        {page === "raport" && <Report />}
        {page === "ustawienia" && <Settings passwordMode={auth.mode === "password"} onLogout={check} />}
      </main>
      <GarminNotice />
      <nav className="tabbar" aria-label={t("Główna")}>
        {TABS.map((t) => (
          <a key={t.path} href={`#/${t.path}`} aria-current={active === t.path ? "page" : undefined}>
            <Icon name={t.icon} size={24} /><span>{t.label}</span>
          </a>
        ))}
      </nav>
    </>
  );
}
