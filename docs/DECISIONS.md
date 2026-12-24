# Decyzje (v2)

Czytaj razem z: [STATUS.md](STATUS.md), [ARCHITECTURE.md](ARCHITECTURE.md), `private/gemini-context.md` (wymagania, dane osobowe, poza gitem).

## Kierunek
Pomagać w: co dziś (mocno / lżej / odpuść), siła i kondycja w czasie, obraz zdrowia, spokojny deficyt z trendu.
To narzędzie do śledzenia i coachingu, nie diagnoza. PWA teraz, iOS później; styl Apple.

To repo jest publiczne: cele, pomiary, zdrowie i decyzje osobiste tylko w `private/DECISIONS-full.md` (poza gitem).

## Decyzje techniczne
- Backend: FastAPI + SQLite zostaje (działające integracje Garmin/Withings/Fitatu). Nowy kod w `app/v2/`, API pod `/api/v2`.
- Frontend: od zera, `web/` (React + TypeScript + Vite).
- Liczby (bilans, trend, prognoza, tempo) liczy kod, nie LLM.
- Jedno źródło prawdy dla celów: `app_config`, edytowalne w aplikacji.
- Stara wersja: kopia w git ref `refs/backup/pre-v2`, baza w `data/backups/health-pre-v2.db`. 

## Zasady
- Dane zdrowotne trafiają do zewnętrznego dostawcy LLM tylko po świadomym wyborze w ustawieniach.
- Bez `APP_PASSWORD` aplikacja odpowiada tylko lokalnie.

## 2026-12-24 — zapis na zewnątrz i pomoc przy ćwiczeniach
- Publiczne API Withings nie ma zapisu pomiarów (sprawdzone w api-reference: tylko Getmeas, scope tylko do danych). Ręczne pomiary (waga, ciśnienie) wysyłamy do Garmina.
- Trening do Garmina: tylko gdy tego dnia nie ma już aktywności siłowej z zegarka; plan można wysłać na zegarek jako trening strukturalny.
- Ćwiczenia zawsze z nazwą z Garmina (PL/EN), po kliknięciu obrazek i instrukcja.
- Nazwy PL tylko z oficjalnych tłumaczeń Garmina; gdy brak ćwiczenia, najbliższe z `approx`. Zdjęcia zdalnie z free-exercise-db (public domain), tylko gdy pokazują ten ruch; inaczej brak zdjęcia.
- Duplikaty: przed wysłaniem czytamy dzień z Garmina; ten sam odczyt lub dowolna obca aktywność siłowa = nic nie wysyłamy. Zmieniamy tylko to, co sami utworzyliśmy (tabela `garmin_push`).

## 2026-12-24 — wersja PL/EN (backend)
- Język per żądanie: nagłówek `X-Lang: pl|en` (albo cookie `lang`), domyślnie pl; `app/v2/i18n.py` (contextvar).
- Dane i kody w bazie zostają po polsku/neutralne; tłumaczymy przy odpowiedzi. Angielskie nazwy odesłane przez klienta (ćwiczenia, sprzęt, cele, plan) zapisują się w polskiej formie.
- Tekst użytkownika i importowane badania bez tłumaczenia. Nowy napis w API = `tr(pl, en)` albo wpis w `i18n_data.py`.
