"""Węzeł jest serwerem dla sąsiadów i klientem rejestru oraz innych węzłów."""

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

    def can_elect(self):
        return (bool(self.ring) and not self.crashed and not self.stopped.is_set()
                and self.round is None and (self.ready or not self.connected))

    def check_leader(self):
        if self.round and time.monotonic() > self.deadline:
            self.log("Przekroczono czas rundy.")
            self.round = self.processing = self.leader = None
        if not self.can_elect():
            return
        if self.leader in self.unreachable:
            self.failures += 1
            if self.failures >= self.attempts:
                self.log(f"Lider {self.leader} nie odpowiada po {self.attempts} próbach.")
                self.leader = None
        else:
            self.failures = 0
        if self.reelect or (self.automatic and self.leader is None):
            self.start_election()

    # 3. Wybory Tanenbauma. Klucz rundy to para (numer, ID inicjatora).

    def begin(self, key):
        self.latest = self.round = key
        self.leader = None
        self.reelect = False
        self.failures = 0
        self.candidates = []
        # Rezerwa na dwa obiegi i sprawdzenie dostępności kandydatów.
        self.deadline = time.monotonic() + (3 * len(self.ring) + 1) * self.timeout

    def start_election(self):
        with self.lock:
            if not self.can_elect():
                return
            self.begin((self.latest[0] + 1, self.id))
            self.candidates = [self.id]
            self.log(f"Rozpoczynam ELECTION z listą {self.candidates}.")
            self.send(ELECTION, self.candidates)

    def accept_message(self, host, data):
        """Obie fazy sprawdzają nadawcę, wersję składu i kolejność rund."""
        if self.crashed or self.stopped.is_set():
            return {"error": "Węzeł niedostępny."}
        if data["version"] != self.version:
            return {"resync": True}
        members = {nid: ip for ip, _, nid in self.ring}
        counter, initiator = data["key"]
        key = (number(counter, "Runda", 1), number(initiator, "Inicjator"))
        nodes = data["nodes"]
        if (members.get(data["sender"]) != host or data["target"] != self.id
                or not nodes or nodes[0] != initiator or len(nodes) != len(set(nodes))
                or not set(nodes).issubset(members) or data.get("leader", initiator) not in members):
            raise ValueError("Niezgodny nadawca lub lista uczestników.")
        # Przy jednoczesnych wyborach wygrywa większa para.
        if key < self.latest or (key == self.latest and self.round is None):
            return {"latest": self.latest}
        if key > self.latest:
            self.begin(key)
        self.unreachable.discard(data["sender"])
        # Inicjator mógł wrócić i rozpocząć wybory przed kolejnym PING.
        self.unreachable.discard(initiator)
        return None

    def election(self, host, data):
        """Pierwszy obieg zbiera ID kolejnych uczestników."""
        with self.lock:
            error = self.accept_message(host, data)
            if error:
                return error
            nodes = data["nodes"]
            if self.id == nodes[0]:
                self.candidates = nodes
                self.log(f"Powrót ELECTION. Kandydaci {nodes}.")
                threading.Thread(target=self.announce, args=(self.round, self.ring, nodes),
                                 daemon=True).start()
            elif self.id in nodes:
                self.log("Inicjator jest niedostępny. Ponawiam wybory.")
                self.round = None
                self.start_election()
            else:
                self.candidates = nodes + [self.id]
                self.log(f"ELECTION • dopisuję ID, lista {self.candidates}.")
                self.send(ELECTION, self.candidates)
            return {"ok": True}

    def announce(self, key, ring, nodes):
        # Kandydat mógł ulec awarii, zanim lista wróciła do inicjatora.
        endpoints = {m[2]: m for m in ring}
        for nid in sorted(nodes, reverse=True):
            if self.round != key:
                return
            if nid == self.id or self.probe(endpoints[nid]):
                break
        with self.lock:
            if self.round == key:
                self.leader = nid
                self.log(f"Najwyższe dostępne ID to {nid}. Rozsyłam COORDINATOR.")
                self.send(COORDINATOR, [self.id], nid)

    def coordinator(self, host, data):
        """Drugi obieg rozsyła wynik i kończy się u inicjatora."""
        with self.lock:
            error = self.accept_message(host, data)
            if error:
                return error
            self.leader = data["leader"]
            self.log(f"COORDINATOR • liderem jest ID {self.leader}.")
            if self.id in data["nodes"]:
                self.log("Zakończono obieg COORDINATOR.")
                self.round = self.processing = None
            else:
                self.send(COORDINATOR, data["nodes"] + [self.id], self.leader)
            return {"ok": True}

    def send(self, procedure, nodes, leader=None):
        # Wysyłka w tle pozwala od razu potwierdzić odbiór poprzednikowi.
        data = dict(key=self.round, version=self.version, nodes=nodes, sender=self.id)
        if leader is not None:
            data["leader"] = leader
        threading.Thread(target=self.forward, args=(procedure, data, self.ring), daemon=True).start()

    def forward(self, procedure, data, ring):
        name = "ELECTION" if procedure == ELECTION else "COORDINATOR"
        index = ring.index((*self.address, self.id))
        for endpoint in ring[index + 1:] + ring[:index]:
            nid = endpoint[2]
            if procedure == COORDINATOR and nid != data["nodes"][0] and nid in data["nodes"]:
                continue
            with self.lock:
                if self.round != data["key"]:
                    return
                if nid in self.unreachable:
                    self.log(f"{name} • pomijam niedostępny węzeł {nid}.")
                    continue
                self.processing = nid
            self.log(f"{name} → ID {nid}")
            try:
                reply = self.call(endpoint, procedure, dict(data, target=nid))
            except Exception as exc:
                with self.lock:
                    if self.round != data["key"]:
                        return
                    self.unreachable.add(nid)
                self.log(f"Pomijam ID {nid} ({exc}).")
                continue
            with self.lock:
                if self.round != data["key"]:
                    return
                if "latest" in reply or reply.get("resync"):
                    if "latest" in reply:
                        self.latest = tuple(reply["latest"])
                    self.round = self.processing = self.leader = None
                    self.reelect = True
                    self.log("Inna wersja listy lub nowsza runda. Ponowię wybory.")
                elif procedure == COORDINATOR and self.id != data["nodes"][0]:
                    self.round = self.processing = None
            return

        with self.lock:
            if self.round == data["key"]:
                if procedure == ELECTION:
                    self.leader = self.id
                    self.log(f"Brak dostępnych następników. Liderem zostaje ID {self.id}.")
                self.round = self.processing = None

    def snapshot(self):
        with self.lock:
            unavailable = self.unreachable | {self.id} if self.crashed else self.unreachable
            return dict(ring=self.ring, version=self.version, state=self.state, ready=self.ready,
                        leader=self.leader, crashed=self.crashed, connected=self.connected,
                        voting=self.round is not None, candidates=tuple(self.candidates),
                        unavailable=frozenset(unavailable), processing=self.processing,
                        can_elect=self.can_elect(), interval=self.interval, attempts=self.attempts)
