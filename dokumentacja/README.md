# Systemy Rozproszone (SR) – Zadanie 3
## Algorytm wyboru lidera (koordynatora) w pierścieniu wg Tanenbauma (SunRPC + Tkinter)

Projekt zrealizowany na przedmiot **Systemy Rozproszone** (Wojskowa Akademia Techniczna).

- **Język programowania:** Python 3
- **Interfejs graficzny:** Tkinter
- **Mechanizm komunikacji:** SunRPC (ONC RPC / RFC 1057) z wykorzystaniem biblioteki `sunrpc`
- **Algorytm:** Wybór lidera w logicznym pierścieniu procesów wg Andrew S. Tanenbauma

---

## 1. Jak szybko uruchomić program?

### Wymagania:
Zainstalowane biblioteki (znajdują się w `.venv` lub instalujemy przez `pip`):
```bash
pip install -r requirements.txt
```

### Uruchomienie węzła:
- **Jednym kliknięciem 3 okna (Najwygodniej do testów):**
  Uruchom plik `uruchom_3_wezly.bat` – automatycznie otworzy 3 okna obok siebie z gotowymi szablonami Węzła 1, 2 i 3!
- **Pojedyncze okno:**
  Uruchom skrypt `uruchom.bat` (lub w konsoli: `python main.py`).

---

## 2. Jak przeprowadzić demonstrację (test na 1 komputerze)?

### Krok 1: Wypełnienie parametrów węzłów
1. Uruchom `uruchom_3_wezly.bat` (otworzą się 3 okna obok siebie).
2. W każdym oknie kliknij przycisk:
   - **`▶ Uruchom Serwer Węzła`**
   *(Zauważ, że w Sekcji 3 na żywo rysuje się graficzna wizualizacja logicznego pierścienia ze strzałkami obiegu).*

### Krok 2: Wybór Lidera (Normalny przebieg)
- W dowolnym oknie (np. **Okno 1**) kliknij przycisk:
  **`🗳 Rozpocznij Wybory Lidera`**
- **Obserwacja w konsoli logów:**
  1. Węzeł 1 wysyła komunikat `ELECTION` z listą `[10]` do Węzła 2.
  2. Węzeł 2 dopisuje swoje ID `[10, 20]` i przesyła do Węzła 3.
  3. Węzeł 3 dopisuje swoje ID `[10, 20, 30]` i przesyła do Węzła 1.
  4. Komunikat wraca do Węzła 1 (widzi swoje ID na liście) -> wybiera najwyższe ID: **30**.
  5. Węzeł 1 rozsyła komunikat `COORDINATOR` informujący, że nowym liderem jest **Węzeł 30**.
  6. W oknie 3 status zmienia się na: **`👑 KOORDYNATOR (LIDER)`**.

### Krok 3: Test odporności na awarię (Fault Tolerance Tanenbauma)
- W **Oknie 2** (Węzeł ID=20) kliknij: **`⚡ Symuluj Awarię`** *(stan zmienia się na czerwony AWARIA)*.
- W **Oknie 1** (Węzeł ID=10) ponownie kliknij **`🗳 Rozpocznij Wybory Lidera`**.
- **Co się dzieje?**
  - Węzeł 1 próbuje wysłać komunikat do Węzła 2, ale ten nie odpowiada.
  - Zgodnie z algorytmem Tanenbauma węzeł 1 **automatycznie pomija uszkodzony węzeł** i wysyła zapytanie do kolejnego sprawnego węzła w pierścieniu (Węzeł 3).
  - Wybory kończą się sukcesem bez udziału uszkodzonego węzła!

---

## 3. Jak uruchomić na kilku fizycznych laptopach / maszynach wirtualnych?

Zgodnie z założeniami projektowymi program może działać w fizycznej sieci LAN:
1. Sprawdź adres IP każdego laptopa w sieci (np. poleceniem `ipconfig` w Windows, np. `192.168.1.11`, `192.168.1.12`).
2. W polach **Sekcji 1** podaj lokalne IP danego laptopa.
3. W polu **Węzły w pierścieniu** w Sekcji 2 wpisz adresy wszystkich laptopów oddzielone przecinkami, np.:
   `192.168.1.11:5001:10, 192.168.1.12:5001:20, 192.168.1.13:5001:30`
4. Uruchom serwery i kliknij `Rozpocznij Wybory Lidera`. Komunikaty SunRPC powędrują przez sieć fizyczną.

---

## 4. Spełnienie założeń projektowych (Do prezentacji prowadzącemu)

Aplikacja w 100% realizuje wytyczne z dokumentu projektowego:
1. **Trzy obszary tematyczne (sekcje) w GUI:**
   - **Sekcja 1 (Konfiguracja sieciowa SunRPC):** lokalny adres IP, port serwera RPC, numer programu (Prog ID), wersja (Vers), protokół (TCP), limit czasu połączenia (timeout). Żadne parametry nie są zapisane na stałe w kodzie – wszystko pobierane jest z pól tekstowych `Entry`.
   - **Sekcja 2 (Konfiguracja algorytmu rozproszonego):** identyfikator procesu (Node ID), topologia pierścienia (uporządkowana lista `IP:PORT:ID`), przyciski sterujące stanem węzła.
   - **Sekcja 3 (Prezentacja działania algorytmu):** graficzny diagram logicznego pierścienia na Canvas (węzły w okręgu, strzałki obiegu, zielone oznaczenie Twojego węzła, złota korona 👑 dla Lidera, czerwone 🔴 dla awarii), kolorowe wskaźniki stanu procesu, aktualnie wybrany koordynator oraz okno logów z dokładnym stemplem czasowym `[HH:MM:SS]` rejestrujące każdy krok algorytmu.

---

## 5. Ściągawka teoretyczna na obronę projektu

| Pytanie prowadzącego | Twoja odpowiedź |
| :--- | :--- |
| **Czym jest SunRPC (ONC RPC)?** | Jest to standard zdalnego wywoływania procedur (RFC 1057). Klient wywołuje procedurę na zdalnej maszynie, przesyłając identyfikator programu (`prog`), wersji (`vers`) oraz procedury (`proc`), a argumenty są serializowane za pomocą formatu XDR (External Data Representation). |
| **Jakie procedury RPC zdefiniowaliście?** | Dwie procedury: `PROC_ELECTION = 1` (przesyłanie listy kandydatów) oraz `PROC_COORDINATOR = 2` (ogłoszenie wybranego lidera w pierścieniu). |
| **Jak działa algorytm pierścienia Tanenbauma?** | Gdy proces zauważy brak lidera, wysyła komunikat `ELECTION` ze swoim ID do następcy. Każdy kolejny proces dopisuje swoje ID do listy i przekazuje dalej. Gdy komunikat wróci do inicjatora (rozpoznaje swoje ID na liście), wybiera węzeł o najwyższym ID (`max(lista)`) i rozsyła po pierścieniu komunikat `COORDINATOR`. |
| **Co dzieje się w przypadku awarii następcy?** | Zgodnie z zasadą Tanenbauma (*skip along the ring*), jeśli bezpośredni następca nie odpowiada (błąd połączenia lub timeout), węzeł pomija go i próbuje połączyć się z kolejnym węzłem w zdefiniowanym logicznym pierścieniu. |

