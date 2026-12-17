"""Pełny pierścień i trasa przez węzły dostępne z tego komputera."""

import math


def successors(ids):
    return dict(zip(ids, ids[1:] + ids[:1]))


def draw_arrow(canvas, start, end, size, kind, both_ways):
    x, y = start
    x2, y2 = end
    length = math.hypot(x2 - x, y2 - y)
    if length <= size * 2:
        return
    dx, dy = (x2 - x) / length, (y2 - y) / length
    # Przy dwóch węzłach strzałki biegną obok siebie w przeciwnych kierunkach.
    offset = size / 3 if both_ways else 0
    x, x2 = x - offset * dy, x2 - offset * dy
    y, y2 = y + offset * dx, y2 + offset * dx
    styles = {
        "broken": dict(fill="#a5afbe", dash=(5, 5), width=2),
        "normal": dict(fill="#526d8c", arrow="last", width=2),
        "bypass": dict(fill="#0061ed", arrow="last", width=4),
    }
    canvas.create_line(x + dx * size, y + dy * size, x2 - dx * size, y2 - dy * size,
                       tags=kind, arrowshape=(9, 11, 5), **styles[kind])


def display_ring(canvas, snapshot, node_id):
    canvas.delete("all")
    ids = [m[2] for m in snapshot.get("ring", ())]
    cx, cy = canvas.winfo_width() / 2, canvas.winfo_height() / 2
    if not ids:
        canvas.create_text(cx, cy, text="Oczekiwanie na skład pierścienia", fill="#587088")
        return

    # Położenia wynikają zawsze z całej listy. Awaria nie przesuwa żadnego koła.
    failed = snapshot["unavailable"]
    active = [nid for nid in ids if nid not in failed]
    ry = max(1, cy - 30)
    rx = max(1, min(cx - 32, ry * 1.5))
    size = min(24, max(10, ry * math.sin(math.pi / len(ids)) * .8)) if len(ids) > 2 else 24
    points = {}
    for i, nid in enumerate(ids):
        angle = math.tau * i / len(ids)
        if len(ids) == 1:
            points[nid] = (cx - size, cy)
        elif len(ids) == 2:
            points[nid] = (cx - rx if i == 0 else cx + rx, cy)
        else:
            points[nid] = (cx + rx * math.sin(angle), cy - ry * math.cos(angle))

    nominal = successors(ids)
    for a, b in nominal.items():
        if a in failed or b in failed:
            draw_arrow(canvas, points[a], points[b], size, "broken", len(ids) == 2)
    for a, b in successors(active).items():
        kind = "normal" if b == nominal[a] else "bypass"
        if a == b:
            # Jedyny osiągalny uczestnik zamyka obieg u siebie.
            x, y = points[a]
            side = 1 if x <= cx else -1
            near, far = x + side * size * .8, x + side * size * 2.8
            canvas.create_line(near, y - size * .65, far, y - size, far, y + size,
                               near, y + size * .65, smooth=True, arrow="last", width=3,
                               fill="#0061ed" if failed else "#526d8c", tags=kind)
        else:
            draw_arrow(canvas, points[a], points[b], size, kind, len(active) == 2)

    for nid, (x, y) in points.items():
        color = "#c5f3d9" if nid == node_id else "#e5ebf3"
        if nid == snapshot["leader"]:
            color = "#ffda77"
        if nid == snapshot["processing"]:
            color = "#8fc6ff"
        if nid in failed:
            color = "#ffaaa5"
        outline = "#176849" if nid == node_id else "#6c8095"
        canvas.create_oval(x-size, y-size, x+size, y+size, fill=color,
                           width=3 if nid == node_id else 1, outline=outline,
                           tags="failed" if nid in failed else "available")
        pixels = max(8, min(15, int(3 * size / len(str(nid)))))
        canvas.create_text(x, y, text=str(nid), font=("Segoe UI", -pixels, "bold"), fill="#142e49")
