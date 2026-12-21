"""Okno startowe i panele administracji oraz wyborów."""

# Osoba 1 — interfejs graficzny, formularze i wspólne kontrolki

import queue
import threading
import tkinter as tk
from datetime import datetime
from tkinter import messagebox, scrolledtext, ttk

from diagram import display_ring, successors
from node import Node
from registry import Registry
from transport import GET_ORDER, REGISTRY_PROGRAM, call_rpc, local_addresses, number, parse_port, parse_seconds, lan_ipv4


def field(parent, row, column, label, width=11, choices=None):
    ttk.Label(parent, text=label).grid(row=row, column=column, sticky="w", padx=5, pady=4)
    if choices is not None:
        entry = ttk.Combobox(parent, width=width, values=choices, state="readonly")
        if len(choices) == 1:
            entry.current(0)
    else:
        entry = ttk.Entry(parent, width=width)
    entry.grid(row=row, column=column + 1, sticky="ew", padx=(0, 10), pady=4)
    return entry


def button(parent, text, command, primary=False):
    style = "Primary.TButton" if primary else "TButton"
    control = ttk.Button(parent, text=text, style=style, command=command)
    control.pack(side="left", padx=(0, 6), pady=3)
    return control


def section(parent, title):
    frame = ttk.LabelFrame(parent, text=title, padding=(9, 5))
    frame.pack(fill="x", pady=(0, 8))
    return frame


def label(parent, text, **options):
    item = ttk.Label(parent, text=text, **options)
    item.pack(anchor="w", pady=3)
    return item


def required(entry, name):
    text = entry.get().strip()
    if not text:
        raise ValueError(f"Uzupełnij pole „{name}”.")
    return text


def integer(entry, name, minimum=0):
    text = required(entry, name)
    if not text.isdecimal():
        raise ValueError(f"Pole „{name}” wymaga liczby całkowitej.")
    return number(int(text), name, minimum)


def seconds(entry, name):
    try:
        return parse_seconds(required(entry, name).replace(",", "."))
    except ValueError:
        raise ValueError(f"Pole „{name}” wymaga dodatniej liczby sekund.") from None


class Application:
    def __init__(self, root):
        self.root = root
        self.root.title("SR4  •  Tanenbaum i SunRPC")
        self.root.configure(bg="#f2f5f9")
        style = ttk.Style(root)
        style.theme_use("clam")
        style.configure(".", font=("Segoe UI", 10), background="#f2f5f9", foreground="#172f47")
        style.configure("TLabelframe", bordercolor="#c5d2df")
        style.configure("TLabelframe.Label", font=("Segoe UI", 10, "bold"))
        style.configure("Title.TLabel", font=("Segoe UI", 15, "bold"))
        style.configure("TButton", padding=(9, 5))
        style.configure("Primary.TButton", foreground="white", background="#145ea1")
        style.map("Primary.TButton", background=[("disabled", "#d0dae5"), ("active", "#0c4c87")],
                  foreground=[("disabled", "#647a8b")])
        self.logs = queue.Queue()
        self.results = queue.Queue()
        self.service = None
        self.busy = False
        self.closing = False
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        self.menu()
        self.poll()

    def clear(self):
        for widget in self.root.winfo_children():
            widget.destroy()
        self.content = ttk.Frame(self.root, padding=14)
        self.content.pack(fill="both", expand=True)
        self.output = None
        self.last = None

    def menu(self):
        self.clear()
        self.role = None
        self.root.minsize(480, 290)
        self.root.geometry("560x325")
        label(self.content, "Wybór lidera w pierścieniu", style="Title.TLabel")
        label(self.content, "Algorytm Tanenbauma  •  SunRPC przez TCP w sieci LAN")
        for role, name, desc in (
            ("registry", "Uruchom serwer rejestracji", "Zatwierdzaj zgłoszenia i zarządzaj składem pierścienia."),
            ("node", "Uruchom węzeł pierścienia", "Dołącz do grupy, przeprowadź wybory i sprawdź wynik."),
        ):
            ttk.Button(self.content, text=name, command=lambda r=role: self.open_panel(r),
                       style="Primary.TButton").pack(fill="x", pady=(12, 0))
            label(self.content, desc)
        ttk.Button(self.content, text="Wyjście", command=self.close).pack(anchor="e", pady=5)

    def open_panel(self, role):
        self.clear()
        self.role = role
        self.inputs = []
        self.root.minsize(980, 690)
        self.root.geometry("1050x715")
        title = ttk.Frame(self.content)
        title.pack(fill="x", pady=(0, 7))
        self.back = ttk.Button(title, text="Wróć do menu", command=self.menu)
        self.back.pack(side="right")
        name = "Serwer rejestracji" if role == "registry" else "Węzeł pierścienia"
        label(title, name, style="Title.TLabel")
        network = section(self.content, "1. Połączenia SunRPC przez TCP")
        self.interfaces = local_addresses()
        self.ip = field(network, 0, 0, "Lokalny IPv4", 30, list(self.interfaces))
        self.refresh_button = ttk.Button(network, text="Odśwież adresy", command=self.refresh_ips)
        self.refresh_button.grid(row=1, column=0, sticky="w", padx=5)
        self.inputs.append(self.refresh_button)
        self.port = field(network, 0, 2, "Port rejestru" if role == "registry" else "Port węzła", 8)
        self.timeout = field(network, 0, 4, "Timeout [s]", 8)
        self.inputs.extend([self.ip, self.port, self.timeout])
        if role == "registry":
            self.build_registry(network)
        else:
            self.build_node(network)
        if not self.interfaces:
            self.log("Połącz się z siecią LAN i kliknij „Odśwież adresy”.")
        self.controls()

    def build_registry(self, network):
        self.interval = field(network, 1, 2, "Odświeżanie [s]", 8)
        self.lease = field(network, 1, 4, "Ważność wpisu [s]", 8)
        self.attempts = field(network, 1, 6, "Próby PING", 6)
        self.inputs.extend([self.interval, self.lease, self.attempts])
        bar = ttk.Frame(network)
        bar.grid(row=2, column=0, columnspan=8, sticky="w")
        self.start = button(bar, "Uruchom rejestr", self.start_service, True)
        self.stop_button = button(bar, "Zatrzymaj rejestr", self.stop)
        self.status = ttk.Label(bar, text="Zatrzymany")
        self.status.pack(side="left", padx=8)

        manage = section(self.content, "2. Uczestnicy pierścienia")
        policy = ttk.Frame(manage)
        policy.pack(fill="x")
        self.automatic = tk.BooleanVar()
        self.opened = tk.BooleanVar(value=True)
        self.auto_switch = ttk.Checkbutton(policy, text="Automatycznie przyjmuj poprawne zgłoszenia",
                                           variable=self.automatic, command=self.set_policy)
        self.auto_switch.pack(side="left", padx=(0, 20))
        self.open_switch = ttk.Checkbutton(policy, text="Rejestracja otwarta",
                                           variable=self.opened, command=self.set_policy)
        self.open_switch.pack(side="left")
        self.version_label = ttk.Label(policy)
        self.version_label.pack(side="right")
        self.policy_label = label(manage, "")
        columns = ["ID", "Następnik", "Adres IP", "Port", "Decyzja", "Dostępność", "Ostatni kontakt"]
        self.table = ttk.Treeview(manage, columns=columns, show="headings", height=6, selectmode="browse")
        for name, width in zip(columns, [95, 95, 140, 70, 110, 125, 120]):
            self.table.heading(name, text=name)
            self.table.column(name, width=width, anchor="center")
        self.table.tag_configure("pending", background="#fff2c4")
        self.table.tag_configure("offline", background="#ffe4e0", foreground="#842823")
        self.table.tag_configure("removed", foreground="#a63430")
        self.table.tag_configure("rejected", foreground="#a63430")
        table_bar = ttk.Scrollbar(manage, command=self.table.yview)
        self.table.configure(yscrollcommand=table_bar.set)
        table_bar.pack(side="right", fill="y")
        self.table.pack(fill="x", pady=3)
        self.table.bind("<<TreeviewSelect>>", lambda _: self.selection())
        actions = ttk.Frame(manage)
        actions.pack(fill="x")
        self.decisions = {}
        for key, name in (("accept", "Akceptuj"), ("reject", "Odrzuć"), ("remove", "Usuń z pierścienia")):
            self.decisions[key] = button(actions, name, lambda k=key: self.decide(k), key == "accept")
        self.build_log(self.content, "3. Historia rejestracji")
        self.set_policy()

    def build_node(self, network):
        self.registry_ip = field(network, 1, 2, "IP rejestru", 17)
        self.registry_port = field(network, 1, 4, "Port rejestru", 8)
        self.inputs.extend([self.registry_ip, self.registry_port])
        self.details = ttk.Label(network, text="Pusty port węzła oznacza automatyczny przydział przez system.")
        self.details.grid(row=2, column=0, columnspan=6, sticky="w", padx=5, pady=4)
        options = section(self.content, "2. Ustawienia i sterowanie pierścieniem")
        config = ttk.Frame(options)
        config.pack(fill="x")
        self.node_id = field(config, 0, 0, "ID węzła", 11)
        self.fetch = ttk.Button(config, text="Pobierz skład", command=self.fetch_order)
        self.fetch.grid(row=0, column=2, padx=5)
        self.successor = field(config, 0, 3, "ID następnika", 11, [])
        self.previous = ttk.Label(config, text="Poprzednik • —", width=25)
        self.previous.grid(row=0, column=5, sticky="w")
        self.successor.bind("<<ComboboxSelected>>", lambda _: self.preview())
        self.order_source = None
        self.order = []
        self.automatic = tk.BooleanVar()
        self.auto_switch = ttk.Checkbutton(config, variable=self.automatic,
                                           text="Automatyczne wybory", command=self.set_elections)
        self.auto_switch.grid(row=0, column=6, padx=4)
        self.inputs.extend([self.node_id, self.fetch])
        actions = ttk.Frame(options)
        actions.pack(fill="x")
        self.start = button(actions, "Dołącz do pierścienia", self.start_service, True)
        self.stop_button = button(actions, "Opuść pierścień", self.stop)
        self.elect = button(actions, "Rozpocznij wybory", lambda: self.service.start_election())
        self.crash = button(actions, "Symuluj awarię", lambda: self.service.toggle_crash())
        self.probe = button(actions, "Testuj łączność", lambda: self.run(self.service.test_connections))
        self.status = label(options, "Wpisz dane rejestru i kliknij „Pobierz skład”.")
        self.ring_text = tk.StringVar()
        ttk.Entry(options, textvariable=self.ring_text, state="readonly").pack(fill="x", pady=2)

        view = ttk.LabelFrame(self.content, text="3. Przebieg wyborów", padding=8)
        view.pack(fill="both", expand=True)
        self.outcome = label(view, "Lider nieznany")
        self.route = tk.StringVar()
        ttk.Entry(view, textvariable=self.route, state="readonly").pack(fill="x", pady=(0, 5))
        left = ttk.Frame(view)
        left.pack(side="left", fill="y", padx=(0, 9))
        self.canvas = tk.Canvas(left, width=315, height=140, bg="white", highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Configure>", lambda _: self.draw())
        label(left, "Zielona ramka • Ty     Żółty • lider     Czerwony • awaria", font=("Segoe UI", 9))
        label(left, "Linia przerywana • przerwa     Niebieska strzałka • ominięcie", font=("Segoe UI", 9))
        right = ttk.Frame(view)
        right.pack(fill="both", expand=True)
        self.build_log(right, "Komunikaty SunRPC")

    def build_log(self, parent, title):
        box = ttk.LabelFrame(parent, text=title, padding=6)
        box.pack(fill="both", expand=True)
        self.output = scrolledtext.ScrolledText(box, wrap="word", height=5, width=40, state="disabled",
                                               bg="#152639", fg="#edf4fa", font=("Consolas", 10), relief="flat")
        self.output.pack(fill="both", expand=True)
        ttk.Button(box, text="Wyczyść logi", command=self.clear_logs).pack(anchor="e", pady=(4, 0))

    def clear_logs(self):
        self.output.config(state="normal")
        self.output.delete("1.0", "end")
        self.output.config(state="disabled")

    def log(self, text):
        self.logs.put(f"[{datetime.now():%H:%M:%S}] {text}\n")

    def refresh_ips(self):
        previous = self.ip.get()
        self.interfaces = local_addresses()
        self.ip.configure(values=list(self.interfaces))
        self.ip.set(previous if previous in self.interfaces else "")
        if len(self.interfaces) == 1:
            self.ip.current(0)
        if not self.interfaces:
            self.log("Brak aktywnego adresu IPv4. Połącz się z siecią LAN i odśwież adresy.")

    def controls(self):
        running = self.service is not None
        enabled = "normal" if not running and not self.busy else "disabled"
        for widget in self.inputs:
            widget.config(state=enabled)
        if enabled == "normal":
            self.ip.config(state="readonly")
        self.start.config(state=enabled)
        self.back.config(state=enabled)
        active = "normal" if running and not self.busy else "disabled"
        self.stop_button.config(state=active)
        if self.role == "registry":
            self.selection()
            self.open_switch.config(state=active)
            self.auto_switch.config(state="disabled" if self.busy else "normal")
            return

        can_choose = enabled == "normal" and self.order
        self.successor.config(state="readonly" if can_choose else "disabled")
        snapshot = self.service.snapshot() if running else {}
        joined = bool(snapshot.get("ring"))
        self.elect.config(state=active if snapshot.get("can_elect") else "disabled")
        self.crash.config(state=active if joined else "disabled",
                          text="Przywróć działanie" if snapshot.get("crashed") else "Symuluj awarię")
        self.probe.config(state=active if joined and not snapshot.get("crashed") else "disabled")
        self.stop_button.config(text="Opuść pierścień" if joined or not running else "Anuluj zgłoszenie")

    # Osoba 2 — obsługa zgłoszeń i pobieranie składu z rejestru

    def selection(self):
        choice = self.table.selection()
        tags = self.table.item(choice[0], "tags") if choice else ()
        for key, widget in self.decisions.items():
            state = "accepted" if key == "remove" else "pending"
            allow = state in tags and self.service is not None and not self.busy
            widget.config(state="normal" if allow else "disabled")

    def set_policy(self):
        if self.service:
            try:
                self.service.set_policy(self.automatic.get(), self.opened.get())
            except OSError as exc:
                self.opened.set(self.service.open)
                self.automatic.set(self.service.automatic)
                messagebox.showerror("Nie udało się zapisać zasad", str(exc))
        if not self.opened.get():
            text = "Nowe zgłoszenia będą odrzucane. Możesz rozpatrzyć zgłoszenia już oczekujące."
        elif self.automatic.get():
            text = "Tryb automatyczny • zgłoszenia oczekujące sprzed zmiany wymagają decyzji."
        else:
            text = "Tryb ręczny • wybierz oczekujący węzeł i kliknij Akceptuj lub Odrzuć."
        self.policy_label.config(text=text)

    def set_elections(self):
        if self.service:
            self.service.automatic = self.automatic.get()

    def decide(self, action):
        selected = self.table.selection()
        if not selected or not self.service:
            return
        try:
            self.service.decide(selected[0], action)
            self.render_registry()
        except (ValueError, OSError) as exc:
            messagebox.showerror("Zmiana składu", str(exc))

    def network_config(self):
        card = required(self.ip, "Lokalny IPv4")
        if card not in local_addresses():
            self.refresh_ips()
            raise ValueError("Wybierz aktywny interfejs sieciowy.")
        ip = self.interfaces[card]
        timeout = seconds(self.timeout, "Timeout")
        if self.role == "registry":
            address = (ip, parse_port(required(self.port, "Port rejestru")))
        else:
            host = lan_ipv4(required(self.registry_ip, "IP rejestru"))
            address = (host, parse_port(required(self.registry_port, "Port rejestru")))
        return ip, timeout, address

    def fetch_order(self):
        try:
            ip, timeout, address = self.network_config()
        except ValueError as exc:
            messagebox.showerror("Pobieranie składu", str(exc))
            return
        self.reset_order()
        self.status.config(text="Pobieranie składu z rejestru…")

        def fetch():
            reply = call_rpc(address, REGISTRY_PROGRAM, GET_ORDER, {}, ip, timeout)
            return address, reply["ids"]

        self.run(fetch)

    def reset_order(self):
        self.order = []
        self.order_source = None
        self.successor.set("")
        self.successor.config(values=[])
        self.ring_text.set("")
        self.previous.config(text="Poprzednik • —")

    def show_order(self, address, ids):
        self.order = ids
        self.order_source = address
        if ids:
            self.ring_text.set("Skład   •   " + " → ".join(map(str, ids + ids[:1])))
        self.successor.config(values=ids)
        if not ids:
            self.status.config(text="Pierścień jest pusty. Pierwszy węzeł dołącza bez wskazywania następnika.")
        elif len(ids) == 1:
            self.successor.current(0)
            self.preview()
        else:
            self.status.config(text="Wybierz ID następnika. Twój węzeł znajdzie się bezpośrednio przed nim.")

    def preview(self):
        index = self.successor.current()
        if index >= 0:
            previous = self.order[index - 1]
            self.previous.config(text=f"Poprzednik • {previous}")
            self.status.config(text=f"Proponowane miejsce w pierścieniu   •   {previous} → Ty → {self.order[index]}")

    # Osoba 1 — uruchamianie i zatrzymywanie usług z okna

    def start_service(self):
        try:
            ip, timeout, address = self.network_config()
            automatic = self.automatic.get()
            if self.role == "registry":
                port = address[1]
                interval = seconds(self.interval, "Odświeżanie")
                lease = seconds(self.lease, "Ważność wpisu")
                attempts = integer(self.attempts, "Próby PING", 1)
                service = Registry(address, timeout, lease, interval, attempts, automatic, self.log)
            else:
                if self.order_source != address:
                    raise ValueError("Najpierw kliknij „Pobierz skład” dla tego rejestru.")
                successor = integer(self.successor, "ID następnika") if self.order else None
                local = self.port.get().strip()
                port = parse_port(local) if local else 0
                if address == (ip, port):
                    raise ValueError("Węzeł i rejestr na jednym adresie wymagają różnych portów.")
                nid = integer(self.node_id, "ID węzła")
                service = Node((ip, port), nid, address, timeout, automatic, self.log, successor)
            service.start()
        except Exception as exc:
            messagebox.showerror("Nie udało się uruchomić", str(exc))
            return

        self.service = service
        self.last = None
        if self.role == "registry":
            self.opened.set(service.open)
            self.set_policy()
            self.status.config(text=f"Aktywny • {ip}:{port}")
        self.controls()

    def run(self, work):
        self.busy = True
        self.controls()

        def worker():
            try:
                self.results.put((work(), None))
            except Exception as exc:
                self.results.put((None, str(exc)))
        threading.Thread(target=worker, daemon=True).start()

    def stop(self):
        service = self.service
        self.service = None
        self.last = None
        if self.role == "registry":
            self.table.delete(*self.table.get_children())
            self.version_label.config(text="")
        else:
            self.details.config(text="Pusty port węzła oznacza automatyczny przydział przez system.")
            self.reset_order()
            self.route.set("")
            self.outcome.config(text="Lider nieznany")
            self.draw()
        self.status.config(text="Zatrzymano.")
        self.run(service.stop)

    def close(self):
        self.closing = True
        if not self.busy:
            if self.service:
                self.stop()
            else:
                self.root.destroy()

    # Osoba 2 — widok zgłoszeń i aktualnego składu po stronie rejestru

    def render_registry(self):
        rows, version, ready = self.service.snapshot()
        title = f"Pierścień v{version}" + ("" if ready else " • uzgadnianie")
        self.version_label.config(text=title)
        present = set(self.table.get_children())
        names = {"accepted": "Przyjęty", "pending": "Oczekuje", "rejected": "Odrzucony", "removed": "Usunięty"}
        links = successors([m.node_id for m in rows if m.status == "accepted"])
        for index, row in enumerate(rows):
            stamp = datetime.fromtimestamp(row.last_seen).strftime("%H:%M:%S")
            offline = row.status == "accepted" and not self.service.active(row)
            available = "Niedostępny" if offline else "Aktywny"
            if row.status in ("rejected", "removed"):
                available = "—"
            successor = links[row.node_id] if row.status == "accepted" else row.successor
            values = (row.node_id, successor if successor is not None else "—", row.host,
                      row.port, names[row.status], available, stamp)
            tags = (row.status, "offline") if offline else (row.status,)
            if row.token in present:
                self.table.item(row.token, values=values, tags=tags)
                self.table.move(row.token, "", index)
                present.remove(row.token)
            else:
                self.table.insert("", index, iid=row.token, values=values, tags=tags)
        for key in present:
            self.table.delete(key)
        self.selection()

    # Osoba 4 — widok wyborów i pierścienia po stronie węzła

    # Definiuje metodę rysowania w klasie Application. self oznacza bieżące okno.
    def draw(self):
        # == porównuje tryb okna z tekstem "node". Kodu pod if używa okno węzła.
        if self.role == "node":
            # Przekazuje do diagramu płótno, ostatni stan lub pusty słownik oraz ID węzła, jeśli
            # usługa już działa.
            display_ring(self.canvas, self.last or {}, self.service.id if self.service else None)

    # Definiuje metodę, która odświeża napisy i diagram w oknie węzła.
    def render_node(self):
        # Wywołuje snapshot() na węźle i przypisuje słownik z aktualnym stanem do zmiennej s.
        s = self.service.snapshot()
        # Porównuje cały nowy słownik s z poprzednim odczytem zapamiętanym w self.last.
        if s == self.last:
            # return kończy to wywołanie metody. Przy identycznym stanie można pominąć odświeżanie.
            return
        # Zapamiętuje nowy odczyt. draw() wykorzysta go do rysowania, a następne odświeżenie do
        # porównania.
        self.last = s
        # s["state"] odczytuje stan ze słownika. in sprawdza, czy stan należy do podanej pary
        # wartości.
        if s["state"] in ("removed", "rejected"):
            # Gdy rejestr usunął węzeł lub odrzucił zgłoszenie, wywołuje obsługę zatrzymania węzła w
            # oknie.
            self.stop()
            # config(text=...) zmienia etykietę statusu. if w środku wybiera komunikat o usunięciu.
            self.status.config(text="Usunięto z pierścienia." if s["state"] == "removed"
                               # else wybiera tekst o odrzuconym zgłoszeniu, bo zewnętrzny if
                               # dopuszcza dwa stany.
                               else "Odrzucono zgłoszenie. Powód podano w logu.")
            # Kończy odświeżanie po ustawieniu komunikatu.
            return
        # Pobiera ID tego węzła z obiektu self.service i zapisuje je w nid.
        nid = self.service.id
        # Tworzy napis z portem. W adresie (IP, port) indeks [1] oznacza drugi element, czyli port.
        details = f"Port węzła • {self.service.address[1]}"
        # is not None sprawdza, czy węzeł otrzymał z rejestru czas między cyklami kontroli.
        if s["interval"] is not None:
            # += dopisuje czas i próg prób PING do napisu. :g pokazuje np. 2 zamiast 2.0.
            details += f"     |     Z rejestru • odświeżanie co {s['interval']:g} s, próby PING {s['attempts']}"
        # Wstawia gotowy napis do etykiety szczegółów w oknie.
        self.details.config(text=details)
        # Wyciąga z odczytu pełny pierścień. Każdy element ma postać (IP, port, ID).
        ring = s["ring"]
        # not odwraca prawdę i fałsz. Ten blok działa przy braku połączenia z rejestrem.
        if not s["connected"]:
            # Jeśli ring zawiera wpisy, program pokazuje, że korzysta z lokalnej listy. Pusta lista
            # oznacza próbę połączenia.
            connection = "Rejestr offline • lista lokalna" if ring else "Próba połączenia z rejestrem"
        # elif sprawdza następny przypadek. Tutaj rejestr odpowiada, a zgłoszenie czeka na decyzję.
        elif s["state"] == "pending":
            # Pokazuje połączenie z rejestrem podczas oczekiwania na przyjęcie.
            connection = "Rejestr połączony"
        # Sprawdza, czy aktywni uczestnicy nadal uzgadniają aktualną wersję składu.
        elif not s["ready"]:
            # Ustawia tekst wyświetlany w trakcie uzgadniania składu.
            connection = "Uzgadnianie składu"
        # else obsługuje przypadek połączonego rejestru i gotowego składu.
        else:
            # Ustawia zwykły komunikat o działającym połączeniu.
            connection = "Rejestr połączony"
        # Tworzy słownik tłumaczeń. [s["state"]] pobiera polską nazwę aktualnego stanu.
        state = {"joining": "Łączenie", "pending": "Czeka na akceptację", "accepted": "Przyjęty"}[s["state"]]
        # Sprawdza, czy w tym oknie zasymulowano awarię węzła.
        if s["crashed"]:
            # Podmienia opis stanu na napis o awarii.
            state = "AWARIA"
            # Podmienia też tekst o kontakcie, który w czasie symulacji jest wstrzymany.
            connection = "Kontakt wstrzymany"
        # Jeśli węzeł działa, sprawdza kolejno, czy bierze udział w wyborach.
        elif s["voting"]:
            # Ustawia stan „Wybory w toku” na czas aktywnej rundy.
            state = "Wybory w toku"
        # Gdy poprzednie warunki nie zaszły, sprawdza, czy węzeł zna już skład.
        elif ring:
            # Przy działającym węźle ze znanym składem wyświetla „Aktywny”.
            state = "Aktywny"
        # f przed napisem pozwala wstawić wartości z klamerek. Etykieta pokazuje ID, stan,
        # połączenie i wersję składu.
        self.status.config(text=f"ID {nid}   •   {state}   •   {connection}   •   skład v{s['version']}")
        # Rozpakowuje każdy wpis na IP (h), port (p) i ID (i). join() łączy gotowe napisy
        # strzałkami.
        self.ring_text.set("Skład   •   " + "    →    ".join(f"{i} ({h}:{p})" for h, p, i in ring))
        # Pobiera ze słownika ID lidera ustalone przez algorytm wyborczy.
        leader = s["leader"]
        # Wybiera napis „Lider nieznany” dla None albo wstawia ID znanego lidera do napisu.
        outcome = "Lider nieznany" if leader is None else f"Lider • {leader}"
        # Sprawdza, czy zapamiętane ID lidera znajduje się wśród niedostępnych węzłów.
        if leader in s["unavailable"]:
            # Dopisuje brak odpowiedzi, gdy lider wciąż jest zapamiętany, ale kontakt z nim się nie
            # udaje.
            outcome += " (brak odpowiedzi)"
        # Oblicza sąsiadów i trasę, jeśli pełna lista pierścienia zawiera jakiekolwiek wpisy.
        if ring:
            # Zachowuje samo ID z każdego wpisu w oryginalnej kolejności. Podkreślenia oznaczają
            # pomijane IP i port.
            ids = [i for _, _, i in ring]
            # index() podaje pozycję własnego ID na liście, licząc od zera.
            index = ids.index(nid)
            # Wstawia poprzednie ID do etykiety. Przy indeksie 0 wyrażenie ids[-1] wskazuje ostatni
            # element.
            self.previous.config(text=f"Poprzednik • {ids[index-1]}")
            # Pokazuje następne ID. % to reszta z dzielenia, więc po ostatniej pozycji wraca do
            # indeksu 0.
            self.successor.set(ids[(index + 1) % len(ids)])
            # Buduje w tej samej kolejności listę ID, które odpowiadają według tego węzła.
            active = [i for i in ids if i not in s["unavailable"]]
            # active[:1] daje listę z pierwszym ID, jeśli istnieje. map(str, ...) zamienia ID na
            # tekst i join() spina je strzałkami.
            path = " → ".join(map(str, active + active[:1]))
            # Wstawia tekst dostępnej trasy. path or "—" daje kreskę, gdy path jest pustym napisem.
            self.route.set("Trasa przez dostępne węzły   •   " + (path or "—"))
            # Sprawdza, czy to lokalny węzeł jest w stanie symulowanej awarii.
            if s["crashed"]:
                # Podmienia podsumowanie, bo podczas awarii lokalny węzeł wstrzymuje kontrolę innych
                # uczestników.
                outcome = "Awaria tego węzła   •   podgląd pozostałych uczestników jest wstrzymany"
            # Tutaj trafia działający lokalny węzeł. Można pokazać jego miejsce na trasie.
            else:
                # Szuka własnego ID na liście dostępnych uczestników, aby ustalić sąsiadów na tej
                # trasie.
                index = active.index(nid)
                # Jeśli własne ID jest ID lidera, wyświetla rolę koordynatora. W innym przypadku
                # jest uczestnikiem.
                role = "Koordynator" if leader == nid else "Uczestnik"
                # Dopisuje do podsumowania rolę i poprzednika na trasie po pominięciu awarii.
                outcome += (f"     |     {role}     |     Na trasie   •   poprzednik {active[index-1]}"
                            # Drugi f-string dołącza następnika. % zamyka dostępną trasę na jej
                            # pierwszym elemencie.
                            f"     •   następnik {active[(index+1) % len(active)]}")
        # Ustawia w oknie gotowy napis z wynikiem i rolą węzła albo komunikatem o awarii.
        self.outcome.config(text=outcome)
        # Wywołuje draw(), które przekaże zapamiętany stan do diagramu.
        self.draw()
        # Odświeża dostępność przycisków, np. „Rozpocznij wybory”.
        self.controls()

    # Osoba 1 — cykliczne odświeżanie okna, odbieranie wyników i logi

    def poll(self):
        try:
            result, error = self.results.get_nowait()
        except queue.Empty:
            pass
        else:
            self.busy = False
            if error:
                self.log(error)
                if self.role == "node" and not self.service:
                    self.status.config(text="Sprawdź dane rejestru i połączenie. Szczegóły w logu.")
            elif result is not None:
                self.show_order(*result)
            if self.closing:
                self.close()
                if not self.busy:
                    return
            self.controls()
        if self.service:
            if self.role == "registry":
                self.render_registry()
            else:
                self.render_node()
        lines = []
        while not self.logs.empty():
            lines.append(self.logs.get_nowait())
        if self.output and lines:
            self.output.config(state="normal")
            self.output.insert("end", "".join(lines))
            self.output.see("end")
            self.output.config(state="disabled")
        self.root.after(120, self.poll)


if __name__ == "__main__":
    root = tk.Tk()
    app = Application(root)
    root.mainloop()
