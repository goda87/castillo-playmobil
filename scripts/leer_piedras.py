"""Lector de las fotos o escaneos de la plantilla de piedras (tarea 8).

Lee las hojas de `plantilla_piedras.py` ya dibujadas (piedras, madera y
suelos; con rotulador o a lápiz) y saca cada dibujo como una imagen en
blanco y negro lista para las tramas:

1. Busca los 4 cuadrados negros de las esquinas: de las manchas oscuras de
   la foto, el grupo de 4 que forma un rectángulo de proporción A4 con
   cuadrados del tamaño que da la perspectiva, y que, enderezado, tiene las
   marcas sobre papel y un código claro arriba (así no confunden las cosas
   oscuras de alrededor de la hoja). Endereza la hoja (homografía) a
   `PX_MM` píxeles por mm, en el sistema de la plantilla.
2. Lee los cuadraditos de arriba para saber el tipo de hoja (`HOJAS`),
   probando la hoja del derecho y del revés (y tumbada si no se distingue).
3. Divide por el fondo del papel (iluminación desigual, sombras) y tapa lo
   que en la foto no es papel (la mesa, si la foto corta la hoja).
4. Alinea cada lado de cada casilla con su línea impresa (el papel abombado
   las mueve hasta un par de mm; se buscan por lo oscuro y lo azul, y un
   ajuste suave de toda la hoja corrige las que se confunden con un dibujo)
   y la borra dividiendo por su perfil: lo dibujado encima queda.
5. En cada casilla, umbral propio entre el papel y su trazo más oscuro
   (rotulador o lápiz flojo, hasta `UMBRAL_MAX`) con histéresis: lo aún
   más claro cuenta si está unido al trazo. Lo que transparenta de la otra
   cara o de la hoja de debajo queda fuera.
6. El contorno del dibujo es el trazo más grande. Si no está cerrado (o
   encierra solo una parte), lo cierra: primero con un cierre morfológico
   (huecos de hasta `HUECO_MAX` mm) y, si no basta, con el segmento de la
   envolvente convexa que falta. La tinta fuera del contorno (rayas que se
   salen) se descarta.

Salida (en `out/piedras/`, se regenera):
- `<foto>-<nn>.png`: RGBA recortado a la piedra; transparente fuera, blanco
  dentro y negro lo dibujado (lo que se graba).
- `indice.json`: fotos leídas y, por dibujo, tipo, foto, casilla, tamaño en
  mm, grosor medio del trazo y cómo se cerró.
- `control/<foto>.jpg`: hoja enderezada para revisar: tinta en negro,
  cierres añadidos en rojo, tinta descartada en gris y piedra en verde.

Las fotos se versionan (las del móvil pueden ser .heic: si por dentro son
JPEG se leen tal cual; si son HEIF hace falta `pillow_heif`). El paso
`grabado` del build lo lanza solo si cambia la lista de fotos o alguna foto
(o este script) es más nueva que `out/piedras/indice.json`. A mano:
    python3 scripts/leer_piedras.py [FOTO|CARPETA ...]
Sin argumentos lee las imágenes de `referencias/piedras*/`, `madera*/` y `suelos*/`
(el tipo de cada hoja lo dicen sus cuadraditos, da igual la carpeta).
"""

import argparse
import glob
import itertools
import math
import os
import sys
from collections import deque

from PIL import (Image, ImageChops, ImageDraw, ImageFilter, ImageFont, ImageMath, ImageOps,
                 UnidentifiedImageError)

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comun  # noqa: E402
import plantilla_piedras as pl  # noqa: E402

PX_MM = 8              # resolución de la hoja enderezada
UMBRAL = 0.55          # tinta segura (rotulador): más oscuro que esta fracción del papel
UMBRAL_MAX = 0.84      # el umbral de una casilla dibujada a lápiz no pasa de aquí:
                       # lo que transparenta de la otra cara o de la hoja de debajo queda fuera
UMBRALES_DEBILES = (0.84, 0.86, 0.88)  # histéresis: lo más claro que cuenta si está unido a
                       # trazo seguro; los siguientes solo si el contorno no encierra todo
PERDIDA_MAX = 2.0      # mm² de tinta perdida dentro de la piedra que se aceptan sin probar más
MEZCLA_UMBRAL = 0.5    # umbral = papel − MEZCLA·(papel − trazo más oscuro de la casilla)
BANDA_LINEA = 0.6      # mm a cada lado de la línea impresa de la casilla (ya alineada)
BUSCA_LINEA = 3.5      # mm que se busca la línea impresa alrededor de donde debería estar
AFINA_LINEA = 2.0      # mm que puede moverse cada lado respecto al opuesto (papel abombado)
TOLERANCIA_AJUSTE = 0.6  # mm que puede apartarse un lado del ajuste suave de la hoja
PESO_AZUL = 2          # al buscar la línea impresa, cuánto pesa lo azul frente a lo oscuro
MARGEN_LINEA = 0.15    # sobre el número de la casilla, tinta = más oscuro que la línea − esto (× papel)
NUMERO = 255           # etiqueta del número de la casilla en `_impreso`
AZUL_NUMERO = 8        # sobre el número, azul − rojo por debajo de esto es lápiz, no la cifra
SUAVIZADO = 0.6        # desenfoque (px) antes de umbralizar, contra los dientes de sierra
MOTA_MIN = 0.8         # mm²: manchas más pequeñas se ignoran
TINTA_MIN = 15.0       # mm²: una casilla con menos tinta está vacía
HUECO_MAX = 4.0        # mm: huecos del contorno que se cierran con el cierre morfológico
HUECO_CERRADA = 2.0    # mm: huecos que se prueban a cerrar aunque el contorno ya encierre algo
CRECE_MIN = 1.2        # … y se cierran si así lo encerrado crece al menos este factor
TRAMO_MIN = 1.5        # mm: tramos de envolvente sin tinta que se dibujan al cerrar
INTERIOR_MIN = 0.25    # fracción de la caja del contorno que debe quedar dentro
GRUPOS_MAX = 30        # grupos de 4 manchas que se prueban como marcas de esquina
GRUPOS_GRANDES = 10    # si ninguno vale, los más grandes (muchos clavos rellenos tapan las marcas)
MARGEN_BITS = 30       # contraste mínimo (0–127) de los cuadraditos del código
DIR_PIEDRAS = os.path.join(comun.OUT_RAIZ, "piedras")   # comunes a todos los elementos
EXTENSIONES = (".jpg", ".jpeg", ".png", ".tif", ".tiff", ".webp", ".heic", ".heif")


# --- geometría ------------------------------------------------------------

def _resolver(a, b):
    """Resuelve a·x = b (Gauss con pivote parcial)."""
    n = len(b)
    m = [fila[:] + [v] for fila, v in zip(a, b)]
    for c in range(n):
        p = max(range(c, n), key=lambda f: abs(m[f][c]))
        m[c], m[p] = m[p], m[c]
        for f in range(c + 1, n):
            k = m[f][c] / m[c][c]
            for j in range(c, n + 1):
                m[f][j] -= k * m[c][j]
    x = [0.0] * n
    for f in range(n - 1, -1, -1):
        x[f] = (m[f][n] - sum(m[f][j] * x[j] for j in range(f + 1, n))) / m[f][f]
    return x


def homografia(origen, destino):
    """Coeficientes (a…h) que llevan los puntos `origen` a `destino`."""
    a, b = [], []
    for (x, y), (u, v) in zip(origen, destino):
        a.append([x, y, 1, 0, 0, 0, -u * x, -u * y])
        b.append(u)
        a.append([0, 0, 0, x, y, 1, -v * x, -v * y])
        b.append(v)
    return _resolver(a, b)


def _envolvente(puntos):
    """Envolvente convexa (cadena monótona), en sentido antihorario."""
    p = sorted(set(puntos))
    if len(p) < 3:
        return p

    def giro(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    inf, sup = [], []
    for q in p:
        while len(inf) >= 2 and giro(inf[-2], inf[-1], q) <= 0:
            inf.pop()
        inf.append(q)
    for q in reversed(p):
        while len(sup) >= 2 and giro(sup[-2], sup[-1], q) <= 0:
            sup.pop()
        sup.append(q)
    return inf[:-1] + sup[:-1]


# --- máscaras (bytearray de w·h, 1 = sí) ----------------------------------

def _mascara(im):
    return bytearray(1 if v else 0 for v in im.tobytes())


def _imagen(m, w, h):
    return Image.frombytes("L", (w, h), bytes(255 if v else 0 for v in m))


def _componentes(m, w, h, ocho=True):
    """Componentes conexas de `m` (listas de índices)."""
    visto = bytearray(len(m))
    vec = (-1, 1, -w, w, -w - 1, -w + 1, w - 1, w + 1) if ocho else (-1, 1, -w, w)
    res = []
    for i0 in range(len(m)):
        if not m[i0] or visto[i0]:
            continue
        visto[i0] = 1
        comp, cola = [i0], deque([i0])
        while cola:
            i = cola.popleft()
            x = i % w
            for d in vec:
                j = i + d
                if j < 0 or j >= len(m) or visto[j] or not m[j]:
                    continue
                if abs(j % w - x) > 1:
                    continue
                visto[j] = 1
                comp.append(j)
                cola.append(j)
        res.append(comp)
    return res


def _exterior(tinta, w, h):
    """Fondo alcanzable desde el borde sin cruzar tinta (vecindad 4)."""
    ext = bytearray(len(tinta))
    cola = deque()
    for x in range(w):
        for i in (x, (h - 1) * w + x):
            if not tinta[i] and not ext[i]:
                ext[i] = 1
                cola.append(i)
    for y in range(h):
        for i in (y * w, y * w + w - 1):
            if not tinta[i] and not ext[i]:
                ext[i] = 1
                cola.append(i)
    while cola:
        i = cola.popleft()
        x = i % w
        for j in (i - w, i + w) + ((i - 1,) if x > 0 else ()) + ((i + 1,) if x < w - 1 else ()):
            if 0 <= j < len(tinta) and not tinta[j] and not ext[j]:
                ext[j] = 1
                cola.append(j)
    return ext


def _caja(indices, w):
    xs = [i % w for i in indices]
    ys = [i // w for i in indices]
    return min(xs), min(ys), max(xs), max(ys)


def _contorno(tinta, w, h):
    """Índices del trazo cuya caja es mayor (el contorno de la piedra)."""
    comps = _componentes(tinta, w, h)
    if not comps:
        return None

    def area(c):
        x0, y0, x1, y1 = _caja(c, w)
        return (x1 - x0 + 1) * (y1 - y0 + 1)
    return max(comps, key=area)


def _cerrado(contorno, w, h):
    """(cerrado, relleno): relleno = contorno + lo que encierra."""
    solo = bytearray(w * h)
    for i in contorno:
        solo[i] = 1
    ext = _exterior(solo, w, h)
    x0, y0, x1, y1 = _caja(contorno, w)
    dentro = sum(1 for i, v in enumerate(ext) if not v and not solo[i])
    relleno = bytearray(0 if v else 1 for v in ext)
    return dentro >= INTERIOR_MIN * (x1 - x0 + 1) * (y1 - y0 + 1), relleno


def _cierre_morfologico(tinta, w, h, r):
    """Tinta tras dilatar y erosionar con un cuadrado de lado 2r+1."""
    im = _imagen(tinta, w, h)
    im = im.filter(ImageFilter.MaxFilter(2 * r + 1)).filter(ImageFilter.MinFilter(2 * r + 1))
    return _mascara(im.point(lambda v: 255 if v > 127 else 0))


def _grosor_trazo(tinta, w, h):
    """Grosor medio del trazo en px: área / (mitad del perímetro)."""
    area = borde = 0
    for i, v in enumerate(tinta):
        if not v:
            continue
        area += 1
        x = i % w
        if (x == 0 or not tinta[i - 1] or x == w - 1 or not tinta[i + 1]
                or i < w or not tinta[i - w] or i >= len(tinta) - w or not tinta[i + w]):
            borde += 1
    return max(2.0, 2.0 * area / max(borde, 1))


def _puentes(tinta, w, h, r):
    """Cierre morfológico de radio `r` px, pero añadiendo solo los trozos nuevos
    que separan el interior del exterior (los puentes sobre los huecos del
    contorno), no las esquinas rellenadas. (tinta, añadido, relleno) o None
    si ni así queda cerrado."""
    cerrada = _cierre_morfologico(tinta, w, h, r)
    ok, relleno = _cerrado(_contorno(cerrada, w, h), w, h)
    if not ok:
        return None
    ext = _exterior(cerrada, w, h)
    interior = bytearray(1 if relleno[i] and not cerrada[i] else 0 for i in range(len(tinta)))
    nuevo = bytearray(1 if cerrada[i] and not tinta[i] else 0 for i in range(len(tinta)))
    anadido = bytearray(len(tinta))
    for comp in _componentes(nuevo, w, h):
        toca_ext = toca_int = False
        for i in comp:
            for j in (i - 1, i + 1, i - w, i + w):
                if 0 <= j < len(tinta):
                    toca_ext |= bool(ext[j])
                    toca_int |= bool(interior[j])
            if toca_ext and toca_int:
                break
        if toca_ext and toca_int:
            for i in comp:
                anadido[i] = 1
    nueva = bytearray(a | b for a, b in zip(tinta, anadido))
    ok, relleno = _cerrado(_contorno(nueva, w, h), w, h)
    return (nueva, anadido, relleno) if ok else None


def cerrar(tinta, w, h):
    """Cierra el contorno si hace falta. Devuelve (tinta, añadido, relleno, cómo)."""
    contorno = _contorno(tinta, w, h)
    ok, relleno = _cerrado(contorno, w, h)
    if ok:
        # Cerrado, pero quizá solo en parte: un hueco pequeño en el borde y
        # una grieta que lo cruza de lado a lado dejan cerrada solo una mitad.
        # Si cerrando huecos pequeños se encierra bastante más, vale eso.
        # (se prueba el mayor y, si sirve, se busca el menor que sirve)
        area = sum(relleno)

        def crece(r):
            res = _puentes(tinta, w, h, r)
            return res if res and sum(res[2]) > CRECE_MIN * area else None
        alto = int(HUECO_CERRADA * PX_MM / 2)
        mejor = crece(alto)
        if not mejor:
            return tinta, bytearray(len(tinta)), relleno, "cerrada"
        bajo = 0                       # bajo no sirve, alto sí
        while alto - bajo > 1:
            medio = (alto + bajo) // 2
            res = crece(medio)
            if res:
                alto, mejor = medio, res
            else:
                bajo = medio
        return mejor + (f"hueco de {2 * alto / PX_MM:.1f} mm",)

    # 1) cierre morfológico, con radio creciente
    for r in range(1, int(HUECO_MAX * PX_MM / 2) + 1):
        res = _puentes(tinta, w, h, r)
        if res:
            return res + (f"hueco de {2 * r / PX_MM:.1f} mm",)

    # 2) tramos de la envolvente convexa del contorno sin tinta cerca
    contorno = _contorno(tinta, w, h)
    grosor = _grosor_trazo(tinta, w, h)
    cerca = _mascara(_imagen(tinta, w, h).filter(ImageFilter.MaxFilter(2 * int(grosor) + 1))
                     .point(lambda v: 255 if v > 127 else 0))
    env = _envolvente([(i % w, i // w) for i in contorno])
    lienzo = Image.new("L", (w, h), 0)
    dib = ImageDraw.Draw(lienzo)
    paso = 0.5
    for a, b in zip(env, env[1:] + env[:1]):
        largo = ((b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2) ** 0.5
        n = max(1, int(largo / paso))
        tramo = []
        for k in range(n + 1):
            x = a[0] + (b[0] - a[0]) * k / n
            y = a[1] + (b[1] - a[1]) * k / n
            libre = not cerca[min(h - 1, int(round(y))) * w + min(w - 1, int(round(x)))]
            if libre:
                tramo.append((x, y))
            if (not libre or k == n) and tramo:
                if len(tramo) * paso >= TRAMO_MIN * PX_MM:
                    # se alarga un poco para que empalme con el trazo
                    dib.line([_atras(tramo[0], a, b, grosor), _atras(tramo[-1], b, a, grosor)],
                             fill=255, width=int(round(grosor)))
                tramo = []
    anadido = bytearray(1 if v and not t else 0 for v, t in zip(_mascara(lienzo), tinta))
    nueva = bytearray(a | b for a, b in zip(tinta, anadido))
    ok, relleno = _cerrado(_contorno(nueva, w, h), w, h)
    if not ok:  # 3) los tramos casi empalman: huecos pequeños entre ellos y el trazo
        for r in range(1, int(HUECO_MAX * PX_MM / 2) + 1):
            res = _puentes(nueva, w, h, r)
            if res:
                nueva, mas, relleno = res
                anadido = bytearray(a | b for a, b in zip(anadido, mas))
                ok = True
                break
    return nueva, anadido, relleno, ("envolvente" if ok else "abierta")


def _atras(p, hacia, desde, d):
    """`p` desplazado `d` px en la dirección desde→hacia (sin pasar de `hacia`)."""
    dx, dy = hacia[0] - desde[0], hacia[1] - desde[1]
    n = (dx * dx + dy * dy) ** 0.5 or 1
    t = min(d, ((hacia[0] - p[0]) ** 2 + (hacia[1] - p[1]) ** 2) ** 0.5)
    return (p[0] + dx / n * t, p[1] + dy / n * t)


# --- hoja ------------------------------------------------------------------

def _normalizada(gris, px_mm):
    """Gris dividido por el fondo del papel (255 = papel, 0 = negro).

    El fondo se estima a ~1 px/mm con un filtro máximo de 11 mm, que borra
    los trazos y también los cuadrados de las esquinas (7 mm).
    """
    w, h = gris.size
    k = max(1.0, px_mm)
    peq = gris.resize((max(1, round(w / k)), max(1, round(h / k))), Image.BILINEAR)
    fondo = peq.filter(ImageFilter.MaxFilter(11)).filter(ImageFilter.GaussianBlur(3))
    fondo = fondo.resize((w, h), Image.BILINEAR)
    return ImageMath.lambda_eval(
        lambda a: a["convert"](a["min"](a["g"] * 255 / (a["f"] + 1), 255), "L"), g=gris, f=fondo)


def _candidatos_marca(gris):
    """Manchas oscuras que pueden ser marcas de esquina: (x, y, lado) en px de la foto."""
    w, h = gris.size
    k = max(1, max(w, h) // 1200)
    peq = gris.resize((w // k, h // k), Image.BILINEAR)
    pw, ph = peq.size
    # la foto abarca algo más que el A4: estimación de px/mm por lo alto
    norm = _normalizada(peq, max(pw, ph) / (1.3 * pl.ALTO_A4))
    # el filtro máximo borra los trazos finos y deja los cuadrados (7 mm)
    oscuro = norm.filter(ImageFilter.MaxFilter(3)).point(lambda v: 255 if v < 110 else 0)
    res = []
    for comp in _componentes(_mascara(oscuro), pw, ph):
        x0, y0, x1, y1 = _caja(comp, pw)
        cw, ch = x1 - x0 + 3, y1 - y0 + 3  # +2: lo que se come el filtro máximo
        # la perspectiva aplasta los cuadrados: se admite hasta 2,2 : 1
        if min(cw, ch) < max(pw, ph) / 250 or max(cw, ch) > max(pw, ph) / 12:
            continue
        if max(cw, ch) > 2.2 * min(cw, ch) or len(comp) < 0.6 * (cw - 2) * (ch - 2):
            continue
        cx = sum(i % pw for i in comp) / len(comp)
        cy = sum(i // pw for i in comp) / len(comp)
        res.append((cx * k + k / 2, cy * k + k / 2, (cw * ch) ** 0.5 * k))
    return res


def _cuadrilatero(cuatro):
    """Los 4 puntos en orden horario (en la imagen) desde el de arriba a la izquierda."""
    cx = sum(p[0] for p in cuatro) / 4
    cy = sum(p[1] for p in cuatro) / 4
    orden = sorted(cuatro, key=lambda p: math.atan2(p[1] - cy, p[0] - cx))
    i = min(range(4), key=lambda j: orden[j][0] + orden[j][1])
    return orden[i:] + orden[:i]


def _error_marcas(cuatro):
    """Lo que se aparta un grupo de 4 candidatos de las marcas de la plantilla
    (proporción del rectángulo y tamaño de cada cuadrado según la perspectiva).
    None si es imposible (no es convexo, o un lado mide mucho más que el opuesto)."""
    q = _cuadrilatero(cuatro)
    giros = []
    for j in range(4):
        a, b, c = q[j], q[(j + 1) % 4], q[(j + 2) % 4]
        giros.append((b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0]))
    if not (all(g > 0 for g in giros) or all(g < 0 for g in giros)):
        return None
    lados = [math.dist(q[j][:2], q[(j + 1) % 4][:2]) for j in range(4)]
    if max(lados[0], lados[2]) > 2 * min(lados[0], lados[2]) \
            or max(lados[1], lados[3]) > 2 * min(lados[1], lados[3]):
        return None
    plantilla = pl.marcas()
    (x0, y0), (x1, _), (_, y2) = plantilla[:3]
    proporcion = abs(y2 - y0) / abs(x1 - x0)          # alto / ancho entre marcas
    a1, a2 = lados[0] + lados[2], lados[1] + lados[3]
    giro = 0 if a2 >= a1 else 1                        # hoja de pie o tumbada en la foto
    err = abs(math.log(max(a1, a2) / min(a1, a2) / proporcion))
    # tamaño de cada cuadrado: el que da la homografía en ese punto (escala local)
    a, b, c, d, e, f, g, h = homografia(plantilla, [p[:2] for p in q[giro:] + q[:giro]])
    det = abs(a * (e - f * h) - b * (d - f * g) + c * (d * h - e * g))
    for (x, y), p in zip(plantilla, q[giro:] + q[:giro]):
        w = abs(g * x + h * y + 1)
        esperado = pl.LADO_MARCA * (det / w ** 3) ** 0.5
        err += abs(math.log(p[2] / esperado)) / 4
    return err


def _grupos_de_marcas(gris):
    """Grupos de 4 candidatos que pueden ser las marcas, del más al menos
    parecido a la plantilla (cada uno en orden horario desde arriba a la izq.).

    Devuelve (los `GRUPOS_MAX` mejores, los `GRUPOS_GRANDES` de más área entre
    los demás). Los segundos se prueban solo si no vale ninguno de los
    primeros: los dibujos con muchas manchas como las marcas (clavos rellenos
    de las bandas) forman cientos de cuadriláteros pequeños que encajan mejor
    que las marcas de verdad y las dejan fuera; la hoja, en cambio, ocupa
    casi toda la foto."""
    cand = _candidatos_marca(gris)
    if len(cand) < 4:
        raise RuntimeError(f"solo se ven {len(cand)} marcas de esquina (hacen falta 4)")
    cand = sorted(cand, key=lambda c: -c[2])[:40]   # los más grandes; con 40 hay de sobra
    grupos = []
    for cuatro in itertools.combinations(cand, 4):
        err = _error_marcas(cuatro)
        if err is not None and err < 1.2:
            q = [p[:2] for p in _cuadrilatero(cuatro)]
            area = abs(sum(q[j][0] * q[j - 1][1] - q[j - 1][0] * q[j][1] for j in range(4))) / 2
            grupos.append((err, area, q))
    grupos.sort(key=lambda g: g[0])
    grandes = sorted(grupos[GRUPOS_MAX:], key=lambda g: -g[1])[:GRUPOS_GRANDES]
    return [g[2] for g in grupos[:GRUPOS_MAX]], [g[2] for g in grandes]


def _enderezada(gris, marcas, giro, caja_mm=None, relleno=255):
    """Hoja enderezada y normalizada a PX_MM (o solo el trozo `caja_mm` =
    (x0, y0, x1, y1) en mm de la plantilla), con las marcas en el orden `giro`.
    `relleno`: gris de lo que cae fuera de la foto (con 0 no aclara el fondo
    estimado del papel de al lado; luego hay que taparlo)."""
    x0, y0, x1, y1 = caja_mm or (0, 0, pl.ANCHO_A4, pl.ALTO_A4)
    destino = [((x - x0) * PX_MM, (y - y0) * PX_MM) for x, y in pl.marcas()]
    coef = homografia(destino, marcas[giro:] + marcas[:giro])
    tam = (int(round((x1 - x0) * PX_MM)), int(round((y1 - y0) * PX_MM)))
    hoja = gris.transform(tam, Image.PERSPECTIVE, coef, Image.BICUBIC, fillcolor=relleno)
    return _normalizada(hoja, PX_MM)


def _son_marcas(gris, marcas, giro):
    """¿Están las 4 marcas, negras y rodeadas de papel, donde dice la plantilla?"""
    r = pl.LADO_MARCA / 2
    for cx, cy in pl.marcas():
        trozo = _enderezada(gris, marcas, giro, (cx - 2 * r, cy - 2 * r, cx + 2 * r, cy + 2 * r))
        n = trozo.width
        dentro = trozo.crop((int(n * 0.35), int(n * 0.35), int(n * 0.65), int(n * 0.65)))
        negro = sum(dentro.tobytes()) / max(1, len(dentro.tobytes()))
        if negro > 90:
            return False
        # anillo de papel entre 1,25 r y 1,9 r del centro (cerca del borde de
        # la foto el papel sale más oscuro: se compara con el negro de la marca)
        anillo = [v for (i, v) in enumerate(trozo.tobytes())
                  if n * 0.31 < max(abs(i % n - n / 2), abs(i // n - n / 2)) < n * 0.47]
        if sum(1 for v in anillo if v > negro + 80) < 0.9 * len(anillo):
            return False
    return True


def _lectura_bits(norm, origen=(0.0, 0.0)):
    """(tipo, margen) del código de arriba; margen = lo lejos del gris medio que
    está el cuadradito más dudoso (0–127). Tipo None si no es ninguno.
    `origen`: esquina (mm) de la plantilla que corresponde al píxel (0, 0) de `norm`."""
    mejor = (None, -1.0)
    for tipo, hoja in pl.HOJAS.items():
        margen = 255.0
        for (x, y, lw, lh), b in zip(pl.bits(tipo), hoja["bits"]):
            m = 0.8  # se mira el centro del cuadradito
            x, y = x - origen[0], y - origen[1]
            caja = tuple(int(round(v * PX_MM)) for v in (x + m, y + m, x + lw - m, y + lh - m))
            region = norm.crop(caja)
            media = sum(region.tobytes()) / max(1, region.width * region.height)
            margen = min(margen, 128 - media if b else media - 128)
        if margen > mejor[1]:
            mejor = (tipo if margen > 0 else None, margen)
    return mejor


def buscar_hoja(gris):
    """(marcas, giro, tipo): las 4 marcas de esquina (px de la foto, en orden
    horario desde arriba a la izquierda), cuántas posiciones hay que girar ese
    orden para que coincida con `pl.marcas()` y el tipo de hoja.

    Se prueban los grupos de manchas oscuras que mejor encajan con la plantilla
    (rectángulo de proporción A4, cuadrados del tamaño que toca) y se queda el
    que, enderezado, tiene las marcas sobre papel y un código claro arriba: así
    no confunden las cosas oscuras de alrededor de la hoja ni la perspectiva.
    """
    xs = [x for x, _, _, _ in pl.bits(next(iter(pl.HOJAS)))]
    caja_bits = (min(xs) - 10, 0.0, max(xs) + pl.LADO_BIT + 10, pl.MARGEN + pl.LADO_MARCA + 10)
    mejor = (None, None, None, -1.0)
    for grupos in _grupos_de_marcas(gris):
        for marcas in grupos:
            # hoja de pie o tumbada en la foto: el lado largo de la plantilla debe
            # caer en el lado largo del cuadrilátero (si se distingue bien)
            ancho = math.dist(marcas[0], marcas[1]) + math.dist(marcas[2], marcas[3])
            alto = math.dist(marcas[1], marcas[2]) + math.dist(marcas[3], marcas[0])
            giros = (0, 2) if alto > 1.15 * ancho else (1, 3) if ancho > 1.15 * alto else range(4)
            for giro in giros:
                norm = _enderezada(gris, marcas, giro, caja_bits)
                tipo, margen = _lectura_bits(norm, caja_bits[:2])
                if tipo and margen >= MARGEN_BITS and margen > mejor[3] and _son_marcas(gris, marcas, giro):
                    mejor = (marcas, giro, tipo, margen)
        if mejor[0] is not None:
            break
    if mejor[0] is None:
        raise RuntimeError("no se encuentran las 4 marcas de esquina y el código de la hoja")
    return mejor[:3]


def abrir(foto):
    """Abre la foto con PIL. Los .heic del móvil a veces son JPEG por dentro
    (los abre PIL tal cual); si son HEIF de verdad hace falta `pillow_heif`."""
    try:
        return Image.open(foto)
    except UnidentifiedImageError:
        if not foto.lower().endswith((".heic", ".heif")):
            raise
    try:
        import pillow_heif
    except ImportError:
        raise RuntimeError("foto HEIF: instala python-pillow-heif o pásala a JPEG "
                           "(heif-convert foto.heic foto.jpg)") from None
    pillow_heif.register_heif_opener()
    return Image.open(foto)


def _fuera_de_la_hoja(gris, marcas, giro):
    """Máscara en coordenadas de la plantilla (a PX_MM): 255 donde la foto no
    ve papel (la hoja cortada por el borde de la foto, la mesa de debajo).

    A 1 px/mm: papel = más claro que la mitad del papel del centro de la hoja
    y unido a él; los dibujos y las marcas quedan dentro (se rellenan los
    agujeros). Se encoge 1 mm por la sombra del borde de la hoja."""
    pw, ph = int(pl.ANCHO_A4), int(pl.ALTO_A4)
    destino = [(x, y) for x, y in pl.marcas()]
    coef = homografia(destino, marcas[giro:] + marcas[:giro])
    peq = gris.transform((pw, ph), Image.PERSPECTIVE, coef, Image.BILINEAR, fillcolor=0)
    peq = peq.filter(ImageFilter.MedianFilter(3))
    centro = sorted(peq.crop((pw // 4, ph // 4, 3 * pw // 4, 3 * ph // 4)).tobytes())
    papel = centro[len(centro) // 2]
    claro = _mascara(peq.point(lambda v: 255 if v > papel / 2 else 0))
    comps = _componentes(claro, pw, ph, ocho=False)
    hoja = bytearray(pw * ph)
    for i in max(comps, key=len) if comps else []:
        hoja[i] = 1
    fuera = _exterior(hoja, pw, ph)            # lo no papel que toca el borde
    im = _imagen(fuera, pw, ph).filter(ImageFilter.MaxFilter(3))
    # = resize(NEAREST), que en Pillow 12.1.1-2ubuntu1.5 falla (SystemError)
    w, h = int(pl.ANCHO_A4 * PX_MM), int(pl.ALTO_A4 * PX_MM)
    return im.transform((w, h), Image.AFFINE, (pw / w, 0, 0, 0, ph / h, 0), Image.NEAREST)


def enderezar(foto):
    """(tipo, hoja normalizada a PX_MM en coordenadas de la plantilla, azul).

    `azul`: azul − rojo de la hoja enderezada (128 = gris neutro), para
    encontrar las líneas impresas de las casillas; None si la foto es gris.
    Lo que queda fuera del papel en la foto sale blanco."""
    color = ImageOps.exif_transpose(abrir(foto)).convert("RGB")
    gris = color.convert("L")
    marcas, giro, tipo = buscar_hoja(gris)
    rojo, _, azul = color.split()
    if rojo.tobytes() == azul.tobytes():
        azul = None
    else:
        azul = ImageMath.lambda_eval(
            lambda a: a["convert"](a["min"](a["max"](a["b"] - a["r"] + 128, 0), 255), "L"),
            b=_enderezada(azul, marcas, giro, relleno=0), r=_enderezada(rojo, marcas, giro, relleno=0))
    norm = ImageChops.lighter(_enderezada(gris, marcas, giro, relleno=0),
                              _fuera_de_la_hoja(gris, marcas, giro))
    return tipo, norm, azul


def _mediana(im, puntos, ancho=0, maximo=False):
    """Mediana del gris en `puntos` = (x, y, horizontal); con `ancho` > 0, de lo
    más oscuro (o lo más claro, con `maximo`) a ±ancho px a lo ancho de la línea."""
    datos, w, h = im.tobytes(), im.width, im.height
    elige = max if maximo else min
    vals = []
    for x, y, horiz in puntos:
        ks = [(0, k) if horiz else (k, 0) for k in range(-ancho, ancho + 1)]
        v = [datos[(y + b) * w + x + a] for a, b in ks if 0 <= x + a < w and 0 <= y + b < h]
        if v:
            vals.append(elige(v))
    vals.sort()
    return vals[len(vals) // 2] if vals else (0 if maximo else 255)


def _lados(caja_mm, lados):
    """Puntos (x, y, horizontal) en px de cada lado de la casilla (sin las esquinas
    redondeadas), con cada lado desplazado lo que diga `lados` = (izq, arr, der, aba)."""
    x, y, cw, ch = caja_mm
    di, da, dd, db = lados
    vs = [int(round(v * PX_MM)) for v in _rango(y + 3, y + ch - 3, 0.25)]
    us = [int(round(u * PX_MM)) for u in _rango(x + 3, x + cw - 3, 0.25)]
    xi, xd = int(round(x * PX_MM)), int(round((x + cw) * PX_MM))
    ya, yb = int(round(y * PX_MM)), int(round((y + ch) * PX_MM))
    return ([(xi + di, v, False) for v in vs], [(u, ya + da, True) for u in us],
            [(xd + dd, v, False) for v in vs], [(u, yb + db, True) for u in us])


def alinear_casilla(norm, azul, caja_mm):
    """(izq, arr, der, aba): desplazamiento en px de cada lado de la línea impresa
    de la casilla respecto a la plantilla.

    Las marcas de las esquinas solo corrigen la perspectiva: si el papel está
    abombado, las casillas quedan hasta un par de mm fuera de sitio y no
    siempre igual por cada lado. Cada lado se puntúa por lo oscuro y, si la
    foto tiene color, por lo azul (`azul`: azul − rojo; el lápiz y el
    rotulador son grises o algo amarillos con la luz de casa), con la mediana
    a lo largo del lado (un trazo torcido no cuenta). Primero se busca un
    desplazamiento común para cada pareja de lados (izq + der, arr + aba)
    con la nota del PEOR de los dos: la línea impresa está en los dos a la
    vez, un trazo dibujado (por oscuro que sea) o la línea de la casilla de
    al lado, solo en uno. Luego cada lado por separado, ±`AFINA_LINEA`."""
    r = int(BUSCA_LINEA * PX_MM)
    f = int(AFINA_LINEA * PX_MM)
    cache = {}

    def nota(i, d):  # cuanto más alta, más parece la línea impresa
        if (i, d) not in cache:
            lados = [0, 0, 0, 0]
            lados[i] = d
            puntos = _lados(caja_mm, lados)[i]
            v = 255 - _mediana(norm, puntos)
            if azul is not None:
                v += PESO_AZUL * (_mediana(azul, puntos) - 128)
            cache[i, d] = v
        return cache[i, d]

    res = [0, 0, 0, 0]
    for a, b in ((0, 2), (1, 3)):
        comun = max(range(-r, r + 1), key=lambda d: (min(nota(a, d), nota(b, d)), -abs(d)))
        for i in (a, b):
            res[i] = max(range(comun - f, comun + f + 1), key=lambda d: (nota(i, d), -abs(d - comun)))
    return tuple(res)


def _ajuste(puntos, grado):
    """Coeficientes del polinomio (grado 1 o 2 en x, y) que mejor ajusta (x, y, v)."""
    def terminos(x, y):
        return [1, x, y] + ([x * x, x * y, y * y] if grado == 2 else [])
    n = len(terminos(0, 0))
    a = [[0.0] * n for _ in range(n)]
    b = [0.0] * n
    for x, y, v in puntos:
        t = terminos(x, y)
        for i in range(n):
            b[i] += t[i] * v
            for j in range(n):
                a[i][j] += t[i] * t[j]
    for i in range(n):
        a[i][i] += 1e-6
    c = _resolver(a, b)
    return lambda x, y: sum(ci * ti for ci, ti in zip(c, terminos(x, y)))


def alinear_hoja(norm, azul, cajas):
    """`alinear_casilla` de todas las casillas, corrigiendo las que se salen.

    El papel se curva poco a poco: cada lado (los izquierdos, los de arriba…)
    sigue un polinomio suave en la hoja. Un lado que se aparta más de
    `TOLERANCIA_AJUSTE` de ese ajuste se ha confundido con un dibujo y se cambia
    por lo que dice el ajuste."""
    al = [list(alinear_casilla(norm, azul, c)) for c in cajas]
    if len(cajas) < 4:
        return [tuple(a) for a in al]
    grado = 2 if len(cajas) >= 10 else 1
    for i in range(4):
        pts = []
        for (x, y, cw, ch), a in zip(cajas, al):
            px = x + (cw if i == 2 else 0 if i == 0 else cw / 2)
            py = y + (ch if i == 3 else 0 if i == 1 else ch / 2)
            pts.append((px, py, a[i]))
        buenos = pts
        for _ in range(3):
            f = _ajuste(buenos, grado)
            nuevos = [p for p in pts if abs(f(p[0], p[1]) - p[2]) <= TOLERANCIA_AJUSTE * PX_MM]
            if len(nuevos) < (6 if grado == 2 else 3) or nuevos == buenos:
                break
            buenos = nuevos
        for a, (px, py, v) in zip(al, pts):
            if abs(f(px, py) - v) > TOLERANCIA_AJUSTE * PX_MM:
                a[i] = int(round(f(px, py)))
    return [tuple(a) for a in al]


def _impreso(caja_mm, origen_px, w, h, num, lados):
    """Lo impreso en la casilla, en el recorte que empieza en `origen_px`: lista
    de w·h con 0 = nada, k + K + 1 = a k px de la línea del borde (k > 0 hacia
    fuera, |k| ≤ K = BANDA_LINEA) y NUMERO = su número."""
    x, y, cw, ch = caja_mm
    di, da, dd, db = lados
    ox, oy = origen_px
    k_max = int(round(BANDA_LINEA * PX_MM))
    xi, xd = x * PX_MM + di - ox, (x + cw) * PX_MM + dd - ox
    ya, yb = y * PX_MM + da - oy, (y + ch) * PX_MM + db - oy
    im = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(im)
    # rectángulos concéntricos de fuera a dentro, de 2 px (sin huecos en las
    # esquinas): cada píxel se queda con el último, el de su distancia
    for k in range(k_max, -k_max - 1, -1):
        d.rounded_rectangle((xi - k, ya - k, xd + k, yb + k), radius=max(1, PX_MM + k),
                            outline=k + k_max + 1, width=2)
    if num is not None:  # número de la casilla: texto de 2,4 mm con la base a 3,2 mm
        d.rectangle((xi + 0.9 * PX_MM, ya + 1.2 * PX_MM,
                     xi + (1.5 + 1.6 * len(str(num))) * PX_MM, ya + 3.5 * PX_MM), fill=NUMERO)
    return im.tobytes()


def perfil_de_linea(norm, cajas, alineadas):
    """Gris de la línea impresa de las casillas a lo ancho (k = −K…K px desde su
    centro, + hacia fuera), como fracción del papel: mediana de todos los
    lados de la hoja ya alineados. Sirve para quitar la línea y ver el lápiz
    que pasa por encima o pegado a ella."""
    k_max = int(round(BANDA_LINEA * PX_MM))
    datos, w, h = norm.tobytes(), norm.width, norm.height
    muestras = {k: [] for k in range(-k_max - 3, k_max + 4)}
    for caja, al in zip(cajas, alineadas):
        for lado, (sx, sy) in zip(_lados(caja, al), ((-1, 0), (0, -1), (1, 0), (0, 1))):
            for x, y, _ in lado[::2]:
                for k in muestras:
                    u, v = x + sx * k, y + sy * k
                    if 0 <= u < w and 0 <= v < h:
                        muestras[k].append(datos[v * w + u])
    med = {k: sorted(m)[len(m) // 2] if m else 255 for k, m in muestras.items()}
    papel = max(1, (med[-k_max - 3] + med[k_max + 3]) / 2)
    return {k: min(1.0, max(0.05, med[k] / papel)) for k in range(-k_max, k_max + 1)}


def _rango(a, b, paso=0.5):
    n = max(0, int((b - a) / paso))
    return [a + i * paso for i in range(n + 1)]


def _tinta_perdida(tinta, relleno, w, h):
    """mm² de tinta que se queda fuera de la piedra pero dentro de su envolvente
    convexa: señal de que el contorno no se ha cerrado del todo (un borde muy
    flojo) y una grieta o una veta se ha quedado con un trozo de la piedra."""
    puntos = []
    for y in range(h):
        fila = relleno[y * w:(y + 1) * w]
        if 1 in fila:
            puntos += [(fila.index(1), y), (w - 1 - fila[::-1].index(1), y)]
    env = _envolvente(puntos)
    if len(env) < 3:
        return 0.0
    lados = list(zip(env, env[1:] + env[:1]))
    n = 0
    for i, (t, r) in enumerate(zip(tinta, relleno)):
        if t and not r:
            x, y = i % w, i // w
            if all((b[0] - a[0]) * (y - a[1]) - (b[1] - a[1]) * (x - a[0]) >= 0 for a, b in lados):
                n += 1
    return n / (PX_MM * PX_MM)


def leer_casilla(norm, caja_mm, margen_mm, num=None, lados=(0, 0, 0, 0), perfil=None, azul=None):
    """Procesa una casilla. Devuelve un dict con las máscaras o None si está vacía.

    Umbral propio de cada casilla, a medio camino entre el papel y su trazo
    más oscuro: el rotulador sale como siempre y el lápiz flojo también
    (hasta `UMBRAL_MAX`). Lo que no llega pero está por debajo de
    `UMBRAL_DEBIL` cuenta si está unido a lo que sí (histéresis); si aun así
    el contorno no encierra toda la piedra (`_tinta_perdida`), se prueba con
    `UMBRALES_DEBILES` más claros y se queda la lectura que menos pierde.
    La línea impresa del borde (`lados`, de `alinear_hoja`) se quita
    dividiendo por su `perfil` (`perfil_de_linea`): lo que se dibuja encima
    o pegado a ella queda como sobre el papel. Sobre el número de la casilla
    (impreso en azul) cuenta lo que es mucho más oscuro que él y, si la foto
    tiene color (`azul`), lo oscuro que no es azul."""
    x, y, cw, ch = caja_mm
    di, da, dd, db = lados
    caja = (int(round((x - margen_mm) * PX_MM)) + di, int(round((y - margen_mm) * PX_MM)) + da,
            int(round((x + cw + margen_mm) * PX_MM)) + dd, int(round((y + ch + margen_mm) * PX_MM)) + db)
    recorte = norm.crop(caja).filter(ImageFilter.GaussianBlur(SUAVIZADO))
    w, h = recorte.size
    datos = recorte.tobytes()
    impreso = _impreso(caja_mm, caja[:2], w, h, num, lados)
    libres = sorted(v for v, m in zip(datos, impreso) if not m)
    papel = libres[len(libres) // 2]
    trazo = libres[len(libres) // 100]
    umbral = max(UMBRAL * papel, min(UMBRAL_MAX * papel, papel - MEZCLA_UMBRAL * (papel - trazo)))
    k_max = int(round(BANDA_LINEA * PX_MM))
    if perfil is None:
        perfil = {k: 1.0 for k in range(-k_max, k_max + 1)}
    factor = [1.0] * 256           # por etiqueta de `_impreso`
    for k, f in perfil.items():
        factor[k + k_max + 1] = 1 / f
    umbral_numero = min(umbral, (perfil[0] - MARGEN_LINEA) * papel)
    color = azul.crop(caja).tobytes() if azul is not None else bytes(len(datos))
    # gris corregido (sin la línea impresa) y si es el número de la casilla
    gris = [v * factor[m] if m != NUMERO else v for v, m in zip(datos, impreso)]
    numero = [m == NUMERO for m in impreso]
    neutro = [azul is not None and c < 128 + AZUL_NUMERO for c in color]

    def umbralizar(u):
        """Tinta más oscura que `u`; sobre el número, solo si no es azul."""
        return bytearray((gris[i] < umbral_numero or (neutro[i] and gris[i] < u)) if numero[i]
                         else gris[i] < u for i in range(len(datos)))
    fuerte = umbralizar(umbral)

    mejor = None
    for debil_rel in UMBRALES_DEBILES:
        debil = umbralizar(max(umbral, debil_rel * papel))
        # histéresis: el lápiz más flojo cuenta si está unido a trazo claro
        # (un borde hecho más suave que el resto del dibujo); suelto, no
        tinta = bytearray(len(datos))
        for comp in _componentes(debil, w, h):
            if any(fuerte[i] for i in comp):
                for i in comp:
                    tinta[i] = 1
        for comp in _componentes(tinta, w, h):
            if len(comp) < MOTA_MIN * PX_MM * PX_MM:
                for i in comp:
                    tinta[i] = 0
        # vacía si no hay tinta lejos de la línea impresa: lo que quede pegado a
        # ella es la propia línea mal borrada (más oscura junto al borde de la foto)
        if sum(1 for t, m in zip(tinta, impreso) if t and not m) < TINTA_MIN * PX_MM * PX_MM:
            return None
        tinta, anadido, relleno, como = cerrar(tinta, w, h)
        perdida = _tinta_perdida(tinta, relleno, w, h) if como != "abierta" else float("inf")
        if mejor is None or perdida < mejor[0]:
            mejor = (perdida, tinta, anadido, relleno, como)
        if perdida <= PERDIDA_MAX:
            break
    _, tinta, anadido, relleno, como = mejor
    descartado = bytearray(1 if t and not r else 0 for t, r in zip(tinta, relleno))
    dibujo = bytearray(1 if t and r else 0 for t, r in zip(tinta, relleno))
    return {"caja": caja, "w": w, "h": h, "dibujo": dibujo, "anadido": anadido,
            "relleno": relleno, "descartado": descartado, "como": como,
            "umbral": umbral / papel}


def png_piedra(c):
    """RGBA recortado a la piedra: transparente fuera, blanco dentro, negro el dibujo."""
    w, h = c["w"], c["h"]
    alfa = _imagen(c["relleno"], w, h)
    color = _imagen(c["dibujo"], w, h).point(lambda v: 255 - v)
    im = Image.merge("RGBA", (color, color, color, alfa))
    return im.crop(alfa.getbbox())


def control(norm, resultados):
    """Hoja de control: verde = piedra, negro = tinta, rojo = cierre, gris = descartado."""
    im = Image.merge("RGB", [norm.point(lambda v: 160 + v * 95 // 255)] * 3)
    capas = (("relleno", (200, 240, 200)), ("dibujo", (0, 0, 0)),
             ("descartado", (150, 150, 150)), ("anadido", (230, 0, 0)))
    for c in resultados:
        if not c.get("w"):
            continue
        x0, y0 = c["caja"][:2]
        for clave, rgb in capas:
            m = _imagen(c[clave], c["w"], c["h"])
            im.paste(Image.new("RGB", m.size, rgb), (x0, y0), m)
    dib = ImageDraw.Draw(im)
    try:  # la fuente por defecto de PIL no tiene tildes
        fuente = ImageFont.truetype("DejaVuSans.ttf", 3 * PX_MM)
    except OSError:
        fuente = ImageFont.load_default(3 * PX_MM)
    for c in resultados:
        x0, y0, x1, y1 = c["caja"]
        dib.rectangle((x0, y0, x1, y1), outline=(90, 150, 230), width=2)
        dib.text((x0 + 6, y0 + 4), f"{c['casilla']}: {c['como']}", fill=(0, 0, 200), font=fuente)
    return im.resize((im.width // 2, im.height // 2), Image.LANCZOS)


def fotos_de(rutas):
    res = []
    for r in rutas:
        if os.path.isdir(r):
            res += sorted(os.path.join(r, f) for f in os.listdir(r)
                          if f.lower().endswith(EXTENSIONES))
        else:
            res.append(r)
    return res


def fotos_por_defecto():
    """Imágenes de `referencias/piedras*/`, `referencias/madera*/` y `referencias/suelos*/`."""
    return fotos_de(sorted(c for patron in ("piedras*", "madera*", "suelos*")
                           for c in glob.glob(os.path.join(comun.RAIZ, "referencias", patron))))


def leer(fotos):
    """Lee las fotos y regenera out/piedras. Devuelve el nº de fotos que fallan."""
    os.makedirs(os.path.join(DIR_PIEDRAS, "control"), exist_ok=True)
    for f in (glob.glob(os.path.join(DIR_PIEDRAS, "*.png"))
              + glob.glob(os.path.join(DIR_PIEDRAS, "control", "*.jpg"))):
        os.remove(f)
    indice, errores = [], 0
    for foto in comun.progreso(fotos, "Leyendo fotos", detalle=os.path.basename):
        base = os.path.splitext(os.path.basename(foto))[0]
        try:
            tipo, norm, azul = enderezar(foto)
        except RuntimeError as e:
            print(f"{foto}: ERROR {e}")
            errores += 1
            continue
        margen = min(pl.HOJAS[tipo]["hueco"]) / 2 - 0.5
        resultados, cuenta = [], {}
        cajas = pl.casillas(tipo)
        alineadas = alinear_hoja(norm, azul, cajas)
        perfil = perfil_de_linea(norm, cajas, alineadas)
        for n, (caja_mm, lados) in enumerate(zip(cajas, alineadas), 1):
            c = leer_casilla(norm, caja_mm, margen, n, lados, perfil, azul)
            if c is None:
                x, y, cw, ch = caja_mm
                c = {"caja": tuple(int(round(v * PX_MM)) for v in (x, y, x + cw, y + ch)),
                     "como": "vacía"}
            c["casilla"] = n
            resultados.append(c)
            cuenta[c["como"].split(" ")[0]] = cuenta.get(c["como"].split(" ")[0], 0) + 1
            if c["como"] in ("vacía", "abierta"):
                continue
            ident = f"{base}-{n:02d}"
            im = png_piedra(c)
            im.save(os.path.join(DIR_PIEDRAS, ident + ".png"))
            indice.append({"id": ident, "tipo": tipo, "foto": os.path.relpath(foto, comun.RAIZ),
                           "casilla": n, "ancho_mm": round(im.width / PX_MM, 1),
                           "alto_mm": round(im.height / PX_MM, 1),
                           "trazo_mm": round(_grosor_trazo(c["dibujo"], c["w"], c["h"]) / PX_MM, 2),
                           "cierre": c["como"]})
        control(norm, resultados).save(os.path.join(DIR_PIEDRAS, "control", base + ".jpg"),
                                       quality=88)
        print(f"{os.path.basename(foto)}: hoja de {tipo}, "
              + ", ".join(f"{v} {k}" for k, v in sorted(cuenta.items())))
    comun.escribir_json(os.path.join(DIR_PIEDRAS, "indice.json"),
                        {"px_mm": PX_MM, "fotos": [os.path.relpath(f, comun.RAIZ) for f in fotos],
                         "piedras": indice})
    cuenta = {t: sum(1 for p in indice if p["tipo"] == t) for t in pl.HOJAS}
    print(f"{DIR_PIEDRAS}: " + ", ".join(f"{n} {t}" for t, n in cuenta.items() if n))
    return errores


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("fotos", nargs="*", help="imágenes o carpetas")
    a = ap.parse_args()
    fotos = fotos_de(a.fotos) if a.fotos else fotos_por_defecto()
    if not fotos:
        sys.exit("no hay fotos de la plantilla de piedras")
    if leer(fotos):
        sys.exit(1)


if __name__ == "__main__":
    main()
