# Kompletny Poradnik: Jak uruchomić projekt na 3 fizycznych laptopach

Niniejszy poradnik krok po kroku tłumaczy, jak bezproblemowo uruchomić i zaprezentować projekt na 3 różnych fizycznych komputerach (np. laptopach studentów na zajęciach na uczelni).

---

## ⚠️ NAJWAŻNIEJSZA ZASADA: Wybór sieci Wi-Fi!

> [!CAUTION]
> **NIE UŻYWAJCIE uczelnianego Wi-Fi (np. eduroam)!**
> Sieci uczelniane mają włączoną tzw. **izolację klientów (AP Isolation)**. Oznacza to, że laptopy podłączone do tej samej sieci nie widzą się nawzajem i nie mogą przesyłać między sobą żadnych pakietów sieciowych.

### ✅ Prawidłowe rozwiązanie: Hotspot z telefonu
1. Jedna osoba włącza **Hotspot osobisty w telefonie** (np. z nazwą `Projekt-SR`).
2. Wszystkie 3 laptopy łączą się z tym samym hotspotem Wi-Fi z telefonu.
3. W sieci z telefonu laptopy widzą się bezpośrednio i komunikacja SunRPC działa bez żadnych przeszkód.

---

## KROK 1: Przygotowanie plików na każdym laptopie

1. Skopiuj cały folder z projektem na Pendrive lub wyślij kolegom (np. zipem).
2. Na każdym laptopie musi być zainstalowany **Python 3** (wersja 3.10, 3.11 lub 3.12).
   *(Podczas instalacji Pythona na Windows koniecznie zaznaczcie checkbox: "Add python.exe to PATH")*.
3. Na każdym laptopie wejdźcie do folderu i dwukliknijcie plik:
   **`instaluj_zaleznosci.bat`**
   *(Skrypt sam zainstaluje wymagane biblioteki `sunrpc` oraz `termcolor`)*.

---

## KROK 2: Zapora sieciowa Windows (Firewall)

Gdy program po raz pierwszy otworzy port serwera, Windows może wyświetlić okienko z pytaniem:
> *"Zapora Windows Defender zablokowała niektóre funkcje tej aplikacji"*

👉 **Koniecznie zaznaczcie oba checkboxy (sieci prywatne i publiczne) i kliknijcie „Zezwól na dostęp”**.

*(Jeśli nadal laptopy się nie widzą, na czas 5 minut prezentacji można tymczasowo wyłączyć Zaporę Windows w: Ustawienia -> Prywatność i bezpieczeństwo -> Zabezpieczenia Windows -> Zapora i ochrona sieci -> wyłącz dla sieci prywatnej).*

---

## KROK 3: Sprawdzenie adresów IP (Przycisk w programie)

Na każdym laptopie uruchomcie program plikiem **`uruchom.bat`**.

W **Sekcji 1** kliknijcie przycisk: **`🌐 Wykryj IP w LAN`**.
Program sam wpisze adres IP tego laptopa do pola tekstowego!

### Przykładowy układ adresów (załóżmy, że telefony przydzieliły):
- **Laptop 1 (np. Twój):** `192.168.43.10`
- **Laptop 2 (kolegi A):** `192.168.43.25`
- **Laptop 3 (kolegi B):** `192.168.43.88`

---

## KROK 4: Wypełnienie pól w programie (DOKŁADNA TABELA)

Oto co DOKŁADNIE każdy z Was musi mieć wpisane w okienku:

| Pole w aplikacji | LAPTOP 1 | LAPTOP 2 | LAPTOP 3 |
| :--- | :--- | :--- | :--- |
| **Lokalny adres IP** | `192.168.43.10` *(Twój)* | `192.168.43.25` *(Kolegi A)* | `192.168.43.88` *(Kolegi B)* |
| **Port SunRPC** | `5001` | `5001` | `5001` |
| **Protokół** | `TCP` | `TCP` | `TCP` |
| **Numer programu (Prog ID)** | `20000001` | `20000001` | `20000001` |
| **Wersja (Vers)** | `1` | `1` | `1` |
| **Timeout [s]** | `3.0` | `3.0` | `3.0` |
| **Node ID (Identyfikator)** | **`10`** | **`20`** | **`30`** |
| **Węzły w pierścieniu** | `192.168.43.10:5001:10, 192.168.43.25:5001:20, 192.168.43.88:5001:30` | `192.168.43.10:5001:10, 192.168.43.25:5001:20, 192.168.43.88:5001:30` | `192.168.43.10:5001:10, 192.168.43.25:5001:20, 192.168.43.88:5001:30` |

> [!IMPORTANT]
> **Zwróć uwagę:**
> Pole **`Węzły w pierścieniu`** musi mieć **IDENTYCZNĄ** zawartość na wszystkich trzech laptopach!
> Jest to lista uporządkowana tworząca logiczny obieg: Laptop 1 ➔ Laptop 2 ➔ Laptop 3 ➔ z powrotem do Laptop 1.

---

## KROK 5: Przebieg demonstracji przed prowadzącym

### Część A: Uruchomienie węzłów
1. Na **Laptopie 1** kliknij: **`▶ Uruchom Serwer Węzła`** *(status zmieni się na zielony AKTYWNY)*.
2. Na **Laptopie 2** kliknij: **`▶ Uruchom Serwer Węzła`** *(status zmieni się na zielony AKTYWNY)*.
3. Na **Laptopie 3** kliknij: **`▶ Uruchom Serwer Węzła`** *(status zmieni się na zielony AKTYWNY)*.

### Część B: Uruchomienie wyboru lidera
1. Na **Laptopie 1** kliknij przycisk: **`🗳 Rozpocznij Wybory Lidera`**.
2. **Co się dzieje na Waszych oczach:**
   - Na **Laptopie 1** w logach widać: utworzenie komunikatu ELECTION z listą `[10]` i wysłanie SunRPC do Laptopa 2 (`192.168.43.25:5001`).
   - Na **Laptopie 2** natychmiast pojawia się wpis: odebrano ELECTION, dopisano własne ID 20 (lista: `[10, 20]`) i przekazano do Laptopa 3 (`192.168.43.88:5001`).
   - Na **Laptopie 3** pojawia się wpis: odebrano ELECTION, dopisano ID 30 (lista: `[10, 20, 30]`) i odesłano do Laptopa 1.
   - Na **Laptopie 1** komunikat wraca: następuje wybór `max([10, 20, 30]) = 30`. Wysłanie komunikatu `COORDINATOR` z informacją o wygranej Laptopa 3.
   - Na **Laptopie 3** status na żywo zmienia się na: **`👑 KOORDYNATOR (LIDER)`**!

### Część C: Test awarii (Prowadzący to uwielbia!)
1. Prowadzący mówi: *"A co jeśli wyłączymy jeden laptop?"*
2. Na **Laptopie 2** klikacie **`⚡ Symuluj Awarię`** (albo zamykacie okno programu). Węzeł 2 przechodzi w stan czerwony `AWARIA`.
3. Na **Laptopie 1** klikacie ponownie: **`🗳 Rozpocznij Wybory Lidera`**.
4. W logach Laptopa 1 widać:
   - *"Próba wysłania SunRPC do węzła ID=20 (192.168.43.25)..."*
   - *"Błąd połączenia z węzłem ID=20. Pomijam go w pierścieniu (skip along the ring)..."*
   - *"Sukces: Komunikat dotarł do kolejnego węzła ID=30 (192.168.43.88)!"*
5. Wybory kończą się sukcesem mimo całkowitego braku odpowiedzi z Laptopa 2!

---

## 🛠 Rozwiązywanie problemów (Troubleshooting)

| Problem | Przyczyna | Rozwiązanie |
| :--- | :--- | :--- |
| **"Błąd połączenia z węzłem... Pomijam go..."** przy normalnym teście | Laptopy nie mają łączności w sieci | 1. Upewnijcie się, że wszyscy są podłączeni do **hotspota z telefonu** (nie eduroam).<br>2. Sprawdźcie czy IP w polu pierścienia na pewno zgadzają się z IP laptopów.<br>3. Wyłączcie na chwilę Zaporę Windows Defender. |
| **"Ten węzeł nie znajduje się na liście pierścienia"** | Wpisano inne ID niż na liście | Upewnij się, że Twoje ID (np. 10) jest wpisane na liście pierścienia po dwukropku (np. `:10`). |
| **Brak modułu `sunrpc`** | Nie uruchomiono skryptu instalacji | Uruchom plik `instaluj_zaleznosci.bat`. |

