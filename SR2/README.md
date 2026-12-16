# SR2 • Wybór lidera w pierścieniu

Program laboratoryjny na Windows. Rejestr zatwierdza uczestników i udostępnia listę. Węzły wybierają lidera bezpośrednio między sobą przez SunRPC po TCP.

## Jak uruchomić na trzech laptopach

1. Połącz laptopy z siecią, w której mogą się wzajemnie komunikować. Rozpakuj ZIP na każdym z nich. Użyj Pythona 3.13 z Tkinterem i pip. Przy pierwszej instalacji uruchom **instaluj_zaleznosci.bat** z dostępem do internetu.
2. Na laptopie A otwórz **uruchom.bat** i wybierz **Uruchom serwer rejestracji**. Wybierz IPv4 karty używanej na zajęciach. Wypełnij pola według tabeli i kliknij **Uruchom rejestr**. Zostaw okno otwarte.
3. Na A otwórz **uruchom.bat** drugi raz. Na B i C uruchom go po jednym razie. W każdym z tych trzech okien wybierz **Uruchom węzeł pierścienia**.
4. W polu **IP rejestru** na każdym laptopie ręcznie wpisz ten sam adres IPv4 widoczny przy napisie „Aktywny” na A. Port wpisz osobno. **Lokalny IPv4** to adres własnej karty danego laptopa.
5. Przy pierwszej próbie pozostaw **Automatyczne wybory** wyłączone. Węzły dołączaj kolejno przyciskiem **Dołącz do pierścienia**.

Wartości w tabeli są przykładowe. Kreska oznacza, że w danym oknie nie ma takiego pola.

| Pole | Rejestr na A | Węzeł na A | Węzeł na B | Węzeł na C |
|---|---|---|---|---|
| Lokalny IPv4 | karta A | karta A | karta B | karta C |
| IP rejestru | — | IPv4 z A | IPv4 z A | IPv4 z A |
| Port rejestru | 5100 | 5100 | 5100 | 5100 |
| Timeout [s] | 2 | 2 | 2 | 2 |
| Port węzła | — | zostaw puste | zostaw puste | zostaw puste |
| ID węzła | — | 10 | 20 | 30 |
| Ważność wpisu [s] | 15 | — | — | — |
| Odświeżanie [s] | 2 | z rejestru | z rejestru | z rejestru |
| Próby PING | 3 | z rejestru | z rejestru | z rejestru |

Pusty port węzła pozwala systemowi wybrać wolny port. Przydzielony numer pojawi się w oknie. Jeśli sieć laboratoryjna dopuszcza tylko określony port, wpisz go ręcznie. Porty węzłów na różnych laptopach mogą być takie same. Sprawdź łączność w obie strony. Rejestr wykonuje zwrotny PING jeszcze przed przyjęciem węzła.

## Jak sprawdzić wynik

1. **Rejestracja ręczna.** Na A sprawdź, czy rejestracja jest otwarta. Przy wyłączonym automatycznym przyjmowaniu zgłoś ID 10. W tabeli rejestru zaznacz oczekujący wiersz i kliknij **Akceptuj**. Możesz również wybrać **Odrzuć**.
2. **Rejestracja automatyczna.** Włącz automatyczne przyjmowanie przed zgłoszeniem 20 i 30. Oczekujące już zgłoszenia nadal wymagają decyzji. Zajęte ID jest odrzucane.
3. **Pierwsza runda.** Poczekaj na tę samą wersję listy w trzech oknach. Na A kliknij **Testuj łączność**, potem **Rozpocznij wybory**. Wszystkie węzły powinny pokazać lidera 30.
4. **Awaria.** Zatrzymaj tylko rejestr. Gdy węzły pokażą „Rejestr offline”, na C kliknij **Symuluj awarię**, a na A rozpocznij wybory. Liderem powinien zostać 20. Dołączenie nowych uczestników wymaga działającego rejestru.
5. **Powrót.** Na C kliknij **Przywróć działanie**. Ponownie uruchom rejestr na tym samym IP i porcie. Po synchronizacji powtórz wybory. Powinien wygrać 30.
6. **Koniec.** W każdym węźle kliknij **Opuść pierścień**. Zatrzymaj rejestr jako ostatni.

Rejestr zapisuje przyjęte sesje w katalogu `%LOCALAPPDATA%\SR2`. Jeśli po zamknięciu programu bez wyrejestrowania stare ID jest nadal zajęte, zaznacz nieużywaną sesję i kliknij **Usuń z pierścienia**. W jednej grupie używaj na wszystkich komputerach wersji SR2.

## Odpytka

Zacznij od [krótkiego omówienia kodu](ODPYTKA.md). Najważniejsze funkcje są w [node.py](program/node.py).
