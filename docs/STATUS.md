# Stan prac

## Zrobione
- Backend v2 (`app/v2`) i PWA (`web/`): Dziś, Trening, Zdrowie, Cele, Coach; PL/EN.
- Siłownia i plan tygodnia, sen, regeneracja i obciążenie (własne heurystyki, niezwalidowane).
- Ciśnienie i badania (`labs.py`), wysyłka do Garmina (`push.py`), nazwy ćwiczeń z Garmina i instrukcje.
- Sync co 6 h, autostart przez launchd.
- Przeprojektowane Dziś, Trening, Zdrowie (375×812, jasny i ciemny, PL/EN). Niesprawdzone na prawdziwym iPhonie.
- Raport dla lekarza (`report.py`, przycisk w Zdrowiu): HTML A4 do druku/PDF. Działa po restarcie serwera; druk na iPhonie niesprawdzony.

## Natywna apka iOS i macOS (`apple/`, gałąź feat/native-apps)
- SwiftUI, cienki klient tego samego API; apka webowa działa równolegle; w backendzie zmieniona tylko gotowość po dzisiejszym treningu. Tryb demo na syntetycznych danych.
- Buduje się na symulator iOS i macOS; ekrany obejrzane na symulatorze (głównie PL, jasny).
- Logowanie z Maca do serwera (Cloudflare Access i hasło) działa.
- Niesprawdzone: Keychain po restarcie, wygaśnięcie sesji, aparat i zdjęcia, druk i udostępnianie, wygląd na Macu.
- 2026-12-30: apka zainstalowana na fizycznym iPhonie i otwiera się (darmowy zespół Apple, instalacja wygasa po 7 dniach; team ID podawany w `xcodebuild`, nie w repo). Do App Store lub TestFlight potrzebne płatne konto.
- Znane braki demo: „Trenuj” na FBW A otwiera wariant B, każde ćwiczenie ma instrukcję wyciskania, plan pokazuje 0 min w strefie 2.

## Niesprawdzone
Wysyłka wagi i treningu na prawdziwym koncie Garmin, instalacja na iPhonie, zdjęcie posiłku w czacie, DeepSeek.

## Następne
Sprawdzenie natywnej apki z serwerem i na iPhonie, edycja wyników badań w UI.

Szczegóły osobiste: `private/STATUS-full.md` (poza gitem).

## Kroki i dystans
- Karta na „Dziś” i ekran `#/ruch` (tydzień, miesiąc, rok; `GET /api/v2/movement`).
- Sync pobiera dzienne kroki i dystans; przy pierwszym uruchomieniu 2 lata wstecz. Historia aktywności jest krótsza niż historia kroków.

## Konta i profile (backend)
- Logowanie Google/Apple, osobne dane i klucze dla każdego profilu, `GET/PUT /api/v2/keys`; testy w `tests/test_accounts.py`.
- Niesprawdzone z prawdziwym Google i Apple; niewdrożone. Na serwerze: `OWNER_EMAIL`, `PUBLIC_URL`, klucze w Ustawieniach, potem można zdjąć Cloudflare Access.

## Szyfrowanie sekretów
- Gotowe w kodzie i plikach wdrożenia, z testami; jeszcze niewdrożone.
- Po wdrożeniu: zapisać kopię klucza z serwera w menedżerze haseł i sprawdzić logowanie Google.

## 2026-12-30: oceny treningów, mikroprogresja, odpoczynek po siłowni

- Ocena zakończonego treningu przez LLM (bez spacerów): powstaje po sync lub zapisie treningu dla dziś i wczoraj, zapisana w `workout_reviews`; ponownie tylko przyciskiem (`GET/POST /api/v2/reviews`).
- Dzień po siłowni jest dniem odpoczynku (gotowość, plan, prompt coacha); cele następnego treningu są nadal widoczne.
- Każda propozycja ćwiczenia idzie do przodu: powtórzenie lub krok ciężaru, po 3 treningach bez zmian dodatkowa seria.
- Niesprawdzone: wygląd kart ocen w webie i na urządzeniach; iPhone bez tej wersji, dopóki nie zostanie wgrana.
