# health-coach

Start: `docs/STATUS.md`, `docs/DECISIONS.md`, `docs/ARCHITECTURE.md`. Po każdej większej zmianie aktualizuj STATUS i DECISIONS.
Repo jest publiczne: dane i decyzje osobiste zapisuj w `docs/private/*-full.md`.
`docs/private/`, `health.db*`, `.env`, `prompts/profile.md` to dane osobowe: nie commitować, nie wysyłać.
Run: `.venv/bin/uvicorn app.main:app`; tests: `.venv/bin/pytest`; frontend: `cd web && npm run build`.
