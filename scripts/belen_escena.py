"""Escena del belén (adorno de Navidad en capas): las siluetas de cada capa, en 2D.

Python puro con shapely (sin FreeCAD): lo usa crear_belen.py para hacer las placas y
se puede dibujar aparte para revisar el diseño (`vista_previa`; con freecadcmd, que
trae shapely y matplotlib).

La escena está dibujada para un adorno de Ø120 mm con el centro en el origen (y hacia
arriba) y se escala con su diámetro; el marco (`AnchoMarco`) y el colgador no se
escalan. De atrás adelante:

  Fondo     disco entero (se pinta de azul: es el cielo)
  Lejos     dunas lejanas y dos palmeras; la estrella va aparte, pegada al fondo
  Establo   colina con el establo y la Sagrada Familia: María, el pesebre y José
  Reyes     duna con los tres Reyes Magos en camello, camino del establo
  Frente    suelo delantero con dos ovejas y la mula

Cada capa es el marco (un anillo) con las siluetas recortadas por dentro y unidas a él,
así que es una sola pieza; todas llevan el colgador con su agujero.
"""

import math

from shapely import affinity
from shapely.geometry import LineString, MultiPolygon, Point, Polygon, box
from shapely.ops import unary_union

RADIO_DISENO = 60.0     # la escena está dibujada para Ø120
CAPAS = ("Fondo", "Lejos", "Establo", "Reyes", "Frente")
SUAVIZADO = 0.5         # mm: redondea las esquinas entrantes y cierra las rendijas finas
SIMPLIFICADO = 0.01     # mm: tolerancia al quitar vértices de las curvas


# --- primitivas -----------------------------------------------------------------

def elipse(cx, cy, rx, ry, angulo=0.0):
    e = affinity.scale(Point(0, 0).buffer(1, quad_segs=24), rx, ry)
    return affinity.translate(affinity.rotate(e, angulo, origin=(0, 0)), cx, cy)


def circulo(cx, cy, r):
    return Point(cx, cy).buffer(r, quad_segs=24)


def poligono(*puntos):
    return Polygon(puntos).buffer(0)


def trazo(puntos, ancho):
    """Línea gruesa con los extremos redondos."""
    return LineString(puntos).buffer(ancho / 2, quad_segs=8)


def bezier(*control, n=20):
    """Puntos de una curva de Bézier (cuadrática o cúbica)."""
    def punto(t):
        pts = list(control)
        while len(pts) > 1:
            pts = [((1 - t) * a[0] + t * b[0], (1 - t) * a[1] + t * b[1]) for a, b in zip(pts, pts[1:])]
        return pts[0]
    return [punto(i / n) for i in range(n + 1)]


def banda(centro, anchos):
    """Banda a lo largo de la polilínea `centro` con un ancho por punto (hojas, troncos,
    cuellos): unión de los tramos entre círculos consecutivos, siempre de una pieza."""
    circulos = [Point(p).buffer(w / 2, quad_segs=12) for p, w in zip(centro, anchos)]
    return unary_union([a.union(b).convex_hull for a, b in zip(circulos, circulos[1:])])


def curva(puntos, n=12):
    """Catmull-Rom por los puntos: polilínea suave."""
    p = [puntos[0]] + list(puntos) + [puntos[-1]]
    salida = []
    for i in range(1, len(p) - 2):
        p0, p1, p2, p3 = p[i - 1], p[i], p[i + 1], p[i + 2]
        for k in range(n):
            t = k / n
            salida.append(tuple(0.5 * ((2 * p1[j]) + (-p0[j] + p2[j]) * t
                                       + (2 * p0[j] - 5 * p1[j] + 4 * p2[j] - p3[j]) * t * t
                                       + (-p0[j] + 3 * p1[j] - 3 * p2[j] + p3[j]) * t ** 3)
                                for j in range(2)))
    salida.append(tuple(puntos[-1]))
    return salida


def contorno_suave(*puntos):
    """Polígono cerrado y suave que pasa por los puntos."""
    pts = list(puntos)
    return Polygon(curva(pts + [pts[0]], n=8)).buffer(0)


def colocar(figura, x, y, escala=1.0, espejo=False):
    """Figura dibujada con los pies en el origen mirando a +x → en (x, y)."""
    if espejo:
        figura = affinity.scale(figura, -1, 1, origin=(0, 0))
    return affinity.translate(affinity.scale(figura, escala, escala, origin=(0, 0)), x, y)


# --- el suelo de cada capa --------------------------------------------------------

class Suelo:
    """Línea del suelo de una capa (de izquierda a derecha) y la región que hay debajo."""

    def __init__(self, puntos):
        self.linea = curva(puntos)

    def y(self, x):
        pts = self.linea
        for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
            if x0 <= x <= x1:
                return y0 + (y1 - y0) * (x - x0) / (x1 - x0)
        return pts[0][1] if x < pts[0][0] else pts[-1][1]

    def region(self):
        return Polygon(self.linea + [(self.linea[-1][0], -80), (self.linea[0][0], -80)])

    def sobre(self, figura, x, escala=1.0, espejo=False, hundir=1.0):
        """Coloca la figura con los pies sobre el suelo en x (hundida `hundir` mm para que
        quede unida a él)."""
        return colocar(figura, x, self.y(x) - hundir, escala, espejo)


# --- figuras (pies en el origen, mirando a +x, tamaño para Ø120) ----------------

def rayo(largo, ancho, angulo):
    """Punta de estrella: rombo desde el centro hacia `angulo` (grados)."""
    r = Polygon([(0, -ancho * 0.6), (largo, 0), (0, ancho * 0.6), (-ancho * 0.6, 0)])
    return affinity.rotate(r, angulo, origin=(0, 0))


def estrella():
    """Estrella de Belén de ocho puntas con la de abajo larga (apunta al establo)."""
    puntas = [rayo(10.5, 3.6, 90), rayo(9.0, 3.4, 0), rayo(9.0, 3.4, 180), rayo(21.0, 3.8, 270)]
    puntas += [rayo(6.2, 2.8, a) for a in (45, 135, 225, 315)]
    e = unary_union(puntas + [circulo(0, 0, 2.6)])
    return e.buffer(-0.35).buffer(0.35)          # puntas un poco romas


def palmera(alto, curvatura, largo_hoja, giro=0.0):
    """Palmera con el pie en el origen: tronco curvo que se estrecha, con anillos, y un
    penacho de hojas que salen hacia arriba y caen en arco, con el borde de abajo dentado."""
    tope = (curvatura, alto)
    tronco = bezier((0, 0), (curvatura * 0.1, alto * 0.55), tope, n=24)
    anchos = [4.4 - 1.6 * i / 24 for i in range(25)]
    partes = [banda(tronco, anchos)]
    for i in range(2, 23, 3):
        x, y = tronco[i]
        partes.append(elipse(x, y, anchos[i] / 2 + 0.7, 0.75))
    # hojas: salen en abanico y caen por su peso, como el chorro de una fuente
    # (ángulo de salida en grados desde +x, largo relativo)
    for ang, largo in ((-12, 1.0), (22, 1.0), (58, 0.85), (122, 0.85), (158, 1.0), (192, 1.0)):
        a = math.radians(ang + giro)
        L = largo_hoja * largo
        eje = [(tope[0] + L * math.cos(a) * t, tope[1] + L * math.sin(a) * t - 0.55 * L * t * t)
               for t in (i / 18 for i in range(19))]
        dx = math.cos(a)
        anchos_h = [1.4 + 2.0 * math.sin(math.pi * min(0.12 + t / 18 * 0.85, 0.97)) for t in range(19)]
        hoja = banda(eje, anchos_h)
        # dientes: muescas en el borde de abajo (el de fuera del arco), como mucho media hoja
        for t in range(5, 17, 2):
            x, y = eje[t]
            ex, ey = x - eje[t - 1][0], y - eje[t - 1][1]
            l = math.hypot(ex, ey) or 1
            ex, ey = ex / l, ey / l
            nx, ny = (ey, -ex) if dx >= 0 else (-ey, ex)     # el lado de abajo
            w = anchos_h[t] / 2
            hoja = hoja.difference(Polygon([
                (x + nx * (w + 1), y + ny * (w + 1)),
                (x + nx * w * 0.1 + ex * 1.3, y + ny * w * 0.1 + ey * 1.3),
                (x + nx * (w + 1) + ex * 2.4, y + ny * (w + 1) + ey * 2.4)]))
        partes.append(hoja)
    partes.append(circulo(tope[0], tope[1], 2.8))
    return unary_union(partes)


def camello_con_rey(corona=0):
    """Camello andando hacia +x con un rey sentado en la joroba que lleva su regalo."""
    patas = [trazo([(-6.2, 11), (-7.0, 5.5), (-6.6, 0)], 2.9),
             trazo([(-3.9, 11), (-2.6, 5.5), (-1.2, 0)], 2.9),
             trazo([(5.0, 11), (5.4, 5.5), (5.0, 0)], 2.9),
             trazo([(7.2, 11), (9.0, 5.5), (10.6, 0)], 2.9)]
    cuerpo = elipse(0, 13, 9.6, 4.7)
    joroba = elipse(-1.2, 16.4, 5.6, 3.6)
    cuello = banda(bezier((6.0, 13.8), (12.6, 12.0), (13.2, 20.6), n=12),
                   [4.6 - 1.4 * i / 12 for i in range(13)])
    cabeza = elipse(15.4, 20.8, 3.5, 2.0, -12)
    oreja = elipse(13.4, 22.6, 1.0, 1.5, 20)
    cola = trazo([(-9.0, 14.4), (-10.6, 10.6)], 2.4)
    # el rey: túnica sentada, manto, cabeza, corona y el regalo en las manos
    tunica = contorno_suave((-4.6, 16.0), (2.4, 16.0), (2.2, 20.5), (1.4, 24.8), (-2.6, 24.8),
                            (-3.8, 20.5))
    manto = contorno_suave((-2.4, 24.6), (-5.4, 21.0), (-7.4, 16.6), (-4.2, 16.4))
    pierna = trazo([(0.5, 16.0), (2.6, 12.6)], 2.6)
    cabeza_rey = circulo(-0.5, 26.9, 2.4)
    puntas = {0: [(-2.7, 28.0), (-2.9, 31.4), (-1.6, 29.6), (-0.5, 31.9), (0.6, 29.6), (1.9, 31.4), (1.7, 28.0)],
              1: [(-2.7, 28.0), (-2.2, 31.0), (-0.5, 29.6), (1.2, 31.0), (1.7, 28.0)],
              2: [(-2.5, 28.0), (-0.5, 32.4), (1.5, 28.0)]}[corona % 3]
    corona_ = poligono(*puntas)
    brazo = trazo([(0.6, 22.4), (3.8, 21.0)], 2.4)
    regalo = [box(3.0, 19.4, 6.6, 23.0), box(2.6, 22.6, 7.0, 23.8)] if corona % 3 == 0 else \
        [elipse(4.8, 21.2, 2.0, 2.3), box(4.0, 22.8, 5.6, 25.0)] if corona % 3 == 1 else \
        [poligono((3.0, 19.4), (6.6, 19.4), (5.6, 24.4), (4.0, 24.4)), circulo(4.8, 24.6, 1.4)]
    return unary_union(patas + [cuerpo, joroba, cuello, cabeza, oreja, cola, tunica, manto,
                                pierna, cabeza_rey, corona_, brazo] + regalo)


def mula():
    """Mula andando hacia +x: orejas largas, crin y cola con borla."""
    patas = [trazo([(-6.0, 9), (-6.6, 4.5), (-6.4, 0)], 2.7),
             trazo([(-3.6, 9), (-2.8, 4.5), (-1.8, 0)], 2.7),
             trazo([(4.8, 9), (5.2, 4.5), (5.0, 0)], 2.7),
             trazo([(7.0, 9), (8.4, 4.5), (9.6, 0)], 2.7)]
    cuerpo = elipse(0, 10.6, 9.0, 4.4)
    cuello = banda(bezier((5.2, 12.0), (8.2, 15.0), (10.4, 19.8), n=10),
                   [6.0 - 2.4 * i / 10 for i in range(11)])
    cabeza = banda(bezier((10.4, 19.8), (13.2, 18.4), (15.2, 14.6), n=8),
                   [4.0 - 0.3 * i / 8 for i in range(9)])
    hocico = elipse(15.2, 14.8, 2.1, 2.0)
    orejas = [elipse(9.2, 23.4, 1.3, 3.6, 18), elipse(11.2, 23.2, 1.3, 3.5, -8)]
    crin = banda(bezier((4.4, 14.0), (7.2, 17.6), (9.0, 22.0), n=8), [2.4] * 9)
    cola = trazo([(-8.6, 12.0), (-10.0, 6.8)], 2.2)
    borla = elipse(-10.2, 5.6, 1.5, 2.1, -10)
    return unary_union(patas + [cuerpo, cuello, cabeza, hocico, crin, cola, borla] + orejas)


def oveja(tumbada=False):
    """Oveja de lana rizada (bultos) mirando a +x; tumbada, sin patas."""
    alto = 3.2 if not tumbada else 0.6
    lana = [elipse(0, alto + 3.6, 6.4, 3.6)]
    for i in range(7):
        a = math.pi * (0.1 + 0.8 * i / 6)
        lana.append(circulo(-math.cos(a) * 5.2, alto + 3.6 + math.sin(a) * 2.9, 1.7))
    lana.append(circulo(-6.0, alto + 2.6, 1.6))
    cabeza = elipse(7.0, alto + 5.0, 2.6, 1.7, -30)
    oreja = elipse(5.6, alto + 6.4, 1.5, 0.9, 25)
    partes = lana + [cabeza, oreja]
    if not tumbada:
        partes += [trazo([(x, alto + 1), (x + d, 0)], 2.3) for x, d in
                   ((-4.6, -0.4), (-1.6, 0.4), (2.0, -0.3), (5.0, 0.5))]
    else:
        partes.append(contorno_suave((-6.2, 0), (6.4, 0), (6.0, alto + 1.5), (-6.0, alto + 1.5)))
    return unary_union(partes)


def maria():
    """María arrodillada mirando a +x, con el manto sobre la cabeza y las manos juntas."""
    manto = contorno_suave((-6.4, 0.0), (-6.6, 3.5), (-5.6, 7.8), (-3.6, 11.8), (-1.0, 15.2),
                           (1.6, 15.6), (3.6, 14.0), (2.6, 11.0), (3.2, 8.2), (3.6, 6.4),
                           (6.8, 3.6), (7.0, 0.0))
    cabeza = circulo(1.6, 12.4, 2.3)
    manos = elipse(4.0, 9.4, 1.2, 1.9, -28)
    return unary_union([manto, cabeza, manos])


def jose():
    """José de pie mirando a +x, con capucha y el cayado delante."""
    tunica = contorno_suave((-5.0, 0.0), (-4.2, 6.0), (-3.2, 12.6), (0.0, 14.2), (3.0, 12.6),
                            (3.8, 6.0), (4.6, 0.0))
    capucha = elipse(-0.6, 16.6, 3.0, 3.4, -8)
    cara = circulo(0.6, 16.8, 2.3)
    brazo = trazo([(1.4, 12.6), (6.6, 10.6)], 2.6)
    cayado = trazo([(7.2, 0.0), (7.2, 20.0)] + [(9.2 - 2.0 * math.cos(a), 20.0 + 2.0 * math.sin(a))
                                                for a in (0.5, 1.2, 1.9, 2.6, 3.1)], 2.6)
    return unary_union([tunica, capucha, cara, brazo, cayado])


def pesebre():
    """Pesebre de patas en X con el Niño fajado encima."""
    artesa = poligono((-6.0, 5.0), (6.0, 5.0), (7.6, 8.8), (-7.6, 8.8))
    patas = [trazo([(-5.4, 0), (3.6, 5.4)], 2.3), trazo([(5.4, 0), (-3.6, 5.4)], 2.3)]
    nino = elipse(1.0, 9.8, 4.6, 1.9)
    cabeza = circulo(-4.0, 10.4, 1.9)
    return unary_union(patas + [artesa, nino, cabeza])


def establo(ancho, alto, viga, fondo):
    """Establo con el pie del poste izquierdo en el origen: tejado a dos aguas con las
    vigas cruzadas en la cumbre y dos postes que bajan hasta `fondo`."""
    x0, x1 = 0.0, ancho
    alero = alto * 0.45
    cumbre = ((x0 + x1) / 2, alto)
    vuelo, cruce = 4.0, 4.0               # alero y lo que siguen las vigas tras la cumbre
    pendiente = (cumbre[1] - alero) / (cumbre[0] - x0)
    izq = (x0 - vuelo, alero - vuelo * pendiente)
    der = (x1 + vuelo, alero - vuelo * pendiente)
    ux, uy = (cumbre[0] - izq[0]), (cumbre[1] - izq[1])
    l = math.hypot(ux, uy)
    ux, uy = ux / l, uy / l
    vigas = [trazo([izq, (cumbre[0] + ux * cruce, cumbre[1] + uy * cruce)], viga),
             trazo([der, (cumbre[0] - ux * cruce, cumbre[1] + uy * cruce)], viga)]
    postes = [box(x0, fondo, x0 + viga, alero + viga), box(x1 - viga, fondo, x1, alero + viga)]
    return unary_union(vigas + postes)


# --- capas ----------------------------------------------------------------------

LEJOS = Suelo([(-62, -22), (-40, -17), (-15, -21), (5, -25), (30, -21), (62, -27)])
COLINA = Suelo([(-62, -40), (-30, -33), (0, -22), (14, -15.5), (30, -14), (62, -14)])
DUNA = Suelo([(-62, -22), (-42, -21), (-24, -23), (-6, -28), (14, -38), (62, -44)])
FRENTE = Suelo([(-62, -36), (-34, -35), (-10, -38), (20, -43), (62, -41)])


def escena():
    """{capa: geometría} de la escena para Ø120 (sin marco), y la estrella aparte."""
    capas = {"Fondo": Polygon()}
    capas["Lejos"] = unary_union([
        LEJOS.region(),
        LEJOS.sobre(palmera(41, 7, 17, giro=-6), -22),
        LEJOS.sobre(palmera(28, -5, 13, giro=6), -41),
    ])
    x_establo, ancho = 9.0, 42.0
    suelo_establo = COLINA.y(x_establo + ancho / 2)
    capas["Establo"] = unary_union([
        COLINA.region(),
        colocar(establo(ancho, 37, 3.4, -6), x_establo, suelo_establo),
        COLINA.sobre(maria(), 18.5),
        COLINA.sobre(pesebre(), 30.5, escala=0.85),
        COLINA.sobre(jose(), 42.0, escala=0.9, espejo=True),
    ])
    capas["Reyes"] = unary_union([DUNA.region()] + [
        DUNA.sobre(camello_con_rey(i), x, escala=e, hundir=1.2)
        for i, (x, e) in enumerate(((-4.0, 0.86), (-26.0, 0.79), (-46.0, 0.73)))])
    capas["Frente"] = unary_union([
        FRENTE.region(),
        FRENTE.sobre(oveja(), -24.0),
        FRENTE.sobre(oveja(tumbada=True), -8.0, escala=0.9, espejo=True),
        FRENTE.sobre(mula(), 27.0, escala=0.95, espejo=True),
    ])
    return capas, colocar(estrella(), 16.0, 37.0)


def colgador(radio, diametro_agujero, madera):
    """(saliente de arriba, agujero) del colgador, centrado en x = 0, para un disco de `radio`."""
    r_ag = diametro_agujero / 2
    yc = radio + r_ag + 1.0
    return circulo(0, yc, r_ag + madera), circulo(0, yc, r_ag)


def capas(diametro, marco, diametro_agujero, madera_agujero, ancho_minimo):
    """{capa: polígono} del adorno de `diametro` (centro en el origen) y el de la estrella.
    Cada capa es una sola pieza: marco + siluetas, con el colgador. Las rendijas de menos
    de 2 × SUAVIZADO se cierran y los huecos de menos de `ancho_minimo`² se rellenan
    (quedarían recortes diminutos entre patas que se cruzan)."""
    radio = diametro / 2
    k = radio / RADIO_DISENO
    escena_, est = escena()
    disco = Point(0, 0).buffer(radio, quad_segs=48)
    dentro = Point(0, 0).buffer(radio - marco, quad_segs=48)
    saliente, agujero = colgador(radio, diametro_agujero, madera_agujero)
    # el saliente se une al disco con un acuerdo redondo (cierre morfológico)
    contorno = unary_union([disco, saliente]).buffer(3, quad_segs=24).buffer(-3, quad_segs=24)
    contorno = unary_union([contorno, disco]).difference(agujero)
    anillo = contorno.difference(dentro)
    salida = {}
    for capa in CAPAS:
        if capa == "Fondo":
            g = contorno
        else:
            g = affinity.scale(escena_[capa], k, k, origin=(0, 0)).intersection(dentro)
            g = unary_union([anillo, g])
            g = g.buffer(SUAVIZADO).buffer(-SUAVIZADO).intersection(contorno)
            if isinstance(g, Polygon):
                g = Polygon(g.exterior, [h for h in g.interiors
                                         if Polygon(h).area >= ancho_minimo ** 2 or h.intersects(agujero.exterior)])
        salida[capa] = g.simplify(SIMPLIFICADO)
    return salida, affinity.scale(est, k, k, origin=(0, 0)).simplify(SIMPLIFICADO)


def partes_finas(poligono_, ancho):
    """Trozos de la silueta más finos que `ancho` (apertura morfológica): [(área, centro)]
    de los que no son una simple punta."""
    abierto = poligono_.buffer(-ancho / 2, quad_segs=8).buffer(ancho / 2, quad_segs=8)
    resto = poligono_.difference(abierto.buffer(0.05))
    trozos = resto.geoms if hasattr(resto, "geoms") else [resto]
    return [(t.area, t.centroid.coords[0]) for t in trozos if t.area > 2.5 * ancho * ancho]


def unica(g):
    """La geometría es un solo polígono (no se cae ningún trozo)."""
    return isinstance(g, Polygon) and not g.is_empty


def vista_previa(ruta, diam=120.0):
    """Dibuja el adorno montado (con los colores del original) y cada capa suelta en `ruta`."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import PathPatch
    from matplotlib.path import Path

    def dibujar(ax, g, color, borde="#3b2a1a"):
        for p in (g.geoms if isinstance(g, MultiPolygon) else [g]):
            if p.is_empty:
                continue
            anillos = [p.exterior] + list(p.interiors)
            verts, codes = [], []
            for a in anillos:
                c = list(a.coords)
                verts += c
                codes += [Path.MOVETO] + [Path.LINETO] * (len(c) - 2) + [Path.CLOSEPOLY]
            ax.add_patch(PathPatch(Path(verts, codes), facecolor=color, edgecolor=borde, lw=0.4))

    cs, est = capas(diam, 6, 4, 3, 2)
    colores = {"Fondo": "#1f3a8a", "Lejos": "#e9dcc0", "Establo": "#f3ead8", "Reyes": "#a0673a",
               "Frente": "#d9b88a"}
    fig, ejes = plt.subplots(1, 2, figsize=(15, 7.4), gridspec_kw={"width_ratios": [1, 1.5]})
    ax = ejes[0]
    for capa in CAPAS:
        dibujar(ax, cs[capa], colores[capa])
        if capa == "Fondo":
            dibujar(ax, est, "#f5efe0")
    ax.set_aspect("equal")
    ax.set_xlim(-diam / 2 - 3, diam / 2 + 3)
    ax.set_ylim(-diam / 2 - 3, diam / 2 + 12)
    ax.axis("off")
    ax = ejes[1]
    paso = diam + 8
    for i, capa in enumerate(CAPAS[1:]):
        dx, dy = (i % 2) * paso, -(i // 2) * (paso + 10)
        dibujar(ax, affinity.translate(cs[capa], dx, dy), colores[capa])
        ax.text(dx, dy + diam / 2 + 9, capa, ha="center")
        finas = partes_finas(cs[capa], 2.0)
        print(capa, "una pieza" if unica(cs[capa]) else f"¡{len(cs[capa].geoms)} trozos!",
              f"finas: {[(round(a, 1), tuple(round(c, 1) for c in cc)) for a, cc in finas]}")
    print("Estrella", "una pieza" if unica(est) else "¡varios trozos!",
          f"finas: {partes_finas(est, 2.0)}")
    ax.set_aspect("equal")
    ax.set_xlim(-diam / 2 - 3, paso + diam / 2 + 3)
    ax.set_ylim(-(paso + 10) - diam / 2 - 3, diam / 2 + 14)
    ax.axis("off")
    fig.tight_layout()
    fig.savefig(ruta, dpi=110)


if __name__ == "__main__":
    import sys
    vista_previa(sys.argv[1], float(sys.argv[2]) if len(sys.argv) > 2 else 120.0)
