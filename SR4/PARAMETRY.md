# SR4 • Parametry serwera rejestracji i węzła

W menu **Uruchom serwer rejestracji** otwiera okno osoby zarządzającej grupą. **Uruchom węzeł pierścienia** otwiera okno uczestnika, którego dalej nazywamy też klientem. Węzeł jest klientem rejestru, a dla pozostałych węzłów pełni również rolę serwera SunRPC.

**Co trzeba przekazać kolejnemu uczestnikowi?** Po uruchomieniu rejestru odczytaj adres przy napisie „Aktywny”. Jeśli widzisz `192.168.1.15:5100`, uczestnik wpisuje `192.168.1.15` w polu **IP rejestru** i `5100` w polu **Port rejestru**. Uzgodnijcie też wolne ID węzła. Pozostałe adresy uczestników pobierze program.

Wszystkie liczby w przykładach są propozycją do ćwiczenia. Adresy IP zależą od sieci w laboratorium. Pola czasu przyjmują dodatnie wartości w sekundach, również ułamkowe, np. `1,5` lub `1.5`.

## 1. Serwer rejestracji

Rejestr sprawdza zgłoszenia, przechowuje skład pierścienia i udostępnia go uczestnikom. Lidera wybierają same węzły.

### Pola konfiguracji

| Pole w oknie | Co wybrać lub wpisać | Jak program używa tej wartości |
|---|---|---|
| **Lokalny IPv4** | Wybierz z listy adres karty Wi-Fi lub Ethernet, przez którą inne laptopy mogą dotrzeć do rejestru. | Na tym adresie rejestr nasłuchuje i z niego wysyła zwrotny PING. Ten sam adres uczestnicy wpisują jako **IP rejestru**. |
| **Port rejestru** | Wpisz wolny port TCP od `1` do `65535`, np. `5100`. Pole jest obowiązkowe. | Na tym porcie rejestr odbiera zgłoszenia, potwierdzenia obecności i prośby o wyjście. Wszyscy uczestnicy podają ten sam numer. |
| **Timeout [s]** | Np. `2`. | Ogranicza czas oczekiwania na pojedynczą operację sieciową po stronie rejestru. Dotyczy też połączenia zwrotnego do zgłaszającego się węzła. Jeśli węzeł nie potwierdzi zgłoszenia, rejestr je odrzuca. |
| **Odświeżanie [s]** | Np. `2`. Musi być krótsze niż ważność wpisu. | Węzeł otrzymuje tę wartość z rejestru. Kontakt z rejestrem i kontrole PING działają niezależnie. Każda z tych czynności powtarza się po podanej przerwie od zakończenia poprzedniego cyklu. Krótszy odstęp oznacza częstsze wiadomości. |
| **Ważność wpisu [s]** | Np. `15`. Musi być dłuższa zarówno od timeoutu rejestru, jak i od odświeżania. | Określa, jak długo od ostatniego kontaktu rejestr uznaje uczestnika za aktywnego. Po upływie tego czasu przyjęty węzeł pozostaje na liście jako niedostępny. Nadal zajmuje ID. Nieodnawiane zgłoszenie oczekujące wygasa. |
| **Próby PING** | Liczba całkowita od `1` do `4294967295`, np. `3`. | Rejestr przesyła ten próg węzłom. Po tylu kolejnych nieudanych kontrolach lidera węzeł uznaje, że nie zna już działającego lidera. Udana kontrola zeruje licznik. |

**Przykład walidacji.** Przy timeoucie `2 s` i odświeżaniu `5 s` ważność wpisu równa `5 s` zostanie odrzucona. Musi być większa od obu wartości. Warto zostawić zapas na opóźnienia sieci.

### Przełączniki rejestru

| Rejestracja otwarta | Automatycznie przyjmuj poprawne zgłoszenia | Co się stanie z nowym zgłoszeniem |
|---|---|---|
| Tak | Tak | Po pomyślnej weryfikacji węzeł zostanie przyjęty bez kliknięcia operatora. |
| Tak | Nie | Poprawne zgłoszenie trafi do tabeli ze statusem **Oczekuje**. Zaznacz wiersz i kliknij **Akceptuj** lub **Odrzuć**. |
| Nie | Dowolnie | Rejestr odrzuci nowe zgłoszenie. Przyjęci uczestnicy nadal mogą odnawiać obecność. |

Włączenie automatycznego przyjmowania dotyczy nowych zgłoszeń. Wcześniejsze zgłoszenia oczekujące nadal wymagają decyzji. Można je rozpatrzyć również po zamknięciu rejestracji.

Rejestr odczytuje IP z połączenia TCP. Sprawdza dane sesji, wykonuje zwrotny PING i sprawdza, czy ID oraz para IP i port są wolne. Sprawdza też wskazanego następnika, ponownie przy ręcznej akceptacji. Wpisy oczekujące i przyjęte rezerwują te dane. Operator nie może zaakceptować zgłoszenia, które nie przeszło weryfikacji.

### Jak czytać tabelę uczestników

| Kolumna | Znaczenie |
|---|---|
| **ID** | Unikalny identyfikator i priorytet w wyborach. Przyjęte wiersze są ułożone w kolejności pierścienia. |
| **Następnik** | Dla oczekującego zgłoszenia to wybrany sąsiad. Dla przyjętego uczestnika to kolejny węzeł w pełnym składzie, także podczas awarii. |
| **Adres IP** i **Port** | Adres komputera i port, na którym dany węzeł odbiera wywołania SunRPC. |
| **Decyzja** | Etap zgłoszenia — Oczekuje, Przyjęty, Odrzucony albo Usunięty. |
| **Dostępność** | Czy od ostatniego kontaktu upłynęło mniej czasu niż ważność wpisu. Status „Przyjęty” może wystąpić razem ze statusem „Niedostępny”. |
| **Ostatni kontakt** | Czas ostatniego kontaktu odnotowanego przez rejestr. |

**Usuń z pierścienia** usuwa przyjętego uczestnika ze składu i zwalnia jego ID. **Zatrzymaj rejestr** zatrzymuje usługę. Węzły z uzgodnioną listą mogą nadal głosować, ale nowe węzły nie dołączą do czasu powrotu rejestru.

## 2. Klient, czyli węzeł pierścienia

### Pola konfiguracji

| Pole w oknie | Co wybrać lub wpisać | Jak program używa tej wartości |
|---|---|---|
| **Lokalny IPv4** | Wybierz adres sieciowy **własnego laptopa**. | Na tym adresie węzeł przyjmuje wywołania i z niego łączy się z rejestrem oraz sąsiadami. Jeżeli jest tylko jeden dostępny adres, program wybiera go automatycznie. |
| **Port węzła** | Zostaw puste, aby system wybrał wolny port. Możesz też wpisać liczbę od `1` do `65535`, np. `5001`. | Pod tym numerem węzeł odbiera PING, ELECTION i COORDINATOR. Po uruchomieniu widać przydzielony port. Węzeł sam przekazuje go rejestrowi. Wpisanie `0` w GUI jest błędem. |
| **Timeout [s]** | Wpisz lokalny limit, np. `2`. | Dotyczy operacji TCP z rejestrem i innymi węzłami, także wysyłania komunikatów wyborczych. Ustawiasz go oddzielnie na każdym komputerze. Przed pierwszą odpowiedzią rejestru określa także przerwę między próbami kontaktu. |
| **IP rejestru** | Ręcznie wpisz IPv4 z okna rejestru, np. `192.168.1.15`. Bez nazwy komputera, portu i prefiksu `http://`. | Wskazuje komputer prowadzący rejestr. Wszystkie węzły jednej grupy wpisują ten sam adres. |
| **Port rejestru** | Ręcznie wpisz numer widoczny w oknie rejestru, np. `5100`. | Wraz z IP rejestru określa, gdzie wysłać GET_ORDER, REGISTER, HEARTBEAT i UNREGISTER. |
| **ID węzła** | Wpisz unikalną liczbę całkowitą od `0` do `4294967295`, np. `20`. | W wyborach wygrywa największe osiągalne ID spośród zebranych kandydatów. |
| **ID następnika** | Po kliknięciu **Pobierz skład** wybierz ID z listy. Gdy w pierścieniu jest jeden uczestnik, program wskazuje go automatycznie. Przy pustej liście pole pozostaje puste. | Węzeł dołącza bezpośrednio przed wybranym uczestnikiem. Poprzednik wynika z kolejności w chwili przyjęcia. |

**Czy mam wpływ na poprzednika?** Tak. Jeżeli w pierścieniu 10 → 30 → 20 → 10 jako węzeł 40 wskażesz 20, otrzymasz 10 → 30 → 40 → 20 → 10. Okno pokazuje przewidywanego poprzednika 30. Gdy przed akceptacją ktoś również dołączy przed 20, poprzednik może się zmienić. Jeżeli 20 opuści pierścień przed akceptacją, pobierz skład i wybierz ponownie. Wybór następnika jest częścią dołączania.

**Czy adresy i porty mogą się powtarzać?** Na laptopie z rejestrem i węzłem oba okna mogą korzystać z tego samego IPv4, ale muszą nasłuchiwać na różnych portach. Na dwóch laptopach o różnych adresach IP węzły mogą mieć taki sam port. Każdy nadal potrzebuje własnego ID.

### Przełącznik „Automatyczne wybory”

| Sytuacja | Włączony | Wyłączony |
|---|---|---|
| Skład uzgodniono, ale nie ma jeszcze lidera | Węzeł może sam rozpocząć wybory. | Operator klika **Rozpocznij wybory** w jednym z okien. |
| Lider nie odpowiada przez ustaloną liczbę prób | Węzeł rozpoczyna nową rundę. | Węzeł oznacza lidera jako nieznanego i czeka na rozpoczęcie rundy. |
| Niedostępny węzeł wrócił | Węzeł może sam ponowić wybory po wykryciu powrotu. | Trasa wraca automatycznie. Aby uzgodnić lidera z powracającym uczestnikiem, uruchom wybory. |
| Inny węzeł rozpoczął wybory | Węzeł bierze udział. | Węzeł również bierze udział. |

Przełącznik działa lokalnie. Jeśli chcesz ręcznie pokazać pierwsze wybory i reakcję na awarię, wyłącz go na wszystkich węzłach. **Wyjątek w SR4** dotyczy m.in. zmiany składu podczas trwającej rundy albo po wyborze lidera. Węzeł, który miał lidera lub brał udział w rundzie, może sam ponowić wybory po uzgodnieniu listy, również w trybie ręcznym.

### Co węzeł otrzymuje z rejestru

- **Odświeżanie i próby PING** pojawiają się w oknie po odpowiedzi rejestru. Węzeł nie wpisuje ich ponownie.
- **Lista uczestników** zawiera IP, port i ID każdego przyjętego uczestnika. Węzeł otrzymuje ją po akceptacji.
- **Wersja składu** rośnie po przyjęciu lub usunięciu uczestnika. W kolejnym HEARTBEAT węzeł potwierdza zapisaną wersję. Przy działającym rejestrze nowe wybory czekają na potwierdzenia aktywnych uczestników.

### Przyciski i statusy

| Element | Działanie |
|---|---|
| **Odśwież adresy** | Ponownie sprawdza karty sieciowe tego komputera. Przycisk występuje w obu oknach. |
| **Pobierz skład** | Pobiera od rejestru wyłącznie ID przyjętych węzłów w kolejności pierścienia. Po zmianie adresu lub portu rejestru ponownie pobierz skład. |
| **Poprzednik** i **ID następnika** | Po przyjęciu pokazują aktualnych sąsiadów z pełnej listy. Program aktualizuje ich przy dołączeniu i wyjściu uczestnika. |
| **Trasa przez dostępne węzły** | Pokazuje obieg po pominięciu niedostępnych ID. Sąsiedzi na tej trasie są widoczni przy wyniku wyborów. Samotny węzeł zamyka pętlę u siebie. |
| **Rysunek** | Zielona ramka oznacza własny węzeł, żółty kolor lidera, jasnoniebieski odbiorcę, a czerwony brak kontaktu. Szare linie przerywane pokazują przerwane połączenia. Niebieska strzałka omija jeden lub kilka niedostępnych węzłów. |
| **Dołącz do pierścienia** | Uruchamia lokalny serwer węzła, a potem wysyła zgłoszenie. Dzięki temu rejestr może wykonać zwrotny PING. |
| **Anuluj zgłoszenie** / **Opuść pierścień** | Zatrzymuje węzeł i próbuje wyrejestrować sesję. Jeśli rejestr jest wyłączony, stary wpis może nadal zajmować ID. |
| **Testuj łączność** | Wykonuje PING SunRPC do uczestników z listy, w tym do własnego węzła. Wyniki widać w logu. |
| **Rozpocznij wybory** | Rozpoczyna obieg ELECTION. Po zebraniu ID inicjator ogłasza lidera przez COORDINATOR. |
| **Symuluj awarię** / **Przywróć działanie** | Wstrzymuje odświeżanie i prawidłowe odpowiedzi węzła, a potem je przywraca. Sesja pozostaje ta sama. |
| **Rejestr offline • lista lokalna** | Węzeł utracił kontakt z rejestrem i korzysta z ostatniej odebranej listy. Nadal próbuje się połączyć. |
| **Wyczyść logi** | Czyści tekst widoczny w oknie. Nie zmienia składu ani wyniku wyborów. |

## 3. Cztery ustawienia, które łatwo pomylić

Załóżmy, że timeout węzła wynosi `2 s`, odświeżanie `2 s`, próg PING `3`, a ważność wpisu `15 s`. Lider właśnie stracił połączenie.

1. **Timeout** ogranicza oczekiwanie na pojedynczą operację TCP. Całe wywołanie RPC może składać się z kilku operacji. Połączenie może też zostać odrzucone od razu.
2. **Odświeżanie** to przerwa po zakończeniu cyklu. Czas obsługi połączeń dodatkowo wydłuża odstęp między kontrolami.
3. **Próby PING** to próg kolejnych nieudanych kontroli lidera. Czas do reakcji zależy także od czasu oczekiwania na odpowiedzi. Pierwszy nieudany PING wystarczy do zaznaczenia węzła na czerwono. Podczas przekazywania ELECTION węzeł może ominąć niedostępnego sąsiada już po jednej nieudanej próbie wysłania.
4. **Ważność wpisu** mierzy rejestr niezależnie od wyborów. Jeśli ostatni kontakt odnotował o 12:00:06, od 12:00:21 uzna wpis za niedostępny. Samo wygaśnięcie nie wybiera nowego lidera.

## 4. Co jest już ustalone w kodzie

W [transport.py](program/transport.py) obie strony używają wspólnej definicji SunRPC. Tych liczb nie wpisuje się w formularzach SR4.

| Parametr | Wartość | Znaczenie |
|---|---|---|
| `NODE_PROGRAM` | `0x20000001` = `536870913` | Identyfikator usługi wspólny dla wszystkich węzłów. |
| `REGISTRY_PROGRAM` | `0x20000002` = `536870914` | Identyfikator usługi rejestru. |
| `PROGRAM_VERSION` | `1` | Wersja interfejsu obu usług. Dołączenie węzła zmienia wersję składu, a wersja interfejsu pozostaje taka sama. |
| Procedury węzła | `1 ELECTION`, `2 COORDINATOR`, `3 PING` | Zbieranie ID, ogłaszanie wyniku i kontrola dostępności. |
| Procedury rejestru | `1 REGISTER`, `2 HEARTBEAT`, `3 UNREGISTER`, `4 GET_ORDER` | Zgłoszenie, odnowienie obecności wraz z pobraniem danych, wyjście i pobranie kolejności ID. |

Węzeł wylicza też limit czasu rundy według wzoru `(3 × liczba wpisów w pierścieniu + 1) × timeout węzła`. Dla trzech wpisów i timeoutu 2 s daje to 20 s. Funkcja `check_leader()` sprawdza ten limit podczas kolejnego cyklu. Chroni to węzeł przed pozostaniem w niedokończonej rundzie.

## 5. Gdzie to sprawdzić w kodzie

- [main.py](program/main.py) — `build_registry()`, `build_node()` i `start_service()` tworzą formularze i odczytują dane.
- [registry.py](program/registry.py) — `register()`, `change()`, `heartbeat()`, `active()` i `ring_status()` obsługują przyjmowanie, obecność i zgodność list.
- [node.py](program/node.py) — `monitor()`, `refresh()`, `watch_peers()`, `check_leader()` i `forward()` pokazują, kiedy węzeł korzysta z parametrów.
- [diagram.py](program/diagram.py) — `display_ring()` rysuje pełny skład i trasę po ominięciu niedostępnych węzłów.
- [transport.py](program/transport.py) — `local_addresses()`, `call_rpc()` i `RpcServer` odpowiadają za karty, połączenia i procedury.

Zobacz również [uruchomienie na trzech laptopach](README.md) oraz [przykład wyborów krok po kroku](ODPYTKA.md).
