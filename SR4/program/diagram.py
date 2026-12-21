# Osoba 4 — wizualizacja pierścienia, awarii i wyniku wyborów

# Opis modułu. Rysunek przedstawia pełny skład i trasę dostępną z punktu widzenia tego węzła.
"""Pełny pierścień i trasa przez węzły dostępne z tego komputera."""

# Wczytuje moduł matematyczny z funkcjami do obliczania odległości i położeń.
import math


# Definiuje funkcję, która dla każdego ID znajdzie następnego uczestnika w podanej kolejności.
def successors(ids):
    # ids[1:] bierze elementy od drugiego, a ids[:1] dokleja pierwszy na końcu. zip() paruje obie
    # listy, więc [10, 30, 20] daje słownik {10: 30, 30: 20, 20: 10}.
    return dict(zip(ids, ids[1:] + ids[:1]))


# Definiuje rysowanie odcinka od start do end. size jest promieniem kół, kind wybiera styl, a
# both_ways oznacza dwie linie w przeciwnych kierunkach.
def draw_arrow(canvas, start, end, size, kind, both_ways):
    # Rozpakowuje parę współrzędnych środka koła, z którego wychodzi linia.
    x, y = start
    # Rozpakowuje parę współrzędnych środka koła, do którego linia prowadzi.
    x2, y2 = end
    # hypot() liczy odległość między środkami z różnic położenia w poziomie i pionie.
    length = math.hypot(x2 - x, y2 - y)
    # Sprawdza, czy w linii między środkami zmieszczą się dwa promienie kół i odcinek między nimi.
    if length <= size * 2:
        # Kończy rysowanie tej strzałki, gdy na odcinek między kołami brakuje miejsca.
        return
    # Dzieli obie różnice przez długość. dx i dy opisują kierunek w przeliczeniu na jeden piksel
    # ruchu.
    dx, dy = (x2 - x) / length, (y2 - y) / length
    # Przy połączeniu w obie strony ustala przesunięcie w bok. W pozostałych przypadkach
    # przesunięcie wynosi zero.
    offset = size / 3 if both_ways else 0
    # Przesuwa obie końcówki w poziomie, aby strzałki w przeciwnych kierunkach rozsunęły się na
    # boki.
    x, x2 = x - offset * dy, x2 - offset * dy
    # Przesuwa końcówki w pionie. Składowe -dy i dx razem dają przesunięcie prostopadłe do odcinka.
    y, y2 = y + offset * dx, y2 + offset * dx
    # Tworzy słownik z trzema zestawami ustawień wyglądu linii.
    styles = {
        # Zapisuje styl przerwanego połączenia. dash=(5, 5) oznacza 5 pikseli kreski i 5 przerwy.
        "broken": dict(fill="#a5afbe", dash=(5, 5), width=2),
        # Zapisuje styl zwykłego połączenia. arrow="last" dodaje grot na końcu linii.
        "normal": dict(fill="#526d8c", arrow="last", width=2),
        # Zapisuje styl ominięcia. Strzałka jest grubsza i ma wyraźny niebieski kolor.
        "bypass": dict(fill="#0061ed", arrow="last", width=4),
    # Zamyka słownik stylów. Dalej klucz kind wskaże jeden z tych zestawów.
    }
    # Rysuje linię skróconą o promień koła z obu stron, dzięki czemu końce wypadają przy
    # krawędziach.
    canvas.create_line(x + dx * size, y + dy * size, x2 - dx * size, y2 - dy * size,
                       # Ustawia etykietę i kształt grotu. ** rozwija wybrany słownik na argumenty,
                       # np. fill i width.
                       tags=kind, arrowshape=(9, 11, 5), **styles[kind])


# Definiuje rysowanie całego pierścienia na płótnie. snapshot to stan węzła, a node_id to ID tego
# okna.
def display_ring(canvas, snapshot, node_id):
    # Czyści płótno przed narysowaniem bieżącej wersji pierścienia.
    canvas.delete("all")
    # Pobiera ID z elementu [2] każdej trójki (IP, port, ID). get() odda pustą krotkę, jeśli brak
    # klucza "ring".
    ids = [m[2] for m in snapshot.get("ring", ())]
    # Dzieli szerokość i wysokość płótna przez dwa, aby znaleźć jego środek.
    cx, cy = canvas.winfo_width() / 2, canvas.winfo_height() / 2
    # Sprawdza, czy lista ID jest pusta.
    if not ids:
        # Wypisuje na środku płótna informację o oczekiwaniu na skład.
        canvas.create_text(cx, cy, text="Oczekiwanie na skład pierścienia", fill="#587088")
        # Kończy metodę po pokazaniu komunikatu. Kółka pojawią się, gdy przyjdzie skład.
        return

    # Pobiera zbiór ID, które ten węzeł uważa za niedostępne.
    failed = snapshot["unavailable"]
    # Buduje listę dostępnych ID w tej samej kolejności, pomijając elementy ze zbioru failed.
    active = [nid for nid in ids if nid not in failed]
    # Wyznacza pionowy promień elipsy z marginesem 30 pikseli. max(1, ...) utrzymuje dodatnią
    # wartość.
    ry = max(1, cy - 30)
    # Wyznacza poziomy promień elipsy. Zostawia margines po bokach i ogranicza rozciągnięcie
    # względem ry.
    rx = max(1, min(cx - 32, ry * 1.5))
    # Dobiera promień kół do odstępu między uczestnikami. Przy maksymalnie dwóch węzłach stosuje
    # stałe 24 piksele.
    size = min(24, max(10, ry * math.sin(math.pi / len(ids)) * .8)) if len(ids) > 2 else 24
    # Tworzy pusty słownik. Będzie w nim para współrzędnych dla każdego ID z pełnego składu.
    points = {}
    # enumerate() daje pozycję i oraz ID nid, więc pętla może wyznaczyć miejsce każdego koła.
    for i, nid in enumerate(ids):
        # math.tau to pełny obrót. Dzielimy go przez liczbę ID i mnożymy przez pozycję w kolejności.
        angle = math.tau * i / len(ids)
        # Sprawdza, czy na diagramie jest tylko jeden węzeł.
        if len(ids) == 1:
            # Ustawia jedno koło nieco na lewo od środka, pozostawiając miejsce na strzałkę do
            # siebie.
            points[nid] = (cx - size, cy)
        # Sprawdza przypadek dwóch węzłów.
        elif len(ids) == 2:
            # Ustawia pierwszy węzeł po lewej i drugi po prawej. Oba są na wysokości środka.
            points[nid] = (cx - rx if i == 0 else cx + rx, cy)
        # Przy co najmniej trzech węzłach używa położeń na elipsie.
        else:
            # Sinus i cosinus zamieniają kąt na przesunięcie poziome i pionowe względem środka
            # elipsy.
            points[nid] = (cx + rx * math.sin(angle), cy - ry * math.cos(angle))

    # Oblicza następniki w pełnym składzie, także dla niedostępnych węzłów.
    nominal = successors(ids)
    # items() zwraca pary. W każdej z nich a to ID węzła, a b to ID jego następnika w pełnym
    # składzie.
    for a, b in nominal.items():
        # Sprawdza, czy choć jeden z końców tego połączenia jest niedostępny.
        if a in failed or b in failed:
            # Rysuje takie połączenie przerywaną linią pomiędzy zapisanymi punktami.
            draw_arrow(canvas, points[a], points[b], size, "broken", len(ids) == 2)

    # Oblicza połączenia między dostępnymi węzłami i przechodzi po parach (ID, następnik).
    for a, b in successors(active).items():
        # Zachowuje zwykły styl przy tym samym następniku. Zmiana następnika daje niebieskie
        # ominięcie.
        kind = "normal" if b == nominal[a] else "bypass"
        # Sprawdza, czy jedyny dostępny węzeł ma na tej trasie samego siebie jako następnika.
        if a == b:
            # Pobiera współrzędne środka tego węzła.
            x, y = points[a]
            # Wybiera stronę pętli. Węzeł po lewej kieruje pętlę w prawo, a węzeł po prawej w lewo.
            side = 1 if x <= cx else -1
            # Wyznacza bliższe i dalsze położenie w poziomie dla punktów pętli.
            near, far = x + side * size * .8, x + side * size * 2.8
            # Podaje współrzędne pierwszych trzech punktów linii rysowanej wokół koła.
            canvas.create_line(near, y - size * .65, far, y - size, far, y + size,
                               # Dodaje ostatni punkt. smooth=True wygładza pętlę, a grot trafia na
                               # koniec.
                               near, y + size * .65, smooth=True, arrow="last", width=3,
                               # Ustawia kolor pętli, niebieski przy ominięciu innych węzłów, i
                               # przypisuje etykietę stylu.
                               fill="#0061ed" if failed else "#526d8c", tags=kind)
        # Gdy następnik jest innym węzłem, można narysować prostą strzałkę między kołami.
        else:
            # Rysuje strzałkę do następnika. Jeśli dostępne są dwa węzły, rozsuwa strzałki obok
            # siebie.
            draw_arrow(canvas, points[a], points[b], size, kind, len(active) == 2)

    # Przechodzi po wszystkich zapisanych punktach. Każdy wpis daje ID i parę współrzędnych środka.
    for nid, (x, y) in points.items():
        # Nadaje bazowy kolor. Własny węzeł ma jasnozielone wypełnienie, pozostałe jasnoszare.
        color = "#c5f3d9" if nid == node_id else "#e5ebf3"
        # Porównuje ID rysowanego koła z ID lidera w odczytanym stanie.
        if nid == snapshot["leader"]:
            # Jeśli to lider, zmienia wypełnienie na żółte.
            color = "#ffda77"
        # Sprawdza, czy to cel ostatniej zapisanej próby wysłania wiadomości w tej rundzie.
        if nid == snapshot["processing"]:
            # Podświetla odbiorcę jasnoniebieskim kolorem, który ma pierwszeństwo przed żółtym.
            color = "#8fc6ff"
        # Sprawdza na końcu dostępność koła.
        if nid in failed:
            # Wypełnia niedostępny węzeł czerwienią. Ostatnie przypisanie ma pierwszeństwo.
            color = "#ffaaa5"
        # Ustawia zieloną ramkę dla węzła tego okna i szarą dla pozostałych.
        outline = "#176849" if nid == node_id else "#6c8095"
        # Rysuje koło w obszarze rozciągającym się o size wokół środka. fill to kolor środka.
        canvas.create_oval(x-size, y-size, x+size, y+size, fill=color,
                           # Ustawia grubość i kolor ramki. Własny węzeł dostaje grubszą ramkę.
                           width=3 if nid == node_id else 1, outline=outline,
                           # Przypisuje kołu etykietę "failed" albo "available", zależnie od
                           # dostępności.
                           tags="failed" if nid in failed else "available")
        # Mierzy długość tekstu ID, żeby zmniejszyć czcionkę dla dłuższych liczb. Ogranicza rozmiar
        # do 8–15 pikseli.
        pixels = max(8, min(15, int(3 * size / len(str(nid)))))
        # Wypisuje ID na środku koła. Ujemny rozmiar czcionki w Tkinter oznacza rozmiar w pikselach.
        canvas.create_text(x, y, text=str(nid), font=("Segoe UI", -pixels, "bold"), fill="#142e49")
