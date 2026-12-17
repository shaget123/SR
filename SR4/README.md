# SR4 • Wybór lidera w pierścieniu

Rejestr przyjmuje uczestników i rozdaje im uporządkowaną listę. Węzły wybierają lidera bezpośrednio przez SunRPC po TCP. **Następnik określa miejsce w pierścieniu. ID określa priorytet w wyborach.**

## Uruchomienie na trzech laptopach

1. Połącz laptopy A, B i C z siecią LAN, która pozwala im komunikować się w obie strony. Na każdym rozpakuj SR4. Potrzebujesz Pythona 3.13 z Tkinterem i pip. Przy pierwszym uruchomieniu otwórz **instaluj_zaleznosci.bat** z dostępem do internetu.
2. Na A uruchom **uruchom.bat** i kliknij **Uruchom serwer rejestracji**. Wybierz lokalny adres IPv4 karty używanej w laboratorium. Wpisz parametry z tabeli, zaznacz **Automatycznie przyjmuj poprawne zgłoszenia** i kliknij **Uruchom rejestr**. Zostaw to okno otwarte.
3. Na A otwórz drugie okno przez **uruchom.bat**. Na B i C uruchom po jednym oknie. W tych trzech oknach kliknij **Uruchom węzeł pierścienia**.
4. Wybierz lokalny adres IPv4 każdego laptopa. We wszystkich trzech oknach węzłów wpisz **IP rejestru** z napisu „Aktywny” na A oraz jego port. Port własny możesz zostawić pusty. Wtedy wybierze go system. Przy pierwszej próbie pozostaw **Automatyczne wybory** wyłączone.
5. Dołączaj w kolejności A, B, C. Na każdym węźle wpisz jego ID, kliknij **Pobierz skład**, sprawdź następnika i kliknij **Dołącz do pierścienia**. Poczekaj na przyjęcie, zanim pobierzesz skład na kolejnym laptopie.

Wartości w tabeli są przykładowe. Kreska oznacza brak pola w danym oknie.

| Pole | Rejestr A | Węzeł A | Węzeł B | Węzeł C |
|---|---|---|---|---|
| Lokalny IPv4 | karta A | karta A | karta B | karta C |
| IP rejestru | — | IPv4 z A | IPv4 z A | IPv4 z A |
| Port rejestru | 5100 | 5100 | 5100 | 5100 |
| Timeout [s] | 2 | 2 | 2 | 2 |
| Odświeżanie [s] | 2 | z rejestru | z rejestru | z rejestru |
| Ważność wpisu [s] | 15 | — | — | — |
| Próby PING | 3 | z rejestru | z rejestru | z rejestru |
| Port węzła | — | puste | puste | puste |
| ID węzła | — | 10 | 20 | 30 |
| ID następnika | — | puste | 10, jedyny wybór | wybierz 20 |

Pierwszy węzeł tworzy pętlę. Drugi daje `10 → 20 → 10`. Trzeci wchodzi **przed 20**, więc jego poprzednikiem zostaje 10. Wszyscy powinni widzieć **10 → 30 → 20 → 10**. Jeśli zamiast 20 wybierzesz 10, uzyskasz `10 → 20 → 30 → 10`.

## Co pokazać na laboratorium

| Próba | Czynność i oczekiwany wynik |
|---|---|
| Wybory | Po uzgodnieniu składu kliknij na A **Testuj łączność**, potem **Rozpocznij wybory**. W logu A zobaczysz powrót listy [10, 30, 20]. Liderem zostanie 30. |
| Awaria zwykłego uczestnika | Na B kliknij **Symuluj awarię**. Po kontroli PING na A i C widać czerwone 20. Przerywane linie pokazują przerwane połączenia. Niebieska strzałka prowadzi z 30 do 10. Lider nadal ma ID 30. |
| Powrót | Na B kliknij **Przywróć działanie**. Po udanym PING strzałki znów prowadzą przez 20. W trybie ręcznym uruchom kolejną rundę, aby powracający węzeł poznał wynik. |
| Awaria rejestru i lidera | Gdy wszystkie węzły mają tę samą listę, zatrzymaj na A sam rejestr. Na C zasymuluj awarię 30. Po wykryciu awarii na A rozpocznij wybory. W trasie **10 → 20 → 10** wygra 20. |
| Przywrócenie | Przywróć 30. Po powrocie pełnej trasy powtórz wybory. Wygra 30. Uruchom ponownie rejestr na tym samym komputerze, IP i porcie. |
| Automatyczne wybory | Włącz je we wszystkich węzłach. Powtórz awarię lidera i poczekaj na ustaloną liczbę nieudanych kontroli. Nowa runda rozpocznie się samoczynnie. Po powrocie 30 węzły mogą ponownie wybrać 30. |
| Zmiana składu | Przy działającym rejestrze na B kliknij **Opuść pierścień**. Wpis 20 znika. Wyłącz automatyczne przyjmowanie, pobierz skład na B i zgłoś 20 przed 30. W rejestrze zaznacz zgłoszenie i kliknij **Akceptuj**. Nowy układ to **10 → 20 → 30 → 10**. |

Na koniec opuść pierścień na każdym węźle. Zatrzymaj rejestr jako ostatni.

## Co zachowuje program

- Awaria połączenia i symulacja awarii zachowują miejsce zajmowane przez sesję. Powrót wykrywa bezpośredni PING. Widok w każdym oknie wynika z pomiarów tego węzła, więc przez chwilę okna mogą się różnić.
- Zamknięcie węzła przez menu próbuje go wyrejestrować. Po nagłym zakończeniu procesu lub wyjściu przy wyłączonym rejestrze stara sesja może nadal zajmować ID. Usuń ją przez **Usuń z pierścienia**, pobierz skład i zgłoś nową sesję.
- Rejestr przechowuje przyjęte sesje w `%LOCALAPPDATA%\SR4`. Bez niego węzły korzystają z ostatniej odebranej listy. Dołączanie i uzgadnianie zmian wymaga przywrócenia rejestru. W całej grupie używaj SR4.

Zobacz [opis parametrów](PARAMETRY.md) i [przebieg wyborów w kodzie](ODPYTKA.md).
