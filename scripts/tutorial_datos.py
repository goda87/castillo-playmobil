"""Tutorial FreeCAD (1/2): extrae del modelo de un elemento los datos y dibuja las figuras.

Lo lanza tutorial.py (paso `tutorial` del despiece de cada elemento); también se
puede ejecutar suelto: CASTILLO_ELEMENTO=silla CASTILLO_OUT=out/elementos/silla
freecadcmd scripts/tutorial_datos.py

Lee el .FCStd del elemento (sin modificarlo) y escribe en <su carpeta>/tmp/tutorial/:
  datos.json        VarSets del modelo y, por capítulo, cada objeto de diseño con
                    su sketch (colocación, vértices, cotas y expresiones),
                    extrusión, simetría, array o primitiva
  fig/sk_<Name>.svg figura de cada sketch en sus coordenadas
  fig/iso_<cap>.svg vista isométrica (líneas ocultas eliminadas) del modelo
                    hasta cada capítulo, con lo nuevo en naranja

Los capítulos del castillo siguen el orden de CAPITULOS; lo que no esté en
ninguno va a «Otras piezas» y se lista en `sin_capitulo` (validar.py lo avisa).
Un juguete suelto tiene un capítulo con sus piezas. Figuras de referencia,
puertas, puente, máquinas de asedio, belén y árbol de Navidad salen de sus grupos (los
cinco últimos los genera un script: no tienen ficha, se listan en el capítulo de los scripts).
"""
import math
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import FreeCAD as App  # noqa: E402
import Part  # noqa: E402
import TechDraw  # noqa: E402
from shapely.geometry import LineString  # noqa: E402
from shapely.ops import unary_union  # noqa: E402

import comun  # noqa: E402
import fc_comun  # noqa: E402

DIR_TUTORIAL = os.path.join(comun.DIR_TMP, "tutorial")
FIG = os.path.join(DIR_TUTORIAL, "fig")

# (clave, título, nombres internos) del castillo, en el orden en que se modela.
# Los nombres que ya no existan se ignoran.
CAPITULOS = [
    ("base", "La base", ["Extrude"]),
    ("muros", "Muros estructurales", ["Extrude001", "Extrude003"]),
    ("fachada", "Fachada principal y su torre", ["Extrude005", "Extrude004"]),
    ("contrafachada", "Contrafachada (pared trasera)", ["Extrude007", "Extrude006"]),
    ("torres", "Torres laterales", ["Extrude009", "TorreDerecha"]),
    ("interiores", "Paredes interiores de las torres",
     ["TorresInterior", "TorresInteriorAtras", "TorresInterior001", "TorresInterior002"]),
    ("izquierda", "Fachada izquierda desmontable", ["FachadaIzquierda"]),
    ("balcon", "Fachada del balcón", ["FachadaBalcon", "FrenteBalcon", "FondoBalcon"]),
    ("suelos", "Suelos y techo",
     ["SueloNave", "SueloIzquierda", "SueloBalcon", "SueloTerraza", "SueloTorres2", "TechoTorres"]),
    ("mensulas", "Ménsulas de los matacanes",
     ["MensulaFrente", "Array", "MensulasFrenteDer",
      "MensulaFrente001", "Array003",
      "MensulaLado", "Array001", "MensulasLadoAtras",
      "MensulaLado001", "Array004",
      "MensulaFachada", "Array002", "MensulasFachadaDer",
      "MensulaFrente002", "Array005", "MensulaFrente003", "Array006",
      "MensulaLado002", "Array007", "MensulaLado003", "Array008"]),
    ("almenas", "Almenas",
     ["AlmenasTorresFrente", "AlmenasTorresAtras", "AlmenasTorresFrente001",
      "AlmenasTorresFrenteInt", "AlmenasTorresAtrasInt", "AlmenasTorresFrenteInt001",
      "AlmenasTorresIzqExt", "AlmenasTorresDerExt", "AlmenasTorresIzqExt001",
      "AlmenasTorresIzqInt", "AlmenasTorresDerInt", "AlmenasTorresIzqInt001",
      "AlmenasTorresFrente002", "AlmenasTorresIzqExt002",
      "AlmenasTorresFrenteInt002", "AlmenasTorresIzqInt002"]),
    ("establo", "Establo", ["VallaEstablo", "PuertaEstablo"]),
]
# Capítulos que salen del contenido de un grupo del modelo (figura de pie en el castillo,
# sentada en la silla).
CAPITULOS_GRUPO = [
    ("playmobil", "Figura Playmobil de referencia", "Referencias"),
]
# Un juguete suelto tiene un capítulo con sus piezas (las que no están en ningún grupo de
# estos). Grupos de objetos que genera un script (sin ficha: se listan en el capítulo de los scripts).
GRUPOS_GENERADOS = [
    ("puertas", "Puertas practicables (generadas por script)", "Puertas"),
    ("puente", "Puente levadizo y torno (generados por script)", "PuenteLevadizo"),
    ("asedio", "Máquinas de asedio (generadas por script)", "Asedio"),
    ("belen", "Belén en capas (generado por script)", "Belen"),
    ("arbol", "Árbol de Navidad (generado por script)", "Arbol"),
]
TIPOS_DISENO = ("Part::Extrusion", "Part::Mirroring", "Part::FeaturePython", "Part::Box",
                "Part::Cylinder", "Part::Compound", "Part::Feature")
SKETCH_VENTANA = "SketchVentanaGotica"
# En el castillo, la figura de pie está aparte (a su izquierda): su isométrica va sola.
SUELTOS = ("playmobil",)


def r(x, n=3):
    return round(float(x), n)


def exprs(o):
    return {a: e for a, e in o.ExpressionEngine}


def placement_dict(p):
    rot = p.Rotation
    ax = rot.Axis
    return {"pos": [r(v) for v in p.Base], "axis": [r(v, 4) for v in ax],
            "angle": r(math.degrees(rot.Angle), 3)}


def ejes_locales(p):
    """Qué eje global es la x, la y y la normal del sketch."""
    rot = p.Rotation

    def nombre(v):
        comps = [(abs(c), i, c) for i, c in enumerate(v)]
        comps.sort(reverse=True)
        _, i, c = comps[0]
        return ("+" if c > 0 else "−") + "XYZ"[i]
    return [nombre(rot.multVec(App.Vector(1, 0, 0))), nombre(rot.multVec(App.Vector(0, 1, 0))),
            nombre(rot.multVec(App.Vector(0, 0, 1)))]


def eje_entero(axis):
    """(0.5774,-0.5774,-0.5774) -> '1, −1, −1' para teclearlo cómodamente."""
    vals = [v for v in axis if abs(v) > 1e-6]
    m = min(abs(v) for v in vals) if vals else 1
    out = []
    for v in axis:
        q = v / m
        out.append(str(int(round(q))) if abs(q - round(q)) < 1e-3 else f"{v:.4f}")
    return ", ".join(out).replace("-", "−")


# ---------------------------------------------------------------- sketches
def punto(sk, geos, ext, gi, pos):
    if gi == -1:
        return (0.0, 0.0) if pos in (1, 2, 3) else None
    if gi == -2:
        return (0.0, 0.0)
    if gi <= -3:
        g = ext[-gi - 1] if -gi - 1 < len(ext) else None
    else:
        g = geos[gi] if 0 <= gi < len(geos) else None
    if g is None:
        return None
    t = type(g).__name__
    if t == "GeomPoint" or t == "Point":
        return (g.X, g.Y)
    if pos == 1:
        p = g.StartPoint
    elif pos == 2:
        p = g.EndPoint
    elif pos == 3:
        p = g.Center if hasattr(g, "Center") else (g.StartPoint + g.EndPoint) * 0.5
    else:
        return None
    return (p.x, p.y)


def geo_linea(geos, ext, gi):
    if gi == -1:
        return ((-1e4, 0), (1e4, 0))
    if gi == -2:
        return ((0, -1e4), (0, 1e4))
    g = ext[-gi - 1] if gi <= -3 else geos[gi]
    if hasattr(g, "StartPoint") and not hasattr(g, "Radius"):
        return ((g.StartPoint.x, g.StartPoint.y), (g.EndPoint.x, g.EndPoint.y))
    return None


def proyectar(p, lin):
    (x1, y1), (x2, y2) = lin
    dx, dy = x2 - x1, y2 - y1
    L = dx * dx + dy * dy
    if L == 0:
        return (x1, y1)
    t = ((p[0] - x1) * dx + (p[1] - y1) * dy) / L
    return (x1 + t * dx, y1 + t * dy)


def segmento_cota(c, geos, ext):
    """Devuelve (p1, p2) aproximados para dibujar la cota."""
    t = c.Type
    f, fp, s, sp = c.First, c.FirstPos, c.Second, c.SecondPos
    try:
        if t in ("Radius", "Diameter"):
            g = geos[f] if f >= 0 else ext[-f - 1]
            cx, cy = g.Center.x, g.Center.y
            a = 0.8
            if type(g).__name__ == "ArcOfCircle":
                a = (g.FirstParameter + g.LastParameter) / 2
            return (cx, cy), (cx + g.Radius * math.cos(a), cy + g.Radius * math.sin(a))
        if t == "Angle":
            p = punto(None, geos, ext, f, 1) or (0, 0)
            return p, p
        if s == -2000:  # un solo elemento
            if fp == 0:  # longitud de una línea
                p1, p2 = punto(None, geos, ext, f, 1), punto(None, geos, ext, f, 2)
            else:  # coordenada de un punto respecto al origen
                p1 = punto(None, geos, ext, f, fp)
                p2 = (0.0, p1[1]) if t == "DistanceX" else (p1[0], 0.0) if t == "DistanceY" else (0.0, 0.0)
                p1, p2 = p2, p1
        else:
            p1 = punto(None, geos, ext, f, fp)
            if sp == 0:  # punto-recta
                lin = geo_linea(geos, ext, s)
                p2 = proyectar(p1, lin) if lin else punto(None, geos, ext, s, 3)
            else:
                p2 = punto(None, geos, ext, s, sp)
        if p1 is None or p2 is None:
            return None
        if t == "DistanceX":
            return p1, (p2[0], p1[1])
        if t == "DistanceY":
            return p1, (p1[0], p2[1])
        return p1, p2
    except Exception:
        return None


DIMS = ("Distance", "DistanceX", "DistanceY", "Radius", "Diameter", "Angle")
NOMBRES_TIPO = {
    "Distance": "Distancia", "DistanceX": "Distancia horizontal", "DistanceY": "Distancia vertical",
    "Radius": "Radio", "Diameter": "Diámetro", "Angle": "Ángulo", "Coincident": "Coincidente",
    "Horizontal": "Horizontal", "Vertical": "Vertical", "PointOnObject": "Punto sobre objeto",
    "Equal": "Igual", "Symmetric": "Simétrico", "Tangent": "Tangente", "Parallel": "Paralelo",
    "Perpendicular": "Perpendicular", "Block": "Bloqueo",
    "InternalAlignment": "alineación interna (automática)", "Weight": "peso de B-spline (automático)",
}


def descr_elemento(gi, pos, geos):
    if gi == -2000:
        return ""
    if gi == -1:
        return "eje H" if pos == 0 else "origen"
    if gi == -2:
        return "eje V" if pos == 0 else "origen"
    base = f"ext{-gi - 2}" if gi <= -3 else f"g{gi + 1}"
    return base + {0: "", 1: ".ini", 2: ".fin", 3: ".centro"}.get(pos, "")


def svg_sketch(sk, geos, ext, cotas, nombre, vertices=()):
    xs, ys = [], []
    for g in geos + ext[2:]:
        try:
            bb = g.toShape().BoundBox
        except Exception:
            continue
        xs += [bb.XMin, bb.XMax]
        ys += [bb.YMin, bb.YMax]
    gx0, gx1, gy0, gy1 = min(xs), max(xs), min(ys), max(ys)
    tam = max(gx1 - gx0, gy1 - gy0, 1)
    dist_origen = max(gx0 - 0, 0 - gx1, gy0 - 0, 0 - gy1, 0)
    origen_dentro = dist_origen < 0.35 * tam
    if origen_dentro:
        xs += [0]
        ys += [0]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    w, h = max(x1 - x0, 1), max(y1 - y0, 1)
    m = max(w, h) * 0.06 + 6
    W, H = w + 2 * m, h + 2 * m
    esc = max(W, H) / 170.0  # tamaños relativos (figura ~170 mm de ancho en el PDF)
    sw = 0.45 * esc
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{x0 - m:.2f} {-y1 - m:.2f} {W:.2f} {H:.2f}" '
           f'font-family="DejaVu Sans, sans-serif">']
    out.append(f'<rect x="{x0 - m}" y="{-y1 - m}" width="{W}" height="{H}" fill="#fff"/>')
    # ejes (solo si pasan por la figura)
    if y0 - m <= 0 <= y1 + m:
        out.append(f'<line x1="{x0 - m}" y1="0" x2="{x1 + m}" y2="0" stroke="#d33" stroke-width="{sw * 0.5}" stroke-dasharray="{3 * esc} {2 * esc}"/>')
    if x0 - m <= 0 <= x1 + m:
        out.append(f'<line x1="0" y1="{-y1 - m}" x2="0" y2="{-y0 + m}" stroke="#3a3" stroke-width="{sw * 0.5}" stroke-dasharray="{3 * esc} {2 * esc}"/>')

    def trazar(g, color, ancho, dash=""):
        tipo = type(g).__name__
        d = f' stroke-dasharray="{dash}"' if dash else ""
        if tipo in ("LineSegment",):
            return (f'<line x1="{g.StartPoint.x:.3f}" y1="{-g.StartPoint.y:.3f}" x2="{g.EndPoint.x:.3f}" '
                    f'y2="{-g.EndPoint.y:.3f}" stroke="{color}" stroke-width="{ancho}"{d}/>')
        if tipo == "Circle":
            return (f'<circle cx="{g.Center.x:.3f}" cy="{-g.Center.y:.3f}" r="{g.Radius:.3f}" fill="none" '
                    f'stroke="{color}" stroke-width="{ancho}"{d}/>')
        if tipo in ("GeomPoint", "Point"):
            return f'<circle cx="{g.X:.3f}" cy="{-g.Y:.3f}" r="{ancho * 1.5}" fill="{color}"/>'
        try:
            pts = g.toShape().discretize(Deflection=0.05 * esc)
            s = " ".join(f"{p.x:.3f},{-p.y:.3f}" for p in pts)
            return f'<polyline points="{s}" fill="none" stroke="{color}" stroke-width="{ancho}"{d}/>'
        except Exception:
            return ""

    for i, g in enumerate(geos):
        if sk.getConstruction(i):
            out.append(trazar(g, "#4a7fd6", sw * 0.7, f"{2 * esc} {1.2 * esc}"))
        else:
            out.append(trazar(g, "#222", sw * 1.3))
    for g in ext[2:]:
        out.append(trazar(g, "#c0c", sw, f"{1 * esc} {1 * esc}"))
    # cotas
    fs = 3.2 * esc
    for c in cotas:
        seg = c.get("_seg")
        if not seg:
            continue
        (ax, ay), (bx, by) = seg
        col = "#e07000" if c["expr"] else "#0a8"
        out.append(f'<line x1="{ax:.3f}" y1="{-ay:.3f}" x2="{bx:.3f}" y2="{-by:.3f}" stroke="{col}" '
                   f'stroke-width="{sw * 0.45}" opacity="0.55"/>')
    colocadas = []
    colocadas_v = []
    for c in cotas:
        seg = c.get("_seg")
        if not seg:
            continue
        (ax, ay), (bx, by) = seg
        col = "#e07000" if c["expr"] else "#0a8"
        txt = str(c["n"])
        rr = fs * (0.62 + 0.18 * max(0, len(txt) - 2))
        L = math.hypot(bx - ax, by - ay) or 1.0
        nx, ny = -(by - ay) / L, (bx - ax) / L
        if L < 1e-6:
            nx, ny = 0.0, 1.0
        mejor, peor = None, None
        for off in (0, 2.3, -2.3, 4.6, -4.6, 6.9, -6.9):
            for t in (0.5, 0.35, 0.65, 0.2, 0.8, 0.08, 0.92):
                x = ax + (bx - ax) * t + nx * off * rr
                y = ay + (by - ay) * t + ny * off * rr
                solape = sum(max(0.0, (rr + r2) * 1.05 - math.hypot(x - x2, y - y2)) for x2, y2, r2 in colocadas)
                if solape == 0:
                    mejor = (x, y, off, t)
                    break
                if peor is None or solape < peor[0]:
                    peor = (solape, (x, y, off, t))
            if mejor:
                break
        mx, my, off, t = mejor or peor[1]
        colocadas.append((mx, my, rr))
        if off:
            px, py = ax + (bx - ax) * t, ay + (by - ay) * t
            out.append(f'<line x1="{px:.3f}" y1="{-py:.3f}" x2="{mx:.3f}" y2="{-my:.3f}" stroke="{col}" '
                       f'stroke-width="{sw * 0.4}" stroke-dasharray="{0.8 * esc} {0.8 * esc}"/>')
        out.append(f'<circle cx="{mx:.3f}" cy="{-my:.3f}" r="{rr:.3f}" fill="#fff" stroke="{col}" stroke-width="{sw * 0.6}"/>')
        out.append(f'<text x="{mx:.3f}" y="{-my + fs * 0.3:.3f}" font-size="{fs * 0.8:.3f}" text-anchor="middle" fill="{col}">{txt}</text>')
    # vértices con coordenadas fijadas
    fv = fs * 0.62
    for v in vertices:
        vx, vy = v["pt"]
        out.append(f'<circle cx="{vx:.3f}" cy="{-vy:.3f}" r="{sw * 1.6:.3f}" fill="#b0006e"/>')
    for v in vertices:
        vx, vy = v["pt"]
        txt = str(v["n"])
        tw = fv * 0.62 * len(txt) + fv * 0.3
        th = fv * 1.1
        mejor, peor = None, None
        for dist in (1.0, 1.9, 2.8, 3.8):
            for ang in (45, 135, -45, -135, 90, -90, 0, 180, 22, 158, -22, -158, 68, 112, -68, -112):
                a = math.radians(ang)
                cx = vx + math.cos(a) * (tw * 0.5 + fv * 0.5) * dist
                cy = vy + math.sin(a) * (th * 0.5 + fv * 0.5) * dist
                caja = (cx - tw / 2, cy - th / 2, cx + tw / 2, cy + th / 2)
                solape = 0.0
                for b in colocadas_v:
                    ix = min(caja[2], b[2]) - max(caja[0], b[0])
                    iy = min(caja[3], b[3]) - max(caja[1], b[1])
                    if ix > 0 and iy > 0:
                        solape += ix * iy
                for x2, y2, r2 in colocadas:
                    if abs(cx - x2) < tw / 2 + r2 and abs(cy - y2) < th / 2 + r2:
                        solape += r2 * r2
                if solape == 0:
                    mejor = (cx, cy, caja, dist)
                    break
                if peor is None or solape < peor[0]:
                    peor = (solape, (cx, cy, caja, dist))
            if mejor:
                break
        cx, cy, caja, dist = mejor or peor[1]
        colocadas_v.append(caja)
        if dist > 1.0:
            out.append(f'<line x1="{vx:.3f}" y1="{-vy:.3f}" x2="{cx:.3f}" y2="{-cy:.3f}" stroke="#b0006e" stroke-width="{sw * 0.3:.3f}" opacity="0.6"/>')
        out.append(f'<rect x="{caja[0]:.3f}" y="{-caja[3]:.3f}" width="{tw:.3f}" height="{th:.3f}" rx="{th * 0.25:.3f}" fill="#fff" fill-opacity="0.85"/>')
        out.append(f'<text x="{cx:.3f}" y="{-cy + fv * 0.36:.3f}" font-size="{fv:.3f}" text-anchor="middle" fill="#b0006e" font-weight="bold">{txt}</text>')
    # etiquetas de ejes
    if y0 - m <= 0 <= y1 + m:
        out.append(f'<text x="{x1 + m * 0.5:.2f}" y="{-fs * 0.4:.2f}" font-size="{fs:.2f}" fill="#d33" text-anchor="middle">x</text>')
    if x0 - m <= 0 <= x1 + m:
        out.append(f'<text x="{fs * 0.5:.2f}" y="{-y1 - m * 0.4:.2f}" font-size="{fs:.2f}" fill="#3a3">y</text>')
    if not origen_dentro:
        # flecha hacia el origen, en la esquina más cercana
        cx, cy = min(max(0, x0), x1), min(max(0, y0), y1)
        ang = math.atan2(0 - cy, 0 - cx)
        ex_, ey_ = cx + math.cos(ang) * m * 0.8, cy + math.sin(ang) * m * 0.8
        out.append(f'<line x1="{cx:.2f}" y1="{-cy:.2f}" x2="{ex_:.2f}" y2="{-ey_:.2f}" stroke="#d33" stroke-width="{sw * 0.8}"/>')
        out.append(f'<circle cx="{ex_:.2f}" cy="{-ey_:.2f}" r="{sw * 2}" fill="#d33"/>')
        out.append(f'<text x="{x0 - m * 0.9:.2f}" y="{-y1 - m * 0.35:.2f}" font-size="{fs * 0.8:.2f}" fill="#d33">'
                   f'origen del sketch fuera de la figura (flecha)</text>')
    out.append("</svg>")
    with open(os.path.join(FIG, f"sk_{nombre}.svg"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(out))
    return {"w": r(w, 1), "h": r(h, 1), "aspect": H / W}


def datos_sketch(sk):
    geos = list(sk.Geometry)
    try:
        ext = list(sk.ExternalGeo)
    except Exception:
        ext = []
    ex = exprs(sk)
    nombres = {c.Name: i for i, c in enumerate(sk.Constraints) if c.Name}
    expr_c = {}
    otras = {}
    for a, e in ex.items():
        mt = re.fullmatch(r"\.?Constraints\[(\d+)\]", a)
        mn = re.fullmatch(r"\.?Constraints\.(\w+)", a)
        if mt:
            expr_c[int(mt.group(1))] = e
        elif mn and mn.group(1) in nombres:
            expr_c[nombres[mn.group(1)]] = e
        else:
            otras[a] = e
    cotas, geom = [], {}
    vert = {}
    for i, c in enumerate(sk.Constraints):
        if c.Type in ("DistanceX", "DistanceY") and c.Second == -2000 and c.FirstPos != 0:
            pt = punto(None, geos, ext, c.First, c.FirstPos)
            clave = (round(pt[0], 4), round(pt[1], 4))
            v = vert.setdefault(clave, {"pt": pt, "orden": (c.First, c.FirstPos), "x": None, "y": None,
                                        "elem": descr_elemento(c.First, c.FirstPos, geos)})
            v["orden"] = min(v["orden"], (c.First, c.FirstPos))
            v["x" if c.Type == "DistanceX" else "y"] = {
                "n": i + 1, "valor": f"{c.Value:.2f}".rstrip("0").rstrip("."), "expr": expr_c.get(i, "")}
            continue
        if c.Type in DIMS:
            v = c.Value
            val = f"{math.degrees(v):.2f}°" if c.Type == "Angle" else f"{v:.2f}".rstrip("0").rstrip(".") + " mm"
            cota = {"n": i + 1, "tipo": NOMBRES_TIPO.get(c.Type, c.Type), "valor": val,
                    "expr": expr_c.get(i, ""), "nombre": c.Name, "ref": not c.Driving,
                    "elems": " – ".join(x for x in (descr_elemento(c.First, c.FirstPos, geos),
                                                   descr_elemento(c.Second, c.SecondPos, geos)) if x)}
            seg = segmento_cota(c, geos, ext)
            cota["_seg"] = seg
            cotas.append(cota)
        else:
            k = NOMBRES_TIPO.get(c.Type, c.Type)
            geom[k] = geom.get(k, 0) + 1
    vertices = sorted(vert.values(), key=lambda v: v["orden"])
    for k, v in enumerate(vertices):
        v["n"] = k + 1
    figura = svg_sketch(sk, geos, ext, cotas, sk.Name, vertices)
    for v in vertices:
        v["pt"] = [r(v["pt"][0]), r(v["pt"][1])]
        v.pop("orden")
    for c in cotas:
        c.pop("_seg", None)
    tipos = {}
    for i, g in enumerate(geos):
        t = {"LineSegment": "líneas", "ArcOfCircle": "arcos", "Circle": "círculos",
             "Point": "puntos", "GeomPoint": "puntos", "BSplineCurve": "B-splines"}.get(type(g).__name__, type(g).__name__)
        if sk.getConstruction(i):
            t += " (construcción)"
        tipos[t] = tipos.get(t, 0) + 1
    sop = [(a.Label, list(b)) for a, b in sk.AttachmentSupport] if sk.AttachmentSupport else []
    extg = [(a.Label, list(b)) for a, b in sk.ExternalGeometry] if sk.ExternalGeometry else []
    try:
        dof = sk.solve()
        libres = sk.getDoF() if hasattr(sk, "getDoF") else None
    except Exception:
        dof, libres = None, None
    return {
        "name": sk.Name, "label": sk.Label, "map": str(sk.MapMode), "soporte": sop,
        "offset": placement_dict(sk.AttachmentOffset), "placement": placement_dict(sk.Placement),
        "eje_entero": eje_entero(sk.Placement.Rotation.Axis),
        "ejes": ejes_locales(sk.Placement), "otras_expr": otras, "cotas": cotas, "vertices": vertices,
        "geom_restr": geom, "tipos_geo": tipos, "n_geo": len(geos), "n_restr": len(sk.Constraints),
        "ext": extg, "figura": figura, "solve": dof, "libres": libres,
    }


# ---------------------------------------------------------------- objetos
def valor_prop(o, p):
    v = getattr(o, p)
    if hasattr(v, "Name") and hasattr(v, "TypeId"):
        return v.Label
    if isinstance(v, App.Vector):
        return [r(v.x), r(v.y), r(v.z)]
    if isinstance(v, (list, tuple)):
        return [x.Label if hasattr(x, "Label") else str(x) for x in v]
    if hasattr(v, "UserString"):
        return v.UserString
    return str(v)


def datos_objeto(o):
    d = {"name": o.Name, "label": o.Label, "type": o.TypeId, "visible": bool(o.Visibility),
         "expr": {a: e for a, e in o.ExpressionEngine if not a.startswith("Grosor")}}
    props = ["Base", "Source", "Dir", "DirMode", "LengthFwd", "LengthRev", "Solid", "Symmetric",
             "Reversed", "TaperAngle", "Normal", "ArrayType", "NumberX", "NumberY", "NumberZ",
             "IntervalX", "IntervalY", "IntervalZ", "Fuse", "Links", "Length", "Width", "Height",
             "Radius", "Fabricacion", "Grosor", "Grabado", "Desmontable", "PasoMontaje",
             "NotaMontaje", "MontarDespues", "Tipo", "Articulo"]
    for p in props:
        if p in o.PropertiesList:
            try:
                d[p] = valor_prop(o, p)
            except Exception:
                pass
    if o.TypeId == "Part::FeaturePython":
        d["Base"] = o.Base.Label
    d["placement"] = placement_dict(o.Placement)
    d["eje_entero"] = eje_entero(o.Placement.Rotation.Axis)
    if hasattr(o, "Shape") and not o.Shape.isNull():
        bb = o.Shape.BoundBox
        d["bbox"] = [r(bb.XMin, 1), r(bb.YMin, 1), r(bb.ZMin, 1), r(bb.XMax, 1), r(bb.YMax, 1), r(bb.ZMax, 1)]
        d["n_solidos"] = len(o.Shape.Solids)
    if o.TypeId == "Part::Extrusion" and getattr(o.Base, "TypeId", "") == "Sketcher::SketchObject":
        d["sketch"] = datos_sketch(o.Base)
    return d


# ---------------------------------------------------------------- vistas isométricas
DIR = App.Vector(-1, -1.2, 0.9)  # desde delante-izquierda-arriba


def visibles_en_iso(objs):
    res = _visibles_en_iso(objs, True)
    if not res:
        # Todo el capítulo oculto en la GUI (p. ej. se han escondido los
        # accesorios para trabajar en el castillo): se dibujan igualmente,
        # sin los objetos que solo son la base de un array (ya van en él).
        origenes = {getattr(getattr(o, "Base", None), "Name", None) for o in objs
                    if o.TypeId == "Part::FeaturePython"}
        res = [o for o in _visibles_en_iso(objs, False) if o.Name not in origenes]
    return res


def _visibles_en_iso(objs, mirar_visibilidad):
    res = []
    for o in objs:
        n = o.Name
        if (mirar_visibilidad and not o.Visibility) or not hasattr(o, "Shape") or o.Shape.isNull():
            continue
        if o.TypeId == "Part::Compound" and n not in ("PlaymobilDePie", "PlaymobilSentado"):
            continue
        if o.TypeId in ("Part::Box", "Part::Cylinder"):
            continue
        res.append(o)
    return res


def edges_2d(shape):
    r_ = TechDraw.projectEx(shape, DIR)
    vis = [r_[0], r_[1], r_[3]]
    lineas = []
    for comp in vis:
        for e in comp.Edges:
            pts = e.discretize(Deflection=0.3)
            if len(pts) >= 2:
                lineas.append([(-p.x, -p.y) for p in pts])
    return lineas


def iso(nombre, previas, nuevas, marco=None):
    todos = previas + nuevas
    comp = Part.makeCompound([o.Shape for o in todos])
    lineas = edges_2d(comp)
    nuevas_geo = None
    if nuevas:
        r2 = TechDraw.projectEx(Part.makeCompound([o.Shape for o in nuevas]), DIR)
        segs = []
        for k in (0, 1, 3, 5, 6, 8):
            for e in r2[k].Edges:
                pts = e.discretize(Deflection=0.3)
                if len(pts) >= 2:
                    segs.append(LineString([(-p.x, -p.y) for p in pts]))
        if segs:
            nuevas_geo = unary_union(segs).buffer(0.08)
    xs = [p[0] for l in lineas for p in l]
    ys = [p[1] for l in lineas for p in l]
    if marco is None:
        marco = (min(xs), min(ys), max(xs), max(ys))
    x0, y0, x1, y1 = marco
    m = 8
    W, H = x1 - x0 + 2 * m, y1 - y0 + 2 * m
    k = max(W, H) / 170
    grises, naranjas = [], []
    for l in lineas:
        s = " ".join(f"{x:.2f},{-y:.2f}" for x, y in l)
        es_nueva = False
        if nuevas_geo is not None:
            mid = LineString(l).interpolate(0.5, normalized=True)
            es_nueva = nuevas_geo.contains(mid)
        (naranjas if es_nueva else grises).append(s)
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{x0 - m:.1f} {-y1 - m:.1f} {W:.1f} {H:.1f}">']
    color_prev = "#8a8a8a" if nuevas else "#3b3129"
    for s in grises:
        out.append(f'<polyline points="{s}" fill="none" stroke="{color_prev}" stroke-width="{0.35 * k:.2f}" stroke-linejoin="round"/>')
    for s in naranjas:
        out.append(f'<polyline points="{s}" fill="none" stroke="#e8710a" stroke-width="{0.6 * k:.2f}" stroke-linejoin="round" stroke-linecap="round"/>')
    out.append("</svg>")
    with open(os.path.join(FIG, f"iso_{nombre}.svg"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(out))
    return marco


# ---------------------------------------------------------------- VarSets
def datos_varsets(doc, modelo="castillo"):
    """VarSets del modelo; en un juguete suelto, los compartidos (copias de los del castillo
    que pone preparar.py) van al final y marcados."""
    varsets = []
    for o in doc.Objects:
        if o.TypeId != "App::VarSet":
            continue
        compartido = modelo != "castillo" and o.Label in comun.COMPARTIDOS
        vs = {"label": o.Label, "name": o.Name, "modelo": modelo, "compartido": compartido, "vars": []}
        for p in o.PropertiesList:
            if p in ("Label", "Label2", "Visibility", "ExpressionEngine", "ExposedVars", "Placement", "Group"):
                continue
            try:
                v = getattr(o, p)
            except Exception:
                continue
            vs["vars"].append({"nombre": p, "tipo": o.getTypeIdOfProperty(p),
                               "valor": v.UserString if hasattr(v, "UserString") else str(v),
                               "num": float(v.Value) if hasattr(v, "Value") else
                               (float(v) if isinstance(v, (int, float)) else None),
                               "grupo": o.getGroupOfProperty(p), "doc": o.getDocumentationOfProperty(p)})
        varsets.append(vs)
    return sorted(varsets, key=lambda v: v["compartido"])


# ---------------------------------------------------------------- capítulos
def grupo(doc, nombre):
    """Grupo por etiqueta o, si no, por nombre interno (el de puertas se llama `Puertas`)."""
    grupos = [o for o in doc.Objects if o.TypeId == "App::DocumentObjectGroup"]
    return (next((o for o in grupos if o.Label == nombre), None)
            or next((o for o in grupos if o.Name == nombre), None))


def de_diseno(objs):
    return [o for o in objs if o.TypeId in TIPOS_DISENO]


def repartir(doc, elemento):
    """[(clave, título, [objetos])] del modelo de `elemento` y la lista de objetos del castillo
    sin capítulo."""
    caps = []
    if elemento == "castillo":
        caps = [(c, t, [doc.getObject(n) for n in ns if doc.getObject(n)]) for c, t, ns in CAPITULOS]
    for c, t, label in CAPITULOS_GRUPO:
        g = grupo(doc, label)
        caps.append((c, t, de_diseno(g.Group) if g else []))
    generados = []
    for c, t, label in GRUPOS_GENERADOS:
        g = grupo(doc, label)
        generados.append((c, t, de_diseno(g.Group) if g else []))
    vistos = {o.Name for _, _, os_ in caps + generados for o in os_}
    resto = [o for o in de_diseno(doc.Objects) if o.Name not in vistos]
    sin_capitulo = []
    if elemento == "castillo":
        if resto:
            caps.append(("otras", "Otras piezas", resto))
            sin_capitulo = [o.Label for o in resto]
    elif resto:
        # las piezas del juguete, antes que su figura de referencia
        caps.insert(0, (elemento, f"{comun.ELEMENTOS[elemento]['titulo']} (modelos/{elemento}.FCStd)", resto))
    return [c for c in caps + generados if c[2]], sin_capitulo


def main():
    elemento = comun.ELEMENTO
    os.makedirs(FIG, exist_ok=True)
    for f in os.listdir(FIG):
        os.remove(os.path.join(FIG, f))
    doc = fc_comun.abrir_documento(comun.FCSTD)
    doc.recompute()
    caps, sin_capitulo = repartir(doc, elemento)
    sueltos = SUELTOS if elemento == "castillo" else ()
    principal = visibles_en_iso([o for c, _, objs in caps if c not in sueltos for o in objs])
    lineas = edges_2d(Part.makeCompound([o.Shape for o in principal]))
    xs = [p[0] for l in lineas for p in l]
    ys = [p[1] for l in lineas for p in l]
    marco = (min(xs), min(ys), max(xs), max(ys))
    iso("final_todo", [o for _, _, objs in caps for o in visibles_en_iso(objs)], [])

    capitulos, previas = [], []
    for clave, titulo, objs in comun.progreso(caps, "Capítulos del tutorial", detalle=lambda c: c[1]):
        nuevas = visibles_en_iso(objs)
        if clave in sueltos:
            iso(clave, [], nuevas)
        else:
            iso(clave, previas, nuevas, marco)
            previas += nuevas
        capitulos.append({"clave": clave, "titulo": titulo, "objetos": [datos_objeto(o) for o in objs]})
        print(f"{titulo}: {len(objs)} objetos")
    ventana = next((o for o in doc.Objects if o.Label == SKETCH_VENTANA), None)
    if sin_capitulo:
        print(f"AVISO: {len(sin_capitulo)} objetos sin capítulo (van a «Otras piezas»): {', '.join(sin_capitulo)}")
    comun.escribir_json(os.path.join(DIR_TUTORIAL, "datos.json"), {
        "elemento": elemento, "varsets": datos_varsets(doc, elemento), "capitulos": capitulos,
        "extra": {"ventana": datos_sketch(ventana)} if ventana else {},
        "sin_capitulo": sin_capitulo, "version": list(App.Version()[:3]),
    })
    print(f"Datos y figuras en {os.path.relpath(DIR_TUTORIAL, comun.RAIZ)}")


if fc_comun.es_script_principal(__file__):
    fc_comun.ejecutar(main)
