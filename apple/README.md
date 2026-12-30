# Forma: natywna aplikacja na iOS i Maca

SwiftUI, jeden projekt i jeden target na iPhone'a, iPada i Maca. To cienki klient: dane i logika zostają w serwerze FastAPI,
a aplikacja webowa działa równolegle bez zmian.

## Uruchomienie
1. Zainstaluj Xcode i otwórz go raz (licencja, dodatkowe komponenty).
2. Otwórz `apple/HealthCoach.xcodeproj`, wybierz schemat **HealthCoach**.
3. **Mac:** cel „My Mac”, Run (⌘R). Podpis „Sign to Run Locally”, konto Apple nie jest potrzebne.
4. **Symulator:** wybierz dowolny iPhone (runtime iOS pobierzesz w Xcode → Settings → Components).
5. **iPhone:** podłącz telefon, włącz na nim Tryb deweloperski, w „Signing & Capabilities” wskaż swój Team (Apple ID), Run.
   Przy darmowym koncie zaufaj deweloperowi w Ustawieniach telefonu, a aplikację trzeba instalować ponownie co 7 dni.

## Logowanie
- Przy pierwszym uruchomieniu wpisz adres serwera (np. produkcyjny albo `http://localhost:8001`); aplikacja go zapamięta. Adresu nie ma w kodzie, bo repo jest publiczne.
- Po „Połącz” widać przyciski „Zaloguj przez Google/Apple” dla dostawców skonfigurowanych na serwerze (systemowe okno logowania, powrót przez `healthcoach://auth`). Hasło aplikacji działa, dopóki serwer je dopuszcza.
- Hasło (jeśli zaznaczysz) trafia tylko do pęku kluczy.
- Klucze i połączenia (Garmin, Fitatu, Withings, modele AI; właściciel także klucze logowania) ustawia się w Ustawieniach.
- **Tryb demo:** przycisk na ekranie logowania albo argument `-demo` (Edit Scheme → Run → Arguments). Dane są fikcyjne, bez serwera.

## Ograniczenia
- Bez trybu offline i bez powiadomień; dane widać tylko przy połączeniu z serwerem.
- Sesja wygasa po 30 dniach, wtedy trzeba zalogować się ponownie.
- Po HTTP działa tylko sieć lokalna (`localhost`, nazwy `.local`). Pod adresem IP w sieci iOS może zablokować połączenie (ATS): użyj nazwy `.local` lub HTTPS.
- Telefon nie widzi `localhost` Maca: użyj nazwy `.local` komputera, a serwer uruchom z `--host 0.0.0.0` i hasłem.
- Tryb demo pamięta tylko część zapisów i tylko do zamknięcia aplikacji.

Zasady dla programistów: [CONVENTIONS.md](CONVENTIONS.md).
