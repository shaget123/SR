# Dokumentacja Techniczna Projektu: Systemy Rozproszone
## Zadanie 3: Algorytm wyboru lidera w pierścieniu Tanenbauma z wykorzystaniem SunRPC

---

## 1. Cel i zakres projektu
Celem projektu jest implementacja rozproszonego algorytmu wyboru koordynatora (lidera) w logicznym pierścieniu procesów w oparciu o algorytm Andrew S. Tanenbauma (*Distributed Systems: Principles and Paradigms*).

Do komunikacji międzywęzłowej wykorzystano mechanizm **SunRPC (ONC RPC / RFC 1057)** w języku **Python**, a interfejs użytkownika zrealizowano w technologii **Tkinter**.

---

## 2. Architektura systemu

### 2.1. Warstwa komunikacji (SunRPC)
Mechanizm SunRPC bazuje na modelu klient-serwer ze zdalnym wywoływaniem procedur:
- **Transport:** Protokół TCP (niezawodny strumień bajtów).
- **Format danych:** XDR (External Data Representation) za pośrednictwem typu `RpcStr`.
- **Zdefiniowane procedury RPC:**
  - `PROC_ELECTION = 1`: Zdalna procedura wywoływana przy przekazywaniu komunikatu wyborczego z listą kandydatów.
  - `PROC_COORDINATOR = 2`: Zdalna procedura rozgłaszająca wybranego lidera w pierścieniu.

### 2.2. Wielowątkowość i bezpieczeństwo GUI
- Serwer `RingTCPServer` nasłuchuje w osobnym wątku roboczym i dla każdego przychodzącego połączenia RPC tworzy niezależny wątek obsługi (`client_worker`). Dzięki temu żaden węzeł nie blokuje się podczas odbierania i przekazywania wiadomości.
- Aktualizacje GUI Tkinter realizowane są za pośrednictwem kolejki wątkowo-bezpiecznej (`queue.Queue`), co zapobiega zjawisku zamarzania interfejsu (*UI freeze*) oraz błędom wielowątkowości w Tcl/Tk.

---

## 3. Przebieg algorytmu Tanenbauma

### 3.1. Faza 1: Inicjacja i obieg komunikatu ELECTION
1. Dowolny węzeł (np. Węzeł A), który wykryje brak koordynatora lub na polecenie operatora, rozpoczyna wybory.
2. Węzeł A tworzy komunikat `ELECTION` z listą zawierającą własny identyfikator: `[ID_A]`.
3. Wysyła komunikat przez SunRPC do swojego bezpośredniego następcy w pierścieniu.
4. Każdy kolejny sprawny węzeł (Węzeł B):
   - Sprawdza, czy jego ID znajduje się już na liście.
   - Jeśli **NIE**: dopisuje swoje ID na koniec listy (`[ID_A, ID_B]`) i przesyła komunikat do swojego następcy.
   - Jeśli **TAK**: oznacza to, że komunikat obiegł cały pierścień i wrócił do inicjatora!

### 3.2. Faza 2: Wybór lidera i obieg komunikatu COORDINATOR
1. Inicjator (Węzeł A) analizuje kompletną listę aktywnych węzłów.
2. Zgodnie z regułą Tanenbauma nowym liderem zostaje węzeł o **najwyższym identyfikatorze**:
   $$\text{Lider} = \max(\text{lista})$$
3. Inicjator aktualizuje swój stan i tworzy komunikat `COORDINATOR` zawierający ID nowego lidera.
4. Komunikat `COORDINATOR` jest przesyłany po pierścieniu:
   - Każdy węzeł zapisuje nowego lidera i przekazuje wiadomość dalej.
   - Węzeł, którego ID odpowiada wybranemu liderowi, przechodzi w stan `👑 KOORDYNATOR (LIDER)`.
5. Gdy komunikat `COORDINATOR` wróci do inicjatora, obieg zostaje zakończony, a wybory sfinalizowane.

---

## 4. Odporność na awarie (Fault Tolerance)
Zgodnie z założeniami Tanenbauma algorytm posiada mechanizm *skip along the ring*:
- Każdy węzeł posiada wiedzę o topologii logicznego pierścienia.
- Jeśli próba połączenia z bezpośrednim następcą zakończy się błędem (`ConnectionRefused` lub `Timeout`), węzeł natychmiast **pomija niedostępnego sąsiada** i próbuje nawiązać połączenie z kolejnym węzłem w pierścieniu.
- Umożliwia to poprawne przeprowadzenie wyborów nawet przy awarii jednego lub kilku procesów.

---

## 5. Spełnienie założeń projektowych

Aplikacja w 100% realizuje wymagania z dokumentu `Założenia-implementacyjne-do-zadań.docx`:
1. **Sekcja 1 (Konfiguracja sieciowa SunRPC):** lokalny adres IP, port serwera RPC, numer programu (Prog ID), numer wersji (Vers), protokół (TCP), timeout połączenia. Żadne parametry nie są wpisane na sztywno w kodzie.
2. **Sekcja 2 (Konfiguracja algorytmu rozproszonego):** identyfikator procesu (Node ID), uporządkowana topologia pierścienia (`IP:PORT:ID`), przyciski sterujące stanem węzła.
3. **Sekcja 3 (Prezentacja działania algorytmu):**
   - Dynamiczny, interaktywny diagram pierścienia narysowany na `tk.Canvas` ze strzałkami obiegu i kolorami stanów,
   - Czytelne etykiety statusu i roli węzła,
   - Okno logów z dokładnym stemplem czasowym `[HH:MM:SS]` rejestrujące każde zdarzenie RPC.

