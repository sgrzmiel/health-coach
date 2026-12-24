# health-coach (v2)

Osobisty tracker zdrowia i coach: Garmin, Withings, Fitatu, czat o jedzeniu i treningu (Claude / Ollama / DeepSeek),
waga i deficyt, gotowość i plan siłowy. FastAPI + SQLite, interfejs PWA (React) w `web/`.

## Uruchomienie

```bash
python3.13 -m venv .venv && .venv/bin/pip install -r requirements.txt
(cd web && npm install && npm run build)
.venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000
```

- Na Macu: http://localhost:8000. Na iPhonie (to samo Wi-Fi): `http://<IP Maca>:8000`, potem Udostępnij → Do ekranu początkowego.
- Logowanie hasłem `APP_PASSWORD` z `.env`. Przy dostępie z sieci ustaw długie hasło; połączenie to zwykłe HTTP.
- Synchronizacja źródeł: przycisk w aplikacji oraz automatycznie co 6 h, gdy serwer działa (`HC_AUTOSYNC=0` wyłącza).
- DeepSeek: dodaj `DEEPSEEK_API_KEY` w `.env` i wybierz go w Ustawieniach (dane zdrowotne trafią do tego dostawcy).

## Autostart (macOS)

Restart po zmianie `.env` lub kodu: `launchctl kickstart -k gui/$(id -u)/local.health-coach`.
Wyłączenie: `launchctl bootout gui/$(id -u)/local.health-coach` i usunięcie pliku z `~/Library/LaunchAgents/`.

## Rozwój

`.venv/bin/pytest`, `cd web && npm run dev` (proxy na :8000), `npm run dev:mock` (dane sztuczne).
Dokumenty: `docs/STATUS.md`, `docs/DECISIONS.md`, `docs/ARCHITECTURE.md`. Stary interfejs: `app/static/` (używany tylko bez `web/dist`).
