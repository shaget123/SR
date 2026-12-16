"""Okno startowe i panele administracji oraz wyborów."""

import math
import queue
import threading
import tkinter as tk
from datetime import datetime
from tkinter import messagebox, scrolledtext, ttk

from node import Node
from registry import Registry
from transport import local_addresses, number, parse_port, parse_seconds, lan_ipv4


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


def display_ring(canvas, snapshot, node_id):
    canvas.delete("all")
    ring = snapshot.get("ring", ())
    cx, cy = canvas.winfo_width() / 2, canvas.winfo_height() / 2
    if not ring:
        canvas.create_text(cx, cy, text="Oczekiwanie na skład pierścienia", fill="#587088")
        return
    radius = max(0, min(cx, cy) - 33) if len(ring) > 1 else 0
    size = min(24, max(12, radius * math.sin(math.pi / len(ring)) * .72)) if len(ring) > 1 else 24
    points = []
    for index, (_, _, nid) in enumerate(ring):
        angle = math.tau * index / len(ring)
        points.append((cx + radius * math.sin(angle), cy - radius * math.cos(angle), nid))
    for (x, y, _), (x2, y2, _) in zip(points, points[1:] + points[:1]):
        length = math.hypot(x2 - x, y2 - y)
        if length <= size * 2:
            continue
        dx, dy = (x2 - x) / length, (y2 - y) / length
        offset = 8 if len(ring) == 2 else 0
        canvas.create_line(x + dx * size - offset * dy, y + dy * size + offset * dx,
                           x2 - dx * (size + 2) - offset * dy, y2 - dy * (size + 2) + offset * dx,
                           width=2, arrow=tk.LAST, fill="#718ba7", arrowshape=(9, 11, 5))
    for x, y, nid in points:
        color = "#c5f3d9" if nid == node_id else "#e5ebf3"
        if nid == snapshot.get("leader"):
            color = "#ffda77"
        if nid == snapshot.get("processing"):
            color = "#8fc6ff"
        if nid in snapshot.get("unavailable", ()) or (nid == node_id and snapshot.get("crashed")):
            color = "#ffaaa5"
        canvas.create_oval(x-size, y-size, x+size, y+size, fill=color, width=3 if nid == node_id else 1,
                           outline="#176849" if nid == node_id else "#6c8095")
        canvas.create_text(x, y, text=str(nid), font=("Segoe UI", 10, "bold"), fill="#142e49")


class Application:
    def __init__(self, root):
        self.root = root
        self.root.title("SR2  •  Tanenbaum i SunRPC")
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
        columns = ["ID", "Adres IP", "Port", "Decyzja", "Dostępność", "Ostatni kontakt"]
        self.table = ttk.Treeview(manage, columns=columns, show="headings", height=6, selectmode="browse")
        for name, width in zip(columns, [65, 155, 75, 135, 120, 130]):
            self.table.heading(name, text=name)
            self.table.column(name, width=width, anchor="center")
        self.table.tag_configure("pending", background="#fff2c4")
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
        self.node_id = field(config, 0, 0, "ID węzła", 9)
        self.automatic = tk.BooleanVar()
        self.auto_switch = ttk.Checkbutton(config, variable=self.automatic,
                                           text="Automatyczne wybory", command=self.set_elections)
        self.auto_switch.grid(row=0, column=4, padx=8)
        self.inputs.append(self.node_id)
        actions = ttk.Frame(options)
        actions.pack(fill="x")
        self.start = button(actions, "Dołącz do pierścienia", self.start_service, True)
        self.stop_button = button(actions, "Opuść pierścień", self.stop)
        self.elect = button(actions, "Rozpocznij wybory", lambda: self.service.start_election())
        self.crash = button(actions, "Symuluj awarię", lambda: self.service.toggle_crash())
        self.probe = button(actions, "Testuj łączność", lambda: self.run(self.service.test_connections))
        self.status = label(options, "Węzeł jest zatrzymany.")
        self.ring_text = tk.StringVar()
        ttk.Entry(options, textvariable=self.ring_text, state="readonly").pack(fill="x", pady=2)

        view = ttk.LabelFrame(self.content, text="3. Przebieg wyborów", padding=8)
        view.pack(fill="both", expand=True)
        self.outcome = label(view, "Lider nieznany")
        self.candidates = label(view, "Kandydaci • —")
        left = ttk.Frame(view)
        left.pack(side="left", fill="y", padx=(0, 9))
        self.canvas = tk.Canvas(left, width=315, height=140, bg="white", highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Configure>", lambda _: self.draw())
        label(left, "Zielony • Ty     Żółty • lider     Szary • uczestnik", font=("Segoe UI", 9))
        label(left, "Niebieski • przekazanie     Czerwony • awaria", font=("Segoe UI", 9))
        self.build_log(view, "Komunikaty SunRPC")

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

        snapshot = self.service.snapshot() if running else {}
        joined = bool(snapshot.get("ring"))
        self.elect.config(state=active if snapshot.get("can_elect") else "disabled")
        self.crash.config(state=active if joined else "disabled",
                          text="Przywróć działanie" if snapshot.get("crashed") else "Symuluj awarię")
        self.probe.config(state=active if joined and not snapshot.get("crashed") else "disabled")
        self.stop_button.config(text="Opuść pierścień" if joined or not running else "Anuluj zgłoszenie")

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

    def start_service(self):
        try:
            card = required(self.ip, "Lokalny IPv4")
            if card not in local_addresses():
                self.refresh_ips()
                raise ValueError("Wybierz aktywny interfejs sieciowy.")
            ip = self.interfaces[card]
            timeout = seconds(self.timeout, "Timeout")
            automatic = self.automatic.get()
            if self.role == "registry":
                port = parse_port(required(self.port, "Port rejestru"))
                interval = seconds(self.interval, "Odświeżanie")
                lease = seconds(self.lease, "Ważność wpisu")
                attempts = integer(self.attempts, "Próby PING", 1)
                service = Registry((ip, port), timeout, lease, interval, attempts, automatic, self.log)
            else:
                host = lan_ipv4(required(self.registry_ip, "IP rejestru"))
                reg_port = parse_port(required(self.registry_port, "Port rejestru"))
                local = self.port.get().strip()
                port = parse_port(local) if local else 0
                if (host, reg_port) == (ip, port):
                    raise ValueError("Węzeł i rejestr na jednym adresie wymagają różnych portów.")
                nid = integer(self.node_id, "ID węzła")
                service = Node((ip, port), nid, (host, reg_port), timeout, automatic, self.log)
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
                work()
            except Exception as exc:
                self.results.put(str(exc))
            else:
                self.results.put(None)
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
            self.ring_text.set("")
            self.outcome.config(text="Lider nieznany")
            self.candidates.config(text="Kandydaci • —")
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

    def render_registry(self):
        rows, version, ready = self.service.snapshot()
        title = f"Pierścień v{version}" + ("" if ready else " • uzgadnianie")
        self.version_label.config(text=title)
        present = set(self.table.get_children())
        names = {"accepted": "Przyjęty", "pending": "Oczekuje", "rejected": "Odrzucony", "removed": "Usunięty"}
        for row in sorted(rows, key=lambda member: member.node_id):
            stamp = datetime.fromtimestamp(row.last_seen).strftime("%H:%M:%S")
            available = "Aktywny" if self.service.active(row) else "Niedostępny"
            if row.status in ("rejected", "removed"):
                available = "—"
            values = (row.node_id, row.host, row.port, names[row.status], available, stamp)
            if row.token in present:
                self.table.item(row.token, values=values, tags=(row.status,))
                present.remove(row.token)
            else:
                self.table.insert("", "end", iid=row.token, values=values, tags=(row.status,))
        for key in present:
            self.table.delete(key)
        self.selection()

    def draw(self):
        if self.role == "node":
            display_ring(self.canvas, self.last or {}, self.service.id if self.service else None)

    def render_node(self):
        s = self.service.snapshot()
        if s == self.last:
            return
        self.last = s
        if s["state"] in ("removed", "rejected"):
            self.stop()
            self.status.config(text="Usunięto z pierścienia." if s["state"] == "removed"
                               else "Odrzucono zgłoszenie. Powód podano w logu.")
            return
        nid = self.service.id
        details = f"Port węzła • {self.service.address[1]}"
        if s["interval"] is not None:
            details += f"     |     Z rejestru • odświeżanie co {s['interval']:g} s, próby PING {s['attempts']}"
        self.details.config(text=details)
        ring = s["ring"]
        if not s["connected"]:
            connection = "Rejestr offline • lista lokalna" if ring else "Próba połączenia z rejestrem"
        elif s["state"] == "pending":
            connection = "Rejestr połączony"
        elif not s["ready"]:
            connection = "Uzgadnianie składu"
        else:
            connection = "Rejestr połączony"
        state = {"joining": "Łączenie", "pending": "Czeka na akceptację", "accepted": "Przyjęty"}[s["state"]]
        if s["crashed"]:
            state = "AWARIA"
        elif s["voting"]:
            state = "Wybory w toku"
        elif ring:
            state = "Aktywny"
        self.status.config(text=f"ID {nid}   •   {state}   •   {connection}   •   skład v{s['version']}")
        self.ring_text.set("    →    ".join(f"{i} ({h}:{p})" for h, p, i in ring))
        leader = s["leader"]
        outcome = "Lider nieznany" if leader is None else f"Lider • {leader}"
        if ring:
            ids = [i for _, _, i in ring]
            index = ids.index(nid)
            role = "Koordynator" if leader == nid else "Uczestnik"
            if s["crashed"]:
                role = "Nieaktywny"
            outcome += f"     |     {role}     |     Poprzednik {ids[index-1]}     |     Następnik {ids[(index+1)%len(ids)]}"
        self.outcome.config(text=outcome)
        self.candidates.config(text="Kandydaci • " + (" → ".join(map(str, s["candidates"])) or "—"))
        self.draw()
        self.controls()

    def poll(self):
        try:
            error = self.results.get_nowait()
        except queue.Empty:
            pass
        else:
            self.busy = False
            if error:
                self.log(error)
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
