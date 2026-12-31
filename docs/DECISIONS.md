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

## 2026-12-24 — raport dla lekarza
- Jedna samodzielna strona HTML (inline CSS/SVG), PDF robi przeglądarka; bez nowych zależności.
- Tylko fakty: bez diagnoz i ocen aplikacji (recovery/strain/sleep score, kategorie ciśnienia). Flagi wyłącznie z zakresów laboratorium.
- Strona 1: podsumowanie i wyniki poza zakresem; niżej ciśnienie, waga, pełne opisy badań, wszystkie wyniki z historią (także w zakresie i bez zakresu), na końcu dane z zegarka jako szacunki.
- Leki i notatki pochodzą z pamięci trenera i zawsze mają „do potwierdzenia”.

## 2026-12-24 — układ ekranów (odejmowanie)
- Dziś odpowiada na „co robić i jak się mam” bez przewijania: werdykt i znane wyniki, plan, kcal/białko, szybkie dodawanie (ciśnienie, waga, posiłek). Reszta to lista jednowierszowa; szczegóły po stuknięciu.
- Nic bez danych nie zajmuje miejsca (pierścień, kafel, ostrzeżenie pokazujemy tylko gdy jest co pokazać).
- Długie archiwa i ustawienia zaawansowane są zwinięte (`Fold`).
- W dzień siłowy Trening zaczyna od sesji z dnia planu (ten sam `day_id` co w planie).

## 2026-12-26 — natywna apka iOS i macOS
- Natywna apka (SwiftUI, jeden projekt) obok webowej; webowej nie usuwamy.
- Cienki klient: synchronizacja, obliczenia i LLM zostają w backendzie.
- Cloudflare Access: logowanie w WKWebView i ciasteczka w sesji apki, bez tokenów serwisowych i bez zmian zabezpieczeń.
- Adres serwera wpisuje użytkownik (repo publiczne); http tylko dla adresów lokalnych.
- Bez zależności zewnętrznych; projekt Xcode z folderem synchronizowanym.

## 2026-12-26 — gotowość po dzisiejszym treningu
- Jeśli dziś była siłownia, mocny trening lub duże łączne obciążenie, gotowość ma maks. 40 i tytuł „Na dziś wystarczy”; regeneracja zostaje oceną z nocy.
- Natywne Dziś pokazuje wszystkie dzisiejsze aktywności, nie tylko plan. Webowe Dziś: bez zmian w układzie.

## 2026-12-30 — konta i profile
- Tożsamość to zweryfikowany e-mail; lista dozwolonych: `OWNER_EMAIL` i `ALLOWED_EMAILS`. Właściciel zachowuje dotychczasowy układ plików (bez migracji).
- Inne profile nigdy nie korzystają z kluczy właściciela.
- Hasło wyłącza się dopiero po pierwszym udanym logowaniu właściciela przez Google/Apple (żeby literówka w kluczu nie odcięła dostępu).
- Wdrożenie nigdy nie nadpisuje kluczy zapisanych na serwerze.

## 2026-12-30 — profile i logowanie Google/Apple zamiast Cloudflare Access
- Profil = zweryfikowany e-mail z listy dozwolonych; klucze i dane osobno dla każdego profilu; klucze ustawia się w Ustawieniach.
- Hasło działa do pierwszego logowania właściciela przez Google/Apple. Cloudflare Access zdejmujemy dopiero po potwierdzonym logowaniu; tunel zostaje.
- Trening zaliczony od 75% planowanego czasu; siłownia i rower przed spacerami.
- Wdrożone 2026-12-30; po potwierdzonym logowaniu Google Access usunięty tego samego dnia.

## 2026-12-30 — szyfrowanie sekretów w spoczynku
- Sekrety w `.env`/`profile.env` i tokeny Withings/Fitatu w bazie: AES-256-GCM (`app/vault.py`). Klucz główny poza katalogiem apki; bez klucza (dev, testy) jak dotąd.
- Zły lub brakujący klucz zatrzymuje start i niczego nie nadpisuje.
- Pliki tokenów Garmina zostają jawne: zapisuje i odświeża je biblioteka `garminconnect`.

## 2026-12-30: ocena raz, odpoczynek bez wyjątków

- Ocena treningu jest zapisywana i nie odświeża się sama (koszt i stabilna treść). Starsze treningi tylko na żądanie.
- Po siłowni następny dzień nie ma treningu, także cardio i ręcznych wpisów planu.
- Mikroprogresja: każda propozycja idzie krok do przodu (powtórzenie, ciężar, a po zastoju seria); wyjątkiem jest słaba gotowość i powrót po przerwie.

## 2026-12-31: jedna gałąź

- Web i natywne rozwijamy razem w `main`: funkcja trafia do backendu i obu klientów w jednej zmianie.
