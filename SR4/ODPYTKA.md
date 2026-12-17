# SR4 • Jak wyjaśnić program na odpytce

Każdy węzeł ma ręcznie nadane ID, które jest też jego priorytetem. Przy dołączaniu wybiera, komu przekaże wiadomość. Rejestr układa pierścień i przekazuje listę. Same wybory mają dwa obiegi. Pierwszy zbiera ID, drugi rozsyła wynik. Wygrywa największe osiągalne ID spośród kandydatów.

## Jak powstaje pierścień

1. W [main.py](program/main.py) funkcja `fetch_order()` wysyła GET_ORDER do rejestru podanego w oknie. Przed przyjęciem wystarczą same ID. Dla składu [10, 20] węzeł 30 wybiera następnika 20. Poprzednikiem jest w tej chwili 10.
2. `Node.start()` uruchamia serwer węzła. `monitor()` wysyła REGISTER z ID, portem, identyfikatorem sesji i następnikiem. Rejestr zna IP z połączenia TCP.
3. W [registry.py](program/registry.py) funkcja `register()` potwierdza sesję przez zwrotny PING i sprawdza poprawność zgłoszenia. Zależnie od przełącznika przyjmuje je automatycznie albo czeka na decyzję operatora.
4. `change()` wstawia nową sesję przed wybranym następnikiem. Powstaje **10 → 30 → 20 → 10**. Pierwszy element listy następuje po ostatnim. Usunięcie 30 połączy z powrotem 10 i 20.
5. HEARTBEAT odnawia obecność i przesyła aktualny skład do węzła. W kolejnym zgłoszeniu węzeł potwierdza odebraną wersję. `ring_status()` sprawdza potwierdzenia aktywnych uczestników. Zmiana składu unieważnia poprzednią rundę. UNREGISTER oznacza świadome wyjście.

## Jedna runda w [node.py](program/node.py)

| Miejsce | Czynność |
|---|---|
| 10, `start_election()` | Zaczyna listę [10] i wysyła ELECTION do 30. |
| 30, `election()` | Dopisuje swoje ID i przekazuje [10, 30] do 20. |
| 20, `election()` | Dopisuje swoje ID i przekazuje [10, 30, 20] do 10. |
| 10, `election()` | Rozpoznaje własne ID na początku listy. Pierwszy obieg jest zakończony. |
| 10, `announce()` | Sprawdza kandydatów od największego ID. Jeśli 30 odpowie i ma tę samą wersję składu, wygrywa 30. |
| 10 → 30 → 20 → 10, `coordinator()` | COORDINATOR przekazuje wynik kolejnym węzłom. Powrót do inicjatora kończy drugi obieg. |

## Pytania prowadzącego

**Co się stanie, gdy 30 przestanie odpowiadać?** `watch_peers()` sprawdza przez PING pozostałe węzły. `probe()` zapamiętuje niedostępne ID w zbiorze `unreachable`. W obu obiegach `forward()` idzie po pełnej liście i pomija te ID. Gdy wysyłka do kolejnego węzła zawiedzie, próbuje następnego. Przy awarii 30 węzeł 10 przekaże wiadomość do 20. Jeśli inicjator jest jedyny, wybierze siebie.

**Kiedy widać awarię, a kiedy ruszają wybory?** Rysunek reaguje już po nieudanym kontakcie. `check_leader()` liczy kolejne nieudane kontrole lidera. Po ustalonym progu może rozpocząć wybory automatyczne. Awaria uczestnika innego niż lider sama w sobie nie wymaga zmiany lidera.

**Skąd wiadomo, że węzeł wrócił?** PING nadal obejmuje pomijane ID. Po udanym kontakcie węzeł wraca do trasy. Jeśli wróci między zebraniem ID a ogłoszeniem wyniku, w trybie automatycznym flaga `reelect` pozwala powtórzyć wybory po zakończeniu rundy. W [diagram.py](program/diagram.py) koła mają stałe pozycje według składu. Strzałki łączą dostępnych uczestników w tej samej kolejności.

**Co przy kilku rundach naraz?** `accept_message()` porównuje pary (numer rundy, ID inicjatora). Pierwszeństwo ma większy numer, a przy remisie większe ID inicjatora. To wybiera rundę. Lidera wyznacza dopiero lista kandydatów.

**Co po awarii rejestru?** Uzgodniony pierścień nadal może wybierać lidera. Dołączenia i zmiany składu wymagają rejestru. Gdy awaria przerwie rozsyłanie nowej wersji, uczestnicy mogą mieć różne listy. Po podziale sieci odseparowane części mogą wybrać różnych liderów. Po odzyskaniu łączności trzeba sprawdzić skład i powtórzyć wybory.

**Gdzie występuje model klient–serwer?** W [transport.py](program/transport.py) `call_rpc()` wywołuje procedurę przez TCP. Argumenty JSON są pakowane jako XDR RpcStr. `RpcServer` kojarzy numer procedury z funkcją. Każdy węzeł jest klientem rejestru oraz sąsiadów i jednocześnie serwerem PING, ELECTION i COORDINATOR.

**Po co wątki?** Okno musi reagować podczas oczekiwania na sieć. Osobno działają kontakt z rejestrem i kontrole PING. Wysyłka w tle pozwala szybko potwierdzić odbiór poprzednikowi. Blokada chroni wspólny stan, a kolejka przekazuje wyniki do okna.
