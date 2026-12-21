"""Rejestr przyjmuje uczestników i rozdaje listę. Nie głosuje w wyborach."""

# Osoba 2 — serwer rejestracji, przyjmowanie węzłów i utrzymywanie składu

import json
import os
import threading
import time
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from uuid import UUID

from transport import (
    GET_ORDER, HEARTBEAT, NODE_PROGRAM, PING, REGISTER, REGISTRY_PROGRAM, UNREGISTER,
    RpcServer, call_rpc, number,
)


@dataclass
class Member:
    node_id: int
    host: str
    port: int
    token: str
    last_seen: float
    successor: int | None  # wskazany przy zgłoszeniu
    status: str = "pending"
    reason: str = ""
    applied: int = 0  # wersja listy, którą węzeł już zapisał


class Registry:
    def __init__(self, address, timeout, lease, interval, attempts, automatic, log):
        if lease <= max(timeout, interval):
            raise ValueError("Ważność wpisu musi być większa od timeoutu i okresu odświeżania.")
        self.address = address
        self.timeout = timeout
        self.lease = lease
        self.interval = interval
        self.attempts = attempts
        self.automatic = automatic
        self.open = True
        self.log = log
        self.lock = threading.RLock()
        self.rows = {}  # token sesji -> uczestnik
        self.order = []  # tokeny przyjętych węzłów w kolejności pierścienia
        self.version = 0
        folder = Path(os.getenv("LOCALAPPDATA", Path.home())) / "SR4"
        self.path = folder / f"rejestr-{address[0]}-{address[1]}.json"
        self.server = RpcServer(address, REGISTRY_PROGRAM, timeout, {
            GET_ORDER: self.get_order, REGISTER: self.register,
            HEARTBEAT: self.heartbeat, UNREGISTER: self.unregister,
        }, log)

    def start(self):
        with self.lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            if self.path.exists():
                state = json.loads(self.path.read_text(encoding="utf-8"))
                self.rows = {row["token"]: Member(**row) for row in state["members"]}
                self.order = list(self.rows)
                self.version = state["version"]
                self.open = state["open"]
            self.server.start()
            self.log(f"Rejestr działa na {self.address[0]}:{self.address[1]}.")

    def stop(self):
        with self.lock:
            self.server.stop()
            self.log("Zatrzymano rejestr. Węzły zachowują ostatnią listę.")

    def save(self, rows, order, version, opened):
        # Po restarcie odtwarzamy tylko przyjęte sesje. Podmiana pliku jest atomowa.
        members = [asdict(rows[token]) for token in order]
        state = dict(members=members, version=version, open=opened)
        temp = self.path.with_suffix(".tmp")
        temp.write_text(json.dumps(state), encoding="utf-8")
        temp.replace(self.path)
        self.rows, self.order = rows, order
        self.version, self.open = version, opened

    def set_policy(self, automatic, opened):
        with self.lock:
            if opened != self.open:
                self.save(self.rows, self.order, self.version, opened)
            self.automatic = automatic

    def active(self, member):
        return time.time() - member.last_seen < self.lease

    def expire(self):
        # Niedostępny uczestnik pozostaje w pierścieniu. Wygasają tylko inne wpisy.
        for token, member in list(self.rows.items()):
            if member.status != "accepted" and not self.active(member):
                del self.rows[token]

    def ids(self):
        return [self.rows[token].node_id for token in self.order]

    def get_order(self, host, data):
        # Przed przyjęciem wystarczą same ID. Adresy dostaną dopiero uczestnicy.
        with self.lock:
            return dict(ids=self.ids())

    def valid_successor(self, successor):
        if not self.order:
            return successor is None
        return successor in self.ids()

    def change(self, member, status, reason):
        order = self.order.copy()
        if status == "accepted":
            # W trakcie ręcznego zatwierdzania wybrany sąsiad mógł odejść.
            if not self.valid_successor(member.successor):
                status = "rejected"
                reason = "Skład się zmienił. Pobierz skład i ponów zgłoszenie."
            elif member.successor is None:
                order.append(member.token)
            else:
                index = self.ids().index(member.successor)
                # Ostatni element poprzedza pierwszy, więc zachowujemy początek listy.
                if index == 0:
                    index = len(order)
                order.insert(index, member.token)
        elif status == "removed":
            order.remove(member.token)

        updated = replace(member, status=status, reason=reason)
        if order != self.order:
            rows = {**self.rows, member.token: updated}
            self.save(rows, order, self.version + 1, self.open)
        else:
            self.rows[member.token] = updated
        self.log(f"ID {member.node_id} • {reason}")

    def decide(self, token, action):
        with self.lock:
            self.expire()
            m = self.rows.get(token)
            if m and m.status == "pending" and action == "accept":
                self.change(m, "accepted", "Operator przyjął zgłoszenie.")
            elif m and m.status == "pending" and action == "reject":
                self.change(m, "rejected", "Operator odrzucił zgłoszenie.")
            elif m and m.status == "accepted" and action == "remove":
                self.change(m, "removed", "Operator usunął węzeł.")
            else:
                raise ValueError("Zgłoszenie wygasło lub zmieniło stan.")

    def register(self, host, data):
        """Adres pochodzi z TCP. Dzwonimy pod podany port, żeby potwierdzić sesję."""
        nid = number(data["node_id"], "ID")
        port = number(data["port"], "Port", 1, 65535)
        token = UUID(data["token"]).hex
        successor = data.get("successor")
        if successor is not None:
            number(successor, "ID następnika")
        with self.lock:
            self.expire()
            if token in self.rows:  # ponowienie po utracie odpowiedzi
                return self.heartbeat(host, data)
            if not self.open:
                return self.reject("Rejestracja jest zamknięta.")
        # Nie blokujemy rejestru podczas połączenia zwrotnego.
        try:
            reply = call_rpc((host, port), NODE_PROGRAM, PING, {"verify": token},
                             self.address[0], self.timeout)
            if reply.get("id") != nid or not reply.get("verified"):
                raise ValueError("Niezgodna sesja lub ID.")
        except Exception as exc:
            return self.reject(f"Węzeł {host}:{port} nie potwierdził zgłoszenia. {exc}")

        with self.lock:
            if token in self.rows:
                return self.heartbeat(host, data)
            if not self.open or not self.server.running.is_set():
                return self.reject("Rejestracja jest zamknięta.")
            for m in self.rows.values():
                if m.status in ("pending", "accepted"):
                    if m.node_id == nid:
                        return self.reject(f"ID {nid} jest już zajęte.")
                    if (m.host, m.port) == (host, port):
                        return self.reject("Adres i port są już zajęte.")
            if not self.valid_successor(successor):
                return self.reject("Nieprawidłowy następnik. Pobierz skład i ponów zgłoszenie.")
            member = Member(nid, host, port, token, time.time(), successor)
            if self.automatic:
                self.change(member, "accepted", "Automatycznie przyjęto zgłoszenie.")
            else:
                self.rows[token] = member
                self.log(f"ID {nid} czeka na decyzję operatora.")
            return self.heartbeat(host, data)

    def reject(self, reason):
        self.log(f"Odrzucono zgłoszenie. {reason}")
        return dict(status="rejected", reason=reason)

    def session(self, host, data):
        m = self.rows.get(data["token"])
        if m and (m.host, m.node_id, m.port) == (host, data["node_id"], data["port"]):
            return m
        return None

    def heartbeat(self, host, data):
        """Jedna odpowiedź zawiera decyzję, ustawienia i aktualny skład."""
        with self.lock:
            self.expire()
            member = self.session(host, data)
            if not member:
                return dict(status="removed", reason="Brak sesji. Dołącz ponownie.")
            member.last_seen = time.time()
            reply = dict(status=member.status, reason=member.reason,
                         interval=self.interval, attempts=self.attempts)
            if member.status == "accepted":
                member.applied = data["version"]
                ring, ready = self.ring_status()
                reply.update(version=self.version, ring=ring, ready=ready)
            return reply

    def ring_status(self):
        members = [self.rows[token] for token in self.order]
        ring = [(m.host, m.port, m.node_id) for m in members]
        ready = all(m.applied == self.version for m in members if self.active(m))
        return ring, ready

    def unregister(self, host, data):
        with self.lock:
            member = self.session(host, data)
            if member and member.status == "accepted":
                self.change(member, "removed", "Opuszczono pierścień.")
            elif member and member.status == "pending":
                del self.rows[member.token]
            return {"ok": True}

    def snapshot(self):
        with self.lock:
            self.expire()
            _, ready = self.ring_status()
            rows = [self.rows[token] for token in self.order]
            rows.extend(m for m in self.rows.values() if m.status != "accepted")
            return rows, self.version, ready
