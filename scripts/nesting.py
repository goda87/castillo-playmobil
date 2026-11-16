"""Geometría 2D del corte: transformaciones, compensación del kerf y del juego,
texto de trazo, nesting y escritura de los SVG.

Sin FreeCAD: lo usan el despiece (despiece_2d.py, para los números de pieza)
y el corte (cortar.py, que desplaza los contornos, coloca las piezas en los
tableros y escribe los SVG).
"""

import math

import comun

# --- Transformaciones 2D -------------------------------------------------------


class T2:
    """Transformación rígida 2D: p' = R p + t."""

    def __init__(self, r=((1, 0), (0, 1)), t=(0, 0)):
        self.r, self.t = r, t

    def __call__(self, p):
        (a, b), (c, d) = self.r
        return (a * p[0] + b * p[1] + self.t[0], c * p[0] + d * p[1] + self.t[1])

    def compose(self, otra):
        """self ∘ otra."""
        (a, b), (c, d) = self.r
        (e, f), (g, h) = otra.r
        r = ((a * e + b * g, a * f + b * h), (c * e + d * g, c * f + d * h))
        return T2(r, self(otra.t))

    def inversa(self):
        (a, b), (c, d) = self.r
        r = ((a, c), (b, d))           # rígida: la inversa del giro es su traspuesta
        return T2(r, (-(a * self.t[0] + c * self.t[1]), -(b * self.t[0] + d * self.t[1])))

    def matriz4(self):
        (a, b), (c, d) = self.r
        return [[a, b, 0, self.t[0]], [c, d, 0, self.t[1]], [0, 0, 1, 0], [0, 0, 0, 1]]

    def lista(self):
        """[[a, b, tx], [c, d, ty]] (para JSON)."""
        (a, b), (c, d) = self.r
        return [[a, b, self.t[0]], [c, d, self.t[1]]]

    @staticmethod
    def de_lista(m):
        return T2(((m[0][0], m[0][1]), (m[1][0], m[1][1])), (m[0][2], m[1][2]))


def rotacion(grados):
    c, s = math.cos(math.radians(grados)), math.sin(math.radians(grados))
    return T2(((round(c, 12), -round(s, 12)), (round(s, 12), round(c, 12))))


def traslacion(dx, dy):
    return T2(t=(dx, dy))


# --- Texto de trazo (números de pieza) -------------------------------------------
# Celda 0.6 × 1, avance 0.9. Las letras que se parecen a una cifra (S/5, B/8,
# O/0, I/1, Z/2, G/6) llevan las esquinas achaflanadas o remates para no confundirlas.

GLIFOS = {
    "0": [[(0, 0), (0.6, 0), (0.6, 1), (0, 1), (0, 0)], [(0, 0), (0.6, 1)]],
    "1": [[(0.15, 0.8), (0.35, 1), (0.35, 0)], [(0.1, 0), (0.6, 0)]],
    "2": [[(0, 1), (0.6, 1), (0.6, 0.5), (0, 0.5), (0, 0), (0.6, 0)]],
    "3": [[(0, 1), (0.6, 1), (0.6, 0), (0, 0)], [(0.1, 0.5), (0.6, 0.5)]],
    "4": [[(0, 1), (0, 0.5), (0.6, 0.5)], [(0.6, 1), (0.6, 0)]],
    "5": [[(0.6, 1), (0, 1), (0, 0.5), (0.6, 0.5), (0.6, 0), (0, 0)]],
    "6": [[(0.6, 1), (0, 1), (0, 0), (0.6, 0), (0.6, 0.5), (0, 0.5)]],
    "7": [[(0, 1), (0.6, 1), (0.2, 0)]],
    "8": [[(0, 0), (0.6, 0), (0.6, 1), (0, 1), (0, 0)], [(0, 0.5), (0.6, 0.5)]],
    "9": [[(0.6, 0.5), (0, 0.5), (0, 1), (0.6, 1), (0.6, 0), (0, 0)]],
    "A": [[(0, 0), (0, 0.7), (0.3, 1), (0.6, 0.7), (0.6, 0)], [(0, 0.45), (0.6, 0.45)]],
    "B": [[(0, 0), (0, 1), (0.45, 1), (0.6, 0.85), (0.6, 0.65), (0.45, 0.5), (0, 0.5)],
          [(0.45, 0.5), (0.6, 0.35), (0.6, 0.15), (0.45, 0), (0, 0)]],
    "C": [[(0.6, 1), (0.15, 1), (0, 0.85), (0, 0.15), (0.15, 0), (0.6, 0)]],
    "D": [[(0, 0), (0, 1), (0.4, 1), (0.6, 0.8), (0.6, 0.2), (0.4, 0), (0, 0)]],
    "E": [[(0.6, 1), (0, 1), (0, 0), (0.6, 0)], [(0, 0.5), (0.45, 0.5)]],
    "F": [[(0.6, 1), (0, 1), (0, 0)], [(0, 0.5), (0.45, 0.5)]],
    "G": [[(0.6, 0.85), (0.45, 1), (0.15, 1), (0, 0.85), (0, 0.15), (0.15, 0), (0.45, 0),
           (0.6, 0.15), (0.6, 0.45), (0.3, 0.45)]],
    "H": [[(0, 0), (0, 1)], [(0.6, 0), (0.6, 1)], [(0, 0.5), (0.6, 0.5)]],
    "I": [[(0.3, 0), (0.3, 1)], [(0.1, 1), (0.5, 1)], [(0.1, 0), (0.5, 0)]],
    "J": [[(0.6, 1), (0.6, 0.15), (0.45, 0), (0.15, 0), (0, 0.15)]],
    "K": [[(0, 0), (0, 1)], [(0.6, 1), (0, 0.4)], [(0.2, 0.6), (0.6, 0)]],
    "L": [[(0, 1), (0, 0), (0.6, 0)]],
    "M": [[(0, 0), (0, 1), (0.3, 0.5), (0.6, 1), (0.6, 0)]],
    "N": [[(0, 0), (0, 1), (0.6, 0), (0.6, 1)]],
    "O": [[(0.15, 0), (0.45, 0), (0.6, 0.15), (0.6, 0.85), (0.45, 1), (0.15, 1), (0, 0.85),
           (0, 0.15), (0.15, 0)]],
    "P": [[(0, 0), (0, 1), (0.6, 1), (0.6, 0.5), (0, 0.5)]],
    "Q": [[(0.15, 0), (0.45, 0), (0.6, 0.15), (0.6, 0.85), (0.45, 1), (0.15, 1), (0, 0.85),
           (0, 0.15), (0.15, 0)], [(0.35, 0.25), (0.65, -0.1)]],
    "R": [[(0, 0), (0, 1), (0.6, 1), (0.6, 0.5), (0, 0.5)], [(0.2, 0.5), (0.6, 0)]],
    "S": [[(0.6, 0.85), (0.45, 1), (0.15, 1), (0, 0.85), (0, 0.65), (0.15, 0.5), (0.45, 0.5),
           (0.6, 0.35), (0.6, 0.15), (0.45, 0), (0.15, 0), (0, 0.15)]],
    "T": [[(0, 1), (0.6, 1)], [(0.3, 1), (0.3, 0)]],
    "U": [[(0, 1), (0, 0.15), (0.15, 0), (0.45, 0), (0.6, 0.15), (0.6, 1)]],
    "V": [[(0, 1), (0.3, 0), (0.6, 1)]],
    "W": [[(0, 1), (0.15, 0), (0.3, 0.5), (0.45, 0), (0.6, 1)]],
    "X": [[(0, 0), (0.6, 1)], [(0, 1), (0.6, 0)]],
    "Y": [[(0, 1), (0.3, 0.5), (0.6, 1)], [(0.3, 0.5), (0.3, 0)]],
    "Z": [[(0, 1), (0.6, 1), (0, 0), (0.6, 0)], [(0.15, 0.5), (0.45, 0.5)]],
    ".": [[(0.25, 0), (0.35, 0), (0.35, 0.1), (0.25, 0.1), (0.25, 0)]],
}
AVANCE = 0.9


def trazos_texto(texto, altura):
    """Polilíneas del texto (cifras, letras A–Z y punto) con la altura dada; y su ancho."""
    trazos, x = [], 0.0
    for ch in str(texto).upper():
        if ch not in GLIFOS:
            raise ValueError(f"no hay glifo para «{ch}» en el texto de trazo")
        for linea in GLIFOS[ch]:
            trazos.append([(x + px * altura, py * altura) for px, py in linea])
        x += AVANCE * altura
    return trazos, x - (AVANCE - 0.6) * altura


# --- Nesting (MaxRects, mejor ajuste por lado corto) ------------------------------

class Hoja:
    def __init__(self, ancho, alto):
        self.libres = [(0.0, 0.0, ancho, alto)]
        self.usados = []

    def mejor(self, w, h):
        mejor = None
        for fx, fy, fw, fh in self.libres:
            for rw, rh, giro in ((w, h, False), (h, w, True)):
                if rw <= fw + 1e-9 and rh <= fh + 1e-9:
                    corto = min(fw - rw, fh - rh)
                    largo = max(fw - rw, fh - rh)
                    cand = (corto, largo, fy, fx, rw, rh, giro)
                    if mejor is None or cand < mejor:
                        mejor = cand
        return mejor

    def colocar(self, x, y, w, h):
        nuevos = []
        for fx, fy, fw, fh in self.libres:
            if x >= fx + fw or x + w <= fx or y >= fy + fh or y + h <= fy:
                nuevos.append((fx, fy, fw, fh))
                continue
            if x > fx:
                nuevos.append((fx, fy, x - fx, fh))
            if x + w < fx + fw:
                nuevos.append((x + w, fy, fx + fw - x - w, fh))
            if y > fy:
                nuevos.append((fx, fy, fw, y - fy))
            if y + h < fy + fh:
                nuevos.append((fx, y + h, fw, fy + fh - y - h))
        self.libres = [r for r in nuevos if not any(
            o is not r and r[0] >= o[0] - 1e-9 and r[1] >= o[1] - 1e-9 and
            r[0] + r[2] <= o[0] + o[2] + 1e-9 and r[1] + r[3] <= o[1] + o[3] + 1e-9
            for o in nuevos)]
        # quitar duplicados exactos
        self.libres = list(dict.fromkeys(self.libres))
        self.usados.append((x, y, w, h))


ORDENES = (
    lambda u: (-max(u["w"], u["h"]), -u["w"] * u["h"]),
    lambda u: (-u["w"] * u["h"],),
    lambda u: (-u["h"], -u["w"]),
    lambda u: (-u["w"], -u["h"]),
    lambda u: (-(u["w"] + u["h"]),),
)


def cabe(u, p):
    """¿Cabe la unidad (w × h, girada o no) en el área útil del tablero?"""
    sep, margen = p["SeparacionPiezas"], p["MargenHoja"]
    ancho = p["AnchoHoja"] - 2 * margen + sep
    alto = p["AltoHoja"] - 2 * margen + sep
    w, h = u["w"] + sep, u["h"] + sep
    return (w <= ancho + 1e-9 and h <= alto + 1e-9) or (h <= ancho + 1e-9 and w <= alto + 1e-9)


def anidar_con_orden(unidades, p, orden):
    sep, margen = p["SeparacionPiezas"], p["MargenHoja"]
    ancho = p["AnchoHoja"] - 2 * margen + sep
    alto = p["AltoHoja"] - 2 * margen + sep
    hojas, colocacion = [], {}
    for k, u in sorted(enumerate(unidades), key=lambda ku: orden(ku[1])):
        w, h = u["w"] + sep, u["h"] + sep
        if not cabe(u, p):
            raise RuntimeError(f"La pieza {u['nombre']} ({u['w']:.1f} x {u['h']:.1f} mm) "
                               f"no cabe en el tablero útil de {p['AnchoHoja']:g} x {p['AltoHoja']:g} mm "
                               f"con {p['MargenHoja']:g} mm de margen")
        eleccion = None
        for i, hoja in enumerate(hojas):
            m = hoja.mejor(w, h)
            if m and (eleccion is None or m[:2] < eleccion[1][:2]):
                eleccion = (i, m)
        if eleccion is None:
            hojas.append(Hoja(ancho, alto))
            eleccion = (len(hojas) - 1, hojas[-1].mejor(w, h))
        i, (_, _, fy, fx, rw, rh, giro) = eleccion
        hojas[i].colocar(fx, fy, rw, rh)
        colocacion[k] = (i, fx + margen, fy + margen, giro)
    ocupacion = [sum(w * h for _, _, w, h in hoja.usados) for hoja in hojas]
    # menos hojas y, a igualdad, la última hoja lo más vacía posible
    return (len(hojas), min(ocupacion) if ocupacion else 0), colocacion


def anidar(unidades, p):
    """Prueba varios órdenes de colocación y se queda con el mejor.

    Escribe en cada unidad `hoja`, `x`, `y` (esquina en el tablero) y `giro`.
    Devuelve el nº de hojas.
    """
    if not unidades:
        return 0
    mejor = min((anidar_con_orden(unidades, p, o) for o in comun.progreso(ORDENES, "Nesting (órdenes)")),
                key=lambda r: r[0])
    (n_hojas, _), colocacion = mejor
    for k, u in enumerate(unidades):
        u["hoja"], u["x"], u["y"], u["giro"] = colocacion[k]
    return n_hojas


def transformacion_unidad(u):
    """T2 de las coordenadas de la unidad a las del tablero, según el nesting."""
    x0, y0, x1, y1 = u["caja"]
    t = traslacion(-x0, -y0)
    if u["giro"]:
        t = traslacion(y1 - y0, 0).compose(rotacion(90)).compose(t)
    return traslacion(u["x"], u["y"]).compose(t)


# --- SVG ---------------------------------------------------------------------------

def d_path(pts, alto, cerrada):
    partes = [f"{x:.4f},{alto - y:.4f}" for x, y in pts]
    return "M " + " L ".join(partes) + (" Z" if cerrada else "")


def escribir_svg(ruta, ancho, alto, titulo, trayectorias):
    lineas = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<svg xmlns="http://www.w3.org/2000/svg" '
        f'xmlns:inkscape="http://www.inkscape.org/namespaces/inkscape" '
        f'width="{ancho:g}mm" height="{alto:g}mm" viewBox="0 0 {ancho:g} {alto:g}">',
        f"<title>{titulo}</title>",
    ]
    capas = (("marcado", comun.COLOR_MARCADO), ("corte", comun.COLOR_CORTE))
    for capa, color in capas:
        lineas.append(f'<g id="{capa}" inkscape:label="{capa}" inkscape:groupmode="layer" '
                      f'fill="none" stroke="{color}" stroke-width="0.1">')
        for t in trayectorias:
            if t["capa"] != capa:
                continue
            lineas.append(
                f'<path data-capa="{capa}" data-orden="{t["orden"]}" data-pieza="{t["pieza"]}" '
                f'data-tipo="{t["tipo"]}" d="{d_path(t["puntos"], alto, t["cerrada"])}"/>')
        lineas.append("</g>")
    lineas.append("</svg>")
    with open(ruta, "w", encoding="utf-8") as f:
        f.write("\n".join(lineas) + "\n")


# --- Compensación del kerf y del juego --------------------------------------------
# Compensación del kerf en los polígonos de corte (Python puro, sin FreeCAD).
#
# La usa cortar.py al hacer los SVG: el despiece guarda los perfiles a su
# medida y el corte desplaza cada contorno kerf/2 hacia fuera de la pieza (el
# contorno exterior crece y los huecos encogen), con el kerf que se quiera, sin
# rehacer ningún despiece.
#
# `desplazar` sirve para desplazamientos pequeños comparados con la pieza
# (décimas de mm): esquinas vivas (inglete, achaflanado si el inglete pasa de
# `LIMITE_INGLETE` veces el desplazamiento, como el de shapely), y las aristas
# cortas que desaparecen al desplazar (rincones) se quitan. Si el contorno
# desplazado se cruza consigo mismo (un paso más estrecho que el kerf se
# cierra: p. ej. una mortaja que toca por una esquina una muesca del borde),
# se parte en lazos por los cruces: el contorno que crece se queda con el lazo
# grande y los bolsillos que quedan encerrados pasan a ser huecos; el hueco que
# encoge puede quedar en varios. Si aun así no sale, devuelve None.

LIMITE_INGLETE = 10.0
EPS = 1e-9


def area(poli):
    """Área con signo (positiva si va en sentido antihorario)."""
    s = 0.0
    n = len(poli)
    for i in range(n):
        x0, y0 = poli[i]
        x1, y1 = poli[(i + 1) % n]
        s += x0 * y1 - x1 * y0
    return s / 2


def _sin_repetidos(poli):
    pts = []
    for p in poli:
        p = (float(p[0]), float(p[1]))
        if not pts or math.dist(p, pts[-1]) > 1e-6:
            pts.append(p)
    while len(pts) > 1 and math.dist(pts[0], pts[-1]) <= 1e-6:
        pts.pop()
    return pts


def _linea(p, q, d):
    """Recta de la arista p→q desplazada d hacia su derecha (fuera, en un polígono antihorario)."""
    dx, dy = q[0] - p[0], q[1] - p[1]
    largo = math.hypot(dx, dy)
    u = (dx / largo, dy / largo)
    n = (u[1], -u[0])
    return {"o": (p[0] + d * n[0], p[1] + d * n[1]), "u": u, "n": n, "p": p, "q": q}


def _corte(a, b):
    """Punto de corte de las rectas a y b (None si son paralelas)."""
    cruz = a["u"][0] * b["u"][1] - a["u"][1] * b["u"][0]
    if abs(cruz) < 1e-12:
        return None
    dx, dy = b["o"][0] - a["o"][0], b["o"][1] - a["o"][1]
    t = (dx * b["u"][1] - dy * b["u"][0]) / cruz
    return (a["o"][0] + t * a["u"][0], a["o"][1] + t * a["u"][1])


def _vertice(a, b, d):
    """Vértice entre la recta a (anterior) y la b: corte de las dos o, si son paralelas,
    el punto de b junto a su origen."""
    v = _corte(a, b)
    if v is None:
        return (b["p"][0] + d * b["n"][0], b["p"][1] + d * b["n"][1])
    return v


def desplazar(poli, d, _perturbado=False):
    """Polígono cerrado (sin repetir el primer punto) desplazado `d`: d > 0 lo agranda
    (contorno exterior de una pieza), d < 0 lo encoge (hueco). Devuelve una lista de
    polígonos simples: con d > 0, el contorno y después los huecos que se hayan cerrado;
    con d < 0, el hueco (o los trozos en que se parte). Mantiene el sentido de recorrido
    y, si no hay cruces, el punto de partida. None si no se puede."""
    pts = _sin_repetidos(poli)
    if len(pts) < 3 or d == 0:
        return [[list(p) for p in pts]] if len(pts) >= 3 else None
    if _perturbado:
        # millonésimas de mm distintas en cada vértice: rompen las aristas colineales que
        # se solapan al cerrarse un paso recto (desaparecen al redondear el resultado)
        pts = [(x + 1e-6 * ((i * 7) % 11 - 5) / 5, y + 1e-6 * ((i * 5) % 13 - 6) / 6)
               for i, (x, y) in enumerate(pts)]
    a0 = area(pts)
    if abs(a0) < EPS:
        return None
    horario = a0 < 0
    if horario:
        pts = pts[::-1]

    def fallo():
        return None if _perturbado else desplazar(poli, d, True)

    n = len(pts)
    lineas = [_linea(pts[i], pts[(i + 1) % n], d) for i in range(n)]

    # Las aristas que se invierten al desplazar (rincones con aristas más cortas que el
    # desplazamiento) desaparecen: se quitan y se vuelve a calcular.
    while True:
        m = len(lineas)
        if m < 3:
            return fallo()
        verts = [_vertice(lineas[i - 1], lineas[i], d) for i in range(m)]
        peor, peor_valor = None, -1e-9
        for i in range(m):
            a, b = verts[i], verts[(i + 1) % m]
            u = lineas[i]["u"]
            avance = (b[0] - a[0]) * u[0] + (b[1] - a[1]) * u[1]
            if avance < peor_valor:
                peor, peor_valor = i, avance
        if peor is None:
            break
        del lineas[peor]

    # Esquinas salientes muy agudas: achaflanadas en vez de un inglete muy largo.
    salida = []
    m = len(lineas)
    for i in range(m):
        a, b = lineas[i - 1], lineas[i]
        v = verts[i]
        cruz = a["u"][0] * b["u"][1] - a["u"][1] * b["u"][0]
        if cruz * d > 0 and a["q"] == b["p"]:
            esquina = b["p"]
            if math.dist(v, esquina) > LIMITE_INGLETE * abs(d):
                salida.append((esquina[0] + d * a["n"][0], esquina[1] + d * a["n"][1]))
                salida.append((esquina[0] + d * b["n"][0], esquina[1] + d * b["n"][1]))
                continue
        salida.append(v)

    lazos = [salida] if es_simple(salida) else _lazos(salida)
    lazos = [lz for lz in (_sin_repetidos(lz) for lz in lazos or []) if len(lz) >= 3]
    if not lazos:
        return fallo()
    minimo = 4 * d * d       # menos que esto son restos de los cruces
    if d > 0:
        lazos.sort(key=area, reverse=True)
        principal = lazos[0]
        if area(principal) <= abs(a0):
            return fallo()
        # los lazos al revés (horarios) son bolsillos encerrados: huecos; los demás, solapes
        lazos = [principal] + [lz for lz in lazos[1:] if area(lz) < -minimo]
    else:
        lazos = [lz for lz in lazos if area(lz) > minimo]
        if not lazos or sum(area(lz) for lz in lazos) >= abs(a0):
            return fallo()
    if any(not es_simple(lz) for lz in lazos):
        return fallo()
    salida = []
    for lz in lazos:
        if (area(lz) > 0) == horario:
            lz = lz[::-1]        # el sentido del original (el vértice 0, el primero)
        salida.append([[round(x, 4), round(y, 4)] for x, y in lz])
    return salida


def _cortes(poli):
    """Cruces entre aristas no vecinas: [(i, ti, j, tj, punto)], o None si alguna se toca
    sin cruzarse (vértice sobre arista, aristas solapadas)."""
    n = len(poli)
    segs = sorted(range(n), key=lambda i: min(poli[i][0], poli[(i + 1) % n][0]))
    activos, cortes = [], []
    for i in segs:
        a, b = poli[i], poli[(i + 1) % n]
        x0 = min(a[0], b[0])
        activos = [j for j in activos if max(poli[j][0], poli[(j + 1) % n][0]) >= x0 - EPS]
        for j in activos:
            if abs(i - j) in (1, n - 1):
                continue
            c, e = poli[j], poli[(j + 1) % n]
            if not _se_cortan(a, b, c, e):
                continue
            rx, ry = b[0] - a[0], b[1] - a[1]
            sx, sy = e[0] - c[0], e[1] - c[1]
            cruz = rx * sy - ry * sx
            if abs(cruz) < 1e-12:
                return None
            ti = ((c[0] - a[0]) * sy - (c[1] - a[1]) * sx) / cruz
            tj = ((c[0] - a[0]) * ry - (c[1] - a[1]) * rx) / cruz
            if not (1e-9 < ti < 1 - 1e-9 and 1e-9 < tj < 1 - 1e-9):
                return None
            cortes.append((i, ti, j, tj, (a[0] + ti * rx, a[1] + ti * ry)))
        activos.append(i)
    return cortes


def _lazos(poli):
    """Parte un polígono que se cruza consigo mismo en lazos simples por los cruces."""
    cortes = _cortes(poli)
    if not cortes:
        return None
    en_arista = {}
    for k, (i, ti, j, tj, _) in enumerate(cortes):
        en_arista.setdefault(i, []).append((ti, k))
        en_arista.setdefault(j, []).append((tj, k))
    recorrido = []
    for i, p in enumerate(poli):
        recorrido.append((p, None))
        recorrido += [(cortes[k][4], k) for _, k in sorted(en_arista.get(i, []))]
    # cada cruce se pasa dos veces: al volver a él, lo recorrido desde la primera vez es un lazo
    lazos, pila, donde = [], [], {}
    for p, k in recorrido:
        if k is not None and k in donde:
            inicio = donde.pop(k)
            lazos.append([q for q, _ in pila[inicio:]])
            for _, kk in pila[inicio + 1:]:
                donde.pop(kk, None)
            del pila[inicio + 1:]
        else:
            if k is not None:
                donde[k] = len(pila)
            pila.append((p, k))
    lazos.append([q for q, _ in pila])
    return lazos


def _orient(a, b, c):
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def _se_cortan(p1, p2, p3, p4):
    d1, d2 = _orient(p3, p4, p1), _orient(p3, p4, p2)
    d3, d4 = _orient(p1, p2, p3), _orient(p1, p2, p4)
    if ((d1 > EPS and d2 < -EPS) or (d1 < -EPS and d2 > EPS)) and \
            ((d3 > EPS and d4 < -EPS) or (d3 < -EPS and d4 > EPS)):
        return True

    def sobre(a, b, c, o):   # c sobre el segmento a-b (colineal)
        return abs(o) <= EPS and min(a[0], b[0]) - EPS <= c[0] <= max(a[0], b[0]) + EPS and \
            min(a[1], b[1]) - EPS <= c[1] <= max(a[1], b[1]) + EPS
    return sobre(p3, p4, p1, d1) or sobre(p3, p4, p2, d2) or sobre(p1, p2, p3, d3) or sobre(p1, p2, p4, d4)


def es_simple(poli):
    """¿El polígono cerrado no se corta a sí mismo? (barrido por x)."""
    n = len(poli)
    segs = sorted(range(n), key=lambda i: min(poli[i][0], poli[(i + 1) % n][0]))
    activos = []
    for i in segs:
        a, b = poli[i], poli[(i + 1) % n]
        x0 = min(a[0], b[0])
        activos = [j for j in activos if max(poli[j][0], poli[(j + 1) % n][0]) >= x0 - EPS]
        y0, y1 = min(a[1], b[1]), max(a[1], b[1])
        for j in activos:
            if abs(i - j) in (1, n - 1):
                continue        # vecinas: comparten un vértice
            c, e = poli[j], poli[(j + 1) % n]
            if max(c[1], e[1]) < y0 - EPS or min(c[1], e[1]) > y1 + EPS:
                continue
            if _se_cortan(a, b, c, e):
                return False
        activos.append(i)
    return True
