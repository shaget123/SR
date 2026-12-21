"""Węzeł jest serwerem dla sąsiadów i klientem rejestru oraz innych węzłów."""

# Osoba 3 — komunikacja sieciowa węzła
# Uruchamianie RPC, wymiana danych z rejestrem, PING i symulacja awarii.

import threading
import time
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

from transport import (
    COORDINATOR, ELECTION, HEARTBEAT, NODE_PROGRAM, PING, REGISTER,
    REGISTRY_PROGRAM, UNREGISTER, RpcServer, call_rpc, number,
)


class Node:
    def __init__(self, address, node_id, registry, timeout, automatic, log, successor=None):
        self.address = address
        self.id = node_id
        self.registry = registry
        self.successor = successor
        self.timeout = timeout
        self.automatic = automatic
        self.log = log
        self.token = uuid4().hex  # jeden identyfikator na całe uruchomienie
        self.lock = threading.RLock()
        self.stopped = threading.Event()
        self.state = "joining"
        self.crashed = self.connected = self.ready = False
        self.interval = self.attempts = None
        self.ring = ()
        self.version = self.failures = 0
        self.leader = self.round = self.processing = None
        self.latest = (0, 0)
        self.reelect = False
        self.candidates = []
        self.unreachable = set()
        self.server = RpcServer(address, NODE_PROGRAM, timeout, {
            PING: self.ping, ELECTION: self.election, COORDINATOR: self.coordinator,
        }, log)
        self.worker = threading.Thread(target=self.monitor, daemon=True)

    def start(self):
        self.server.start()
        self.address = (self.address[0], self.server.port)
        self.log(f"Węzeł {self.id} nasłuchuje na {self.address[0]}:{self.address[1]}.")
        self.worker.start()

    def stop(self):
        self.stopped.set()
        with self.lock:
            self.round = None
        self.server.stop()
        self.worker.join()
        if self.state in ("accepted", "pending", "joining"):
            try:
                self.request(UNREGISTER)
            except Exception as exc:
                self.log(f"Nie wyrejestrowano węzła. {exc}")

    def toggle_crash(self):
        with self.lock:
            self.crashed = not self.crashed
            self.round = self.leader = self.processing = None
            self.failures = 0
            self.candidates = []
            self.log("Symulacja awarii." if self.crashed else "Przywrócono węzeł.")

    # 1. Rejestracja i wspólna lista uczestników

    def request(self, procedure):
        data = dict(node_id=self.id, token=self.token, port=self.address[1], version=self.version)
        if procedure == REGISTER:
            data["successor"] = self.successor
        return call_rpc(self.registry, REGISTRY_PROGRAM, procedure, data, self.address[0], self.timeout)

    def monitor(self):
        while not self.stopped.is_set():
            if not self.crashed:
                try:
                    self.refresh()
                except Exception as exc:
                    if self.connected or not self.ring:
                        self.log(f"Rejestr niedostępny. {exc}")
                    self.connected = False
            # Przed pierwszą odpowiedzią znamy tylko timeout z formularza.
            self.stopped.wait(self.interval or self.timeout)

    def refresh(self):
        reply = self.request(REGISTER if self.state == "joining" else HEARTBEAT)
        with self.lock:
            if self.crashed or self.stopped.is_set():
                return
            if not self.connected:
                self.log("Połączono z rejestrem.")
            self.connected = True
            if reply["status"] != self.state:
                self.state = reply["status"]
                self.log(reply["reason"] or "Zgłoszenie czeka na decyzję operatora.")
            if self.state in ("removed", "rejected"):
                self.stopped.set()
                self.round = None
                self.server.stop()
                return
            self.interval = reply["interval"]
            self.attempts = reply["attempts"]
            if self.state == "pending":
                return
            self.ready = reply["ready"]
            if self.version != reply["version"]:
                # Zmiana składu unieważnia wynik i komunikaty starej rundy.
                self.reelect = self.reelect or self.leader is not None or self.round is not None
                self.version = reply["version"]
                first = not self.ring
                self.ring = tuple(tuple(item) for item in reply["ring"])
                self.round = self.leader = self.processing = None
                self.candidates = []
                self.failures = 0
                self.unreachable.intersection_update(m[2] for m in self.ring)
                if first:
                    threading.Thread(target=self.watch_peers, daemon=True).start()
                self.log(f"Pierścień v{self.version} • {[m[2] for m in self.ring]}")

    # 2. Kontrola dostępności

    def ping(self, host, data):
        if self.crashed or self.stopped.is_set():
            return {"error": "Węzeł niedostępny."}
        if "verify" in data:
            return dict(id=self.id, verified=data["verify"] == self.token)
        return dict(id=self.id, version=self.version)

    def call(self, endpoint, procedure, data):
        host, port, _ = endpoint
        return call_rpc((host, port), NODE_PROGRAM, procedure, data, self.address[0], self.timeout)

    def watch_peers(self):
        # Kontrola sąsiadów działa również wtedy, gdy rejestr nie odpowiada.
        with ThreadPoolExecutor() as pool:
            while not self.stopped.is_set():
                with self.lock:
                    peers = [m for m in self.ring if m[2] != self.id]
                    version = self.version
                if not self.crashed:
                    list(pool.map(self.probe, peers))
                    with self.lock:
                        if self.version == version:
                            self.check_leader()
                self.stopped.wait(self.interval)

    def probe(self, endpoint):
        nid = endpoint[2]
        version = self.version
        try:
            reply = self.call(endpoint, PING, {})
            alive = reply["id"] == nid
            compatible = alive and reply.get("version") == version
        except Exception:
            alive = compatible = False
        with self.lock:
            if self.crashed or self.stopped.is_set() or version != self.version:
                return False
            if nid == self.id:
                return compatible
            if endpoint not in self.ring:
                return False
            if not alive and nid not in self.unreachable:
                self.unreachable.add(nid)
                self.log(f"ID {nid} nie odpowiada. Omijam go w pierścieniu.")
            elif alive and nid in self.unreachable:
                self.unreachable.remove(nid)
                self.log(f"ID {nid} znów odpowiada. Wraca na swoje miejsce.")
                # Gdy powrót nastąpił w trakcie rundy, lista kandydatów mogła już
                # ominąć ten węzeł. Po zakończeniu rundy ponowimy wybory.
                if self.automatic:
                    self.reelect = True
        # Inna wersja listy oznacza synchronizację, a nie awarię.
        return compatible

    def test_connections(self):
        for endpoint in self.ring:
            result = "odpowiada" if self.probe(endpoint) else "brak potwierdzenia"
            self.log(f"PING {endpoint[2]} • {result}")

    # Osoba 4 — algorytm Tanenbauma i stan dla wizualizacji
    # W pierścieniu 10 → 30 → 20 → 10, gdy zaczyna 10, ELECTION wraca do niego
    # z listą [10, 30, 20]. Inicjator wybiera 30, jeśli 30 nadal odpowiada,
    # i drugim obiegiem COORDINATOR przekazuje ten wynik pozostałym.

    # Definiuje metodę, która sprawdza, czy ten węzeł może teraz rozpocząć wybory.
    def can_elect(self):
        # bool(self.ring) wymaga niepustej listy. and wymaga też działającego i niezatrzymanego
        # węzła.
        return (bool(self.ring) and not self.crashed and not self.stopped.is_set()
                # round is None oznacza brak aktywnej rundy. Potrzeba uzgodnionego składu lub
                # odłączenia od rejestru.
                and self.round is None and (self.ready or not self.connected))

    # Definiuje kontrolę lidera i rundy. watch_peers() wywołuje ją po cyklu PING.
    def check_leader(self):
        # Sprawdza, czy runda trwa i czy upłynął jej limit. monotonic() mierzy czas odporny na
        # zmianę zegara systemowego.
        if self.round and time.monotonic() > self.deadline:
            # Zapisuje w logu informację o przekroczeniu limitu czasu.
            self.log("Przekroczono czas rundy.")
            # Przypisuje None trzem polom. Porzuca bieżącą rundę, cel wysyłki i zapamiętanego
            # lidera.
            self.round = self.processing = self.leader = None
        # not odwraca wynik can_elect(). Ten warunek wykrywa sytuację, w której kolejna runda
        # jeszcze nie może ruszyć.
        if not self.can_elect():
            # Kończy to sprawdzenie przed zmianą licznika prób lub rozpoczęciem nowej rundy.
            return
        # in sprawdza, czy ID lidera znajduje się w lokalnym zbiorze niedostępnych węzłów.
        if self.leader in self.unreachable:
            # += 1 zwiększa licznik kolejnych cykli kontroli z niedostępnym liderem.
            self.failures += 1
            # Porównuje licznik z progiem prób przekazanym przez rejestr.
            if self.failures >= self.attempts:
                # Wpisuje do logu ID lidera i liczbę prób. f-string wstawia wartości z klamerek w
                # napis.
                self.log(f"Lider {self.leader} nie odpowiada po {self.attempts} próbach.")
                # Ustawia stan „lider nieznany”. Następny warunek może teraz uruchomić wybory.
                self.leader = None
        # Ten blok obejmuje przypadek, w którym zapamiętanego lidera nie ma w zbiorze niedostępnych
        # ID.
        else:
            # Zeruje licznik, aby kolejne niepowodzenie liczyć od początku.
            self.failures = 0
        # Sprawdza, czy trzeba ponowić rundę albo czy w trybie automatycznym brakuje lidera. reelect
        # działa też w trybie ręcznym.
        if self.reelect or (self.automatic and self.leader is None):
            # Rozpoczyna rundę wyborów w tym węźle.
            self.start_election()

    # Definiuje przygotowanie rundy na podstawie key, czyli pary (numer rundy, ID inicjatora).
    def begin(self, key):
        # round to runda aktywna teraz. latest zachowa informację o tym kluczu także po zakończeniu
        # rundy.
        self.latest = self.round = key
        # Czyści wcześniejszy wynik, bo rozpoczyna się wybór lidera.
        self.leader = None
        # Kasuje prośbę o ponowienie, ponieważ właśnie rozpoczyna się runda.
        self.reelect = False
        # Rozpoczyna rundę z wyzerowanym licznikiem nieudanych kontroli lidera.
        self.failures = 0
        # Ustawia pustą listę kandydatów. ELECTION dopiero zbierze ID.
        self.candidates = []
        # Wyznacza czas końca rundy. Wzór daje zapas na dwa obiegi i sprawdzanie dostępności
        # kandydatów.
        self.deadline = time.monotonic() + (3 * len(self.ring) + 1) * self.timeout

    # Definiuje start rundy. Tę metodę wywołuje m.in. przycisk „Rozpocznij wybory”.
    def start_election(self):
        # with zajmuje blokadę na czas bloku i zwalnia ją przy wyjściu. Inny wątek poczeka ze zmianą
        # wspólnego stanu.
        with self.lock:
            # Sprawdza pod blokadą, czy są warunki do rozpoczęcia rundy.
            if not self.can_elect():
                # Kończy wywołanie, jeśli runda już trwa lub brakuje innego warunku startu.
                return
            # latest[0] to numer ostatnio poznanej rundy. Zwiększa go o jeden i dodaje własne ID
            # jako inicjatora.
            self.begin((self.latest[0] + 1, self.id))
            # Tworzy listę z własnym ID. Dla węzła 10 pierwsza wiadomość zawiera [10].
            self.candidates = [self.id]
            # Zapisuje w logu rozpoczęcie zbierania ID i aktualną listę.
            self.log(f"Rozpoczynam ELECTION z listą {self.candidates}.")
            # Zleca wysłanie ELECTION do następnego dostępnego uczestnika.
            self.send(ELECTION, self.candidates)

    # Definiuje wspólną kontrolę odebranej wiadomości. host to IP nadawcy, a data to słownik z
    # treścią RPC.
    def accept_message(self, host, data):
        # Opis metody widoczny w dokumentacji Pythona. Oba rodzaje wiadomości przechodzą tę samą
        # kontrolę.
        """Obie fazy sprawdzają nadawcę, wersję składu i kolejność rund."""
        # Sprawdza, czy lokalny węzeł symuluje awarię lub został zatrzymany.
        if self.crashed or self.stopped.is_set():
            # Zwraca słownik z błędem do odesłania nadawcy.
            return {"error": "Węzeł niedostępny."}
        # != sprawdza, czy wersja składu w wiadomości różni się od wersji zapisanej lokalnie.
        if data["version"] != self.version:
            # Zwraca nadawcy resync. Ta odpowiedź oznacza, że węzły pracują na różnych wersjach
            # składu.
            return {"resync": True}
        # Buduje słownik ID → IP z listy (IP, port, ID). Podkreślenie oznacza pominięty port.
        members = {nid: ip for ip, _, nid in self.ring}
        # Rozpakowuje dwuelementowy klucz z wiadomości do zmiennych counter i initiator.
        counter, initiator = data["key"]
        # number() sprawdza poprawność liczb. Numer rundy musi wynosić co najmniej 1. Para służy do
        # porównania rund.
        key = (number(counter, "Runda", 1), number(initiator, "Inicjator"))
        # Pobiera ID z dotychczasowego obiegu. W obydwu fazach pierwsze na liście jest ID
        # inicjatora.
        nodes = data["nodes"]
        # Pierwsza część warunku sprawdza, czy IP pasuje do ID nadawcy i czy target wskazuje na ten
        # węzeł.
        if (members.get(data["sender"]) != host or data["target"] != self.id
                # Sprawdza, czy lista jest pusta, ma złego inicjatora na początku lub powtórzone ID.
                # set() usuwa powtórzenia.
                or not nodes or nodes[0] != initiator or len(nodes) != len(set(nodes))
                # Sprawdza, czy wszystkie ID z listy oraz lider należą do składu. Przy braku pola
                # leader używa ID inicjatora.
                or not set(nodes).issubset(members) or data.get("leader", initiator) not in members):
            # raise przerywa sprawdzanie błędem, jeśli zachodzi któryś z warunków niepoprawnej
            # wiadomości.
            raise ValueError("Niezgodny nadawca lub lista uczestników.")
        # Porównuje pary od lewej. Odrzuca niższy numer rundy, niższe ID przy remisie lub wiadomość
        # z zakończonej już rundy.
        if key < self.latest or (key == self.latest and self.round is None):
            # Zwraca nadawcy klucz, który ten węzeł już zna.
            return {"latest": self.latest}
        # Sprawdza, czy wiadomość przynosi klucz o wyższym pierwszeństwie.
        if key > self.latest:
            # Przejmuje nowszą rundę i przygotowuje jej lokalny stan.
            self.begin(key)
        # discard() usuwa ID nadawcy ze zbioru niedostępnych. Gdy ID już tam nie ma, operacja jest
        # poprawna.
        self.unreachable.discard(data["sender"])
        # Usuwa również ID inicjatora z niedostępnych. Mógł wrócić i ruszyć z rundą przed kolejnym
        # PING.
        self.unreachable.discard(initiator)
        # None oznacza, że sprawdzanie się powiodło i można obsłużyć wiadomość.
        return None

    # Definiuje odbiór ELECTION, czyli pierwszego obiegu wyborów.
    def election(self, host, data):
        # Opis metody. Treść wiadomości powiększa się o ID kolejnych odwiedzonych węzłów.
        """Pierwszy obieg zbiera ID kolejnych uczestników."""
        # Chroni stan rundy podczas sprawdzania wiadomości i dopisywania ID.
        with self.lock:
            # Wywołuje wspólną kontrolę. Wynik to None po przyjęciu albo słownik odpowiedzi przy
            # odmowie.
            error = self.accept_message(host, data)
            # Sprawdza, czy zamiast None kontrola zwróciła odpowiedź odmowną.
            if error:
                # Natychmiast odsyła tę odpowiedź i kończy obsługę ELECTION.
                return error
            # Pobiera z wiadomości dotychczasową listę kandydatów.
            nodes = data["nodes"]
            # nodes[0] to pierwsze ID, czyli inicjator. Jeśli jest własne, wiadomość domknęła obieg.
            if self.id == nodes[0]:
                # Zapamiętuje listę, która wróciła z pełnego obiegu ELECTION.
                self.candidates = nodes
                # Wypisuje zebraną listę kandydatów w logu węzła.
                self.log(f"Powrót ELECTION. Kandydaci {nodes}.")
                # Tworzy wątek wywołujący announce() z kluczem rundy, pełnym składem i zebranymi ID.
                threading.Thread(target=self.announce, args=(self.round, self.ring, nodes),
                                 # daemon=True pozwala aplikacji zakończyć się mimo pracy tego
                                 # wątku. start() uruchamia wątek.
                                 daemon=True).start()
            # Sprawdza, czy wiadomość wróciła do innego uczestnika, który zdążył się już dopisać.
            # Obieg ominął inicjatora.
            elif self.id in nodes:
                # Zapisuje w logu powód ponowienia wyborów.
                self.log("Inicjator jest niedostępny. Ponawiam wybory.")
                # Porzuca bieżącą rundę, aby można było rozpocząć następną.
                self.round = None
                # Próbuje rozpocząć nową rundę z tego węzła.
                self.start_election()
            # Ten przypadek dotyczy węzła, którego ID jeszcze nie pojawiło się w obiegu.
            else:
                # + łączy dwie listy. Przykładowo [10] + [30] tworzy nową listę [10, 30].
                self.candidates = nodes + [self.id]
                # Zapisuje w logu listę po dopisaniu własnego ID.
                self.log(f"ELECTION • dopisuję ID, lista {self.candidates}.")
                # Zleca przekazanie ELECTION z uzupełnioną listą kolejnemu węzłowi.
                self.send(ELECTION, self.candidates)
            # Odsyła poprzednikowi potwierdzenie przyjęcia ELECTION.
            return {"ok": True}

    # Definiuje wybór i ogłoszenie lidera. Metodę wykonuje inicjator po powrocie listy z ELECTION.
    def announce(self, key, ring, nodes):
        # Buduje słownik ID → wpis (IP, port, ID) dla szybkiego odszukania adresu kandydata.
        endpoints = {m[2]: m for m in ring}
        # sorted(..., reverse=True) ustawia ID od największego do najmniejszego. Pętla sprawdza je w
        # tej kolejności.
        for nid in sorted(nodes, reverse=True):
            # Sprawdza, czy podczas ogłaszania nadal obowiązuje klucz rundy zapisany na początku.
            if self.round != key:
                # Kończy ogłaszanie, jeżeli runda została porzucona lub zastąpiona.
                return
            # Własne ID przyjmuje od razu. Innego kandydata pyta przez PING i sprawdza jego wersję
            # składu.
            if nid == self.id or self.probe(endpoints[nid]):
                # break kończy pętlę. Bieżące nid to najwyższe ID kandydata, którego udało się
                # potwierdzić.
                break
        # Zajmuje blokadę przed zapisaniem wspólnego stanu. Sprawdzanie po sieci odbywało się
        # wcześniej poza tą blokadą.
        with self.lock:
            # Ponownie porównuje klucz, bo w czasie PING mogła zostać przyjęta nowa runda.
            if self.round == key:
                # Zapisuje ID wybranego lidera w stanie inicjatora.
                self.leader = nid
                # Informuje w logu o wyborze lidera i rozpoczęciu ogłaszania.
                self.log(f"Najwyższe dostępne ID to {nid}. Rozsyłam COORDINATOR.")
                # Rozpoczyna COORDINATOR od listy odwiedzonych [self.id]. Pole leader zawiera wynik
                # zapisany w nid.
                self.send(COORDINATOR, [self.id], nid)

    # Definiuje odbiór COORDINATOR, czyli drugiego obiegu wyborów.
    def coordinator(self, host, data):
        # Opis metody. W drugim obiegu uczestnicy poznają już ustalone ID lidera.
        """Drugi obieg rozsyła wynik i kończy się u inicjatora."""
        # Zajmuje blokadę podczas odczytu rundy i zmiany lidera.
        with self.lock:
            # Sprawdza nadawcę, wersję składu i klucz rundy tym samym kodem co przy ELECTION.
            error = self.accept_message(host, data)
            # Sprawdza, czy kontrola zwróciła odpowiedź odmowną.
            if error:
                # Odsyła odmowę. Kolejne linie wykonają się przy przyjętej wiadomości.
                return error
            # Zapisuje w tym węźle ID lidera otrzymane w polu leader.
            self.leader = data["leader"]
            # Wypisuje zapamiętany wynik wyborów w logu.
            self.log(f"COORDINATOR • liderem jest ID {self.leader}.")
            # Sprawdza, czy to ID jest już na liście odwiedzonych. Zwykle oznacza to powrót do
            # inicjatora, który zaczął listę.
            if self.id in data["nodes"]:
                # Zapisuje zakończenie drugiego obiegu w logu inicjatora.
                self.log("Zakończono obieg COORDINATOR.")
                # Czyści aktywną rundę i cel wysyłki. Wynik nadal jest w polu self.leader.
                self.round = self.processing = None
            # Ten przypadek dotyczy uczestnika, do którego wynik dotarł po raz pierwszy.
            else:
                # Dopisuje własne ID do listy odwiedzonych i przekazuje dalej ten sam wynik.
                self.send(COORDINATOR, data["nodes"] + [self.id], self.leader)
            # Odsyła poprzednikowi potwierdzenie przyjęcia COORDINATOR.
            return {"ok": True}

    # Definiuje przygotowanie wysyłki obu rodzajów wiadomości. leader=None to domyślny brak wyniku w
    # ELECTION.
    def send(self, procedure, nodes, leader=None):
        # Zapisuje w słowniku klucz rundy, wersję składu, listę ID i własne ID jako nadawcę.
        data = dict(key=self.round, version=self.version, nodes=nodes, sender=self.id)
        # Sprawdza, czy wywołujący przekazał ID lidera.
        if leader is not None:
            # Dodaje lidera jako oddzielne pole wiadomości.
            data["leader"] = leader
        # Uruchamia forward() w osobnym wątku. Odbiorca może potwierdzić poprzednią wiadomość bez
        # czekania na wysyłkę następnej.
        threading.Thread(target=self.forward, args=(procedure, data, self.ring), daemon=True).start()

    # Definiuje wysyłanie do następnego dostępnego węzła według przekazanego składu.
    def forward(self, procedure, data, ring):
        # Wybiera czytelną nazwę procedury do logów na podstawie jej numeru.
        name = "ELECTION" if procedure == ELECTION else "COORDINATOR"
        # *self.address rozpakowuje IP i port. index() wyszukuje pozycję trójki (własne IP, port,
        # ID) w pierścieniu.
        index = ring.index((*self.address, self.id))
        # Łączy fragment listy po własnej pozycji z fragmentem przed nią. W [10, 30, 20] węzeł 30
        # próbuje kolejno 20 i 10.
        for endpoint in ring[index + 1:] + ring[:index]:
            # Wyciąga ID odbiorcy z trzeciej pozycji wpisu (IP, port, ID).
            nid = endpoint[2]
            # Przy rozsyłaniu wyniku wykrywa odbiorcę, który już go dostał. Inicjator jest
            # wyjątkiem, bo czeka na powrót wyniku.
            if procedure == COORDINATOR and nid != data["nodes"][0] and nid in data["nodes"]:
                # continue przechodzi prosto do sprawdzenia następnego odbiorcy w pętli.
                continue
            # Chroni wspólny stan podczas sprawdzania rundy i dostępności odbiorcy.
            with self.lock:
                # Sprawdza, czy wysyłana wiadomość wciąż należy do aktywnej rundy.
                if self.round != data["key"]:
                    # Kończy wysyłanie wiadomości z anulowanej lub zastąpionej rundy.
                    return
                # Sprawdza, czy lokalny zbiór niedostępnych zawiera ID odbiorcy.
                if nid in self.unreachable:
                    # Zapisuje w logu, którego węzła nie da się obecnie użyć jako następnika.
                    self.log(f"{name} • pomijam niedostępny węzeł {nid}.")
                    # Przechodzi do próby z kolejnym wpisem z pierścienia.
                    continue
                # Zapamiętuje wybranego odbiorcę, aby okno mogło podświetlić jego koło.
                self.processing = nid
            # Zapisuje w logu rodzaj wiadomości oraz ID wybranego odbiorcy.
            self.log(f"{name} → ID {nid}")
            # try rozpoczyna blok, w którym spodziewamy się możliwego błędu wysyłki.
            try:
                # Wywołuje RPC na adresie odbiorcy. dict(data, target=nid) kopiuje treść i dodaje ID
                # adresata.
                reply = self.call(endpoint, procedure, dict(data, target=nid))
            # except przechwytuje błąd wywołania. exc przechowuje szczegóły, np. przekroczenie czasu
            # oczekiwania.
            except Exception as exc:
                # Zajmuje blokadę przed aktualizacją wspólnego zbioru niedostępnych.
                with self.lock:
                    # Sprawdza, czy w czasie nieudanej próby nie zmienił się klucz rundy.
                    if self.round != data["key"]:
                        # Porzuca stare wywołanie, jeśli klucz się zmienił.
                        return
                    # Dodaje ID do zbioru niedostępnych po nieudanej wysyłce. Kolejny cykl PING może
                    # wykryć jego powrót.
                    self.unreachable.add(nid)
                # Wpisuje pominięte ID i treść błędu w logu.
                self.log(f"Pomijam ID {nid} ({exc}).")
                # Przechodzi do kolejnego odbiorcy, bo ta próba się nie udała.
                continue
            # Po otrzymaniu odpowiedzi ponownie zajmuje blokadę, zanim zmieni stan rundy.
            with self.lock:
                # Porównuje klucz wysłanej wiadomości z obecną rundą po oczekiwaniu na RPC.
                if self.round != data["key"]:
                    # Kończy obsługę spóźnionej odpowiedzi, jeżeli runda uległa zmianie.
                    return
                # Sprawdza, czy odbiorca odrzucił rundę przez latest albo zgłosił różną wersję
                # składu przez resync.
                if "latest" in reply or reply.get("resync"):
                    # Sprawdza, czy odpowiedź zawiera klucz rundy znany odbiorcy.
                    if "latest" in reply:
                        # Zamienia odebrany klucz na krotkę i zachowuje go do następnych porównań.
                        self.latest = tuple(reply["latest"])
                    # Czyści rundę, zapisany cel wysyłki i lidera po odmowie przyjęcia wiadomości.
                    self.round = self.processing = self.leader = None
                    # Ustawia znacznik ponowienia. check_leader() wykorzysta go, gdy będzie można
                    # zacząć.
                    self.reelect = True
                    # Zapisuje w logu powód przerwania i planowane ponowienie.
                    self.log("Inna wersja listy lub nowsza runda. Ponowię wybory.")
                # Po przyjętym COORDINATOR sprawdza, czy wysyłał zwykły uczestnik. Pierwsze ID listy
                # należy do inicjatora.
                elif procedure == COORDINATOR and self.id != data["nodes"][0]:
                    # Kończy lokalny udział uczestnika po przekazaniu wyniku następnikowi.
                    self.round = self.processing = None
            # Kończy funkcję po obsłużeniu odpowiedzi. Kolejny odbiorca jest potrzebny podczas
            # pomijania lub po błędzie wywołania.
            return

        # Po wyczerpaniu wszystkich adresów zajmuje blokadę, aby domknąć lokalny stan.
        with self.lock:
            # Sprawdza, czy brak odbiorcy dotyczy nadal bieżącej rundy.
            if self.round == data["key"]:
                # Sprawdza, czy nieudany obieg był pierwszą fazą, czyli ELECTION.
                if procedure == ELECTION:
                    # Przy braku dostępnych następników w ELECTION ustawia siebie jako lidera.
                    self.leader = self.id
                    # Zapisuje w logu własne ID jako wynik oraz powód takiego wyboru.
                    self.log(f"Brak dostępnych następników. Liderem zostaje ID {self.id}.")
                # Czyści klucz aktywnej rundy i ostatnie podświetlenie odbiorcy.
                self.round = self.processing = None

    # Definiuje metodę tworzącą słownik ze stanem węzła dla okna.
    def snapshot(self):
        # Blokada pozwala zebrać wszystkie pola podczas jednego odczytu wspólnego stanu.
        with self.lock:
            # Przy własnej awarii operator | tworzy sumę zbioru niedostępnych i jednoelementowego
            # zbioru z własnym ID.
            unavailable = self.unreachable | {self.id} if self.crashed else self.unreachable
            # Zwraca słownik. Pierwsze pola opisują pełny skład, jego wersję, stan zgłoszenia i
            # gotowość składu.
            return dict(ring=self.ring, version=self.version, state=self.state, ready=self.ready,
                        # Dołącza ID lidera, informację o lokalnej awarii i stan połączenia z
                        # rejestrem.
                        leader=self.leader, crashed=self.crashed, connected=self.connected,
                        # Aktywna runda oznacza trwające wybory. tuple() oddaje kopię kandydatów w
                        # postaci niemodyfikowalnej krotki.
                        voting=self.round is not None, candidates=tuple(self.candidates),
                        # frozenset() kopiuje niedostępne ID do niemodyfikowalnego zbioru.
                        # processing zawiera cel wysyłki dla diagramu.
                        unavailable=frozenset(unavailable), processing=self.processing,
                        # Dołącza informację do przycisku wyborów oraz ustawienia interwału kontroli
                        # i progu prób PING.
                        can_elect=self.can_elect(), interval=self.interval, attempts=self.attempts)
