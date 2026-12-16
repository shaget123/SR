# SR2 • Streszczenie projektu dla kolejnego czatu

Pracuję nad projektem laboratoryjnym z systemów rozproszonych. Zadanie polega na wyborze lidera w logicznym pierścieniu według Tanenbauma z użyciem SunRPC. Zależy mi na prostym kodzie, który potrafię wyjaśnić na odpytce. Proszę odpowiadać po polsku, krok po kroku, na przykładach z mojego kodu.

## Właściwa wersja

Aktualny projekt znajduje się w katalogu **SR2** w repozytorium grupy. Kod SR2 jest w **SR2/program**. Do pracy z kodem w nowym czacie warto dołączyć cztery pliki Python lub archiwum SR2. Samo streszczenie opisuje założenia i zachowanie programu.

## Wymagania prowadzącego

- Model klient–serwer, dwie warstwy, algorytm rozproszony, komunikacja SunRPC. Program ma działać na różnych fizycznych komputerach.
- GUI ma pokazywać konfigurację połączeń, konfigurację algorytmu i przebieg działania, w tym komunikaty z czasem.
- Prowadzący wymaga konfiguracji parametrów sieciowych i algorytmicznych z GUI, bez zaszytych wartości domyślnych. Zwrócił też uwagę na ograniczenie ręcznego przepisywania parametrów komunikacyjnych.
- Prowadzący dopuścił centralny serwer rejestracji i dystrybucji listy uczestników. Wybory prowadzą węzły. Dokumentacja jest opcjonalna, przewidziano pytania z kodu.

## Decyzje przyjęte w SR2

1. **Użytkownik wpisuje ręcznie IP i port rejestru.** Pozostaje to świadomą decyzją projektu. Nie używamy mDNS, DNS-SD, rozgłoszeń do wykrywania rejestru ani plików zaproszeń. Wcześniejsze rozmowy o mDNS dotyczyły propozycji.
2. Program wykrywa aktywne adresy IPv4 przez `psutil`. Użytkownik wybiera kartę LAN. Brak lokalnego demo i obsługi adresów pętli zwrotnej. Pusty port węzła oznacza przydział przez system, można też wskazać port ręcznie.
3. **Prog ID i wersję przyjęliśmy jako stałe interfejsu SunRPC** w `transport.py`. To założenie zaakceptowane przez użytkownika. Nie ma osobnego potwierdzenia prowadzącego, że taki wyjątek spełnia jego wymagania.
4. Operator rejestru podaje port, swój timeout, okres odświeżania, ważność wpisu i liczbę prób PING. Może otworzyć lub zamknąć rejestrację oraz przełączać przyjmowanie ręczne i automatyczne. Wcześniej oczekujące zgłoszenia wymagają decyzji.
5. Operator węzła wybiera własny IPv4, podaje IP i port rejestru, własny timeout i unikalne ID. Może włączyć automatyczne wybory. **Rejestr nie przydziela ID ani portu węzła.** Węzeł pobiera okres odświeżania i próg PING z rejestru.

## Kod i przepływ danych

Python, Tkinter, SunRPC przez TCP. Dane JSON są pakowane w XDR jako `RpcStr`. Węzeł wywołuje procedury rejestru i sąsiadów jako klient, a jako serwer obsługuje wywołania innych procesów.

| Plik | Najważniejsze elementy |
|---|---|
| `program/main.py` | Formularze, walidacja, start i zatrzymywanie usług, tabela, rysunek pierścienia i logi. Zacznij od `start_service()`. |
| `program/transport.py` | `call_rpc()`, `RpcServer`, wykrywanie kart, stałe `NODE_PROGRAM = 0x20000001`, `REGISTRY_PROGRAM = 0x20000002`, `PROGRAM_VERSION = 1`. |
| `program/registry.py` | REGISTER (1), HEARTBEAT (2), UNREGISTER (3). Rejestr odczytuje IP z TCP, sprawdza sesję zwrotnym PING i pilnuje unikalności ID oraz pary IP i port. |
| `program/node.py` | ELECTION (1), COORDINATOR (2), PING (3). `monitor()` cyklicznie wywołuje `refresh()` i `check_leader()`. |

W SR2 odpowiedź na HEARTBEAT zawiera decyzję i wspólne ustawienia, a dla przyjętych węzłów również listę posortowaną według ID, jej wersję i gotowość grupy. Potwierdzenie wersji wraca w następnym HEARTBEAT. Nie ma oddzielnych procedur GET_CONFIG, GET_STATUS, GET_MEMBERS ani ACK_MEMBERS.

## Wybory i awarie

- Dowolny uprawniony węzeł może zacząć rundę. Przykładowy obieg to `10 → 20 → 30 → 10`. ELECTION zbiera ID, a po powrocie listy inicjator sprawdza kandydatów od największego ID. COORDINATOR rozsyła wynik. Funkcja `forward()` próbuje następnego uczestnika po nieudanym połączeniu.
- Przy jednoczesnych rundach pierwszeństwo ma większa para `(numer rundy, ID inicjatora)`. Lidera wyznacza największe dostępne ID spośród kandydatów. Wersja składu jest osobnym numerem.
- Przy zmianie składu węzły przerywają starą rundę. Jeżeli węzeł znał lidera lub trwały wybory, może ponowić je po uzgodnieniu listy także w trybie ręcznym. Nowy uczestnik nie ma zagwarantowanej roli inicjatora.
- Po serii nieudanych PING węzeł zeruje informację o liderze. W trybie automatycznym rozpoczyna wybory. Rejestr oddzielnie ocenia ważność wpisu. Niedostępny przyjęty uczestnik zachowuje ID aż do wyjścia albo usunięcia przez operatora.
- Po awarii rejestru działające węzły mogą korzystać z ostatniej odebranej listy. Nowe zgłoszenia wymagają rejestru. Przyjęte sesje są zapisywane w `%LOCALAPPDATA%\SR2` według IP i portu rejestru. Podział sieci może spowodować wybór różnych liderów. Awaria podczas aktualizacji listy może pozostawić różne wersje składu.

## Jak uruchomić i co już sprawdzono

Na Windows z Pythonem 3.13 należy raz uruchomić `instaluj_zaleznosci.bat`, a następnie `uruchom.bat` dla każdego okna. Przykład na laboratorium obejmuje rejestr i węzeł 10 na laptopie A, węzeł 20 na B oraz 30 na C. Przykładowy port rejestru to 5100, oba timeouty i odświeżanie po 2 s, ważność wpisu 15 s, próg PING 3.

W dotychczasowych testach na jednym komputerze przez kartę Ethernet sprawdzono m.in. oba tryby przyjmowania, odrzucanie zajętego ID, zmiany składu, równoczesne wybory, awarię lidera i powrót rejestru. Oczekiwane wyniki dla trzech węzłów to lider 30, po jego awarii 20, po powrocie i kolejnej rundzie ponownie 30. **Nie potwierdzono jeszcze działania na kilku fizycznych laptopach.**

W folderze SR2 znajdują się [instrukcja uruchomienia](README.md), [opis parametrów](PARAMETRY.md) i [omówienie kodu na odpytkę](ODPYTKA.md).
