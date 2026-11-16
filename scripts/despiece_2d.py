"""Paso 2 del despiece: piezas en 2D, listas para colocarlas en cualquier tablero.

Lee el manifiesto del elemento y sus piezas con juntas (piezas/*.brep) y
prepara, sin saber aún en qué tablero irán:

- Perfil 2D de cada pieza (corte por su plano medio), a su medida: el kerf
  lo compensa cortar.py (kerf.py), así que no depende del láser.
- Número de pieza: las piezas iguales (mismo perfil, girado o volteado)
  comparten número; delante va el prefijo del elemento (S3 = pieza 3 de la
  silla; el castillo no lleva prefijo).
- Corte común: las piezas unidas por peine de esquina con el mismo grosor
  se pueden colocar encajadas, desplegadas en el plano, y cortar su borde
  compartido una sola vez (cortar.py no compensa el kerf de esas piezas; la
  junta queda floja en 2 × kerf). Se preparan tres planes de unidades:
  `no` (todas sueltas), `parejas` (de dos en dos, cada pieza en una como
  mucho) y `racimos` (árboles de juntas desplegadas, como el desarrollo de
  una caja); cuál se usa lo decide el corte, elemento por elemento
  ([corte_comun] de laser.ini, --corte-comun). Cada racimo tiene de reserva
  sus parejas (y sus piezas sueltas) y cada pareja sus dos piezas, por si no
  caben en el tablero que se pida.
- Unidades de nesting: una pieza suelta, una pareja o un racimo, con sus
  trayectorias (huecos, compartido, contorno) y el número de cada pieza (marcado
  vectorial) ya colocado fuera del material: dentro de un hueco que se
  desecha o junto a la pieza, dentro de la caja de la unidad, a ≥ 1 mm +
  comun.KERF_MAX/2 de la pieza (a ≥ 1 mm del corte con cualquier kerf).
- Zona de trama de las piezas con `Grabado` (`zona_grabado` en el
  manifiesto, y `zona_grabado_b` para la cara de abajo si `DosCaras`): la
  trama la dibuja después el paso `grabado`.

Salida: unidades.json (las unidades, en mm, coordenadas de la unidad, y los
planes `no`, `parejas` y `racimos`: qué unidades cubren todas las piezas) y el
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


RATIO_CAJA = 1.3   # caja de una pareja o un racimo / suma de las cajas de sus piezas (como mucho)


def juntas_desplegables(manifiesto):
    """Juntas de esquina que se pueden cortar con un solo borde, de la más larga a la más
    corta: [(junta, T2 que lleva B, en sus coordenadas locales, a encajar con A)]. Hace falta
    el mismo grosor, que ninguna sea desmontable, lengüetas y no tener que voltear B."""
    por_id = {x["id"]: x for x in manifiesto["piezas"]}
    salida = []
    for j in sorted((j for j in manifiesto["juntas"] if j["tipo"] == "esquina"),
                    key=lambda j: -(j["s1"] - j["s0"])):
        a, b = por_id[j["A"]], por_id[j["B"]]
        if a["grosor"] != b["grosor"] or a["desmontable"] or b["desmontable"] or j["lenguetas"] == 0:
            continue
        t = transformacion_pareja(j, a, b)
        if t is not None:
            salida.append((j, t))
    return salida


def solapan(fa, fb):
    ba, bb = fa.BoundBox, fb.BoundBox
    if ba.XMin > bb.XMax - 1e-6 or bb.XMin > ba.XMax - 1e-6 or \
            ba.YMin > bb.YMax - 1e-6 or bb.YMin > ba.YMax - 1e-6:
        return False
    return fa.common(fb).Area > 0.01


def desplegable(colocadas, caras, nuevas):
    """¿Las piezas `nuevas` del grupo ({pieza: T2}) no pisan a las demás y el grupo no
    desperdicia mucho tablero (RATIO_CAJA)?"""
    fs = {q: transformar_cara(caras[q], t) for q, t in colocadas.items()}
    for q in nuevas:
        for r in fs:
            if r != q and (r not in nuevas or r > q) and solapan(fs[q], fs[r]):
                return False
    caja = Part.makeCompound(list(fs.values())).BoundBox
    suma = sum(caras[q].BoundBox.XLength * caras[q].BoundBox.YLength for q in fs)
    return caja.XLength * caja.YLength <= RATIO_CAJA * suma + 1e-6


def montar_grupo(g, piezas, caras, p):
    """Caras definitivas de un grupo de corte común ({pieza: cara} en coordenadas del grupo),
    o None si no vale. En cada junta, A recupera su franja (y la holgura de sus muescas) y
    se le quita B: el borde compartido es exactamente el contorno de las lengüetas de B."""
    fs = {q: transformar_cara(caras[q], t) for q, t in g["colocadas"].items()}
    for j in g["aristas"]:
        relleno = transformar_cara(relleno_a(j, piezas[j["A"]], p["Holgura"]), g["colocadas"][j["A"]])
        fs[j["A"]] = unir(fs[j["A"]].fuse(relleno))
    for j in g["aristas"]:
        fs[j["A"]] = unir(fs[j["A"]].cut(fs[j["B"]]))
    if any(len(f.Faces) != 1 for f in fs.values()):
        return None
    fs = {q: f.Faces[0] for q, f in fs.items()}
    ids = list(fs)
    if any(solapan(fs[ids[i]], fs[ids[k]]) for i in range(len(ids)) for k in range(i + 1, len(ids))):
        return None
    return fs


def buscar_parejas(candidatas, piezas, caras, p, dentro=None):
    """Parejas de corte común (cada pieza en una como mucho), la junta más larga primero; con
    `dentro`, solo entre esas piezas. [{"colocadas": {A: T2(), B: t}, "aristas": [junta]}]."""
    usadas, parejas = set(), []
    for j, t in candidatas:
        a, b = j["A"], j["B"]
        if a in usadas or b in usadas or (dentro is not None and not {a, b} <= dentro):
            continue
        g = {"colocadas": {a: T2(), b: t}, "aristas": [j]}
        if desplegable(g["colocadas"], caras, [b]) and montar_grupo(g, piezas, caras, p) is not None:
            usadas.update((a, b))
            parejas.append(g)
    return parejas


def buscar_racimos(candidatas, caras):
    """Racimos de corte común: árboles de juntas desplegables (como el desarrollo de una
    caja). Se añaden las juntas de la más larga a la más corta, uniendo piezas sueltas y
    racimos, mientras las piezas no se pisen y el racimo no desperdicie tablero."""
    grupos, de = [], {}
    for j, t in candidatas:
        a, b = j["A"], j["B"]
        ga, gb = de.get(a), de.get(b)
        if ga is not None and ga == gb:
            continue                     # cerraría un ciclo: un desarrollo plano es un árbol
        if ga is None and gb is None:
            nuevo, nuevas = {"colocadas": {a: T2(), b: t}, "aristas": [j]}, [b]
        elif gb is None:
            g = grupos[ga]
            nuevo = {"colocadas": {**g["colocadas"], b: g["colocadas"][a].compose(t)}, "aristas": g["aristas"] + [j]}
            nuevas = [b]
        elif ga is None:
            g = grupos[gb]
            nuevo = {"colocadas": {**g["colocadas"], a: g["colocadas"][b].compose(t.inversa())},
                     "aristas": g["aristas"] + [j]}
            nuevas = [a]
        else:                            # dos racimos: el de B se lleva al marco del de A
            g1, g2 = grupos[ga], grupos[gb]
            m = g1["colocadas"][a].compose(t).compose(g2["colocadas"][b].inversa())
            movidas = {q: m.compose(tq) for q, tq in g2["colocadas"].items()}
            nuevo = {"colocadas": {**g1["colocadas"], **movidas}, "aristas": g1["aristas"] + g2["aristas"] + [j]}
            nuevas = list(movidas)
        if not desplegable(nuevo["colocadas"], caras, nuevas):
            continue
        for gi in {ga, gb} - {None}:
            grupos[gi] = None
        grupos.append(nuevo)
        for q in nuevo["colocadas"]:
            de[q] = len(grupos) - 1
    return [g for g in grupos if g is not None]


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


def trayectorias_grupo(exteriores):
    """Separa los contornos de un grupo de corte común ([(pieza, puntos)]) en los tramos que
    comparten dos piezas ({(A, B): [cadenas]}, se cortan una vez) y lo propio de cada una
    ({pieza: [cadenas]})."""
    cajas = {pid: (min(x for x, _ in e), min(y for _, y in e), max(x for x, _ in e), max(y for _, y in e))
             for pid, e in exteriores}

    def cerca(a, b):
        return not (a[0] > b[2] + 1e-3 or b[0] > a[2] + 1e-3 or a[1] > b[3] + 1e-3 or b[1] > a[3] + 1e-3)

    segs = {}
    for pid, e in exteriores:
        puntos = [q for otro, eo in exteriores if otro != pid and cerca(cajas[pid], cajas[otro]) for q in eo]
        segs[pid] = partir(segmentos(e), puntos)
    duenos = {}
    for pid, _ in exteriores:
        for s in segs[pid]:
            duenos.setdefault(clave(*s), []).append(pid)
    compartidos, propios = {}, {}
    for pid, _ in exteriores:
        for s in segs[pid]:
            d = list(dict.fromkeys(duenos[clave(*s)]))
            if len(d) > 1:
                if pid == d[0]:
                    compartidos.setdefault((d[0], d[1]), []).append(s)
            else:
                propios.setdefault(pid, []).append(s)
    return ({par: encadenar(ss) for par, ss in compartidos.items()},
            {pid: encadenar(ss) for pid, ss in propios.items()})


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
    if u["comun"]:
        compartidos, propios = trayectorias_grupo(exteriores)
        for (ida, idb), cadenas in compartidos.items():
            tr["compartido"] += [{"pieza": f"{ida}+{idb}", "cerrada": False, "puntos": c} for c in cadenas]
        for pid, cadenas in propios.items():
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
         "tipo": u["tipo"], "comun": u["comun"],
         "piezas": [{"id": pid, "t": t.lista()} for pid, t, _ in u["piezas"]],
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

    # Corte común: parejas y racimos (cuáles se usan lo decide cortar.py, por elemento).
    candidatas = juntas_desplegables(man)
    parejas = buscar_parejas(candidatas, piezas, caras, p)
    racimos = []
    for g in buscar_racimos(candidatas, caras):
        caras_g = montar_grupo(g, piezas, caras, p)
        dentro = set(g["colocadas"])
        sub = [s for s in buscar_parejas(candidatas, piezas, caras, p, dentro) if caras_g is None or
               set(s["colocadas"]) != dentro]
        racimos.append((g, caras_g, sub))

    # Unidades, a su medida (el kerf lo compensa cortar.py): cada pieza suelta, cada pareja
    # (de reserva, sus dos piezas) y cada racimo (de reserva, sus parejas y piezas sueltas).
    def clave_grupo(g):
        return (tuple(sorted(g["colocadas"])), tuple(sorted((j["A"], j["B"], round(j["s0"], 3))
                                                           for j in g["aristas"])))

    trabajos, vistos = [], set()
    for pid in piezas:
        trabajos.append(("suelta", pid, None))
    for g in parejas + [s for _, _, sub in racimos for s in sub]:
        if clave_grupo(g) not in vistos:
            vistos.add(clave_grupo(g))
            trabajos.append(("pareja", g, montar_grupo(g, piezas, caras, p)))
    for g, caras_g, _ in racimos:
        if caras_g is not None and clave_grupo(g) not in vistos:
            vistos.add(clave_grupo(g))
            trabajos.append(("pareja" if len(g["colocadas"]) == 2 else "racimo", g, caras_g))

    unidades, ident_de, ident_suelta = [], {}, {}

    def nombre_trabajo(tr):
        ids = [tr[1]] if tr[0] == "suelta" else list(tr[1]["colocadas"])
        return "+".join(piezas[q]["nombre"] for q in ids)

    for tipo, g, caras_g in comun.progreso(trabajos, "Números de pieza", detalle=nombre_trabajo):
        ident = f"U{len(unidades) + 1:03d}"
        if tipo == "suelta":
            u = {"nombre": piezas[g]["nombre"], "piezas": [(g, T2(), caras[g])], "tipo": "suelta", "comun": False}
            ident_suelta[g] = ident
            extra = {}
        else:
            orden = list(g["colocadas"])
            u = {"nombre": "+".join(piezas[q]["nombre"] for q in orden), "tipo": tipo, "comun": True,
                 "piezas": [(q, g["colocadas"][q], caras_g[q]) for q in orden]}
            ident_de[clave_grupo(g)] = ident
            extra = {}
        preparar_unidad(u, etiquetas, p)
        unidades.append(unidad_json(ident, u, piezas, extra))
    # reservas: la pareja se parte en sus piezas; el racimo, en sus parejas y piezas sueltas
    por_ident = {u["id"]: u for u in unidades}

    def descomponer(sub, dentro):
        en_sub = {q for s in sub for q in s["colocadas"]}
        return [ident_de[clave_grupo(s)] for s in sub] + [ident_suelta[q] for q in piezas if q in dentro - en_sub]

    for g in parejas + [s for _, _, sub in racimos for s in sub]:
        por_ident[ident_de[clave_grupo(g)]]["reserva"] = [ident_suelta[q] for q in g["colocadas"]]
    for g, caras_g, sub in racimos:
        if caras_g is not None:
            por_ident[ident_de[clave_grupo(g)]]["reserva"] = (
                [ident_suelta[q] for q in g["colocadas"]] if len(g["colocadas"]) == 2
                else descomponer(sub, set(g["colocadas"])))

    en_parejas = {q for g in parejas for q in g["colocadas"]}
    plan_racimos, en_racimos = [], set()
    for g, caras_g, sub in racimos:
        dentro = set(g["colocadas"])
        en_racimos |= dentro
        plan_racimos += [ident_de[clave_grupo(g)]] if caras_g is not None else descomponer(sub, dentro)
    planes = {
        "no": [ident_suelta[q] for q in piezas],
        "parejas": [ident_de[clave_grupo(g)] for g in parejas] + [ident_suelta[q] for q in piezas
                                                                   if q not in en_parejas],
        "racimos": plan_racimos + [ident_suelta[q] for q in piezas if q not in en_racimos],
    }
    validos = [g for g, caras_g, _ in racimos if caras_g is not None]

    for x in man["piezas"]:
        x["numero"] = numeros[x["id"]]
        x["etiqueta"] = etiquetas[x["id"]]
        x["corte_comun"] = x["id"] in en_parejas | en_racimos
        x["area_perfil"] = round(caras[x["id"]].Area, 3)
    man["grupos"] = [{"numero": numeros[ids[0]], "etiqueta": etiquetas[ids[0]], "piezas": ids,
                      "grosor": piezas[ids[0]]["grosor"], "nombre": piezas[ids[0]]["label"]}
                     for ids in grupos]
    man["corte_comun"] = {"parejas": [list(g["colocadas"]) for g in parejas],
                          "racimos": [list(g["colocadas"]) for g in validos]}
    man["avisos_svg"] = avisos
    comun.escribir_json(os.path.join(comun.OUT, "unidades.json"), {"unidades": unidades, "planes": planes})
    comun.escribir_manifiesto(man)
    print(f"{len(unidades)} unidades de nesting; corte común: {len(parejas)} parejas, {len(validos)} racimos "
          f"({', '.join(str(len(g['colocadas'])) for g in validos) or '-'} piezas); "
          f"{len(grupos)} piezas distintas (números {etiquetas[grupos[0][0]]}–{etiquetas[grupos[-1][0]]}).")
    for a in avisos:
        print("AVISO:", a)


if fc_comun.es_script_principal(__file__):
    fc_comun.ejecutar(main)
