# Olibilo jako aplikacja desktopowa (macOS)

Data: 2026-12-28. Status: projekt zaakceptowany w rozmowie, spec do przeglądu.

## Cel

Ktoś bez Dockera, Pythona i Node pobiera instalator, instaluje, zakłada konto i korzysta.
Aplikacja działa w pełni samodzielnie, z danymi na tym komputerze. Aktualizacja nie kasuje
danych. Wersja dockerowa i jej PWA działają jak dziś.

Poza zakresem: dostęp z telefonu lub innych komputerów, synchronizacja, Mac z Intelem, Windows (nie ma na czym go przetestować), Linux,
podpisywanie i notaryzacja, autoaktualizacja. Dane z Dockera przenosi się przez Backup → Restore.

## Próba techniczna (macOS, Apple Silicon)

Działa: eksport statyczny frontendu, FastAPI + pywebview w jednym procesie, logowanie,
trwałość `localStorage` (`private_mode=False`), pobieranie Excela przez natywne okno zapisu
(`ALLOW_DOWNLOADS`), paczka PyInstaller na pustym katalogu danych (119 MB).

Nie działa: powiadomienia przeglądarkowe (uprawnienie `denied`).

Niesprawdzone: PDF, backup, wybór pliku przy Restore, działanie w tle, autostart,
natywne powiadomienia, `keyring` w paczce, niepodpisana aplikacja na innym komputerze.

## Budowa

- Jeden proces: uvicorn w wątku + okno pywebview, pakowane PyInstallerem. Kod launchera
  w `backend/desktop.py`. Zależności desktopowe w osobnej grupie w `pyproject.toml`, poza
  obrazem Dockera.
- Frontend: `output: "export"` tylko dla buildu desktopowego, z pustym `NEXT_PUBLIC_API_URL`
  (to samo pochodzenie). `manifest.ts` dostaje `dynamic = "force-static"`. FastAPI serwuje pliki
  i mapuje `/login` na `login.html`.
- `proxy.ts` nie działa w eksporcie: przekierowanie niezalogowanych przechodzi do klienta,
  nagłówki bezpieczeństwa (CSP itd.) do FastAPI.
- Sieć: tylko `127.0.0.1`, stały port 47615, sprawdzanie nagłówka `Host` (ochrona przed DNS
  rebinding). Druga kopia aplikacji nie startuje; zajęty port daje czytelny komunikat.
- Dane w katalogu `~/Library/Application Support/Olibilo`: baza, losowy `JWT_SECRET` tworzony przy pierwszym starcie, ustawienia SMTP, log.
- Przed migracją bazy powstaje jej kopia. Nieudana migracja zatrzymuje start z komunikatem.
- Sesja logowania 30 dni. Ciasteczka bez `Secure` (HTTP na pętli zwrotnej), `/docs` wyłączone.

## E-mail

- Ustawienia → Powiadomienia → „Serwer poczty”: adres, port, login, hasło, nadawca, TLS,
  **Wyślij test**. Tak samo w aplikacji na Maca i w Dockerze.
- Każde konto ma własne ustawienia; nic nie jest współdzielone i nie ma serwera domyślnego.
  `SMTP_*` i `REMINDER_FROM` z `.env` przestają być używane.
- Hasło: Pęk kluczy (Mac) albo zaszyfrowane w bazie (Docker). API go nie zwraca.
- W Dockerze dozwolone porty 25, 465, 587, 2525 (test poczty nie może służyć do skanowania sieci).
  Port 465 używa TLS od początku, pozostałe STARTTLS.
- Link resetu hasła idzie przez serwer poczty tego konta; konto bez serwera go nie dostanie.
- Powiadomienia systemowe dotyczą tylko konta zalogowanego w oknie.
- Kopia zapasowa zawiera serwer poczty bez hasła (sekcja `mail`). Restore zachowuje zapisane hasło
  tylko wtedy, gdy serwer się nie zmienia.

## Przypomnienia

- Poza obecnym tickiem co minutę tryb desktopowy uruchamia co 15 minut nadrabianie
  (`send_catchup_reminders`). Po wybudzeniu komputera dzisiejsze zaległości wychodzą w ciągu
  15 minut; flagi wysłania chronią przed duplikatami. Test: po uśpieniu i przy błędzie SMTP.
- Zamknięcie okna nie kończy aplikacji, zostaje w Docku. „Zakończ” kończy.
- Autostart po zalogowaniu domyślnie włączony, z przełącznikiem w Ustawieniach.
- Ograniczenie: jeśli komputer jest wyłączony przez cały dzień, przypomnienia z tego dnia
  (i miesięczne podsumowanie w ostatni dzień miesiąca) przepadają. Pomoc ma to mówić wprost.

## Powiadomienia systemowe

Zastępują przeglądarkowe (wywołanie z Pythona). Jeśli nie zadziałają w niepodpisanej aplikacji,
w pierwszej wersji są ukryte; e-mail i Telegram zostają.

## Wydanie

| Kiedy | Artefakty | Gdzie |
|---|---|---|
| Pull request | brak | — |
| Push do `main` | `.dmg` (arm64), wersja `dev-<sha>` | Actions → Artifacts, 7 dni |
| Release | `Olibilo-<wersja>-macos-arm64.dmg` | strona Releases |

Aktualizacja to ręczna instalacja nowej
wersji. Obrazy Docker bez zmian. Minimalna wersja macOS do ustalenia przy budowaniu.

Razem ze zmianą: pomoc w aplikacji (wszystkie języki), README (w tym obejście ostrzeżeń
o braku podpisu), CHANGELOG, Non-Goals w PRD (dziś wykluczają build na konkretną platformę).

## Testy

Backend: zapis i odczyt ustawień SMTP (z podstawionym magazynem haseł), brak endpointów
w trybie serwerowym, nadrabianie przypomnień, serwowanie plików i nagłówek `Host`.
CI: paczka startuje i odpowiada na `/health`. Przed pierwszym wydaniem ręczne sprawdzenie
na prawdziwym Macu.
