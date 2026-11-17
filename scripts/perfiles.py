"""Perfiles 2D exactos de las placas y colisiones de sus movimientos.

Todas las placas son prismas (perfil 2D × intervalo) a lo largo de un eje
global: casi siempre su normal; una placa inclinada que solo gira alrededor
de un eje (el tejado del ariete) es un prisma a lo largo de ese eje, con su
sección inclinada como perfil. Los movimientos de montaje son traslaciones a
lo largo de los ejes. Con eso las colisiones se resuelven en 2D (shapely):

- barrer una placa a lo largo de su normal alarga su intervalo de grosor;
- barrerla en su plano es la suma de Minkowski del perfil con un segmento;
- dos prismas se cortan con volumen > 0 si sus perfiles/intervalos se
  solapan (misma normal) o si coinciden las proyecciones sobre el tercer
  eje de sus perfiles recortados por la franja del otro (normales
  distintas).

Además se muestrea cada perfil en una rejilla de vóxeles para el
planificador (planificador.py), que no depende de FreeCAD.

Se usa desde freecadcmd (necesita FreeCAD para cortar los sólidos).
"""

import math

import numpy as np
import shapely
from shapely import affinity
from shapely.geometry import Polygon

import FreeCAD as App
import Part

RESOLUCION = 0.5   # mm por vóxel
DESFASE = 0.0123   # la rejilla no coincide con caras en cotas redondas
AREA_MIN = 1e-3    # mm²: por debajo es contacto, no choque
LARGO_MIN = 1e-3   # mm
HOLGURA_CONTACTO = 0.01  # mm que se encogen las franjas: el contacto no es choque
REJILLA = 1e-4     # mm: precisión fija de shapely (evita fallos topológicos de GEOS)
DESVIACION = 0.01  # mm al discretizar arcos
EJES = (App.Vector(1, 0, 0), App.Vector(0, 1, 0), App.Vector(0, 0, 1))


def eje_normal(solido):
    """Eje global a lo largo del cual la placa es un prisma: su normal si va a escuadra;
    si está inclinada, el eje al que son paralelas todas sus caras de canto."""
    caras = [f for f in solido.Faces if f.Surface.TypeId == "Part::GeomPlane"]
    n = max(caras, key=lambda f: f.Area).normalAt(0, 0)
    comp = [abs(n.x), abs(n.y), abs(n.z)]
    i = int(np.argmax(comp))
    if abs(comp[i] - 1) <= 1e-6:
        return i
    for i, e in enumerate(EJES):
        lo, hi = [(solido.BoundBox.XMin, solido.BoundBox.XMax), (solido.BoundBox.YMin, solido.BoundBox.YMax),
                  (solido.BoundBox.ZMin, solido.BoundBox.ZMax)][i]
        if all(_canto_o_tapa(f, e) for f in solido.Faces):
            seccion = Part.makeFace(solido.slice(e, (lo + hi) / 2), "Part::FaceMakerBullseye")
            if abs(seccion.Area * (hi - lo) - solido.Volume) < 1e-3 * solido.Volume:
                return i
    raise RuntimeError("placa inclinada que no es un prisma a lo largo de ningún eje")


def _canto_o_tapa(cara, e):
    """La cara es paralela al eje `e` (canto de un prisma a lo largo de e) o perpendicular (tapa)."""
    tipo = cara.Surface.TypeId
    if tipo == "Part::GeomPlane":
        d = abs(cara.normalAt(0, 0).dot(e))
        return d < 1e-6 or abs(d - 1) < 1e-6
    return tipo == "Part::GeomCylinder" and abs(abs(cara.Surface.Axis.dot(e)) - 1) < 1e-6


class Perfil:
    """Placa como prisma: perfil 2D en los ejes (a, b) × [lo, hi] en el eje n."""

    def __init__(self, solido):
        self.n = eje_normal(solido)
        self.a, self.b = [e for e in range(3) if e != self.n]
        bb = solido.BoundBox
        self.bb = [(bb.XMin, bb.XMax), (bb.YMin, bb.YMax), (bb.ZMin, bb.ZMax)]
        self.lo, self.hi = self.bb[self.n]
        corte = solido.slice(EJES[self.n], (self.lo + self.hi) / 2)
        poly = None
        for w in corte:
            pts = [(p[self.a], p[self.b]) for p in w.discretize(Deflection=DESVIACION)]
            anillo = Polygon(pts).buffer(0)
            poly = anillo if poly is None else poly.symmetric_difference(anillo)
        self.poly = shapely.set_precision(poly, REJILLA)
        self.area = poly.area

    def mascara(self):
        """Vóxeles: índices de rejilla por eje y máscara del perfil."""
        ks = [indices(*self.bb[e]) for e in range(3)]
        ca = centro(np.arange(ks[self.a][0], ks[self.a][1] + 1))
        cb = centro(np.arange(ks[self.b][0], ks[self.b][1] + 1))
        ga, gb = np.meshgrid(ca, cb, indexing="ij")
        m = shapely.contains_xy(self.poly, ga, gb)
        return {"ks": ks, "normal": self.n, "planos": [self.a, self.b], "mascara": m,
                "bb": self.bb}


def indices(lo, hi):
    """Índices de rejilla cuyos centros caen dentro de [lo, hi]."""
    return (int(math.ceil((lo - DESFASE) / RESOLUCION - 0.5)),
            int(math.floor((hi - DESFASE) / RESOLUCION - 0.5)))


def centro(k):
    return (k + 0.5) * RESOLUCION + DESFASE


# --- Colisiones exactas ------------------------------------------------------------

def minkowski_segmento(poly, v):
    """Perfil barrido por el vector 2D v (unión del perfil, su trasladado y
    los paralelogramos que barre cada arista)."""
    if abs(v[0]) < 1e-12 and abs(v[1]) < 1e-12:
        return poly
    anillos = []
    for g in getattr(poly, "geoms", [poly]):
        anillos.append(np.asarray(g.exterior.coords))
        anillos += [np.asarray(i.coords) for i in g.interiors]
    quads = []
    for c in anillos:
        p, q = c[:-1], c[1:]
        quad = np.stack([p, q, q + v, p + v, p], axis=1)
        cruz = (q - p)[:, 0] * v[1] - (q - p)[:, 1] * v[0]
        quads.append(quad[np.abs(cruz) > 1e-9])
    partes = [poly, affinity.translate(poly, v[0], v[1])]
    if quads:
        partes += list(shapely.polygons(np.concatenate(quads)))
    partes = shapely.set_precision(np.array(partes, dtype=object), REJILLA)
    return shapely.union_all(partes, grid_size=REJILLA)


def _solape(i1, i2):
    return min(i1[1], i2[1]) - max(i1[0], i2[0])


def _proyeccion_franja(poly, ejes_poly, eje_franja, franja, eje_k):
    """Intervalos sobre eje_k de las partes de poly dentro de la franja."""
    ia, ib = ejes_poly
    f0, f1 = franja[0] + HOLGURA_CONTACTO, franja[1] - HOLGURA_CONTACTO
    if f1 <= f0:
        return []
    if eje_franja == ia:
        caja = shapely.box(f0, -1e6, f1, 1e6)
    else:
        caja = shapely.box(-1e6, f0, 1e6, f1)
    trozo = shapely.intersection(poly, caja, grid_size=REJILLA)
    k = 0 if eje_k == ia else 1
    salida = []
    for g in getattr(trozo, "geoms", [trozo]):
        if g.geom_type == "Polygon" and g.area > AREA_MIN:
            x0, y0, x1, y1 = g.bounds
            salida.append((x0, x1) if k == 0 else (y0, y1))
    return salida


def prismas_se_cortan(n1, int1, ab1, s1, n2, int2, ab2, s2):
    if n1 == n2:
        return (_solape(int1, int2) > LARGO_MIN
                and shapely.intersection(s1, s2, grid_size=REJILLA).area > AREA_MIN)
    k = 3 - n1 - n2
    k1 = _proyeccion_franja(s1, ab1, n2, int2, k)
    if not k1:
        return False
    k2 = _proyeccion_franja(s2, ab2, n1, int1, k)
    return any(_solape(x, y) > LARGO_MIN for x in k1 for y in k2)


class Barrido:
    """Volumen que ocupa una placa (desplazada `desde`) al moverse `v` (eje)."""

    def __init__(self, perfil, desde, v):
        p = perfil
        self.n, self.ab = p.n, (p.a, p.b)
        eje = int(np.argmax(np.abs(v)))
        largo = v[eje]
        lo, hi = p.lo + desde[p.n], p.hi + desde[p.n]
        poly = affinity.translate(p.poly, desde[p.a], desde[p.b])
        if eje == p.n:
            self.intervalo = (lo + min(0, largo), hi + max(0, largo))
            self.poly = poly
        else:
            self.intervalo = (lo, hi)
            v2 = np.array([largo if eje == p.a else 0.0, largo if eje == p.b else 0.0])
            self.poly = minkowski_segmento(poly, v2)
        self.bb = [(p.bb[e][0] + desde[e] + min(0, v[e]), p.bb[e][1] + desde[e] + max(0, v[e]))
                   for e in range(3)]

    def choca(self, q):
        if any(self.bb[e][1] <= q.bb[e][0] + LARGO_MIN or q.bb[e][1] <= self.bb[e][0] + LARGO_MIN
               for e in range(3)):
            return False
        return prismas_se_cortan(self.n, self.intervalo, self.ab, self.poly,
                                 q.n, (q.lo, q.hi), (q.a, q.b), q.poly)


def choques_trayectoria(perfiles, moviles, vectores, presentes, planos=None, a_tope=()):
    """Piezas de `presentes` con las que chocan las `moviles` al recorrer
    los vectores (en orden, partiendo de la posición montada).

    Las parejas de `a_tope` se comprueban con los perfiles `planos` (las
    placas sin juntas): así se evalúa una unión que se va a pegar a tope.
    """
    choques = set()
    desde = np.zeros(3)
    for v in vectores:
        v = np.asarray(v, float)
        for pid in moviles:
            barridos = {}
            for q in presentes:
                if q in moviles or q in choques:
                    continue
                plano = frozenset((pid, q)) in a_tope
                fuente = planos if plano else perfiles
                if plano not in barridos:
                    barridos[plano] = Barrido(fuente[pid], desde, v)
                if barridos[plano].choca(fuente[q]):
                    choques.add(q)
        desde = desde + v
    return choques
