# SR2 • Jak wyjaśnić kod na odpytce

## Od czego zacząć

„Każdy węzeł zna listę uczestników uporządkowaną według ID. Otrzymuje ją z rejestru. Wybory przebiegają w dwóch obiegach. Pierwszy zbiera ID działających węzłów, drugi przekazuje wszystkim wynik. Wygrywa największe osiągalne ID.”

## Prześledź jedną rundę w program/node.py

Załóżmy, że węzeł 10 rozpoczyna wybory w grupie 10, 20, 30.

| Krok | Która funkcja? | Co się dzieje? |
|---|---|---|
| 1 | `start_election()` na 10 | Tworzy listę [10] i wysyła ELECTION do 20. |
| 2 | `election()` na 20 | Dopisuje swoje ID i przekazuje [10, 20] do 30. |
| 3 | `election()` na 30 | Przekazuje [10, 20, 30] do 10. |
| 4 | `election()` na 10 | Rozpoznaje siebie na początku listy. Obieg się zakończył. |
| 5 | `announce()` na 10 | Sprawdza kandydatów od największego ID. Jeśli 30 odpowie, ogłasza lidera 30. |
| 6 | `coordinator()` | COORDINATOR przechodzi przez 20 i 30 do 10. Każdy zapisuje wynik. |

**Kto wysyła do następnego węzła?** Funkcja `forward()` zaczyna od sąsiada po prawej stronie listy. Po ostatnim elemencie wraca na początek. Jeżeli 30 nie odpowie, 20 próbuje przekazać komunikat do 10. Wtedy największe zebrane ID to 20.

**Co z jednym węzłem?** Jeśli inicjator nie może przekazać ELECTION żadnemu następnikowi, wybiera siebie. Przy podziale sieci odseparowane grupy mogą uzyskać różne wyniki. Po odzyskaniu łączności trzeba sprawdzić skład i powtórzyć wybory.

**Co z dwiema rundami naraz?** W `accept_message()` porównujemy pary (numer rundy, ID inicjatora). Większy numer ma pierwszeństwo, przy remisie wygrywa większe ID inicjatora. Ta reguła wybiera rundę. Lidera nadal wyznacza lista kandydatów.

## Skąd węzeł zna uczestników?

1. W [main.py](program/main.py) funkcja `start_service()` czyta formularz i uruchamia rejestr albo węzeł. IP i port rejestru uczestnik wpisuje ręcznie. Pusty port własny oznacza prośbę do systemu operacyjnego o wolny port.
2. W [node.py](program/node.py) funkcja `monitor()` cyklicznie wywołuje `refresh()`. Pierwszy kontakt to REGISTER. Węzeł podaje ID, numer portu i losowy identyfikator sesji. Rejestr odczytuje IP z połączenia TCP.
3. W [registry.py](program/registry.py) funkcja `register()` sprawdza odpowiedź na PING, kolizje ID oraz pary IP i port. Zgłoszenie jest przyjmowane automatycznie albo czeka na decyzję operatora w `decide()`.
4. Kolejne wywołania HEARTBEAT odnawiają obecność. W odpowiedzi rejestr przekazuje decyzję, okres odświeżania, liczbę prób PING i przyjętym uczestnikom listę posortowaną według ID. UNREGISTER służy do opuszczenia grupy.
5. Przy zmianie składu rośnie numer wersji listy. Węzeł przerywa starą rundę i potwierdza nową wersję w kolejnym HEARTBEAT. Funkcja `ring_status()` sprawdza potwierdzenia aktywnych uczestników. Komunikaty z innej wersji listy nie są łączone z bieżącą rundą.

## Pytania o SunRPC i awarie

**Dlaczego węzeł jest zarazem klientem i serwerem?** Jako klient wywołuje procedury rejestru i sąsiadów. Jako serwer przyjmuje ELECTION, COORDINATOR i PING. Rejestr sam działa jako klient podczas zwrotnego PING.

**Gdzie jest SunRPC?** W [transport.py](program/transport.py) funkcja `call_rpc()` tworzy wywołanie TCPClient i wysyła dane JSON zakodowane w XDR jako RpcStr. Po drugiej stronie `RpcServer` przypisuje numer procedury do funkcji. `dispatch()` rozpakowuje argumenty i pakuje odpowiedź.

**Które numery trzeba odróżniać?** IP i port wskazują punkt połączenia. NODE_PROGRAM i REGISTRY_PROGRAM wskazują usługę, PROGRAM_VERSION określa wersję interfejsu. Numer procedury wskazuje funkcję w danej usłudze. ID węzła bierze udział w wyborach. Numer wersji składu zmienia się po przyjęciu lub usunięciu uczestnika.

**Jak wykrywamy awarię?** Rejestr mierzy czas od ostatniego kontaktu. Niezależnie od tego `check_leader()` sprawdza lidera przez PING. W trybie automatycznym brak lidera uruchamia wybory. W trybie ręcznym pierwszą rundę i rundę po awarii uruchamia operator. Zmiana składu podczas rundy lub po wyborze lidera powoduje ponowne wybory również w trybie ręcznym.

**Po co wątki?** Okno ma reagować podczas oczekiwania na sieć. Wysyłka w tle pozwala od razu potwierdzić odbiór poprzednikowi. Blokada `lock` chroni wspólny stan, a kolejka przenosi komunikaty do okna.

**Co po zatrzymaniu rejestru?** Węzły mogą korzystać z ostatniej odebranej listy. Jeżeli awaria nastąpi w trakcie zmiany składu, mogą chwilowo mieć różne wersje. Nowe zgłoszenia i uzgodnienie składu wymagają powrotu rejestru.
