"""Lector de las fotos o escaneos de la plantilla de piedras (tarea 8).

Lee las hojas de `plantilla_piedras.py` ya dibujadas y saca cada piedra como
una imagen en blanco y negro lista para la trama de sillería:

1. Busca los 4 cuadrados negros de las esquinas y endereza la hoja
   (homografía) a `PX_MM` píxeles por mm, en el sistema de la plantilla.
2. Lee los cuadraditos de arriba para saber el tipo de hoja (`HOJAS`). Si
   no encaja, prueba la hoja girada (foto del revés o apaisada).
3. Divide por el fondo del papel (iluminación desigual, sombras) y se queda
   solo con lo muy oscuro: el rotulador. Las casillas azules y lo que
   transparenta de la otra cara del papel quedan fuera.
4. En cada casilla: el contorno de la piedra es el trazo más grande. Si no
   está cerrado, lo cierra: primero con un cierre morfológico (huecos de
   hasta `HUECO_MAX` mm) y, si no basta, con el segmento de la envolvente
   convexa que falta. La tinta fuera del contorno (rayas que se salen) se
   descarta.

Salida (en `out/piedras/`, se regenera):
- `<foto>-<nn>.png`: RGBA recortado a la piedra; transparente fuera, blanco
  dentro y negro lo dibujado (lo que se graba).
- `indice.json`: tipo, foto, casilla, tamaño en mm, grosor medio del trazo
  y cómo se cerró.
- `control/<foto>.jpg`: hoja enderezada para revisar: tinta en negro,
  cierres añadidos en rojo, tinta descartada en gris y piedra en verde.

Las fotos no se versionan. El paso `grabado` del build lo lanza solo si las
fotos (o este script) son más nuevas que `out/piedras/indice.json`. A mano:
    python3 scripts/leer_piedras.py [FOTO|CARPETA ...]
Sin argumentos lee las imágenes de `referencias/piedras*/`, `madera*/` y `suelos*/`
(el tipo de cada hoja lo dicen sus cuadraditos, da igual la carpeta).
"""

import argparse
import glob
import os
import sys
from collections import deque

from PIL import Image, ImageDraw, ImageFilter, ImageMath, ImageOps

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comun  # noqa: E402
import plantilla_piedras as pl  # noqa: E402

PX_MM = 8              # resolución de la hoja enderezada
UMBRAL = 0.55          # tinta: más oscuro que esta fracción del papel
SUAVIZADO = 0.6        # desenfoque (px) antes de umbralizar, contra los dientes de sierra
MOTA_MIN = 0.8         # mm²: manchas más pequeñas se ignoran
TINTA_MIN = 15.0       # mm²: una casilla con menos tinta está vacía
HUECO_MAX = 4.0        # mm: huecos del contorno que se cierran con el cierre morfológico
TRAMO_MIN = 1.5        # mm: tramos de envolvente sin tinta que se dibujan al cerrar
INTERIOR_MIN = 0.25    # fracción de la caja del contorno que debe quedar dentro
DIR_PIEDRAS = os.path.join(comun.OUT, "piedras")
EXTENSIONES = (".jpg", ".jpeg", ".png", ".tif", ".tiff", ".webp")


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


def cerrar(tinta, w, h):
    """Cierra el contorno si hace falta. Devuelve (tinta, añadido, relleno, cómo)."""
    contorno = _contorno(tinta, w, h)
    ok, relleno = _cerrado(contorno, w, h)
    if ok:
        return tinta, bytearray(len(tinta)), relleno, "cerrada"

    # 1) cierre morfológico, con radio creciente
    for r in range(1, int(HUECO_MAX * PX_MM / 2) + 1):
        cerrada = _cierre_morfologico(tinta, w, h, r)
        contorno = _contorno(cerrada, w, h)
        ok, relleno = _cerrado(contorno, w, h)
        if not ok:
            continue
        # Solo se añaden los trozos nuevos que separan el interior del
        # exterior (el puente sobre el hueco), no las esquinas rellenadas.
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
        if ok:
            return nueva, anadido, relleno, f"hueco de {2 * r / PX_MM:.1f} mm"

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


def buscar_marcas(gris):
    """Centros (en px de la foto) de los 4 cuadrados negros de las esquinas."""
    w, h = gris.size
    k = max(1, max(w, h) // 800)
    peq = gris.resize((w // k, h // k), Image.BILINEAR)
    pw, ph = peq.size
    # la foto abarca algo más que el A4: estimación de px/mm por lo alto
    norm = _normalizada(peq, max(pw, ph) / (1.3 * pl.ALTO_A4))
    # el filtro máximo borra los trazos finos y deja los cuadrados (7 mm)
    oscuro = norm.filter(ImageFilter.MaxFilter(5)).point(lambda v: 255 if v < 110 else 0)
    candidatos = []
    for comp in _componentes(_mascara(oscuro), pw, ph):
        x0, y0, x1, y1 = _caja(comp, pw)
        cw, ch = x1 - x0 + 1, y1 - y0 + 1
        if cw < 4 or ch < 4 or max(cw, ch) > max(pw, ph) / 12:
            continue
        if abs(cw - ch) > 0.35 * max(cw, ch) or len(comp) < 0.7 * cw * ch:
            continue
        cx = sum(i % pw for i in comp) / len(comp)
        cy = sum(i // pw for i in comp) / len(comp)
        candidatos.append((cx * k + k / 2, cy * k + k / 2, len(comp)))
    if len(candidatos) < 4:
        raise RuntimeError(f"solo se ven {len(candidatos)} marcas de esquina (hacen falta 4)")
    marcas = []
    for ex, ey in ((0, 0), (w, 0), (w, h), (0, h)):
        marcas.append(min(candidatos, key=lambda c: (c[0] - ex) ** 2 + (c[1] - ey) ** 2)[:2])
    if len(set(marcas)) < 4:
        raise RuntimeError("no se distinguen las 4 marcas de esquina")
    return marcas


def _tipo_por_bits(norm):
    for tipo, hoja in pl.HOJAS.items():
        leidos = []
        for x, y, lw, lh in pl.bits(tipo):
            m = 0.8  # se mira el centro del cuadradito
            caja = tuple(int(round(v * PX_MM)) for v in (x + m, y + m, x + lw - m, y + lh - m))
            region = norm.crop(caja)
            media = sum(region.tobytes()) / max(1, region.width * region.height)
            leidos.append(1 if media < 128 else 0)
        if tuple(leidos) == tuple(hoja["bits"]):
            return tipo
    return None


def enderezar(foto):
    """(tipo, hoja normalizada a PX_MM en coordenadas de la plantilla)."""
    gris = ImageOps.exif_transpose(Image.open(foto)).convert("L")
    marcas = buscar_marcas(gris)
    destino = [(x * PX_MM, y * PX_MM) for x, y in pl.marcas()]
    tam = (int(pl.ANCHO_A4 * PX_MM), int(pl.ALTO_A4 * PX_MM))
    for giro in range(4):  # foto girada: se prueban los 4 órdenes de las marcas
        orden = marcas[giro:] + marcas[:giro]
        coef = homografia(destino, orden)
        hoja = gris.transform(tam, Image.PERSPECTIVE, coef, Image.BICUBIC, fillcolor=255)
        norm = _normalizada(hoja, PX_MM)
        tipo = _tipo_por_bits(norm)
        if tipo:
            return tipo, norm
    raise RuntimeError("no se reconoce el tipo de hoja (cuadraditos de arriba)")


def leer_casilla(norm, caja_mm, margen_mm):
    """Procesa una casilla. Devuelve un dict con las máscaras o None si está vacía."""
    x, y, cw, ch = caja_mm
    caja = tuple(int(round(v * PX_MM)) for v in
                 (x - margen_mm, y - margen_mm, x + cw + margen_mm, y + ch + margen_mm))
    recorte = norm.crop(caja).filter(ImageFilter.GaussianBlur(SUAVIZADO))
    w, h = recorte.size
    umbral = int(UMBRAL * 255)
    tinta = _mascara(recorte.point(lambda v: 255 if v < umbral else 0))
    for comp in _componentes(tinta, w, h):
        if len(comp) < MOTA_MIN * PX_MM * PX_MM:
            for i in comp:
                tinta[i] = 0
    if sum(tinta) < TINTA_MIN * PX_MM * PX_MM:
        return None
    tinta, anadido, relleno, como = cerrar(tinta, w, h)
    descartado = bytearray(1 if t and not r else 0 for t, r in zip(tinta, relleno))
    dibujo = bytearray(1 if t and r else 0 for t, r in zip(tinta, relleno))
    return {"caja": caja, "w": w, "h": h, "dibujo": dibujo, "anadido": anadido,
            "relleno": relleno, "descartado": descartado, "como": como}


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
    for c in resultados:
        x0, y0, x1, y1 = c["caja"]
        dib.rectangle((x0, y0, x1, y1), outline=(90, 150, 230), width=2)
        dib.text((x0 + 6, y0 + 4), f"{c['casilla']}: {c['como']}", fill=(0, 0, 200),
                 font_size=3 * PX_MM)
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
    for f in glob.glob(os.path.join(DIR_PIEDRAS, "*.png")):
        os.remove(f)
    indice, errores = [], 0
    for foto in comun.progreso(fotos, "Leyendo fotos", detalle=os.path.basename):
        base = os.path.splitext(os.path.basename(foto))[0]
        try:
            tipo, norm = enderezar(foto)
        except RuntimeError as e:
            print(f"{foto}: ERROR {e}")
            errores += 1
            continue
        margen = min(pl.HOJAS[tipo]["hueco"]) / 2 - 0.5
        resultados, cuenta = [], {}
        for n, caja_mm in enumerate(pl.casillas(tipo), 1):
            c = leer_casilla(norm, caja_mm, margen)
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
                        {"px_mm": PX_MM, "piedras": indice})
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
