"""Paso 2 del despiece: piezas en 2D, listas para colocarlas en cualquier tablero.

Lee el manifiesto del elemento y sus piezas con juntas (piezas/*.brep) y
prepara, sin saber aún en qué tablero irán:

- Perfil 2D de cada pieza (corte por su plano medio), a su medida: el kerf
  lo compensa cortar.py (kerf.py), así que no depende del láser.
- Número de pieza: las piezas iguales (mismo perfil, girado o volteado)
  comparten número; delante va el prefijo del elemento (S3 = pieza 3 de la
  silla; el castillo no lleva prefijo).
- Corte común: las parejas unidas por peine de esquina con el mismo grosor
  se colocan encajadas y su borde compartido se corta una sola vez (cortar.py
  no compensa el kerf de esas piezas; la junta queda floja en kerf).
  Cada pieza de una pareja tiene además su unidad suelta de reserva, por si
  la pareja no cabe en el tablero que se pida.
- Unidades de nesting: una pieza suelta o una pareja, con sus trayectorias
  (huecos, compartido, contorno) y el número de cada pieza (marcado
  vectorial) ya colocado fuera del material: dentro de un hueco que se
  desecha o junto a la pieza, dentro de la caja de la unidad, a ≥ 1 mm +
  comun.KERF_MAX/2 de la pieza (a ≥ 1 mm del corte con cualquier kerf).
- Zona de trama de las piezas con `Grabado` (`zona_grabado` en el
  manifiesto, y `zona_grabado_b` para la cara de abajo si `DosCaras`): la
  trama la dibuja después el paso `grabado`.

Salida: unidades.json (las unidades, en mm, coordenadas de la unidad) y el
manifiesto con `numero`, `etiqueta` y las zonas de grabado de cada pieza y
`grupos`. El nesting y los SVG los hace cortar.py.
Uso: CASTILLO_ELEMENTO=silla CASTILLO_OUT=out/elementos/silla freecadcmd scripts/despiece_2d.py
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
from nesting import T2, rotacion, traslacion, trazos_texto  # noqa: E402,F401

TOL = 1e-4

# --- Geometría 2D -------------------------------------------------------------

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


def _es_circulo(hilo):
    return len(hilo.Edges) == 1 and isinstance(hilo.Edges[0].Curve, Part.Circle)


def _offset_circulo(hilo, delta):
    c = hilo.Edges[0].Curve
    return Part.Wire([Part.Circle(c.Center, V(0, 0, 1), c.Radius + delta).toShape()])


def compensar_kerf(cara, kerf, pid, avisos):
    """Contorno hacia fuera kerf/2 (huecos hacia dentro), con OCC.

    El corte usa kerf.desplazar (Python puro); esta la usa validar.py para
    comprobar los contornos de los SVG con un cálculo independiente.

    Los hilos circulares completos se compensan analíticamente (r ± kerf/2), porque
    `makeOffset2D` de OCC invierte el sentido de los círculos cuyo eje apunta en −z
    (agrandando esos taladros en vez de encogerlos, o encogiendo los discos volteados).
    En el resto se prueba primero con esquinas vivas y, si OCC falla, con esquinas
    redondeadas (radio kerf/2, despreciable), con la cara tal cual y dada la vuelta y
    en los dos sentidos, comprobando que el contorno crezca y los huecos encojan.
    """
    ow = cara.OuterWire
    huecos = [w for w in cara.Wires if not w.isSame(ow)]
    huecos_circ = [w for w in huecos if _es_circulo(w) and w.Edges[0].Curve.Radius > kerf / 2]
    huecos_otros = [w for w in huecos if w not in huecos_circ]

    if _es_circulo(ow) and not huecos_otros:
        hilos = [_offset_circulo(ow, kerf / 2)] + [_offset_circulo(w, -kerf / 2) for w in huecos_circ]
        f = Part.makeFace(hilos, "Part::FaceMakerBullseye")
        if f.normalAt(0, 0).z < 0:
            f.reverse()
        return f

    base = Part.makeFace([ow] + huecos_otros, "Part::FaceMakerBullseye") if huecos_circ else cara
    if base.normalAt(0, 0).z < 0:
        base.reverse()
    a_ext0 = Part.Face(base.OuterWire).Area
    a_huecos0 = a_ext0 - base.Area
    invertida = base.copy()
    invertida.reverse()
    for union in (2, 0):
        for c, d in ((base, kerf / 2), (base, -kerf / 2), (invertida, kerf / 2), (invertida, -kerf / 2)):
            try:
                resultado = c.makeOffset2D(d, join=union)
            except Exception:
                continue
            if len(resultado.Faces) != 1 or resultado.Faces[0].Area <= base.Area:
                continue      # tiene que crecer
            f = resultado.Faces[0]
            a_ext1 = Part.Face(f.OuterWire).Area
            if a_ext1 <= a_ext0 or (huecos_otros and a_ext1 - f.Area >= a_huecos0):
                continue      # el contorno tiene que crecer y los huecos encoger
            if huecos_circ:
                hilos = list(f.Wires) + [_offset_circulo(w, -kerf / 2) for w in huecos_circ]
                f = Part.makeFace(hilos, "Part::FaceMakerBullseye")
            if f.normalAt(0, 0).z < 0:
                f.reverse()
            return f
    # Último recurso: el polígono discretizado con shapely, esquinas en inglete.
    from shapely.geometry import Polygon
    ext, huecos_pts = poligonos(cara)
    poly = Polygon(ext, huecos_pts).buffer(kerf / 2, join_style=2, mitre_limit=10)
    if poly.geom_type == "Polygon" and poly.area > cara.Area:
        f = cara_desde_puntos(list(poly.exterior.coords)[:-1])
        for h in poly.interiors:
            f = f.cut(cara_desde_puntos(list(h.coords)[:-1]))
        if len(f.Faces) == 1:
            f = f.Faces[0]
            if f.normalAt(0, 0).z < 0:
                f.reverse()
            return f
    avisos.append(f"{pid}: sin compensación de kerf (falló el offset)")
    return cara


# --- Número de pieza -----------------------------------------------------------

def colocar_numero(cara, numero, altura_max, cerca=None):
    """Busca dónde cabe el número dentro de la cara (lejos de sus bordes).

    Prueba primero las posiciones más cercanas a `cerca` (por defecto el
    centro de la cara). Devuelve (trazos, caja) o None.
    """
    bb = cara.BoundBox
    c = cerca if cerca is not None else cara.CenterOfMass
    for altura in (altura_max, altura_max * 0.75, altura_max * 0.5):
        trazos, ancho = trazos_texto(numero, altura)
        for giro in (0, 90):
            w, h = (ancho, altura) if giro == 0 else (altura, ancho)
            # el corte crece hasta KERF_MAX/2 hacia el número
            margen = max(1.0, altura * 0.3) + comun.KERF_MAX / 2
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
    Siempre a una distancia >= margen de la pieza a su medida (ver colocar_numero).
    Devuelve [(pid, trazos)] en coordenadas de la unidad.
    """
    altura = p["AlturaTexto"]
    franja = altura + 3.0 + comun.KERF_MAX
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
        # (si la pareja no cabe en el tablero, cortar.py usa las piezas sueltas de reserva)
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


# --- Unidades de nesting --------------------------------------------------------------

def redondear(pts):
    return [[round(x, 4), round(y, 4)] for x, y in pts]


def trayectorias_unidad(u):
    """Trayectorias de corte y marcado de la unidad, en sus coordenadas, en orden de corte
    (números → huecos → compartido → contornos)."""
    tr = {"numero": [], "hueco": [], "compartido": [], "exterior": []}
    exteriores = []
    for pid, _, cara in u["piezas"]:
        ext, huecos = poligonos(cara)
        exteriores.append((pid, ext))
        tr["hueco"] += [{"pieza": pid, "cerrada": True, "puntos": h} for h in huecos]
    for pid, trazos in u["etiquetas"]:
        tr["numero"] += [{"pieza": pid, "cerrada": False, "puntos": t} for t in trazos]
    if u["pareja"]:
        (ida, ea), (idb, eb) = exteriores
        comp, solo_a, solo_b = trayectorias_pareja(ea, eb)
        tr["compartido"] += [{"pieza": f"{ida}+{idb}", "cerrada": False, "puntos": c} for c in comp]
        for pid, cadenas in ((ida, solo_a), (idb, solo_b)):
            for c in cadenas:
                cerrada = math.dist(c[0], c[-1]) < 1e-3
                tr["exterior"].append({"pieza": pid, "cerrada": cerrada,
                                       "puntos": c[:-1] if cerrada else c})
    else:
        tr["exterior"] += [{"pieza": pid, "cerrada": True, "puntos": ext} for pid, ext in exteriores]
    salida = []
    for tipo in ("numero", "hueco", "compartido", "exterior"):
        for t in tr[tipo]:
            salida.append({"tipo": tipo, "pieza": t["pieza"], "cerrada": t["cerrada"],
                           "puntos": redondear(t["puntos"])})
    return salida


def unidad_json(ident, u, piezas, extra=None):
    bb = u["bb"]
    d = {"id": ident, "nombre": u["nombre"], "grosor": piezas[u["piezas"][0][0]]["grosor"],
         "pareja": u["pareja"], "piezas": [{"id": pid, "t": t.lista()} for pid, t, _ in u["piezas"]],
         "caja": [round(bb.XMin, 4), round(bb.YMin, 4), round(bb.XMax, 4), round(bb.YMax, 4)],
         "trayectorias": trayectorias_unidad(u)}
    d.update(extra or {})
    return d


def preparar_unidad(u, numeros, p):
    u["etiquetas"] = etiquetar_unidad(u, numeros, p)
    bb = Part.makeCompound([c for _, _, c in u["piezas"]]).BoundBox
    for _, trazos in u["etiquetas"]:
        for x, y in (q for tr in trazos for q in tr):
            bb.add(V(x, y, 0))
    u["bb"] = bb


def main():
    comun.asegurar_dirs()
    man = comun.leer_manifiesto()
    p = man["parametros"]
    avisos = []
    formas = fc_comun.cargar_piezas_locales(man)
    piezas = {x["id"]: x for x in man["piezas"]}
    prefijo = comun.ELEMENTOS.get(man.get("elemento", "castillo"), {}).get("prefijo", "")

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

    numeros, grupos = agrupar_iguales(man["piezas"], caras)
    etiquetas = {pid: f"{prefijo}{n}" for pid, n in numeros.items()}
    parejas = buscar_parejas(man, caras, p) if p.get("CorteComun") else []
    en_pareja = {x["A"] for x in parejas} | {x["B"] for x in parejas}

    # Unidades: parejas de corte común y piezas sueltas, a su medida (el kerf lo compensa
    # cortar.py). Las piezas de una pareja tienen también su unidad suelta, de reserva.
    sueltas = {pid: {"nombre": piezas[pid]["nombre"], "piezas": [(pid, T2(), caras[pid])], "pareja": False}
               for pid in piezas}
    unidades = []
    todas = [(par, {"nombre": f"{piezas[par['A']]['nombre']}+{piezas[par['B']]['nombre']}",
                    "piezas": [(par["A"], T2(), par["cara_a"]), (par["B"], par["tB"], par["cara_b"])],
                    "pareja": True}) for par in parejas] + [(None, u) for u in sueltas.values()]
    ids_pareja = {}
    for par, u in comun.progreso(todas, "Números de pieza", detalle=lambda x: x[1]["nombre"]):
        preparar_unidad(u, etiquetas, p)
        ident = f"U{len(unidades) + 1:03d}"
        if par is not None:
            ids_pareja[par["A"]] = ids_pareja[par["B"]] = ident
            unidades.append(unidad_json(ident, u, piezas))
        else:
            pid = u["piezas"][0][0]
            extra = {"reserva_de": ids_pareja[pid]} if pid in en_pareja else {}
            unidades.append(unidad_json(ident, u, piezas, extra))

    for x in man["piezas"]:
        x["numero"] = numeros[x["id"]]
        x["etiqueta"] = etiquetas[x["id"]]
        x["corte_comun"] = x["id"] in en_pareja
        x["area_perfil"] = round(caras[x["id"]].Area, 3)
    man["grupos"] = [{"numero": numeros[ids[0]], "etiqueta": etiquetas[ids[0]], "piezas": ids,
                      "grosor": piezas[ids[0]]["grosor"], "nombre": piezas[ids[0]]["label"]}
                     for ids in grupos]
    man["corte_comun"] = [[par["A"], par["B"]] for par in parejas]
    man["avisos_svg"] = avisos
    comun.escribir_json(os.path.join(comun.OUT, "unidades.json"), {"unidades": unidades})
    comun.escribir_manifiesto(man)
    print(f"{len(unidades)} unidades de nesting ({len(parejas)} parejas con corte común), "
          f"{len(grupos)} piezas distintas (números {etiquetas[grupos[0][0]]}–{etiquetas[grupos[-1][0]]}).")
    for a in avisos:
        print("AVISO:", a)


if fc_comun.es_script_principal(__file__):
    fc_comun.ejecutar(main)
