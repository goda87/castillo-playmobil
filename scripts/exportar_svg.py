"""Paso 2: plot de corte en SVG.

Lee out/manifest.json y las piezas con juntas (out/piezas/*.brep) y genera
un SVG por tablero en out/svg/<grosor>mm_hoja<N>.svg:

- Perfil 2D de cada pieza (corte por su plano medio).
- Compensación de kerf (el contorno crece kerf/2, los huecos encogen).
- Número de pieza (marcado vectorial, azul) fuera del material de la pieza:
  dentro de un hueco que se desecha o junto a ella en el tablero. Las
  piezas iguales (mismo perfil, girado o volteado) comparten número.
- Corte común: las parejas unidas por peine de esquina con el mismo grosor
  se colocan encajadas y su borde compartido se corta una sola vez (esas
  piezas no llevan compensación de kerf; la junta queda floja en kerf).
- Nesting por rectángulos (MaxRects, giros de 90°) en tableros de
  AnchoHoja x AltoHoja con MargenHoja libre en el perímetro.
- Orden de corte: marcado → huecos interiores → bordes compartidos →
  contornos exteriores.
- Zona de trama de las piezas con `Grabado` (`zona_grabado` en el
  manifiesto, y `zona_grabado_b` para la cara de abajo si `DosCaras`): la
  trama la dibuja después el paso `grabado`.

Actualiza el manifiesto con la colocación de cada pieza en su hoja.
Uso: freecadcmd scripts/exportar_svg.py
"""

import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import FreeCAD as App  # noqa: E402
import Part  # noqa: E402

import comun  # noqa: E402
import fc_comun  # noqa: E402
from fc_comun import V  # noqa: E402

TOL = 1e-4

# Fuente de trazo simple para los números (celda 0.6 x 1, avance 0.9).
DIGITOS = {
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
}
AVANCE = 0.9


# --- Geometría 2D -------------------------------------------------------------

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

    def matriz4(self):
        (a, b), (c, d) = self.r
        return [[a, b, 0, self.t[0]], [c, d, 0, self.t[1]], [0, 0, 1, 0], [0, 0, 0, 1]]


def rotacion(grados):
    c, s = math.cos(math.radians(grados)), math.sin(math.radians(grados))
    return T2(((round(c, 12), -round(s, 12)), (round(s, 12), round(c, 12))))


def traslacion(dx, dy):
    return T2(t=(dx, dy))


def puntos_hilo(hilo):
    pts = [(v.x, v.y) for v in hilo.discretize(Deflection=0.01)]
    if len(pts) > 1 and math.dist(pts[0], pts[-1]) < TOL:
        pts.pop()
    return pts


def cara_perfil(local, grosor):
    hilos = local.slice(V(0, 0, 1), grosor / 2)
    cara = Part.makeFace(hilos, "Part::FaceMakerBullseye")
    cara.translate(V(0, 0, -grosor / 2))
    return cara


def poligonos(cara):
    """(exterior, [huecos]) como listas de puntos 2D."""
    exterior = puntos_hilo(cara.OuterWire)
    huecos = [puntos_hilo(w) for w in cara.Wires if not w.isSame(cara.OuterWire)]
    return exterior, huecos


def unir(forma):
    """Une las caras coplanarias adyacentes (removeSplitter solo lo hace en láminas)."""
    if len(forma.Faces) <= 1:
        return forma
    return Part.Shell(forma.Faces).removeSplitter()


def cara_desde_puntos(pts):
    """Cara plana en z = 0 con normal +z (para que las fusiones se unan)."""
    cara = Part.Face(Part.makePolygon([V(x, y, 0) for x, y in pts] + [V(*pts[0], 0)]))
    if cara.normalAt(0, 0).z < 0:
        cara.reverse()
    return cara


def transformar_cara(cara, t):
    (a, b), (c, d) = t.r
    m = App.Matrix(a, b, 0, t.t[0], c, d, 0, t.t[1], 0, 0, 1, 0, 0, 0, 0, 1)
    f = cara.copy()
    f.transformShape(m)
    return f


def compensar_kerf(cara, kerf, pid, avisos):
    """Contorno hacia fuera kerf/2 (huecos hacia dentro).

    Primero con esquinas vivas; si OCC falla, con esquinas redondeadas
    (radio kerf/2, despreciable); si también falla, sin compensar.
    """
    for union in (2, 0):
        try:
            resultado = cara.makeOffset2D(kerf / 2, join=union)
            if len(resultado.Faces) == 1:
                return resultado.Faces[0]
        except Exception:
            pass
    avisos.append(f"{pid}: sin compensación de kerf (falló el offset)")
    return cara


# --- Número de pieza -----------------------------------------------------------

def trazos_numero(numero, altura):
    trazos, x = [], 0.0
    for ch in str(numero):
        for linea in DIGITOS[ch]:
            trazos.append([(x + px * altura, py * altura) for px, py in linea])
        x += AVANCE * altura
    return trazos, x - (AVANCE - 0.6) * altura


def colocar_numero(cara, numero, altura_max, cerca=None):
    """Busca dónde cabe el número dentro de la cara (lejos de sus bordes).

    Prueba primero las posiciones más cercanas a `cerca` (por defecto el
    centro de la cara). Devuelve (trazos, caja) o None.
    """
    bb = cara.BoundBox
    c = cerca if cerca is not None else cara.CenterOfMass
    for altura in (altura_max, altura_max * 0.75, altura_max * 0.5):
        trazos, ancho = trazos_numero(numero, altura)
        for giro in (0, 90):
            w, h = (ancho, altura) if giro == 0 else (altura, ancho)
            margen = max(1.0, altura * 0.3)
            paso = max(1.0, altura / 2)
            candidatos = []
            y = bb.YMin + margen
            while y + h + margen <= bb.YMax:
                x = bb.XMin + margen
                while x + w + margen <= bb.XMax:
                    candidatos.append((math.hypot(x + w / 2 - c.x, y + h / 2 - c.y), x, y))
                    x += paso
                y += paso
            for _, x, y in sorted(candidatos):
                muestras = [(x - margen + i * (w + 2 * margen) / 4, y - margen + k * (h + 2 * margen) / 2)
                            for i in range(5) for k in range(3)]
                if not all(cara.isInside(V(px, py, 0), 1e-6, True) for px, py in muestras):
                    continue
                caja = cara_desde_puntos([(x - margen, y - margen), (x + w + margen, y - margen),
                                          (x + w + margen, y + h + margen), (x - margen, y + h + margen)])
                if caja.cut(cara).Area < 1e-6:
                    t = traslacion(x, y) if giro == 0 else traslacion(x + w, y).compose(rotacion(90))
                    return [[t(p) for p in tr] for tr in trazos], caja
    return None


def rectangulo(x0, y0, x1, y1):
    return cara_desde_puntos([(x0, y0), (x1, y0), (x1, y1), (x0, y1)])


def etiquetar_unidad(u, numeros, p):
    """Coloca el número de cada pieza de la unidad donde no quede en la pieza.

    1. Dentro de un hueco de la propia pieza (el recorte se desecha).
    2. Fuera de la pieza, en un hueco libre del rectángulo de la unidad.
    3. Fuera de la pieza, en una franja que se añade debajo de la unidad.
    Siempre a una distancia >= margen del contorno de corte.
    Devuelve [(pid, trazos)] en coordenadas de la unidad.
    """
    altura = p["AlturaTexto"]
    franja = altura + 3.0
    caras_u = [c for _, _, c in u["piezas"]]
    union = caras_u[0] if len(caras_u) == 1 else unir(caras_u[0].fuse(caras_u[1:]))
    bb = union.BoundBox
    ocupado = []
    etiquetas = []

    def libre(zona):
        for caja in ocupado:
            zona = zona.cut(caja)
        return zona.Faces

    for pid, _, cara in u["piezas"]:
        numero = numeros[pid]
        c = cara.CenterOfMass
        huecos = sorted((Part.Face(w) for w in cara.Wires if not w.isSame(cara.OuterWire)),
                        key=lambda f: -f.Area)
        zonas = [f for h in huecos for f in libre(h)]
        fuera = libre(rectangulo(bb.XMin, bb.YMin, bb.XMax, bb.YMax).cut(union))
        zonas += sorted(fuera, key=lambda f: f.distToShape(Part.Vertex(c))[0])
        con_franja = libre(rectangulo(bb.XMin, bb.YMin - franja, bb.XMax, bb.YMax).cut(union))
        zonas += sorted(con_franja, key=lambda f: f.distToShape(Part.Vertex(c))[0])
        for zona in zonas:
            if zona.Area < altura * altura:
                continue
            r = colocar_numero(zona, numero, altura, cerca=c)
            if r is not None:
                trazos, caja = r
                etiquetas.append((pid, trazos))
                ocupado.append(caja)
                break
        else:
            raise RuntimeError(f"{pid}: no hay sitio para el número de pieza")
    return etiquetas


# --- Zona grabada (sillería) -----------------------------------------------------

def zona_grabado(pid, piezas, caras, globales, sil, cara_b=False):
    """Parte de la cara de arriba (o de abajo, `cara_b`) que lleva trama.

    Es el perfil menos lo que tapan las piezas que se apoyan en esa cara
    (con `MargenContacto`), encogido `MargenBorde` desde los cortes. Las
    piezas `Desmontable` (trancas, hojas, fachada izquierda) no tapan: se
    quitan o se abren y lo de detrás se ve. Lista
    de {"exterior", "huecos"} en coordenadas locales 2D (vistas desde
    arriba también la cara de abajo).
    """
    from shapely.geometry import Polygon
    from shapely.ops import unary_union

    x = piezas[pid]
    corte = -0.05 if cara_b else x["grosor"] + 0.05
    pl = fc_comun.placement_de_lista(x["colocacion"])
    ext, huecos = poligonos(caras[pid])
    zona = Polygon(ext, huecos).buffer(0)
    caja = globales[pid].BoundBox
    caja.enlarge(1.0)
    huellas = []
    for otra, forma in globales.items():
        if otra == pid or piezas[otra]["desmontable"] or not caja.intersect(forma.BoundBox):
            continue
        local = fc_comun.a_local(forma, pl)
        if not local.BoundBox.ZMin < corte < local.BoundBox.ZMax:
            continue
        hilos = local.slice(V(0, 0, 1), corte)
        if not hilos:
            continue
        seccion = Part.makeFace(hilos, "Part::FaceMakerBullseye")
        for f in seccion.Faces:
            e, hs = poligonos(f)
            huellas.append(Polygon(e, hs).buffer(0))
    if huellas:
        zona = zona.difference(unary_union(huellas).buffer(sil["MargenContacto"], join_style=2))
    zona = zona.buffer(-sil["MargenBorde"], join_style=2).simplify(0.02)
    partes = [zona] if zona.geom_type == "Polygon" else list(getattr(zona, "geoms", []))
    redondear = lambda pts: [[round(a, 3), round(b, 3)] for a, b in pts]  # noqa: E731
    return [{"exterior": redondear(z.exterior.coords[:-1]),
             "huecos": [redondear(h.coords[:-1]) for h in z.interiors]}
            for z in partes if z.geom_type == "Polygon" and z.area > 1.0]


# --- Piezas iguales ---------------------------------------------------------------

def firma(cara):
    huecos = sorted(round(Part.Face(w).Area, 1) for w in cara.Wires if not w.isSame(cara.OuterWire))
    return (round(cara.Area, 1), round(cara.OuterWire.Length, 1), tuple(huecos))


def congruentes(a, b, tol=0.05):
    """¿Coinciden los perfiles a y b girando o dando la vuelta a la pieza?"""
    pb = puntos_hilo(b.OuterWire)
    aristas_b = [(pb[i], pb[(i + 1) % len(pb)]) for i in range(len(pb))]
    for volteada in (False, True):
        cara = a
        if volteada:
            cara = a.mirror(V(0, 0, 0), V(1, 0, 0)).Faces[0]
            if cara.normalAt(0, 0).z < 0:
                cara.reverse()
        pa = puntos_hilo(cara.OuterWire)
        i = max(range(len(pa)), key=lambda k: math.dist(pa[k], pa[(k + 1) % len(pa)]))
        p0, p1 = pa[i], pa[(i + 1) % len(pa)]
        largo = math.dist(p0, p1)
        ang_a = math.atan2(p1[1] - p0[1], p1[0] - p0[0])
        candidatas = [e for e in aristas_b if abs(math.dist(*e) - largo) < 1e-3][:40]
        for q0, q1 in candidatas:
            for s0, s1 in ((q0, q1), (q1, q0)):
                giro = math.degrees(math.atan2(s1[1] - s0[1], s1[0] - s0[0]) - ang_a)
                r = rotacion(giro)
                rp = r(p0)
                t = T2(r.r, (s0[0] - rp[0], s0[1] - rp[1]))
                movida = transformar_cara(cara, t)
                if movida.cut(b).Area < tol and b.cut(movida).Area < tol:
                    return True
    return False


def agrupar_iguales(piezas, caras):
    """Número por grupo de piezas iguales (mismo grosor y mismo perfil)."""
    grupos = []  # [(grosor, firma, cara, [ids])]
    for x in piezas:
        cara, f = caras[x["id"]], firma(caras[x["id"]])
        for g in grupos:
            if g[0] == x["grosor"] and g[1] == f and congruentes(cara, g[2]):
                g[3].append(x["id"])
                break
        else:
            grupos.append((x["grosor"], f, cara, [x["id"]]))
    numeros = {pid: n for n, g in enumerate(grupos, 1) for pid in g[3]}
    return numeros, [g[3] for g in grupos]


# --- Corte común ----------------------------------------------------------------

def dir2(rot_inv, v):
    w = rot_inv.multVec(V(*v))
    return (w.x, w.y), abs(w.z)


def punto2(pl_inv, p):
    w = pl_inv.multVec(p)
    return (w.x, w.y)


def transformacion_pareja(j, pa, pb):
    """T2 que lleva B (coordenadas locales) a encajar con A, o None."""
    if j["tipo"] != "esquina":
        return None
    d, u, m = V(*j["d"]), V(*j["u"]), V(*j["m"])
    pla = fc_comun.placement_de_lista(pa["colocacion"])
    plb = fc_comun.placement_de_lista(pb["colocacion"])
    ia, ib = pla.inverse(), plb.inverse()
    # Las lengüetas de B rellenan las muescas de A: la base de las lengüetas
    # (línea de contacto de B) cae sobre el borde exterior de la franja y
    # apuntan hacia dentro de A.
    hacia_dentro = 1 if j["u_interior"] > j["u_borde"] else -1
    da, e1 = dir2(ia.Rotation, d)
    ta, e2 = dir2(ia.Rotation, u * hacia_dentro)
    db, e3 = dir2(ib.Rotation, d)
    tb, e4 = dir2(ib.Rotation, -m)
    if max(e1, e2, e3, e4) > 1e-6:
        return None
    # R = [da ta] [db tb]^-1 (bases ortonormales).
    det_a = da[0] * ta[1] - da[1] * ta[0]
    det_b = db[0] * tb[1] - db[1] * tb[0]
    if det_a * det_b < 0:
        return None  # haría falta dar la vuelta a B
    r = ((da[0] * db[0] + ta[0] * tb[0], da[0] * db[1] + ta[0] * tb[1]),
         (da[1] * db[0] + ta[1] * tb[0], da[1] * db[1] + ta[1] * tb[1]))
    s = j["s0"]
    pa_ = punto2(ia, d * s + u * j["u_borde"] + m * j["plano"])
    pb_ = punto2(ib, d * s + u * ((j["u0"] + j["u1"]) / 2) + m * j["plano"])
    rp = T2(r)(pb_)
    return T2(r, (pa_[0] - rp[0], pa_[1] - rp[1]))


def rect_a(ia, d, u, m, plano, s_ini, s_fin, u_ini, u_fin):
    esquinas = [d * s + u * uu + m * plano
                for s, uu in ((s_ini, u_ini), (s_fin, u_ini), (s_fin, u_fin), (s_ini, u_fin))]
    return cara_desde_puntos([punto2(ia, q) for q in esquinas])


def relleno_a(j, pa, holgura):
    """Zona de A que ocupa la franja de la junta, incluida la holgura.

    En corte común el borde compartido es el contorno de las lengüetas de B,
    así que A recupera la franja entera y el sobrecorte de sus muescas.
    """
    d, u, m = V(*j["d"]), V(*j["u"]), V(*j["m"])
    ia = fc_comun.placement_de_lista(pa["colocacion"]).inverse()
    h = holgura / 2
    dentro = 1 if j["u_interior"] > j["u_borde"] else -1
    u_fin = j["u_interior"] + dentro * h
    caras = [rect_a(ia, d, u, m, j["plano"], j["s0"], j["s1"], j["u_borde"], u_fin)]
    n, largo = j["segmentos"], j["s1"] - j["s0"]
    for i in (range(1, n, 2) if n >= 3 else [0]):
        s_ini = j["s0"] + i * largo / n - (h if n >= 3 else 0)
        s_fin = j["s0"] + (i + 1) * largo / n + (h if n >= 3 else 0)
        caras.append(rect_a(ia, d, u, m, j["plano"], s_ini, s_fin, j["u_borde"], u_fin))
    return unir(caras[0].fuse(caras[1:]))


def buscar_parejas(manifiesto, caras, p):
    por_id = {x["id"]: x for x in manifiesto["piezas"]}
    juntas = sorted((j for j in manifiesto["juntas"] if j["tipo"] == "esquina"),
                    key=lambda j: -(j["s1"] - j["s0"]))
    usadas, parejas = set(), []
    for j in juntas:
        a, b = por_id[j["A"]], por_id[j["B"]]
        if a["id"] in usadas or b["id"] in usadas or a["grosor"] != b["grosor"]:
            continue
        if a["desmontable"] or b["desmontable"] or j["lenguetas"] == 0:
            continue
        t = transformacion_pareja(j, a, b)
        if t is None:
            continue
        cara_a = unir(caras[a["id"]].fuse(relleno_a(j, a, p["Holgura"])))
        cara_b = transformar_cara(caras[b["id"]], t)
        cara_a = unir(cara_a.cut(cara_b))
        if len(cara_a.Faces) != 1 or cara_a.common(cara_b).Area > 0.01:
            continue
        cara_a = cara_a.Faces[0]
        comp = Part.makeCompound([cara_a, cara_b]).BoundBox
        suma = caras[a["id"]].BoundBox.XLength * caras[a["id"]].BoundBox.YLength + \
            caras[b["id"]].BoundBox.XLength * caras[b["id"]].BoundBox.YLength
        if comp.XLength * comp.YLength > 1.3 * suma:
            continue
        util_w = p["AnchoHoja"] - 2 * p["MargenHoja"]
        util_h = p["AltoHoja"] - 2 * p["MargenHoja"]
        lados = sorted((comp.XLength, comp.YLength))
        if lados[0] > min(util_w, util_h) or lados[1] > max(util_w, util_h):
            continue
        usadas.update((a["id"], b["id"]))
        parejas.append({"A": a["id"], "B": b["id"], "tB": t, "cara_a": cara_a, "cara_b": cara_b})
    return parejas


# --- Segmentos compartidos --------------------------------------------------------

def segmentos(poli):
    return [(poli[i], poli[(i + 1) % len(poli)]) for i in range(len(poli))]


def sobre_segmento(p, a, b):
    ab = (b[0] - a[0], b[1] - a[1])
    largo2 = ab[0] ** 2 + ab[1] ** 2
    if largo2 < TOL ** 2:
        return False
    t = ((p[0] - a[0]) * ab[0] + (p[1] - a[1]) * ab[1]) / largo2
    if t <= 1e-9 or t >= 1 - 1e-9:
        return False
    proy = (a[0] + t * ab[0], a[1] + t * ab[1])
    return math.dist(p, proy) < 1e-3


def partir(segs, puntos):
    salida = []
    for a, b in segs:
        cortes = [p for p in puntos if sobre_segmento(p, a, b)]
        cortes.sort(key=lambda p: math.dist(a, p))
        cadena = [a] + cortes + [b]
        salida += [(cadena[i], cadena[i + 1]) for i in range(len(cadena) - 1)
                   if math.dist(cadena[i], cadena[i + 1]) > TOL]
    return salida


def clave(a, b):
    ka = (round(a[0], 3), round(a[1], 3))
    kb = (round(b[0], 3), round(b[1], 3))
    return (ka, kb) if ka <= kb else (kb, ka)


def encadenar(segs):
    """Une segmentos sueltos en polilíneas abiertas."""
    restantes = list(segs)
    cadenas = []
    while restantes:
        a, b = restantes.pop(0)
        cadena = [a, b]
        crecio = True
        while crecio:
            crecio = False
            for i, (p, q) in enumerate(restantes):
                if math.dist(p, cadena[-1]) < 1e-3:
                    cadena.append(q)
                elif math.dist(q, cadena[-1]) < 1e-3:
                    cadena.append(p)
                elif math.dist(q, cadena[0]) < 1e-3:
                    cadena.insert(0, p)
                elif math.dist(p, cadena[0]) < 1e-3:
                    cadena.insert(0, q)
                else:
                    continue
                restantes.pop(i)
                crecio = True
                break
        cadenas.append(cadena)
    return cadenas


def trayectorias_pareja(ext_a, ext_b):
    """Separa los contornos de la pareja en compartido y propio de cada uno."""
    sa = partir(segmentos(ext_a), ext_b)
    sb = partir(segmentos(ext_b), ext_a)
    claves_b = {clave(a, b) for a, b in sb}
    compartidos = [s for s in sa if clave(*s) in claves_b]
    kc = {clave(*s) for s in compartidos}
    solo_a = [s for s in sa if clave(*s) not in kc]
    solo_b = [s for s in sb if clave(*s) not in kc]
    return encadenar(compartidos), encadenar(solo_a), encadenar(solo_b)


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


def anidar_con_orden(unidades, p, orden):
    sep, margen = p["SeparacionPiezas"], p["MargenHoja"]
    ancho = p["AnchoHoja"] - 2 * margen + sep
    alto = p["AltoHoja"] - 2 * margen + sep
    hojas, colocacion = [], {}
    for k, u in sorted(enumerate(unidades), key=lambda ku: orden(ku[1])):
        w, h = u["w"] + sep, u["h"] + sep
        if (w > ancho or h > alto) and (h > ancho or w > alto):
            raise RuntimeError(f"La pieza {u['nombre']} ({u['w']:.1f} x {u['h']:.1f} mm) "
                               f"no cabe en el tablero útil")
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
    return (len(hojas), min(ocupacion)), colocacion


def anidar(unidades, p):
    """Prueba varios órdenes de colocación y se queda con el mejor."""
    mejor = min((anidar_con_orden(unidades, p, o) for o in comun.progreso(ORDENES, "Nesting (órdenes)")),
                key=lambda r: r[0])
    (n_hojas, _), colocacion = mejor
    for k, u in enumerate(unidades):
        u["hoja"], u["x"], u["y"], u["giro"] = colocacion[k]
    return n_hojas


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


def main():
    comun.asegurar_dirs()
    for f in os.listdir(comun.DIR_SVG):
        if f.endswith(".svg"):
            os.remove(os.path.join(comun.DIR_SVG, f))
    man = comun.leer_manifiesto()
    p = man["parametros"]
    avisos = []
    if p["SeparacionPiezas"] < comun.SEPARACION_MINIMA:
        avisos.append(f"SeparacionPiezas = {p['SeparacionPiezas']:g} mm en el modelo; "
                      f"se usa el mínimo de {comun.SEPARACION_MINIMA:g} mm")
        p["SeparacionPiezas"] = comun.SEPARACION_MINIMA
    formas = fc_comun.cargar_piezas_locales(man)
    piezas = {x["id"]: x for x in man["piezas"]}

    caras = {pid: cara_perfil(formas[pid], piezas[pid]["grosor"])
             for pid in comun.progreso(list(piezas), "Perfiles 2D")}
    for pid, cara in caras.items():
        if abs(cara.Area * piezas[pid]["grosor"] - piezas[pid]["volumen"]) > 0.5:
            raise RuntimeError(f"{pid}: el perfil 2D no coincide con el volumen (no es una placa)")

    grabadas = [pid for pid in piezas if piezas[pid]["grabado"]]
    if grabadas:
        globales = {pid: fc_comun.a_global(formas[pid], fc_comun.placement_de_lista(
            piezas[pid]["colocacion"])) for pid in piezas}
        sil = man.get("silleria") or {k: v for k, (v, _, _) in comun.PARAMETROS_SILLERIA.items()}
        for pid in comun.progreso(grabadas, "Zonas de grabado", detalle=lambda x: piezas[x]["nombre"]):
            piezas[pid]["zona_grabado"] = zona_grabado(pid, piezas, caras, globales, sil)
            if piezas[pid].get("dos_caras"):
                piezas[pid]["zona_grabado_b"] = zona_grabado(pid, piezas, caras, globales, sil, True)
            if not piezas[pid]["zona_grabado"]:
                avisos.append(f"{pid} ({piezas[pid]['nombre']}): Grabado, pero no queda cara "
                              f"libre para la trama")

    parejas = buscar_parejas(man, caras, p) if p.get("CorteComun") else []
    en_pareja = {x["A"] for x in parejas} | {x["B"] for x in parejas}

    # Unidades de nesting: geometría en coordenadas de unidad.
    unidades = []
    for par in parejas:
        unidades.append({"nombre": f"{piezas[par['A']]['nombre']}+{piezas[par['B']]['nombre']}",
                         "piezas": [(par["A"], T2(), par["cara_a"]),
                                    (par["B"], par["tB"], par["cara_b"])],
                         "pareja": True})
    for pid in comun.progreso(list(piezas), "Compensando el kerf"):
        if pid in en_pareja:
            continue
        cara = caras[pid]
        if p["Kerf"] > 0:
            cara = compensar_kerf(cara, p["Kerf"], pid, avisos)
        unidades.append({"nombre": piezas[pid]["nombre"], "piezas": [(pid, T2(), cara)],
                         "pareja": False})

    numeros, grupos = agrupar_iguales(man["piezas"], caras)
    for u in comun.progreso(unidades, "Números de pieza", detalle=lambda u: u["nombre"]):
        u["etiquetas"] = etiquetar_unidad(u, numeros, p)
        bb = Part.makeCompound([c for _, _, c in u["piezas"]]).BoundBox
        for _, trazos in u["etiquetas"]:
            for x, y in (q for tr in trazos for q in tr):
                bb.add(V(x, y, 0))
        u["bb"] = bb
        u["w"], u["h"] = bb.XLength, bb.YLength

    hojas_manifiesto, colocaciones = [], {}
    for grosor in sorted({x["grosor"] for x in piezas.values()}):
        grupo = [u for u in unidades if piezas[u["piezas"][0][0]]["grosor"] == grosor]
        n_hojas = anidar(grupo, p)
        for h in range(n_hojas):
            nombre = f"{grosor:g}mm_hoja{h + 1}.svg"
            trayectorias = {"marcado": [], "huecos": [], "compartido": [], "exterior": []}
            ids_hoja = []
            for u in (u for u in grupo if u["hoja"] == h):
                # unidad → hoja: bb.min al origen, giro, y posición
                t_u = traslacion(-u["bb"].XMin, -u["bb"].YMin)
                if u["giro"]:
                    t_u = traslacion(u["h"], 0).compose(rotacion(90)).compose(t_u)
                t_u = traslacion(u["x"], u["y"]).compose(t_u)
                exteriores = []
                for pid, t_p, cara in u["piezas"]:
                    ids_hoja.append(pid)
                    t_total = t_u.compose(t_p)
                    colocaciones[pid] = (nombre, h, t_total)
                    cara_hoja = transformar_cara(cara, t_u)
                    ext, huecos = poligonos(cara_hoja)
                    exteriores.append((pid, ext))
                    for hueco in huecos:
                        trayectorias["huecos"].append((pid, "hueco", hueco, True))
                for pid, trazos in u["etiquetas"]:
                    for tr in trazos:
                        trayectorias["marcado"].append((pid, "numero", [t_u(q) for q in tr], False))
                if u["pareja"]:
                    (ida, ea), (idb, eb) = exteriores
                    comp, solo_a, solo_b = trayectorias_pareja(ea, eb)
                    for c in comp:
                        trayectorias["compartido"].append((f"{ida}+{idb}", "compartido", c, False))
                    for pid, cadenas in ((ida, solo_a), (idb, solo_b)):
                        for c in cadenas:
                            cerrada = math.dist(c[0], c[-1]) < 1e-3
                            trayectorias["exterior"].append(
                                (pid, "exterior", c[:-1] if cerrada else c, cerrada))
                else:
                    for pid, ext in exteriores:
                        trayectorias["exterior"].append((pid, "exterior", ext, True))

            lista, orden = [], 0
            for tipo in ("marcado", "huecos", "compartido", "exterior"):
                for pid, clase, pts, cerrada in trayectorias[tipo]:
                    orden += 1
                    lista.append({"capa": "marcado" if tipo == "marcado" else "corte",
                                  "orden": orden, "pieza": pid, "tipo": clase,
                                  "cerrada": cerrada, "puntos": pts})
            for t in lista:
                for x, y in t["puntos"]:
                    if not (p["MargenHoja"] - 1e-6 <= x <= p["AnchoHoja"] - p["MargenHoja"] + 1e-6
                            and p["MargenHoja"] - 1e-6 <= y <= p["AltoHoja"] - p["MargenHoja"] + 1e-6):
                        raise RuntimeError(f"{nombre}: geometría fuera del área útil ({x:.2f}, {y:.2f})")
            escribir_svg(os.path.join(comun.DIR_SVG, nombre), p["AnchoHoja"], p["AltoHoja"],
                         f"Castillo Playmobil - {grosor:g} mm - hoja {h + 1}", lista)
            corte = sum(comun.longitud(t["puntos"], t["cerrada"]) for t in lista if t["capa"] == "corte")
            marcado = sum(comun.longitud(t["puntos"], t["cerrada"]) for t in lista if t["capa"] == "marcado")
            hojas_manifiesto.append({
                "archivo": nombre, "grosor": grosor, "indice": len(hojas_manifiesto),
                "piezas": ids_hoja, "trayectorias": len(lista),
                "longitud_corte": corte, "longitud_marcado": marcado,
            })
            print(f"{nombre}: {len(ids_hoja)} piezas, {len(lista)} trayectorias, "
                  f"{corte / 1000:.2f} m de corte")

    indice_hoja = {h["archivo"]: h["indice"] for h in hojas_manifiesto}
    for x in man["piezas"]:
        x["numero"] = numeros[x["id"]]
        nombre, _, t = colocaciones[x["id"]]
        x["hoja"] = {"archivo": nombre, "indice": indice_hoja[nombre], "matriz": t.matriz4(),
                     "corte_comun": x["id"] in en_pareja}
    man["hojas"] = hojas_manifiesto
    man["corte_comun"] = [[par["A"], par["B"]] for par in parejas]
    man["grupos"] = [{"numero": numeros[ids[0]], "piezas": ids, "grosor": piezas[ids[0]]["grosor"],
                      "nombre": piezas[ids[0]]["label"]} for ids in grupos]
    man["avisos_svg"] = avisos
    comun.escribir_manifiesto(man)
    print(f"{len(hojas_manifiesto)} hojas, {len(parejas)} parejas con corte común, "
          f"{len(grupos)} piezas distintas (numeradas 1–{len(grupos)}).")
    for a in avisos:
        print("AVISO:", a)


if fc_comun.es_script_principal(__file__):
    fc_comun.ejecutar(main)
