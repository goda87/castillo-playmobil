"""Paso 2b: trama de sillería grabada con las piedras dibujadas a mano (tarea 8).

Lee el manifiesto (`zona_grabado` de cada pieza con `Grabado`, que calcula
exportar_svg.py) y las piedras de `out/piedras/` (leer_piedras.py; si las
fotos son más nuevas, las vuelve a leer) y monta la sillería:

- Hiladas de `AltoHilada` alineadas con la altura real del castillo (Z = 0
  en la cara de arriba de la base), así que siguen de una pieza a otra.
- Llagas alternas: medio sillar de desfase entre hiladas, con una variación
  `VariacionLargo` por llaga. Las piezas del mismo plano comparten trama
  (mismas piedras a ambos lados de una junta).
- Cada hueco lleva una piedra dibujada al azar (no la misma que su vecina,
  a veces volteada en horizontal) estirada a su tamaño, con `Junta`
  alrededor. De vez en cuando, una piedra sorpresa de 1,5 sillares × 2
  hiladas, solo donde cabe entera; salen todas las sorpresas al menos una
  vez si hay sitio.
- Se graba (negro) lo que no es el interior blanco de una piedra: el dibujo
  y la junta. Todo es determinista (`Semilla`).

Salida: out/grabado/<id>.png (1 bit, negro = grabar, en coordenadas locales
de la pieza: cara de arriba en el tablero) y una capa `grabado` en cada SVG
de corte con esas imágenes colocadas. Actualiza el manifiesto
(`grabado_imagen` por pieza y `grabado` con el resumen y las sorpresas).
Uso: python3 scripts/grabado.py
"""

import base64
import io
import math
import os
import random
import re
import sys

from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comun  # noqa: E402
import leer_piedras  # noqa: E402
import plantilla_piedras  # noqa: E402

DIR_GRABADO = os.path.join(comun.OUT, "grabado")
RES_SORPRESAS = 2.0      # px/mm de la máscara con la que se busca sitio a las sorpresas
SEPARACION_SORPRESAS = 5  # en sillares, entre sorpresas del mismo plano
ATLAS_PX_MM = 4          # resolución de la sillería en los renders de Blender
ATLAS_MARGEN = 4         # px en blanco alrededor de cada imagen del atlas


# --- piedras dibujadas ----------------------------------------------------

def piedras_al_dia():
    """Índice de out/piedras, releyendo las fotos si han cambiado. None si no hay."""
    fotos = leer_piedras.fotos_por_defecto()
    indice = os.path.join(leer_piedras.DIR_PIEDRAS, "indice.json")
    if fotos:
        fuentes = fotos + [leer_piedras.__file__, plantilla_piedras.__file__]
        if not os.path.exists(indice) or os.path.getmtime(indice) < max(map(os.path.getmtime, fuentes)):
            print("Leyendo las fotos de las piedras...")
            if leer_piedras.leer(fotos):
                raise RuntimeError("no se han podido leer todas las fotos de las piedras")
    return comun.leer_json(indice) if os.path.exists(indice) else None


class Dibujo:
    """Piedra dibujada: huella (todo lo que ocupa) y tinta (lo negro), en L 0/255."""

    def __init__(self, p):
        im = Image.open(os.path.join(leer_piedras.DIR_PIEDRAS, p["id"] + ".png")).convert("RGBA")
        r, _, _, a = im.split()
        self.id = p["id"]
        self.huella = Image.eval(a, lambda v: 255 if v > 127 else 0)
        tinta = Image.eval(r, lambda v: 255 if v <= 127 else 0)
        self.tinta = Image.composite(tinta, Image.new("L", im.size, 0), self.huella)
        self.ancho, self.alto = p["ancho_mm"], p["alto_mm"]
        self.trazo = p.get("trazo_mm", 0.0)


def dibujos_de(indice):
    res = {t: [] for t in plantilla_piedras.HOJAS}
    for p in indice["piedras"]:
        res[p["tipo"]].append(Dibujo(p))
    return res


# --- trama de un plano ----------------------------------------------------

class Plano:
    """Trama de sillería de un plano del castillo (todas las piezas coplanarias).

    Coordenadas: s = horizontal a lo largo del plano, z = altura (mm).
    """

    def __init__(self, clave, sil, n_piedras):
        self.clave, self.sil, self.n = clave, sil, n_piedras
        self.sorpresas = []  # (hilada, s0, s1, id)

    def _azar(self, *partes):
        return random.Random("|".join(str(p) for p in (self.sil["Semilla"], self.clave) + partes))

    def llaga(self, k, n):
        """Posición s de la llaga n de la hilada k."""
        largo, var = self.sil["LargoSillar"], self.sil["VariacionLargo"]
        return (n + 0.5 * (k % 2)) * largo + self._azar(k, n).uniform(-var / 2, var / 2) * largo

    def primera_llaga(self, k, s):
        """Índice de la última llaga de la hilada k en s o antes."""
        n = math.floor(s / self.sil["LargoSillar"] - 0.5 * (k % 2)) + 1
        while self.llaga(k, n) > s:
            n -= 1
        return n

    def piedra(self, k, n):
        """(índice de dibujo, volteada) de la piedra n de la hilada k."""
        def bruto(m):
            return self._azar(k, m, "p").randrange(self.n)
        i = bruto(n)
        if self.n > 1 and i == bruto(n - 1):
            i = (i + 1) % self.n
        return i, self._azar(k, n, "v").random() < 0.5

    def sillares(self, k, s_min, s_max):
        """[(s0, s1, n)] de la hilada k entre s_min y s_max, sin los huecos de las sorpresas."""
        largo = self.sil["LargoSillar"]
        n = self.primera_llaga(k, s_min)
        tramos = []
        while self.llaga(k, n) < s_max:
            tramos.append([self.llaga(k, n), self.llaga(k, n + 1), n])
            n += 1
        for hk, s0, s1, _ in self.sorpresas:
            if k not in (hk, hk + 1):
                continue
            nuevos = []
            for a, b, m in tramos:
                if b <= s0 or a >= s1:
                    nuevos.append([a, b, m])
                    continue
                if a < s0:
                    nuevos.append([a, s0, m])
                if b > s1:
                    nuevos.append([s1, b, m])
            # un resto muy corto junto a la sorpresa se une a su vecino
            tramos = []
            for t in nuevos:
                if t[1] - t[0] < 0.35 * largo and tramos and abs(tramos[-1][1] - t[0]) < 1e-9:
                    tramos[-1][1] = t[1]
                else:
                    tramos.append(t)
            for i in range(len(tramos) - 2, -1, -1):
                t, sig = tramos[i], tramos[i + 1]
                if t[1] - t[0] < 0.35 * largo and abs(t[1] - sig[0]) < 1e-9:
                    sig[0] = t[0]
                    del tramos[i]
        return [tuple(t) for t in tramos]


def marco_plano(pz):
    """(clave del plano, cs, cz): s = x + cs, z = y + cz en la cara de arriba. None si no es vertical."""
    m = pz["colocacion"]
    if abs(m[2][1] - 1) > 1e-6:
        return None
    g = pz["grosor"]
    t = [m[i][2] * g + m[i][3] for i in range(3)]  # punto local (0, 0, g) en el mundo
    eje_s = [m[i][0] for i in range(3)]
    normal = [m[i][2] for i in range(3)]
    desplazamiento = sum(a * b for a, b in zip(t, normal))
    clave = ",".join(f"{v:.3f}" for v in normal) + f"@{desplazamiento:.1f}"
    return clave, sum(a * b for a, b in zip(t, eje_s)), t[2]


# --- máscaras de la zona --------------------------------------------------

def caja_zona(zona):
    xs = [x for z in zona for x, _ in z["exterior"]]
    ys = [y for z in zona for _, y in z["exterior"]]
    return min(xs), min(ys), max(xs), max(ys)


def mascara_zona(zona, caja, res):
    x0, _, x1, y1 = caja
    w = max(1, math.ceil((x1 - x0) * res))
    h = max(1, math.ceil((y1 - caja[1]) * res))
    im = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(im)

    def px(pts):
        return [((x - x0) * res, (y1 - y) * res) for x, y in pts]
    for z in zona:
        d.polygon(px(z["exterior"]), fill=255)
        for hueco in z["huecos"]:
            d.polygon(px(hueco), fill=0)
    return im


# --- sorpresas ------------------------------------------------------------

def elegir_sorpresas(grabadas, planos, sil, ids_sorpresas, areas):
    """Reparte las sorpresas por los planos. Devuelve [(pid, hilada, s0, s1, id)]."""
    largo, alto = sil["LargoSillar"], sil["AltoHilada"]
    ancho = 1.5 * largo
    area_total = sum(areas.values())
    candidatos = []
    for pid, pz, clave, cs, cz in grabadas:
        caja = caja_zona(pz["zona_grabado"])
        mascara = mascara_zona(pz["zona_grabado"], caja, RES_SORPRESAS)
        x0, y0, x1, y1 = caja
        plano = planos[clave]
        k0 = math.floor((y0 + cz) / alto)
        for k in range(k0, math.floor((y1 + cz) / alto)):
            n = plano.primera_llaga(k, x0 + cs)
            while plano.llaga(k, n) + ancho < x1 + cs:
                s0 = plano.llaga(k, n)
                n += 1
                bx0, bx1 = s0 - cs, s0 + ancho - cs
                by0, by1 = k * alto - cz, (k + 2) * alto - cz
                if bx0 < x0 or by0 < y0 or by1 > y1:
                    continue
                trozo = mascara.crop((math.floor((bx0 - x0) * RES_SORPRESAS),
                                      math.floor((y1 - by1) * RES_SORPRESAS),
                                      math.ceil((bx1 - x0) * RES_SORPRESAS),
                                      math.ceil((y1 - by0) * RES_SORPRESAS)))
                if trozo.getextrema()[0] == 255:
                    candidatos.append((pid, clave, k, s0))
    # Por rondas: en cada una, una sorpresa por pieza (de la de más cara
    # grabada a la de menos), lejos de las demás del mismo plano.
    random.Random(f"{sil['Semilla']}|sorpresas").shuffle(candidatos)
    por_pieza = {}
    for c in candidatos:
        por_pieza.setdefault(c[0], []).append(c)
    orden_piezas = sorted(por_pieza, key=lambda pid: -areas[pid])
    objetivo = max(len(ids_sorpresas), round(area_total / 1e6 * sil["SorpresasPorM2"]))
    minimo = SEPARACION_SORPRESAS * largo
    elegidas = []
    while len(elegidas) < objetivo:
        antes = len(elegidas)
        for pid in orden_piezas:
            if len(elegidas) >= objetivo:
                break
            for c in por_pieza[pid]:
                _, clave, k, s0 = c
                if all(e[1] != clave or math.hypot(s0 - e[3], (k - e[2]) * alto) >= minimo
                       for e in elegidas):
                    elegidas.append(c)
                    por_pieza[pid].remove(c)
                    break
        if len(elegidas) == antes:
            break
    orden = list(ids_sorpresas)
    random.Random(f"{sil['Semilla']}|dibujos").shuffle(orden)
    res = []
    for i, (pid, clave, k, s0) in enumerate(sorted(elegidas)):
        ident = orden[i % len(orden)]
        planos[clave].sorpresas.append((k, s0, s0 + ancho, ident))
        res.append((pid, k, s0, s0 + ancho, ident))
    return res


# --- imagen de una pieza --------------------------------------------------

def imagen_pieza(pz, plano, cs, cz, sil, dibujos):
    """(imagen 1 bit, caja local, nº de piedras, nº de sorpresas)."""
    res, alto, junta = sil["Resolucion"], sil["AltoHilada"], sil["Junta"]
    caja = caja_zona(pz["zona_grabado"])
    x0, y0, x1, y1 = caja
    zona = mascara_zona(pz["zona_grabado"], caja, res)
    # Se graba lo que no cubre ninguna piedra (junta) y la tinta de todas.
    # Cada piedra crece medio trazo por cada lado: los contornos de piedras
    # vecinas se solapan y forman una sola línea.
    huellas = Image.new("L", zona.size, 0)
    tintas = Image.new("L", zona.size, 0)
    cache = {}

    def pegar(dib, voltear, bx0, by0, bx1, by1):
        mx = dib.trazo * (bx1 - bx0) / dib.ancho / 2
        my = dib.trazo * (by1 - by0) / dib.alto / 2
        c = (round((bx0 - mx - x0) * res), round((y1 - by1 - my) * res),
             round((bx1 + mx - x0) * res), round((y1 - by0 + my) * res))
        w, h = c[2] - c[0], c[3] - c[1]
        if w < 2 or h < 2:
            return
        k = (dib.id, voltear, w, h)
        if k not in cache:
            par = []
            for m in (dib.huella, dib.tinta):
                m = m.transpose(Image.FLIP_LEFT_RIGHT) if voltear else m
                par.append(m.resize((w, h), Image.BILINEAR).point(lambda v: 255 if v > 127 else 0))
            cache[k] = par
        huellas.paste(255, c[:2], cache[k][0])
        tintas.paste(255, c[:2], cache[k][1])

    piedras = sorpresas = 0
    for k in range(math.floor((y0 + cz) / alto), math.ceil((y1 + cz) / alto)):
        by0, by1 = k * alto - cz + junta / 2, (k + 1) * alto - cz - junta / 2
        for s0, s1, n in plano.sillares(k, x0 + cs, x1 + cs):
            i, voltear = plano.piedra(k, n)
            pegar(dibujos["piedras"][i], voltear, s0 - cs + junta / 2, by0, s1 - cs - junta / 2, by1)
            piedras += 1
    por_id = {d.id: d for d in dibujos["sorpresas"]}
    for k, s0, s1, ident in plano.sorpresas:
        bx0, bx1 = s0 - cs + junta / 2, s1 - cs - junta / 2
        by0, by1 = k * alto - cz + junta / 2, (k + 2) * alto - cz - junta / 2
        if bx1 < x0 or bx0 > x1 or by1 < y0 or by0 > y1:
            continue
        pegar(por_id[ident], False, bx0, by0, bx1, by1)
        sorpresas += 1
    # madera (255) = huella sin tinta; lo demás se graba (0)
    lienzo = Image.composite(Image.new("L", zona.size, 0), huellas, tintas)
    blanco = Image.new("L", zona.size, 255)
    final = Image.composite(lienzo, blanco, zona)
    return final.point(lambda v: 255 if v > 127 else 0, "1"), caja, piedras, sorpresas


# --- atlas para Blender ------------------------------------------------------

def atlas(imagenes, res):
    """Junta las imágenes {id: im} (a `res` px/mm) en una sola textura gris para los renders.

    Más baja de resolución (`ATLAS_PX_MM`), en filas ordenadas por altura y
    con margen blanco: el píxel (0, 0) de cada esquina es madera, así que las
    caras sin coordenadas UV salen sin grabar. Devuelve la imagen y, por
    pieza, [x, y, kx, ky]: posición en el atlas (px, desde arriba a la
    izquierda) y px/mm en cada eje.
    """
    reducidas = {}
    for pid, im in imagenes.items():
        k = ATLAS_PX_MM / res
        reducidas[pid] = im.convert("L").resize(
            (max(1, round(im.width * k)), max(1, round(im.height * k))), Image.BOX)
    m = ATLAS_MARGEN
    area = sum((r.width + m) * (r.height + m) for r in reducidas.values())
    ancho = max(max(r.width for r in reducidas.values()) + 2 * m, math.ceil(math.sqrt(area) * 1.1))
    sitios, x, y, alto_fila = {}, m, m, 0
    for pid in sorted(reducidas, key=lambda i: (-reducidas[i].height, i)):
        r = reducidas[pid]
        if x + r.width + m > ancho:
            x, y, alto_fila = m, y + alto_fila + m, 0
        sitios[pid] = (x, y)
        x += r.width + m
        alto_fila = max(alto_fila, r.height)
    im = Image.new("L", (ancho, y + alto_fila + m), 255)
    entradas = {}
    for pid, (x, y) in sitios.items():
        r, orig = reducidas[pid], imagenes[pid]
        im.paste(r, (x, y))
        entradas[pid] = [x, y, r.width / orig.width * res, r.height / orig.height * res]
    return im, entradas



# --- SVG ------------------------------------------------------------------

def capa_svg(hoja, piezas, alto):
    """Capa `grabado` (imágenes incrustadas) de una hoja de corte."""
    lineas = ['<g id="grabado" inkscape:label="grabado" inkscape:groupmode="layer">']
    for pz in piezas:
        gi = pz.get("grabado_imagen")
        if not gi or pz["hoja"]["archivo"] != hoja:
            continue
        m = pz["hoja"]["matriz"]
        a, b, c, d, tx, ty = m[0][0], m[0][1], m[1][0], m[1][1], m[0][3], m[1][3]
        x0, y1 = gi["origen"]
        e = a * x0 + b * y1 + tx
        f = alto - (c * x0 + d * y1 + ty)
        with open(os.path.join(comun.OUT, gi["archivo"]), "rb") as fh:
            datos = base64.b64encode(fh.read()).decode("ascii")
        lineas.append(
            f'<image data-capa="grabado" data-pieza="{pz["id"]}" x="0" y="0" '
            f'width="{gi["ancho_mm"]:.4f}" height="{gi["alto_mm"]:.4f}" preserveAspectRatio="none" '
            f'style="image-rendering:pixelated" '
            f'transform="matrix({a:g} {-c:g} {-b:g} {d:g} {e:.4f} {f:.4f})" '
            f'xlink:href="data:image/png;base64,{datos}"/>')
    lineas.append("</g>")
    return "\n".join(lineas)


def insertar_capa(ruta, capa):
    with open(ruta, encoding="utf-8") as f:
        svg = f.read()
    svg = re.sub(r'<g id="grabado".*?</g>\n', "", svg, flags=re.S)
    if 'xmlns:xlink' not in svg:
        svg = svg.replace('<svg xmlns="http://www.w3.org/2000/svg" ',
                          '<svg xmlns="http://www.w3.org/2000/svg" '
                          'xmlns:xlink="http://www.w3.org/1999/xlink" ', 1)
    # debajo de las demás capas: se graba antes de cortar
    svg = re.sub(r"(</title>\n)", lambda mt: mt.group(1) + capa + "\n", svg, count=1)
    with open(ruta, "w", encoding="utf-8") as f:
        f.write(svg)


# --- main -----------------------------------------------------------------

def main():
    man = comun.leer_manifiesto()
    sil = man.get("silleria") or {k: v for k, (v, _, _) in comun.PARAMETROS_SILLERIA.items()}
    os.makedirs(DIR_GRABADO, exist_ok=True)
    for f in os.listdir(DIR_GRABADO):
        os.remove(os.path.join(DIR_GRABADO, f))
    for pz in man["piezas"]:
        pz.pop("grabado_imagen", None)

    avisos = []
    grabadas = []
    for pz in man["piezas"]:
        if not pz["grabado"] or not pz.get("zona_grabado"):
            continue
        marco = marco_plano(pz)
        if marco is None:
            avisos.append(f"{pz['id']} ({pz['nombre']}): solo se graba sillería en piezas verticales")
            continue
        grabadas.append((pz["id"], pz) + marco)

    indice = piedras_al_dia()
    dibujos = dibujos_de(indice) if indice else None
    if not grabadas or not dibujos or not dibujos["piedras"]:
        if grabadas:
            avisos.append("no hay piedras dibujadas (out/piedras): los SVG salen sin sillería")
        man["grabado"] = {"piezas": 0, "piedras": 0, "sorpresas": [], "avisos": avisos}
        for h in man["hojas"]:
            insertar_capa(os.path.join(comun.DIR_SVG, h["archivo"]), capa_svg(h["archivo"], [], 0))
        comun.escribir_manifiesto(man)
        for a in avisos:
            print("AVISO:", a)
        return

    planos = {}
    for _, _, clave, _, _ in grabadas:
        planos.setdefault(clave, Plano(clave, sil, len(dibujos["piedras"])))
    areas = {}
    for pid, pz, _, _, _ in grabadas:
        m = mascara_zona(pz["zona_grabado"], caja_zona(pz["zona_grabado"]), RES_SORPRESAS)
        areas[pid] = m.histogram()[255] / RES_SORPRESAS ** 2
    area = sum(areas.values())
    ids_sorpresas = [d.id for d in dibujos["sorpresas"]]
    colocadas = elegir_sorpresas(grabadas, planos, sil, ids_sorpresas, areas) if ids_sorpresas else []

    total_piedras = 0
    imagenes = {}
    for pid, pz, clave, cs, cz in grabadas:
        im, caja, n_p, n_s = imagen_pieza(pz, planos[clave], cs, cz, sil, dibujos)
        archivo = os.path.join("grabado", pid + ".png")
        im.save(os.path.join(comun.OUT, archivo), optimize=True, transparency=1)
        res = sil["Resolucion"]
        pz["grabado_imagen"] = {"archivo": archivo, "px_mm": res, "origen": [caja[0], caja[3]],
                                "ancho_mm": im.width / res, "alto_mm": im.height / res,
                                "piedras": n_p, "sorpresas": n_s}
        total_piedras += n_p
        imagenes[pid] = im
    im_atlas, entradas = atlas(imagenes, sil["Resolucion"])
    im_atlas.save(os.path.join(DIR_GRABADO, "atlas.png"), optimize=True)
    for pid, pz, _, _, _ in grabadas:
        pz["grabado_imagen"]["atlas"] = [round(v, 6) for v in entradas[pid]]

    por_id = {pz["id"]: pz for pz in man["piezas"]}
    for h in man["hojas"]:
        insertar_capa(os.path.join(comun.DIR_SVG, h["archivo"]),
                      capa_svg(h["archivo"], man["piezas"], man["parametros"]["AltoHoja"]))
    vistas = {s[4] for s in colocadas}
    if len(vistas) < len(ids_sorpresas):
        avisos.append(f"solo caben {len(vistas)} de las {len(ids_sorpresas)} piedras sorpresa")
    man["grabado"] = {
        "piezas": len(grabadas), "piedras": total_piedras, "area_mm2": round(area),
        "dibujos": {"piedras": len(dibujos["piedras"]), "sorpresas": len(ids_sorpresas)},
        "sorpresas": [{"pieza": pid, "nombre": por_id[pid]["nombre"], "dibujo": ident,
                       "z": round(k * sil["AltoHilada"], 1), "s": round(s0, 1)}
                      for pid, k, s0, _, ident in colocadas],
        "atlas": {"archivo": os.path.join("grabado", "atlas.png"), "px_mm": ATLAS_PX_MM,
                  "ancho": im_atlas.width, "alto": im_atlas.height},
        "avisos": avisos,
    }
    comun.escribir_manifiesto(man)
    print(f"Sillería: {len(grabadas)} piezas, {area / 1e6:.2f} m², {total_piedras} piedras "
          f"({len(dibujos['piedras'])} dibujos) y {len(colocadas)} sorpresas "
          f"({len(vistas)}/{len(ids_sorpresas)} dibujos).")
    for a in avisos:
        print("AVISO:", a)


if __name__ == "__main__":
    main()
