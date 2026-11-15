"""Compensación del kerf en los polígonos de corte (Python puro, sin FreeCAD).

La usa cortar.py al hacer los SVG: el despiece guarda los perfiles a su
medida y el corte desplaza cada contorno kerf/2 hacia fuera de la pieza (el
contorno exterior crece y los huecos encogen), con el kerf que se quiera, sin
rehacer ningún despiece.

`desplazar` sirve para desplazamientos pequeños comparados con la pieza
(décimas de mm): esquinas vivas (inglete, achaflanado si el inglete pasa de
`LIMITE_INGLETE` veces el desplazamiento, como el de shapely), y las aristas
cortas que desaparecen al desplazar (rincones) se quitan. Si el contorno
desplazado se cruza consigo mismo (un paso más estrecho que el kerf se
cierra: p. ej. una mortaja que toca por una esquina una muesca del borde),
se parte en lazos por los cruces: el contorno que crece se queda con el lazo
grande y los bolsillos que quedan encerrados pasan a ser huecos; el hueco que
encoge puede quedar en varios. Si aun así no sale, devuelve None.
"""

import math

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
