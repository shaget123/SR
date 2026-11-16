# ==============================================================================
# PROJEKT: SYSTEMY ROZPROSZONE (SR) - ZADANIE 3
# TEMAT: Wybór lidera (koordynatora) w pierścieniu w oparciu o algorytm Tanenbauma
# MECHANIZM KOMUNIKACJI: SunRPC (ONC RPC / RFC 1057)
# JĘZYK: Python 3
# INTERFEJS GRAFICZNY: Tkinter
# AUTORZY: Zespół projektowy
# ==============================================================================

import sys
import time
import socket
import json
import threading
import queue
import math
from datetime import datetime

# Biblioteki interfejsu graficznego Tkinter
import tkinter as tk
from tkinter import ttk, scrolledtext, messagebox

# Biblioteka SunRPC (zgodnie z wymogiem prowadzącego)
import sunrpc
from sunrpc.server import TCPServer
from sunrpc.client import TCPClient
from sunrpc.types import RpcStr


# ==============================================================================
# NUMERY PROCEDUR ZDALNYCH (SunRPC Procedure Numbers)
# W SunRPC każda zdalna funkcja ma swój numer procedury:
# - Procedura 1: PROC_ELECTION     -> przekazywanie komunikatu o wyborach
# - Procedura 2: PROC_COORDINATOR  -> ogłoszenie wybranego nowego lidera
# ==============================================================================
PROC_ELECTION = 1
PROC_COORDINATOR = 2


# ==============================================================================
# KLASA SERWERA SunRPC DLA WĘZŁA W PIERŚCIENIU
# ==============================================================================
class RingTCPServer(TCPServer):
    """
    Wielowątkowy serwer SunRPC oparty o protokół TCP.
    Nasłuchuje zapytań RPC od innych węzłów w pierścieniu.
    """
    def __init__(self, host: str, port: int, prog: int, vers: int, node_logic):
        # Wywołanie konstruktora bazowego z biblioteki sunrpc
        super().__init__(host, port, prog, vers)
        self.node_logic = node_logic  # Referencja do logiki węzła
        self.is_running = True

        # Rejestracja dostępnych procedur RPC
        # Gdy inny węzeł wywoła procedurę 1, uruchomi się self.rpc_handle_election
        self.add_method(PROC_ELECTION, self.rpc_handle_election)
        # Gdy inny węzeł wywoła procedurę 2, uruchomi się self.rpc_handle_coordinator
        self.add_method(PROC_COORDINATOR, self.rpc_handle_coordinator)

    def bind(self):
        """
        Bindowanie gniazda serwera TCP.
        Bindowanie do "0.0.0.0" gwarantuje, że serwer nasłuchuje na wszystkich
        fizycznych interfejsach sieciowych (Wi-Fi, Ethernet, localhost),
        dzięki czemu aplikacja bezproblemowo odbiera połączenia od innych fizycznych urządzeń w sieci LAN.
        """
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind(("0.0.0.0", self.port))

    def listen(self):
        """
        Pętla nasłuchująca na przychodzące połączenia TCP SunRPC.
        Każde połączenie jest obsługiwane w osobnym wątku, aby nie blokować serwera.
        """
        self.sock.listen(10)
        self.sock.settimeout(0.5)  # Timeout pozwala na bezpieczne zatrzymanie pętli

        while self.is_running:
            try:
                client_sock, _ = self.sock.accept()
                # Uruchomienie obsługi klienta w osobnym wątku
                t = threading.Thread(target=self._client_worker, args=(client_sock,), daemon=True)
                t.start()
            except socket.timeout:
                continue
            except OSError:
                break

    def _client_worker(self, client_sock):
        """Obsługuje pojedyncze zapytanie SunRPC i zamyka gniazdo."""
        try:
            self.handle_call(client_sock)
        finally:
            try:
                client_sock.close()
            except Exception:
                pass

    def stop(self):
        """Zatrzymanie serwera RPC."""
        self.is_running = False
        try:
            self.sock.close()
        except Exception:
            pass

    def rpc_handle_election(self, packer, unpacker):
        """
        Obsługa zdalnej procedury ELECTION (wybory).
        Odbiera komunikat w formacie SunRPC XDR (RpcStr).
        """
        # Jeśli węzeł ma symulowaną awarię, odrzuca połączenie / nie przetwarza
        if self.node_logic.is_crashed:
            RpcStr("ERROR_CRASHED").pack(packer)
            return

        # Rozpakowanie argumentu tekstowego XDR
        data_str = RpcStr().unpack(unpacker)
        data = json.loads(data_str)

        # Odesłanie potwierdzenia SunRPC SUCCESS do nadawcy
        RpcStr("OK").pack(packer)

        # Przekazanie przetwarzania algorytmu do osobnego wątku (asynchronicznie)
        threading.Thread(target=self.node_logic.on_election_received, args=(data,), daemon=True).start()

    def rpc_handle_coordinator(self, packer, unpacker):
        """
        Obsługa zdalnej procedury COORDINATOR (ogłoszenie nowego lidera).
        """
        if self.node_logic.is_crashed:
            RpcStr("ERROR_CRASHED").pack(packer)
            return

        data_str = RpcStr().unpack(unpacker)
        data = json.loads(data_str)

        # Odesłanie potwierdzenia SunRPC SUCCESS do nadawcy
        RpcStr("OK").pack(packer)

        # Przekazanie przetwarzania algorytmu do osobnego wątku
        threading.Thread(target=self.node_logic.on_coordinator_received, args=(data,), daemon=True).start()


# ==============================================================================
# KLASA LOGIKI ALGORYTMU PIERŚCIENIA TANENBAUMA
# ==============================================================================
class RingNodeLogic:
    """
    Implementacja logiczna algorytmu wyboru koordynatora w pierścieniu
    opisanego przez Andrew S. Tanenbauma (Distributed Systems).
    """
    def __init__(self, gui_callback):
        self.gui = gui_callback  # Funkcja do raportowania zdarzeń do GUI

        # Konfiguracja sieciowa
        self.host = "127.0.0.1"
        self.port = 5001
        self.prog = 20000001
        self.vers = 1
        self.timeout = 2.0

        # Parametry algorytmu
        self.node_id = 10                  # Identyfikator tego procesu
        self.ring_topology = []            # Lista węzłów w pierścieniu [(host, port, id), ...]
        self.current_leader = None         # Aktualnie znany lider
        self.is_crashed = False            # Flaga symulacji awarii węzła
        self.in_election = False           # Czy wybory są w trakcie

        # Obiekt serwera
        self.server = None
        self.server_thread = None

    def log(self, message: str):
        """Wypisuje komunikat ze stemplem czasu w konsoli GUI."""
        timestamp = datetime.now().strftime("%H:%M:%S")
        self.gui.append_log(f"[{timestamp}] {message}")

    def update_gui_status(self):
        """Wymusza odświeżenie kontrolek stanu w GUI."""
        self.gui.refresh_status_display()

    # --------------------------------------------------------------------------
    # ZARZĄDZANIE SERWEREM
    # --------------------------------------------------------------------------
    def start_node(self, host: str, port: int, prog: int, vers: int, timeout: float, node_id: int, ring_list: list):
        """Uruchamia serwer SunRPC dla tego węzła."""
        self.host = host
        self.port = port
        self.prog = prog
        self.vers = vers
        self.timeout = timeout
        self.node_id = node_id
        self.ring_topology = ring_list
        self.is_crashed = False

        self.server = RingTCPServer(self.host, self.port, self.prog, self.vers, self)
        self.server.bind()
        self.server_thread = threading.Thread(target=self.server.listen, daemon=True)
        self.server_thread.start()

        self.log(f"Serwer SunRPC został URUCHOMIONY na {self.host}:{self.port} (Program: {self.prog}, Vers: {self.vers}).")
        self.log(f"Węzeł zainicjalizowany z ID={self.node_id}. Liczba węzłów w pierścieniu: {len(self.ring_topology)}.")
        self.update_gui_status()

    def stop_node(self):
        """Zatrzymuje działanie węzła."""
        if self.server:
            self.server.stop()
            self.server = None
        self.log("Serwer SunRPC został ZATRZYMANY.")
        self.update_gui_status()

    def toggle_crash(self):
        """Włącza lub wyłącza symulację awarii węzła."""
        self.is_crashed = not self.is_crashed
        if self.is_crashed:
            self.log("⚠️ SYMULACJA AWARII: Węzeł przestał odpowiadać na zapytania w pierścieniu!")
        else:
            self.log("✅ Węzeł został PRZYWRÓCONY do sprawnego działania.")
        self.update_gui_status()

    # --------------------------------------------------------------------------
    # WYZNACZANIE NASTĘPCOW W PIERŚCIENIU (Odporność na awarie Tanenbauma)
    # --------------------------------------------------------------------------
    def get_successors(self) -> list:
        """
        Zwraca uporządkowaną listę potencjalnych następców w logicznym pierścieniu.
        Pierwszy element to bezpośredni następca. Kolejne to węzły zapasowe
        używane w przypadku awarii (zgodnie z algorytmem Tanenbauma: 'skip along the ring').
        """
        idx = -1
        for i, (h, p, nid) in enumerate(self.ring_topology):
            if nid == self.node_id:
                idx = i
                break

        if idx == -1:
            return []

        n = len(self.ring_topology)
        ordered_succs = []
        for offset in range(1, n):
            ordered_succs.append(self.ring_topology[(idx + offset) % n])
        return ordered_succs

    # --------------------------------------------------------------------------
    # WYSYŁANIE KOMUNIKATU PRZEZ SunRPC
    # --------------------------------------------------------------------------
    def send_rpc_call(self, target_host: str, target_port: int, proc_num: int, payload_data: dict) -> bool:
        """
        Wykonuje zdalne wywołanie SunRPC (TCPClient) do zadanego węzła.
        """
        # Klasa klienta z możliwością ustawienia limitu czasu połączenia (timeout)
        class CustomTCPClient(TCPClient):
            def __init__(c_self, h, p, prg, vrs, to):
                super().__init__(h, p, prg, vrs)
                c_self.to = to

            def connect(c_self):
                c_self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                c_self.sock.settimeout(c_self.to)
                c_self.sock.connect((c_self.host, c_self.port))

        client = CustomTCPClient(target_host, target_port, self.prog, self.vers, self.timeout)
        try:
            client.connect()
            # Utworzenie wywołania procedury SunRPC
            call = client.make_call(proc_num)
            # Serializacja danych do JSON i spakowanie do XDR RpcStr
            json_str = json.dumps(payload_data)
            call.pack(RpcStr(json_str))

            # Wykonanie wywołania RPC
            client.do_call(call)

            # Odebranie odpowiedzi
            resp = call.unpack(RpcStr())
            return resp == "OK"
        finally:
            try:
                client.close()
            except Exception:
                pass

    def forward_to_ring(self, proc_num: int, payload_data: dict) -> bool:
        """
        Wysyła komunikat do następcy w pierścieniu.
        Jeśli bezpośredni następca uległ awarii (brak połączenia),
        automatycznie pomija go i próbuje wysłać do kolejnego węzła w pierścieniu.
        """
        candidates = self.get_successors()
        if not candidates:
            self.log("BŁĄD: Brak zdefiniowanych innych węzłów w pierścieniu!")
            return False

        for h, p, nid in candidates:
            try:
                self.log(f"Próba wysłania SunRPC (Procedura {proc_num}) do węzła ID={nid} ({h}:{p})...")
                ok = self.send_rpc_call(h, p, proc_num, payload_data)
                if ok:
                    self.log(f"✅ Sukces: Komunikat dotarł do węzła ID={nid} ({h}:{p}).")
                    return True
                else:
                    self.log(f"⚠️ Węzeł ID={nid} odrzucił komunikat (może symulować awarię). Próbuję kolejnego...")
            except Exception as e:
                self.log(f"⚠️ Błąd połączenia z węzłem ID={nid} ({h}:{p}): {e}. Pomijam go w pierścieniu...")

        self.log("❌ BŁĄD KRYTYCZNY: Żaden z kolejnych węzłów w pierścieniu nie odpowiedział!")
        return False

    # --------------------------------------------------------------------------
    # GŁÓWNA LOGIKA ALGORYTMU WYBORU KOORDYNATORA W PIERŚCIENIU TANENBAUMA
    # --------------------------------------------------------------------------
    def start_election(self):
        """
        KROK 1: Inicjacja wyboru lidera przez ten węzeł.
        Zgodnie z Tanenbaumem: węzeł tworzy komunikat ELECTION zawierający
        listę aktywnych procesów. Na początku na liście umieszcza tylko siebie.
        """
        if self.is_crashed:
            self.log("Węzeł jest w stanie awarii - nie może rozpocząć wyborów!")
            return

        self.in_election = True
        self.update_gui_status()

        self.log("=" * 60)
        self.log(f"ROZPOCZĘTO WYBORY LIDERA (inicjator: węzeł ID={self.node_id})")
        self.log("Tworzenie komunikatu ELECTION z listą: [" + str(self.node_id) + "]")

        election_message = {
            "initiator": self.node_id,
            "nodes": [self.node_id]  # Lista kandydatów
        }

        # Wysłanie komunikatu do następcy w pierścieniu
        threading.Thread(target=self.forward_to_ring, args=(PROC_ELECTION, election_message), daemon=True).start()

    def on_election_received(self, data: dict):
        """
        KROK 2: Obsługa odebranego komunikatu ELECTION.
        """
        initiator = data.get("initiator")
        nodes_list = data.get("nodes", [])

        self.log("-" * 50)
        self.log(f"📥 Otrzymano komunikat ELECTION! Inicjator={initiator}, Dotychczasowa lista={nodes_list}")

        # SPRAWDZENIE: Czy mój identyfikator znajduje się już na liście?
        if self.node_id in nodes_list:
            # ==================================================================
            # SYTUACJA A: Komunikat obiegł cały pierścień i wrócił do inicjatora!
            # ==================================================================
            self.log(f"🎯 Komunikat ELECTION powrócił do inicjatora (ID={self.node_id})!")
            self.log(f"Pełna lista aktywnych uczestników pierścienia: {nodes_list}")

            # Wybór węzła o najwyższym identyfikatorze (Tanenbaum rule: max ID wins)
            new_leader = max(nodes_list)
            self.current_leader = new_leader
            self.in_election = False
            self.log(f"👑 WYBÓR DOKONANY! Nowym koordynatorem (liderem) zostaje węzeł o najwyższym ID = {new_leader}!")

            # Przygotowanie komunikatu COORDINATOR do rozesłania w pierścieniu
            coord_message = {
                "initiator": self.node_id,
                "leader": new_leader
            }

            self.log("Wysyłanie komunikatu COORDINATOR z informacją o nowym liderze do pierścienia...")
            self.forward_to_ring(PROC_COORDINATOR, coord_message)
            self.update_gui_status()

        else:
            # ==================================================================
            # SYTUACJA B: Komunikat krąży w pierścieniu.
            # Węzeł dopisuje swoje ID do listy i przekazuje dalej.
            # ==================================================================
            nodes_list.append(self.node_id)
            self.in_election = True
            self.log(f"➕ Dopisano własne ID ({self.node_id}) do listy kandydatów. Nowa lista: {nodes_list}")
            self.update_gui_status()

            new_message = {
                "initiator": initiator,
                "nodes": nodes_list
            }

            self.log("Przekazywanie komunikatu ELECTION do następcy w pierścieniu...")
            self.forward_to_ring(PROC_ELECTION, new_message)

    def on_coordinator_received(self, data: dict):
        """
        KROK 3: Obsługa odebranego komunikatu COORDINATOR (ogłoszenie lidera).
        """
        initiator = data.get("initiator")
        leader = data.get("leader")

        self.current_leader = leader
        self.in_election = False

        self.log("-" * 50)
        self.log(f"📢 Otrzymano komunikat COORDINATOR! Lider pierścienia: ID={leader} (ogłoszony przez węzeł {initiator}).")

        if leader == self.node_id:
            self.log("⭐ JA JESTEM NOWYM KOORDYNATOREM (LIDEREM) TEGO PIERŚCIENIA! ⭐")
        else:
            self.log(f"Uznano węzeł ID={leader} jako aktualnego koordynatora.")

        self.update_gui_status()

        # Jeśli to ten węzeł był inicjatorem wiadomości COORDINATOR, komunikat obiegł cały pierścień
        if initiator == self.node_id:
            self.log("✅ Komunikat COORDINATOR obiegł cały pierścień i powrócił do inicjatora.")
            self.log("🎉 Procedura wyboru lidera Tanenbauma została POMYŚLNIE ZAKOŃCZONA!")
            self.log("=" * 60)
        else:
            # Przekaż komunikat dalej, aby pozostali uczestnicy pierścienia dowiedzieli się o liderze
            self.log("Przekazywanie komunikatu COORDINATOR do następcy w pierścieniu...")
            self.forward_to_ring(PROC_COORDINATOR, data)


# ==============================================================================
# INTERFEJS GRAFICZNY TKINTER (Aplikacja okienkowa)
# ==============================================================================
class RingElectionApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Systemy Rozproszone - Wybór Lidera w Pierścieniu (Tanenbaum + SunRPC)")
        self.root.geometry("900x780")
        self.root.minsize(800, 700)

        # Bezpieczne wątkowo kolejki do aktualizacji GUI z wątków roboczych RPC
        self.log_queue = queue.Queue()
        self.status_queue = queue.Queue()

        # Logika węzła
        self.node = RingNodeLogic(self)

        # Budowa trzech wymaganych sekcji w GUI
        self.build_ui()

        # Uruchomienie cyklicznego odbierania komunikatów z kolejek w głównym wątku GUI
        self.check_queues()

        # Obsługa bezpiecznego zamykania okna
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

    def check_queues(self):
        """Cykliczne opróżnianie kolejek zdarzeń w wątku głównym Tkinter."""
        try:
            while not self.log_queue.empty():
                msg = self.log_queue.get_nowait()
                self.txt_logs.insert(tk.END, msg + "\n")
                self.txt_logs.see(tk.END)

            while not self.status_queue.empty():
                self.status_queue.get_nowait()
                self._update_status_ui()
        except Exception:
            pass

        # Ponowne zaplanowanie sprawdzenia za 100 ms
        self.root.after(100, self.check_queues)

    def build_ui(self):
        """
        Budowa 3 obszarów tematycznych (sekcji) zgodnie z wytycznymi projektu:
        1. Sekcja konfiguracji parametrów połączeń sieciowych (SunRPC)
        2. Sekcja konfiguracji parametrów algorytmu rozproszonego
        3. Sekcja prezentacji działania algorytmu
        """
        main_frame = ttk.Frame(self.root, padding="10")
        main_frame.pack(fill=tk.BOTH, expand=True)

        # ----------------------------------------------------------------------
        # SEKCJA 1: KONFIGURACJA POŁĄCZEŃ SIECIOWYCH (SunRPC)
        # Żadnych wartości na stałe w kodzie - wszystkie parametry w polach Entry!
        # ----------------------------------------------------------------------
        sec1 = ttk.LabelFrame(main_frame, text=" 1. Konfiguracja połączeń sieciowych (SunRPC) ", padding="10")
        sec1.pack(fill=tk.X, padx=5, pady=5)

        # Wiersz 1: IP lokalne, przycisk wykrywania i Port
        ttk.Label(sec1, text="Lokalny adres IP:").grid(row=0, column=0, sticky=tk.W, padx=5, pady=3)
        self.entry_ip = ttk.Entry(sec1, width=15)
        self.entry_ip.grid(row=0, column=1, sticky=tk.W, padx=5, pady=3)

        self.btn_detect_ip = ttk.Button(sec1, text="🌐 Wykryj IP w LAN", command=self.on_detect_ip_clicked)
        self.btn_detect_ip.grid(row=0, column=2, sticky=tk.W, padx=3, pady=3)

        ttk.Label(sec1, text="Port SunRPC:").grid(row=0, column=3, sticky=tk.W, padx=5, pady=3)
        self.entry_port = ttk.Entry(sec1, width=8)
        self.entry_port.grid(row=0, column=4, sticky=tk.W, padx=5, pady=3)

        ttk.Label(sec1, text="Protokół:").grid(row=0, column=5, sticky=tk.W, padx=5, pady=3)
        self.entry_proto = ttk.Entry(sec1, width=6)
        self.entry_proto.insert(0, "TCP")
        self.entry_proto.grid(row=0, column=6, sticky=tk.W, padx=5, pady=3)

        # Wiersz 2: Program ID, Version, Timeout
        ttk.Label(sec1, text="Numer programu (Prog ID):").grid(row=1, column=0, sticky=tk.W, padx=5, pady=3)
        self.entry_prog = ttk.Entry(sec1, width=15)
        self.entry_prog.grid(row=1, column=1, sticky=tk.W, padx=5, pady=3)

        ttk.Label(sec1, text="Wersja programu (Vers):").grid(row=1, column=2, columnspan=2, sticky=tk.E, padx=5, pady=3)
        self.entry_vers = ttk.Entry(sec1, width=8)
        self.entry_vers.grid(row=1, column=4, sticky=tk.W, padx=5, pady=3)

        ttk.Label(sec1, text="Timeout [s]:").grid(row=1, column=5, sticky=tk.W, padx=5, pady=3)
        self.entry_timeout = ttk.Entry(sec1, width=6)
        self.entry_timeout.grid(row=1, column=6, sticky=tk.W, padx=5, pady=3)

        # ----------------------------------------------------------------------
        # SEKCJA 2: KONFIGURACJA ALGORYTMU ROZPROSZONEGO (Pierścień Tanenbauma)
        # ----------------------------------------------------------------------
        sec2 = ttk.LabelFrame(main_frame, text=" 2. Konfiguracja algorytmu rozproszonego (Pierścień Tanenbauma) ", padding="10")
        sec2.pack(fill=tk.X, padx=5, pady=5)

        # ID węzła
        ttk.Label(sec2, text="Identyfikator tego węzła (Node ID):").grid(row=0, column=0, sticky=tk.W, padx=5, pady=3)
        self.entry_node_id = ttk.Entry(sec2, width=12)
        self.entry_node_id.grid(row=0, column=1, sticky=tk.W, padx=5, pady=3)

        # Przyciski szybkiego wypełnienia pól (ułatwienie testowania na zajęciach)
        quick_frame = ttk.Frame(sec2)
        quick_frame.grid(row=0, column=2, columnspan=2, sticky=tk.E, padx=5, pady=3)
        ttk.Label(quick_frame, text="Szybkie szablony testowe:").pack(side=tk.LEFT, padx=3)
        ttk.Button(quick_frame, text="Węzeł 1", width=8, command=lambda: self.apply_preset(1)).pack(side=tk.LEFT, padx=2)
        ttk.Button(quick_frame, text="Węzeł 2", width=8, command=lambda: self.apply_preset(2)).pack(side=tk.LEFT, padx=2)
        ttk.Button(quick_frame, text="Węzeł 3", width=8, command=lambda: self.apply_preset(3)).pack(side=tk.LEFT, padx=2)

        # Topologia pierścienia (lista węzłów w formacie IP:PORT:ID)
        ttk.Label(sec2, text="Węzły w pierścieniu (kolejność obrotu: IP:PORT:ID):").grid(row=1, column=0, sticky=tk.W, padx=5, pady=3)
        self.entry_ring = ttk.Entry(sec2, width=70)
        self.entry_ring.grid(row=1, column=1, columnspan=3, sticky=tk.W + tk.E, padx=5, pady=3)

        # Przyciski sterujące serwerem i algorytmem
        btn_frame = ttk.Frame(sec2)
        btn_frame.grid(row=2, column=0, columnspan=4, sticky=tk.W + tk.E, pady=8)

        self.btn_start = tk.Button(btn_frame, text="▶ Uruchom Serwer Węzła", bg="#d4edda", fg="#155724", font=("Arial", 9, "bold"), command=self.on_start_clicked)
        self.btn_start.pack(side=tk.LEFT, padx=4)

        self.btn_stop = tk.Button(btn_frame, text="⏹ Zatrzymaj Serwer", bg="#f8d7da", fg="#721c24", state=tk.DISABLED, command=self.on_stop_clicked)
        self.btn_stop.pack(side=tk.LEFT, padx=4)

        self.btn_elect = tk.Button(btn_frame, text="🗳 Rozpocznij Wybory Lidera", bg="#cce5ff", fg="#004085", font=("Arial", 9, "bold"), state=tk.DISABLED, command=self.on_elect_clicked)
        self.btn_elect.pack(side=tk.LEFT, padx=12)

        self.btn_crash = tk.Button(btn_frame, text="⚡ Symuluj Awarię", bg="#fff3cd", fg="#856404", state=tk.DISABLED, command=self.on_crash_clicked)
        self.btn_crash.pack(side=tk.LEFT, padx=4)

        self.btn_test_net = tk.Button(btn_frame, text="🔍 Testuj Łączność w LAN", bg="#e8f4fd", fg="#0d6efd", font=("Arial", 9), command=self.on_test_net_clicked)
        self.btn_test_net.pack(side=tk.RIGHT, padx=4)

        # ----------------------------------------------------------------------
        # SEKCJA 3: PREZENTACJA DZIAŁANIA ALGORYTMU
        # Prezentacja stanu, ról, lidera oraz szczegółowy log ze stemplem czasu
        # ----------------------------------------------------------------------
        sec3 = ttk.LabelFrame(main_frame, text=" 3. Prezentacja działania algorytmu ", padding="10")
        sec3.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        # Panel wizualnego statusu węzła
        status_panel = ttk.Frame(sec3, padding="5")
        status_panel.pack(fill=tk.X, pady=2)

        ttk.Label(status_panel, text="Stan węzła:", font=("Arial", 10, "bold")).grid(row=0, column=0, padx=5, sticky=tk.W)
        self.lbl_status = tk.Label(status_panel, text="ZATRZYMANY", bg="#6c757d", fg="white", font=("Arial", 10, "bold"), padx=10, pady=2)
        self.lbl_status.grid(row=0, column=1, padx=5, sticky=tk.W)

        ttk.Label(status_panel, text="Rola w pierścieniu:", font=("Arial", 10, "bold")).grid(row=0, column=2, padx=10, sticky=tk.W)
        self.lbl_role = tk.Label(status_panel, text="Brak", bg="#e2e3e5", fg="#383d41", font=("Arial", 10), padx=8, pady=2)
        self.lbl_role.grid(row=0, column=3, padx=5, sticky=tk.W)

        ttk.Label(status_panel, text="Wybrany Koordynator (Lider):", font=("Arial", 10, "bold")).grid(row=0, column=4, padx=10, sticky=tk.W)
        self.lbl_leader = tk.Label(status_panel, text="Nieznany", bg="#ffeeba", fg="#856404", font=("Arial", 10, "bold"), padx=10, pady=2)
        self.lbl_leader.grid(row=0, column=5, padx=5, sticky=tk.W)

        # Podział na lewy panel (Wizualizacja graficzna pierścienia) i prawy panel (Logi)
        content_frame = ttk.Frame(sec3)
        content_frame.pack(fill=tk.BOTH, expand=True, pady=5)

        # Lewy panel: Graficzna wizualizacja logicznego pierścienia na Canvas
        vis_frame = ttk.LabelFrame(content_frame, text=" Wizualizacja pierścienia ", padding="5")
        vis_frame.pack(side=tk.LEFT, fill=tk.Y, padx=(0, 8))

        self.canvas = tk.Canvas(vis_frame, width=240, height=240, bg="#ffffff", highlightthickness=1, highlightbackground="#cccccc")
        self.canvas.pack(fill=tk.BOTH, expand=True)

        legend_frame = ttk.Frame(vis_frame)
        legend_frame.pack(fill=tk.X, pady=(4, 0))
        ttk.Label(legend_frame, text="Legenda:\n🟢 Twój węzeł   👑 Koordynator (Lider)\n🔴 Awaria węzła   ⚪ Inny węzeł", font=("Arial", 8), justify=tk.CENTER).pack(anchor=tk.CENTER)

        # Prawy panel: Konsola logów ze znacznikiem czasu
        log_frame = ttk.Frame(content_frame)
        log_frame.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True)

        log_header = ttk.Frame(log_frame)
        log_header.pack(fill=tk.X, pady=(0, 2))
        ttk.Label(log_header, text="Kroki wykonania algorytmu (stempel czasowy, komunikaty RPC):", font=("Arial", 9, "italic")).pack(side=tk.LEFT)
        ttk.Button(log_header, text="Wyczyść logi", command=self.clear_logs).pack(side=tk.RIGHT)

        self.txt_logs = scrolledtext.ScrolledText(log_frame, wrap=tk.WORD, height=16, font=("Consolas", 9), bg="#1e1e1e", fg="#d4d4d4", insertbackground="white")
        self.txt_logs.pack(fill=tk.BOTH, expand=True)

        # Rysowanie początkowego stanu pierścienia
        self.draw_ring_canvas()

    # --------------------------------------------------------------------------
    # METODY INTERFEJSU
    # --------------------------------------------------------------------------
    def detect_lan_ip(self) -> str:
        """Pobiera lokalny adres IP w sieci LAN (Wi-Fi lub Ethernet)."""
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            # Użycie gniazda UDP do określenia właściwego interfejsu sieciowego
            s.connect(("8.8.8.8", 80))
            ip = s.getsockname()[0]
        except Exception:
            try:
                ip = socket.gethostbyname(socket.gethostname())
            except Exception:
                ip = "127.0.0.1"
        finally:
            s.close()
        return ip

    def on_detect_ip_clicked(self):
        """Obsługa przycisku wykrywania własnego adresu IP w sieci LAN."""
        my_ip = self.detect_lan_ip()
        self.entry_ip.delete(0, tk.END)
        self.entry_ip.insert(0, my_ip)
        self.append_log(f"Wykryto lokalny adres IP tego urządzenia: {my_ip}")

    def apply_preset(self, node_num: int):
        """Pomocnicze wypełnienie pól szablonem testowym (wszystko w polach Entry)."""
        self.entry_ip.delete(0, tk.END)
        self.entry_ip.insert(0, "127.0.0.1")

        self.entry_port.delete(0, tk.END)
        self.entry_port.insert(0, str(5000 + node_num))

        self.entry_prog.delete(0, tk.END)
        self.entry_prog.insert(0, "20000001")

        self.entry_vers.delete(0, tk.END)
        self.entry_vers.insert(0, "1")

        self.entry_timeout.delete(0, tk.END)
        self.entry_timeout.insert(0, "2.0")

        self.entry_node_id.delete(0, tk.END)
        self.entry_node_id.insert(0, str(node_num * 10))

        # Topologia pierścienia z 3 węzłami
        self.entry_ring.delete(0, tk.END)
        self.entry_ring.insert(0, "127.0.0.1:5001:10, 127.0.0.1:5002:20, 127.0.0.1:5003:30")

        # Odświeżenie rysunku pierścienia
        self.draw_ring_canvas()

    def draw_ring_canvas(self):
        """Rysuje graficzną reprezentację logicznego pierścienia na Canvas."""
        if not hasattr(self, 'canvas'):
            return

        self.canvas.delete("all")

        # Pobranie węzłów z logiki lub z pola tekstowego
        ring = self.node.ring_topology
        if not ring:
            raw = self.entry_ring.get().strip() if hasattr(self, 'entry_ring') else ""
            ring = []
            for item in raw.split(","):
                parts = item.strip().split(":")
                if len(parts) == 3:
                    try:
                        ring.append((parts[0].strip(), int(parts[1].strip()), int(parts[2].strip())))
                    except ValueError:
                        pass

        if not ring:
            self.canvas.create_text(120, 120, text="Brak danych\no pierścieniu\n(Wybierz szablon)", font=("Arial", 9), fill="#888888", justify=tk.CENTER)
            return

        n = len(ring)
        cx, cy, R = 120, 120, 75
        pts = []

        for i, (h, p, nid) in enumerate(ring):
            angle = 2 * math.pi * i / n - math.pi / 2
            x = cx + R * math.cos(angle)
            y = cy + R * math.sin(angle)
            pts.append((x, y, nid))

        # Rysowanie strzałek obiegu w pierścieniu
        for i in range(n):
            x1, y1, _ = pts[i]
            x2, y2, _ = pts[(i + 1) % n]
            self.canvas.create_line(x1, y1, x2, y2, arrow=tk.LAST, width=2, fill="#b0bec5", arrowshape=(8, 10, 3))

        # Rysowanie węzłów
        curr_id = None
        try:
            curr_id = int(self.entry_node_id.get().strip())
        except Exception:
            curr_id = self.node.node_id

        for x, y, nid in pts:
            is_me = (nid == curr_id)
            is_leader = (self.node.current_leader == nid)
            is_crashed = is_me and self.node.is_crashed

            if is_crashed:
                fill_color = "#ff8787"
                outline_color = "#c92a2a"
                label = f"ID: {nid}\nAWARIA"
            elif is_leader:
                fill_color = "#ffd43b"
                outline_color = "#f59f00"
                label = f"👑 ID: {nid}\nLIDER"
            elif is_me:
                fill_color = "#8ce99a"
                outline_color = "#2b8a3e"
                label = f"ID: {nid}\n(TY)"
            else:
                fill_color = "#f1f3f5"
                outline_color = "#adb5bd"
                label = f"ID: {nid}"

            r = 25
            outline_width = 3 if is_me else 1.5
            self.canvas.create_oval(x - r, y - r, x + r, y + r, fill=fill_color, outline=outline_color, width=outline_width)
            self.canvas.create_text(x, y, text=label, font=("Arial", 8, "bold"), justify=tk.CENTER)

    def append_log(self, text: str):
        """Dodanie wpisu do kolejki logów (bezpieczne z dowolnego wątku)."""
        self.log_queue.put(text)

    def clear_logs(self):
        """Czyszczenie konsoli logów."""
        self.txt_logs.delete("1.0", tk.END)

    def refresh_status_display(self):
        """Żądanie aktualizacji etykiet stanu w GUI (bezpieczne z dowolnego wątku)."""
        self.status_queue.put(True)

    def _update_status_ui(self):
        """Faktyczna aktualizacja kontrolek w głównym wątku GUI."""
        # Stan węzła
        if self.node.server is None:
            self.lbl_status.config(text="ZATRZYMANY", bg="#6c757d", fg="white")
            self.lbl_role.config(text="Brak", bg="#e2e3e5", fg="#383d41")
        elif self.node.is_crashed:
            self.lbl_status.config(text="AWARIA (CRASH)", bg="#dc3545", fg="white")
            self.lbl_role.config(text="Nieaktywny", bg="#f8d7da", fg="#721c24")
        elif self.node.in_election:
            self.lbl_status.config(text="WYBORY W TOKU", bg="#fd7e14", fg="white")
            self.lbl_role.config(text="Kandydat / Inicjator", bg="#ffe8d6", fg="#d9480f")
        else:
            self.lbl_status.config(text="AKTYWNY", bg="#28a745", fg="white")
            if self.node.current_leader == self.node.node_id:
                self.lbl_role.config(text="👑 KOORDYNATOR (LIDER)", bg="#d4edda", fg="#155724")
            else:
                self.lbl_role.config(text="Zwykły proces", bg="#d1ecf1", fg="#0c5460")

        # Wybrany lider
        if self.node.current_leader is not None:
            self.lbl_leader.config(text=f"Węzeł ID: {self.node.current_leader}", bg="#d4edda", fg="#155724")
        else:
            self.lbl_leader.config(text="Brak (wybierz lidera)", bg="#ffeeba", fg="#856404")

        # Przełączanie przycisku awarii
        if self.node.is_crashed:
            self.btn_crash.config(text="🔄 Przywróć Działanie", bg="#d4edda", fg="#155724")
        else:
            self.btn_crash.config(text="⚡ Symuluj Awarię", bg="#fff3cd", fg="#856404")

        # Aktualizacja rysunku pierścienia
        self.draw_ring_canvas()

    def on_start_clicked(self):
        """Obsługa kliknięcia przycisku Uruchom Węzeł."""
        try:
            ip = self.entry_ip.get().strip()
            port = int(self.entry_port.get().strip())
            prog = int(self.entry_prog.get().strip())
            vers = int(self.entry_vers.get().strip())
            timeout = float(self.entry_timeout.get().strip())
            node_id = int(self.entry_node_id.get().strip())

            raw_ring = self.entry_ring.get().strip()
            if not raw_ring:
                messagebox.showerror("Błąd", "Podaj listę węzłów w pierścieniu!")
                return

            ring_list = []
            for item in raw_ring.split(","):
                parts = item.strip().split(":")
                if len(parts) == 3:
                    h, p, nid = parts[0].strip(), int(parts[1].strip()), int(parts[2].strip())
                    ring_list.append((h, p, nid))

            if not any(nid == node_id for _, _, nid in ring_list):
                messagebox.showwarning("Uwaga", f"Ten węzeł (ID={node_id}) nie znajduje się na podanej liście pierścienia!")

            self.node.start_node(ip, port, prog, vers, timeout, node_id, ring_list)

            # Aktualizacja stanu przycisków
            self.btn_start.config(state=tk.DISABLED)
            self.btn_stop.config(state=tk.NORMAL)
            self.btn_elect.config(state=tk.NORMAL)
            self.btn_crash.config(state=tk.NORMAL)

        except Exception as e:
            messagebox.showerror("Błąd uruchamiania", f"Nie udało się uruchomić serwera SunRPC:\n{e}")

    def on_stop_clicked(self):
        """Obsługa kliknięcia Zatrzymaj Serwer."""
        self.node.stop_node()
        self.btn_start.config(state=tk.NORMAL)
        self.btn_stop.config(state=tk.DISABLED)
        self.btn_elect.config(state=tk.DISABLED)
        self.btn_crash.config(state=tk.DISABLED)

    def on_elect_clicked(self):
        """Obsługa kliknięcia Rozpocznij Wybory."""
        self.node.start_election()

    def on_crash_clicked(self):
        """Obsługa symulacji awarii węzła."""
        self.node.toggle_crash()

    def on_test_net_clicked(self):
        """Sprawdza łączność sieciową TCP ze wszystkimi węzłami zdefiniowanymi w pierścieniu."""
        raw_ring = self.entry_ring.get().strip()
        if not raw_ring:
            messagebox.showwarning("Uwaga", "Wpisz najpierw listę węzłów w pierścieniu!")
            return

        ring_list = []
        for item in raw_ring.split(","):
            parts = item.strip().split(":")
            if len(parts) == 3:
                try:
                    ring_list.append((parts[0].strip(), int(parts[1].strip()), int(parts[2].strip())))
                except ValueError:
                    pass

        if not ring_list:
            messagebox.showerror("Błąd", "Niepoprawny format listy węzłów (wymagane IP:PORT:ID)!")
            return

        def _probe_worker():
            self.append_log("=" * 60)
            self.append_log("🔍 ROZPOCZĘTO TEST ŁĄCZNOŚCI SIECIOWEJ W LAN...")
            my_node_id = None
            try:
                my_node_id = int(self.entry_node_id.get().strip())
            except Exception:
                pass

            for h, p, nid in ring_list:
                if nid == my_node_id:
                    self.append_log(f"ℹ️ Węzeł ID={nid} ({h}:{p}) -> Ten komputer (węzeł lokalny).")
                    continue

                self.append_log(f"Badanie połączenia z węzłem ID={nid} pod adresem {h}:{p}...")
                s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                s.settimeout(2.0)
                try:
                    s.connect((h, p))
                    self.append_log(f"✅ SUKCES: Węzeł ID={nid} ({h}:{p}) jest OSIĄGALNY, a serwer RPC działa!")
                except ConnectionRefusedError:
                    self.append_log(f"⚠️ UWAGA: Maszyna {h} odpowiada, ale serwer na porcie {p} nie jest włączony (kliknij 'Uruchom Serwer Węzła' na drugim laptopie).")
                except socket.timeout:
                    self.append_log(f"❌ BŁĄD: Timeout połączenia z {h}:{p}! Sprawdź czy oba laptopy są w tym samym Wi-Fi (np. hotspot) i czy Zapora Windows nie blokuje portu {p}.")
                except Exception as err:
                    self.append_log(f"❌ BŁĄD połączenia z {h}:{p}: {err}")
                finally:
                    try:
                        s.close()
                    except Exception:
                        pass
            self.append_log("=" * 60)

        threading.Thread(target=_probe_worker, daemon=True).start()

    def on_close(self):
        """Bezpieczne zamknięcie aplikacji i zwolnienie gniazd sieciowych."""
        try:
            self.node.stop_node()
        except Exception:
            pass
        self.root.destroy()


# ==============================================================================
# PUNKT STARTOWY PROGRAMU
# ==============================================================================
if __name__ == "__main__":
    # Inicjalizacja głównego okna aplikacji Tkinter
    root = tk.Tk()
    app = RingElectionApp(root)

    # Opcjonalny argument wiersza poleceń: np. python main.py 1 / 2 / 3
    if len(sys.argv) > 1:
        arg = sys.argv[1].strip()
        if arg in ("1", "2", "3"):
            node_idx = int(arg)
            app.apply_preset(node_idx)
            # Rozmieszczenie okien obok siebie na ekranie
            x_offset = 30 + (node_idx - 1) * 380
            root.geometry(f"920x800+{x_offset}+50")

    root.mainloop()
