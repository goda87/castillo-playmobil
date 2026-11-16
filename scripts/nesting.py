"""Geometría 2D, texto de trazo, nesting y escritura de los SVG de corte.

Sin FreeCAD: lo usan el despiece (despiece_2d.py, para los números de pieza)
y el corte (cortar.py, que coloca las piezas en los tableros y escribe los SVG).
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
