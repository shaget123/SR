"""Wspólny transport obu programów SunRPC. Dane JSON są pakowane jako XDR RpcStr."""

# Osoba 3 — komunikacja sieciowa, adresy i obsługa SunRPC przez TCP

import ipaddress
import json
import math
import socket
import threading
from functools import partial

import psutil
from sunrpc.client import TCPClient
from sunrpc.server import TCPServer
from sunrpc.types import RpcStr


# Definicja interfejsu SunRPC. Obie strony używają tych samych numerów.
NODE_PROGRAM = 0x20000001
REGISTRY_PROGRAM = 0x20000002
PROGRAM_VERSION = 1  # wersja obu usług, niezależna od wersji składu pierścienia

# Numery procedur w obrębie każdej z usług
ELECTION, COORDINATOR, PING = 1, 2, 3
REGISTER, HEARTBEAT, UNREGISTER, GET_ORDER = 1, 2, 3, 4


def lan_ipv4(text):
    try:
        ip = ipaddress.IPv4Address(text)
    except ipaddress.AddressValueError:
        raise ValueError("Wpisz adres IPv4 wyświetlony w oknie rejestru.") from None
    if ip.is_loopback or ip.is_unspecified or ip.is_multicast or ip.is_reserved:
        raise ValueError("Wybierz adres IPv4 karty sieciowej używanej w laboratorium.")
    return str(ip)


def local_addresses():
    """Powiąż aktywne adresy IPv4 z nazwami interfejsów wyświetlanymi w GUI."""
    stats = psutil.net_if_stats()
    choices = {}
    for name, entries in psutil.net_if_addrs().items():
        if name not in stats or not stats[name].isup:
            continue
        for entry in entries:
            if entry.family != socket.AF_INET:
                continue
            try:
                ip = lan_ipv4(entry.address)
            except ValueError:
                continue
            choices[f"{ip}  •  {name}"] = ip
    return choices


def number(value, name, minimum=0, maximum=0xFFFFFFFF):
    if type(value) is not int or not minimum <= value <= maximum:
        raise ValueError(f"{name} musi być liczbą z zakresu {minimum}–{maximum}.")
    return value


def parse_port(text):
    if not text.isdecimal() or not 1 <= int(text) <= 65535:
        raise ValueError("Port musi mieścić się w zakresie 1–65535.")
    return int(text)


def parse_seconds(text):
    seconds = float(text)
    if not math.isfinite(seconds) or not 0 < seconds <= threading.TIMEOUT_MAX:
        raise ValueError("Czas w sekundach musi być dodatnią, skończoną liczbą.")
    return seconds


def call_rpc(address, program, procedure, data, source, timeout):
    """Jedno połączenie TCP, jedno wywołanie SunRPC i jedna odpowiedź."""
    host, port = address
    client = TCPClient(host, port, program, PROGRAM_VERSION)
    with socket.socket() as sock:
        sock.settimeout(timeout)
        sock.bind((source, 0))  # wyjście przez kartę wybraną w oknie
        sock.connect(address)
        client.sock = sock
        call = client.make_call(procedure)
        call.pack(RpcStr(json.dumps(data)))
        client.do_call(call)
        result = json.loads(call.unpack(RpcStr()))
    if "error" in result:
        raise ValueError(result["error"])
    return result


class RpcServer(TCPServer):
    def __init__(self, address, program, timeout, methods, log):
        host, port = address
        super().__init__(lan_ipv4(host), port, program, PROGRAM_VERSION)
        self.timeout = timeout
        self.log = log
        self.peer = threading.local()
        self.running = threading.Event()
        for procedure, handler in methods.items():
            self.add_method(procedure, partial(self.dispatch, handler))

    def dispatch(self, handler, packer, unpacker):
        try:
            request = json.loads(RpcStr().unpack(unpacker))
            if not isinstance(request, dict):
                raise ValueError("Oczekiwano obiektu JSON.")
            result = handler(self.peer.ip, request)
        except (ValueError, KeyError, TypeError, OverflowError, EOFError) as exc:
            result = {"error": f"Błędne dane zgłoszenia ({exc})."}
        except Exception as exc:
            self.log(f"Błąd obsługi SunRPC: {exc}")
            result = {"error": "Błąd serwera SunRPC."}
        RpcStr(json.dumps(result)).pack(packer)

    def start(self):
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
                self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            else:
                self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.sock.bind((self.host, self.port))
            self.port = self.sock.getsockname()[1]  # także gdy port przydzielił system
            self.sock.listen()
            self.sock.settimeout(self.timeout)
        except OSError:
            self.sock.close()
            raise

        self.running.set()
        threading.Thread(target=self.listen, daemon=True).start()

    def listen(self):
        while self.running.is_set():
            try:
                connection, _ = self.sock.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            threading.Thread(target=self.handle_connection, args=(connection,), daemon=True).start()

    def handle_connection(self, connection):
        with connection:
            try:
                self.peer.ip = connection.getpeername()[0]
                connection.settimeout(self.timeout)
                if self.running.is_set():
                    self.handle_call(connection)
            except (OSError, EOFError):
                pass

    def stop(self):
        self.running.clear()
        self.sock.close()
