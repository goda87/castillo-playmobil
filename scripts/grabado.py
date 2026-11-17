"""Paso 2b: tramas grabadas con los dibujos hechos a mano (tarea 8).

Sillería en muros y torres (abajo), madera en puertas, puente y trancas y
losas o tarima en los suelos (por la cara de arriba, en hiladas por el
plano del suelo, como la sillería; las losas especiales son las sorpresas).

Paso 3 del despiece de un elemento. Lee su manifiesto (`zona_grabado` de cada
pieza con `Grabado`, que calcula despiece_2d.py) y las piedras de
`out/piedras/` (leer_piedras.py; si las fotos son más nuevas, las vuelve a
leer) y monta la sillería:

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

Salida (en la carpeta del elemento): grabado/<id>.png (1 bit, negro =
grabar, en coordenadas locales de la pieza: cara de arriba en el tablero) y
grabado/trazos.json, las mismas imágenes trazadas en vectores (potrace).
Actualiza el manifiesto (`grabado_imagen` por pieza y `grabado` con el
resumen y las sorpresas).

Las capas de los SVG las pone cortar.py con `capas_hojas`: la capa `grabado`
con las imágenes colocadas, la primera pasada (cara B) con sus agujeros de
registro y la copia en svg_vectorial/ con el grabado como trazados rellenos
(un trazado cerrado por pieza, en coordenadas absolutas de la hoja, para
programas que no importan imágenes, como Rhino). También `atlas` (todas las
imágenes juntas para los renders de Blender).
Uso: CASTILLO_ELEMENTO=silla CASTILLO_OUT=out/elementos/silla python3 scripts/grabado.py
"""

import base64
import io
import math
import os
import random
import re
import subprocess
import sys

from PIL import Image, ImageDraw, ImageFilter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comun  # noqa: E402
import leer_piedras  # noqa: E402
import plantilla_piedras  # noqa: E402

DIR_GRABADO = os.path.join(comun.OUT, "grabado")
RES_SORPRESAS = 2.0      # px/mm de la máscara con la que se busca sitio a las sorpresas
SEPARACION_SORPRESAS = 5  # en sillares, entre sorpresas del mismo plano
ATLAS_PX_MM = 4          # resolución de la sillería en los renders de Blender
ATLAS_MARGEN = 4         # px en blanco alrededor de cada imagen del atlas
RADIO_REGISTRO = 1.5     # mm, agujeros de registro de la cara B
N_REGISTRO = 3
COLOR_REGISTRO = "#00A000"   # marcas de alineación: ni se cortan ni se graban
SUFIJO_CARA_B = "_caraB.svg"
# potrace con sus valores por defecto (motas de ≤ 2 px fuera, esquinas suaves)
# y todo en un solo trazado por imagen; lee PBM por la entrada estándar
POTRACE = ["potrace", "--backend", "svg", "--flat", "--output", "-", "-"]
DECIMALES_VECTOR = 2     # mm: potrace ya redondea a 0,1 px (0,01 mm a 10 px/mm)


# --- piedras dibujadas ----------------------------------------------------

def piedras_al_dia():
    """Índice de out/piedras, releyendo las fotos si han cambiado. None si no hay."""
    fotos = leer_piedras.fotos_por_defecto()
    indice = os.path.join(leer_piedras.DIR_PIEDRAS, "indice.json")
    if fotos:
        fuentes = fotos + [leer_piedras.__file__, plantilla_piedras.__file__]
        leidas = comun.leer_json(indice).get("fotos") if os.path.exists(indice) else None
        if (leidas != [os.path.relpath(f, comun.RAIZ) for f in fotos]  # fotos nuevas o borradas
                or os.path.getmtime(indice) < max(map(os.path.getmtime, fuentes))):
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
        hiladas = self.sil.get("HiladasSorpresa", 2)
        for hk, s0, s1, _ in self.sorpresas:
            if not hk <= k < hk + hiladas:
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
    """Reparte las sorpresas por los planos. Devuelve [(pid, hilada, s0, s1, id)].

    Una sorpresa mide `AnchoSorpresa` sillares × `HiladasSorpresa` hiladas
    (1,5 × 2 en la sillería, 2 × 2 en las losas).
    """
    largo, alto = sil["LargoSillar"], sil["AltoHilada"]
    ancho = sil.get("AnchoSorpresa", 1.5) * largo
    hiladas = sil.get("HiladasSorpresa", 2)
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
                by0, by1 = k * alto - cz, (k + hiladas) * alto - cz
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

class Lienzo:
    """Dibujos pegados sobre la zona grabada de una cara (coordenadas locales).

    Se graba lo que no cubre ningún dibujo (junta) y la tinta de todos. Cada
    dibujo crece medio trazo por cada lado: los contornos de dibujos vecinos
    se solapan y forman una sola línea.
    """

    def __init__(self, zona, res):
        self.caja = caja_zona(zona)
        self.res = res
        self.zona = mascara_zona(zona, self.caja, res)
        self.huellas = Image.new("L", self.zona.size, 0)
        self.tintas = Image.new("L", self.zona.size, 0)
        self.cache = {}

    def pegar(self, dib, bx0, by0, bx1, by1, voltear=False, girar=False, invertir=False, tapar=False):
        """Estira `dib` a la caja local (bx0, by0)–(bx1, by1).

        voltear: espejo izquierda-derecha; invertir: arriba-abajo; girar: 90°
        (el alto del dibujo va a lo largo de x); tapar: borra la tinta que
        hubiera debajo (bandas y adornos sobre los tablones).
        """
        x0, _, _, y1 = self.caja
        res = self.res
        ancho, alto = (dib.alto, dib.ancho) if girar else (dib.ancho, dib.alto)
        mx = dib.trazo * (bx1 - bx0) / ancho / 2
        my = dib.trazo * (by1 - by0) / alto / 2
        c = (round((bx0 - mx - x0) * res), round((y1 - by1 - my) * res),
             round((bx1 + mx - x0) * res), round((y1 - by0 + my) * res))
        w, h = c[2] - c[0], c[3] - c[1]
        if w < 2 or h < 2:
            return
        k = (dib.id, voltear, girar, invertir, w, h)
        if k not in self.cache:
            par = []
            for m in (dib.huella, dib.tinta):
                if girar:
                    m = m.transpose(Image.ROTATE_90)
                if voltear:
                    m = m.transpose(Image.FLIP_LEFT_RIGHT)
                if invertir:
                    m = m.transpose(Image.FLIP_TOP_BOTTOM)
                par.append(m.resize((w, h), Image.BILINEAR).point(lambda v: 255 if v > 127 else 0))
            self.cache[k] = par
        huella, tinta = self.cache[k]
        if tapar:
            self.tintas.paste(0, c[:2], huella)
        self.huellas.paste(255, c[:2], huella)
        self.tintas.paste(255, c[:2], tinta)

    def imagen(self):
        """Imagen de 1 bit: madera (blanco) = huella sin tinta; lo demás se graba (negro)."""
        lienzo = Image.composite(Image.new("L", self.zona.size, 0), self.huellas, self.tintas)
        final = Image.composite(lienzo, Image.new("L", self.zona.size, 255), self.zona)
        return final.point(lambda v: 255 if v > 127 else 0, "1")


def imagen_pieza(pz, plano, cs, cz, sil, normales, especiales, girar=False):
    """Hiladas de dibujos: (imagen 1 bit, caja local, nº de piedras, nº de sorpresas).

    `normales` llenan las hiladas y `especiales` van en los huecos de las
    sorpresas del plano. girar: los dibujos están de pie (tablones) y se
    tumban a lo largo de la hilada.
    """
    alto, junta = sil["AltoHilada"], sil["Junta"]
    hiladas = sil.get("HiladasSorpresa", 2)
    lz = Lienzo(pz["zona_grabado"], sil["Resolucion"])
    x0, y0, x1, y1 = lz.caja
    piedras = sorpresas = 0
    for k in range(math.floor((y0 + cz) / alto), math.ceil((y1 + cz) / alto)):
        by0, by1 = k * alto - cz + junta / 2, (k + 1) * alto - cz - junta / 2
        for s0, s1, n in plano.sillares(k, x0 + cs, x1 + cs):
            i, voltear = plano.piedra(k, n)
            lz.pegar(normales[i], s0 - cs + junta / 2, by0, s1 - cs - junta / 2, by1, voltear, girar)
            piedras += 1
    por_id = {d.id: d for d in especiales}
    for k, s0, s1, ident in plano.sorpresas:
        bx0, bx1 = s0 - cs + junta / 2, s1 - cs - junta / 2
        by0, by1 = k * alto - cz + junta / 2, (k + hiladas) * alto - cz - junta / 2
        if bx1 < x0 or bx0 > x1 or by1 < y0 or by0 > y1:
            continue
        lz.pegar(por_id[ident], bx0, by0, bx1, by1)
        sorpresas += 1
    return lz.imagen(), lz.caja, piedras, sorpresas


# --- madera (puertas, puente, trancas) -------------------------------------

def eje_tablones(pz, centro):
    """'y' si los tablones van a lo largo de la y local de la pieza, 'x' si de la x.

    Puerta y Tablones: de pie (en las piezas verticales la y local es la Z
    del castillo) o, en las inclinadas (el tejado del ariete), bajando por la
    pendiente (la y local sube por ella); en las tumbadas, a lo largo del lado
    largo. Tablero: atravesados, perpendiculares a la dirección de paso
    (la que va del centro del castillo `centro` a la pieza: el puente sale
    del castillo). Viga: a lo largo del lado largo.
    """
    x0, y0, _, x1, y1, _ = pz["bbox_local"]
    largo_x = x1 - x0 >= y1 - y0
    if pz["trama"] in ("Puerta", "Tablones"):
        inclinada = abs(pz["colocacion"][2][1]) > 0.5      # la y local sube más de 30°
        return "y" if marco_plano(pz) or inclinada else ("x" if largo_x else "y")
    if pz["trama"] == "Tablero":
        m = pz["colocacion"]
        medio = [(x0 + x1) / 2, (y0 + y1) / 2]
        paso = [m[i][0] * medio[0] + m[i][1] * medio[1] + m[i][3] - centro[i] for i in range(2)]
        en_x = abs(m[0][0] * paso[0] + m[1][0] * paso[1])   # el paso a lo largo de la x local
        en_y = abs(m[0][1] * paso[0] + m[1][1] * paso[1])
        return "x" if en_x < en_y else "y"
    return "x" if largo_x else "y"


def tablones(pz, tab, centro):
    """Tablones de la pieza: [(v0, v1)] a lo ancho, iguales en las dos caras (atraviesan la madera)."""
    eje = eje_tablones(pz, centro)
    x0, y0, _, x1, y1, _ = pz["bbox_local"]
    v0, v1 = (x0, x1) if eje == "y" else (y0, y1)
    n = 1 if pz["trama"] == "Viga" else max(1, round((v1 - v0) / tab["AnchoTablon"]))
    azar = random.Random(f"{tab['Semilla']}:{pz['id']}:tablones")
    # Tablones: todos iguales, para que caigan en los escalones de la silueta del parapeto
    variacion = 0 if pz["trama"] == "Tablones" else tab["VariacionAncho"]
    pesos = [1 + azar.uniform(-0.5, 0.5) * variacion for _ in range(n)]
    total, cortes, acum = sum(pesos), [v0], 0.0
    for p in pesos:
        acum += p
        cortes.append(v0 + (v1 - v0) * acum / total)
    return list(zip(cortes, cortes[1:]))


def imagen_madera(pz, zona, cara_b, tab, res, dibujos, centro):
    """Madera de una cara: (imagen 1 bit, caja local, nº de dibujos).

    La cara B (la de abajo) se mira desde el otro lado: sus dibujos van en
    espejo en coordenadas locales, así se leen bien al voltear el tablero.
    """
    lz = Lienzo(zona, res)
    eje = eje_tablones(pz, centro)
    x0, y0, _, x1, y1, _ = pz["bbox_local"]
    u0, u1 = (y0, y1) if eje == "y" else (x0, x1)
    largo = u1 - u0
    girar = eje == "x"
    azar = random.Random(f"{tab['Semilla']}:{pz['id']}:{'B' if cara_b else 'A'}")

    def caja(ua, ub, va, vb):
        return (va, ua, vb, ub) if eje == "y" else (ua, va, ub, vb)

    def espejo(v):
        return v != cara_b

    n = 0
    anterior = None
    for va, vb in tablones(pz, tab, centro):
        opciones = [d for d in dibujos["tablones"] if d is not anterior] or dibujos["tablones"]
        dib = anterior = azar.choice(opciones)
        lz.pegar(dib, *caja(u0, u1, va, vb), voltear=espejo(azar.random() < 0.5), girar=girar,
                 invertir=azar.random() < 0.5)
        n += 1
    v_ini, v_fin = tablones(pz, tab, centro)[0][0], tablones(pz, tab, centro)[-1][1]
    alto = tab["AltoBanda"]
    if pz["trama"] in ("Puerta", "Tablero", "Tablones") and dibujos["bandas"] and largo > 4 * alto:
        for centro in (u0 + tab["PosicionBandas"] * largo, u1 - tab["PosicionBandas"] * largo):
            lz.pegar(azar.choice(dibujos["bandas"]), *caja(centro - alto / 2, centro + alto / 2, v_ini, v_fin),
                     voltear=espejo(azar.random() < 0.5), girar=girar, tapar=True)
            n += 1
    if pz["trama"] == "Puerta" and dibujos["adornos"]:
        lado = min(tab["LadoAdorno"], 0.7 * (v_fin - v_ini), 0.25 * largo)
        uc, vc = u0 + tab["AlturaAdorno"] * largo, (v_ini + v_fin) / 2
        lz.pegar(azar.choice(dibujos["adornos"]), *caja(uc - lado / 2, uc + lado / 2, vc - lado / 2, vc + lado / 2),
                 voltear=cara_b, girar=girar, tapar=True)
        n += 1
    return lz.imagen(), lz.caja, n


# --- suelos (losas y tarima) -------------------------------------------------

# (eje s, eje z) del plano en el castillo: las losas siempre en X/Y, así
# siguen de un suelo a otro; la tarima, a lo largo del lado largo del suelo.
EJES_X = ((1, 0, 0), (0, 1, 0))
EJES_Y = ((0, 1, 0), (-1, 0, 0))
GIROS = [None, Image.FLIP_LEFT_RIGHT, Image.FLIP_TOP_BOTTOM, Image.ROTATE_90,
         Image.ROTATE_180, Image.ROTATE_270, Image.TRANSPOSE, Image.TRANSVERSE]


def _columnas(pz):
    m = pz["colocacion"]
    return [[m[i][j] for i in range(3)] for j in range(4)]   # ejes local x, y, z y origen


def eje_tarima(pz):
    """EJES_X o EJES_Y: las tablas van a lo largo del lado más largo del suelo en el castillo."""
    lx, ly, _, _ = _columnas(pz)
    x0, y0, _, x1, y1, _ = pz["bbox_local"]
    en_x = abs(lx[0]) * (x1 - x0) + abs(ly[0]) * (y1 - y0)
    en_y = abs(lx[1]) * (x1 - x0) + abs(ly[1]) * (y1 - y0)
    return EJES_X if en_x >= en_y else EJES_Y


def marco_suelo(pz, ejes):
    """(clave del plano, cs, cz, a) de un suelo con la cara grabada arriba; None si no lo es.

    En el plano s = a11·x + a12·y + cs, z = a21·x + a22·y + cz (x, y
    locales); los a son 0 o ±1 porque los suelos van a escuadra.
    """
    lx, ly, lz, o = _columnas(pz)
    if abs(lz[2] - 1) > 1e-6:
        return None
    ex, ey = ejes
    dot = lambda u, v: sum(p * q for p, q in zip(u, v))  # noqa: E731
    a = tuple(dot(u, e) for e in (ex, ey) for u in (lx, ly))
    if any(min(abs(v), abs(abs(v) - 1)) > 1e-6 for v in a):
        return None
    a = tuple(round(v) for v in a)
    t = [lz[i] * pz["grosor"] + o[i] for i in range(3)]
    return f"{t[2]:.1f}|{ex}", dot(t, ex), dot(t, ey), a


def zona_en_plano(zona, a):
    def f(pts):
        return [[a[0] * x + a[1] * y, a[2] * x + a[3] * y] for x, y in pts]
    return [{"exterior": f(z["exterior"]), "huecos": [f(h) for h in z["huecos"]]} for z in zona]


def a_local(im, caja, a, res):
    """Imagen hecha en el plano (s a la derecha, z arriba) → en coordenadas locales (x, y).

    Devuelve (imagen, caja local). La inversa de `a` es su traspuesta: x =
    a11·p + a21·q, y = a12·p + a22·q; el giro de PIL que lleva la derecha
    del plano a (a11, −a12) y su abajo a (−a21, a22) se busca probándolos.
    """
    derecha, abajo = (a[0], -a[1]), (-a[2], a[3])
    prueba = Image.new("L", (3, 2), 0)
    for v, xy in ((1, (0, 0)), (2, (1, 0)), (3, (0, 1))):
        prueba.putpixel(xy, v)
    for op in GIROS:
        t = prueba if op is None else prueba.transpose(op)
        donde = {t.getpixel((c, r)): (c, r) for c in range(t.width) for r in range(t.height)}
        if ((donde[2][0] - donde[1][0], donde[2][1] - donde[1][1]) == derecha
                and (donde[3][0] - donde[1][0], donde[3][1] - donde[1][1]) == abajo):
            break
    else:
        raise RuntimeError(f"no hay giro de imagen para {a}")
    p0, q1 = caja[0], caja[3]
    p1, q0 = p0 + im.width / res, q1 - im.height / res
    esquinas = [(a[0] * p + a[2] * q, a[1] * p + a[3] * q) for p in (p0, p1) for q in (q0, q1)]
    xs, ys = [e[0] for e in esquinas], [e[1] for e in esquinas]
    return (im if op is None else im.transpose(op)), (min(xs), min(ys), max(xs), max(ys))


def suelos(piezas, dibujos, sil, sue, avisos):
    """Losas (con especiales de 2 × 2) y tarima en los suelos. Devuelve (resumen, imágenes)."""
    res = sil["Resolucion"]
    base = {"Junta": sil["Junta"], "Semilla": sue["Semilla"], "Resolucion": res}
    tramas = {
        "Losas": (dibujos["losas"], dibujos["losas_especiales"], False, dict(
            base, AltoHilada=sue["LadoLosa"], LargoSillar=sue["LadoLosa"],
            VariacionLargo=sue["VariacionLosa"], SorpresasPorM2=sue["EspecialesPorM2"],
            AnchoSorpresa=2, HiladasSorpresa=2)),
        "Tarima": (dibujos["tablones"], [], True, dict(
            base, AltoHilada=sue["AnchoTabla"], LargoSillar=sue["LargoTabla"],
            VariacionLargo=sue["VariacionTabla"], SorpresasPorM2=0)),
    }
    resumen, imagenes = {}, {}
    for trama, (normales, especiales, girar, par) in tramas.items():
        lista = [pz for pz in piezas if pz["trama"] == trama]
        if not lista:
            continue
        if not normales:
            avisos.append(f"no hay {comun.DIBUJOS_TRAMA[trama]} dibujados (out/piedras): "
                          f"{len(lista)} suelos de {trama.lower()} salen sin trama")
            continue
        grabadas, giros = [], {}
        for pz in lista:
            marco = marco_suelo(pz, EJES_X if trama == "Losas" else eje_tarima(pz))
            if marco is None:
                avisos.append(f"{pz['id']} ({pz['nombre']}): solo se graban suelos horizontales "
                              f"y a escuadra, por la cara de arriba")
                continue
            clave, cs, cz, a = marco
            giros[pz["id"]] = (pz, a)
            en_plano = {"id": pz["id"], "nombre": pz["nombre"], "zona_grabado": zona_en_plano(pz["zona_grabado"], a)}
            grabadas.append((pz["id"], en_plano, clave, cs, cz))
        hechas, colocadas, areas = montar(grabadas, normales, especiales, par, f"Suelos de {trama.lower()}", girar)
        n_normales = 0
        for pid, (im, caja, n_p, n_s) in hechas.items():
            pz, a = giros[pid]
            im, caja = a_local(im, caja, a, res)
            guardar_imagen(pz, "grabado_imagen", im, caja, res, pid, dibujos=n_p, especiales=n_s)
            imagenes[pid] = im
            n_normales += n_p
        vistas = {c[4] for c in colocadas}
        if len(vistas) < len(especiales):
            avisos.append(f"solo caben {len(vistas)} de las {len(especiales)} losas especiales")
        resumen[trama.lower()] = {
            "piezas": len(hechas), "dibujos": n_normales, "area_mm2": round(sum(areas.values())),
            "especiales": [{"pieza": pid, "nombre": giros[pid][0]["nombre"], "dibujo": ident}
                           for pid, _, _, _, ident in colocadas]}
        print(f"Suelos de {trama.lower()}: {len(hechas)} piezas, {sum(areas.values()) / 1e6:.2f} m², "
              f"{n_normales} {'losas' if trama == 'Losas' else 'tablas'} ({len(normales)} dibujos)"
              + (f" y {len(colocadas)} especiales ({len(vistas)}/{len(especiales)} dibujos)"
                 if trama == "Losas" else "") + ".")
    return resumen, imagenes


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

def capa_svg(hoja, piezas, alto, clave="grabado_imagen", espejo=None):
    """Capa `grabado` (imágenes incrustadas) de una hoja de corte.

    `clave`: imagen de la cara A (`grabado_imagen`) o B (`grabado_imagen_b`).
    `espejo`: ancho del tablero para la cara B, que se graba con el tablero
    boca abajo (volteado de izquierda a derecha: x → ancho − x).
    """
    lineas = ['<g id="grabado" inkscape:label="grabado" inkscape:groupmode="layer">']
    for pz, gi in imagenes_hoja(hoja, piezas, clave):
        a, b, c, d, e, f = matriz_imagen(pz, gi, alto)
        if gi["archivo"] not in _BASE64:
            with open(os.path.join(comun.OUT, gi["archivo"]), "rb") as fh:
                _BASE64[gi["archivo"]] = base64.b64encode(fh.read()).decode("ascii")
        datos = _BASE64[gi["archivo"]]
        volteo = f"matrix(-1 0 0 1 {espejo:g} 0) " if espejo is not None else ""
        lineas.append(
            f'<image data-capa="grabado" data-pieza="{pz["id"]}" x="0" y="0" '
            f'width="{gi["ancho_mm"]:.4f}" height="{gi["alto_mm"]:.4f}" preserveAspectRatio="none" '
            f'style="image-rendering:pixelated" '
            f'transform="{volteo}matrix({a:g} {b:g} {c:g} {d:g} {e:.4f} {f:.4f})" '
            f'xlink:href="data:image/png;base64,{datos}"/>')
    lineas.append("</g>")
    return "\n".join(lineas)


_BASE64 = {}   # imagen → PNG en base64 (las copias de una pieza comparten imagen)


def imagenes_hoja(hoja, piezas, clave):
    """[(pieza, imagen)] de las piezas de `hoja` que tienen la imagen `clave`."""
    return [(pz, pz[clave]) for pz in piezas if pz.get(clave) and pz["hoja"]["archivo"] == hoja]


def matriz_imagen(pz, gi, alto, espejo=None):
    """Matriz SVG (a b c d e f) que lleva la imagen (mm, y hacia abajo) a la hoja.

    `espejo`: ancho del tablero si va en espejo (cara B: x → ancho − x).
    """
    m = pz["hoja"]["matriz"]
    a, b, c, d, tx, ty = m[0][0], m[0][1], m[1][0], m[1][1], m[0][3], m[1][3]
    x0, y1 = gi["origen"]
    e = a * x0 + b * y1 + tx
    f = alto - (c * x0 + d * y1 + ty)
    sa, sb, sc, sd = a, -c, -b, d
    if espejo is not None:
        return -sa, sb, -sc, sd, espejo - e, f
    return sa, sb, sc, sd, e, f


# --- SVG vectorial: el grabado trazado con potrace ------------------------

_RE_TRAZO = re.compile(r"[MmLlCcZz]|-?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")


def segmentos_potrace(d):
    """Subtrayectorias cerradas de un `d` de potrace, en coordenadas absolutas.

    Cada una es [("M", p), ("L", p) | ("C", p1, p2, p), ...]. potrace usa M/m,
    l, c y z (relativos salvo el primero) y repite el comando sin escribirlo.
    """
    toks = _RE_TRAZO.findall(d)
    subs, actual, cmd, i = [], None, "M", 0
    x = y = x0 = y0 = 0.0
    while i < len(toks):
        if toks[i].isalpha():
            cmd = toks[i]
            i += 1
            if cmd in "Zz":
                if actual:
                    subs.append(actual)
                actual, x, y = None, x0, y0
            continue
        rel = cmd.islower()
        n = 6 if cmd in "Cc" else 2
        v = [float(t) for t in toks[i:i + n]]
        i += n
        if rel:
            v = [q + (x if k % 2 == 0 else y) for k, q in enumerate(v)]
        x, y = v[-2], v[-1]
        if cmd in "Mm":
            if actual:
                subs.append(actual)
            actual, x0, y0 = [("M", (x, y))], x, y
            cmd = "l" if rel else "L"      # los pares que siguen a un M son líneas
        elif cmd in "Ll":
            actual.append(("L", (x, y)))
        else:
            actual.append(("C", (v[0], v[1]), (v[2], v[3]), (x, y)))
    if actual:
        subs.append(actual)
    return subs


def trazar(gi):
    """Contornos de lo negro (lo que se graba) de una imagen de grabado.

    Devuelve las subtrayectorias de `segmentos_potrace` en mm de la imagen
    (origen arriba a la izquierda, y hacia abajo), como el `<image>` del SVG.
    """
    im = Image.open(os.path.join(comun.OUT, gi["archivo"])).convert("L")
    pbm = io.BytesIO()
    im.point(lambda v: 0 if v < 128 else 255).convert("1").save(pbm, "PPM")
    r = subprocess.run(POTRACE, input=pbm.getvalue(), capture_output=True)
    if r.returncode != 0:
        raise SystemExit(f"potrace falló con {gi['archivo']}: {r.stderr.decode(errors='replace')}")
    svg = r.stdout.decode("ascii")
    vb = re.search(r'viewBox="0 0 ([\d.]+) ([\d.]+)"', svg)
    tr = re.search(r'translate\(([-\d.]+),([-\d.]+)\) scale\(([-\d.]+),([-\d.]+)\)', svg)
    if not vb or not tr:
        raise SystemExit(f"salida de potrace inesperada con {gi['archivo']}")
    # potrace: unidades de su viewBox (= píxeles) con y hacia arriba bajo translate·scale
    kx, ky = gi["ancho_mm"] / float(vb.group(1)), gi["alto_mm"] / float(vb.group(2))
    tx, ty, sx, sy = (float(v) for v in tr.groups())

    def mm(q):
        return ((tx + sx * q[0]) * kx, (ty + sy * q[1]) * ky)

    return [[(s[0],) + tuple(mm(q) for q in s[1:]) for s in sub]
            for d in re.findall(r'<path d="([^"]*)"', svg) for sub in segmentos_potrace(d)]


def trazar_todo(piezas):
    """{archivo de imagen: subtrayectorias} de todas las imágenes de grabado (caras A y B)."""
    imagenes = [pz[c] for pz in piezas for c in ("grabado_imagen", "grabado_imagen_b") if pz.get(c)]
    return {gi["archivo"]: trazar(gi)
            for gi in comun.progreso(imagenes, "Trazando el grabado", detalle=lambda gi: gi["archivo"])}


def capa_svg_vectorial(hoja, piezas, alto, trazos, clave="grabado_imagen", espejo=None):
    """Capa `grabado` en vectores: un trazado relleno por pieza, en coordenadas de hoja."""
    lineas = ['<g id="grabado" inkscape:label="grabado" inkscape:groupmode="layer" '
              f'fill="{comun.COLOR_GRABADO}" stroke="none">']
    nd = DECIMALES_VECTOR
    for pz, gi in imagenes_hoja(hoja, piezas, clave):
        subs = trazos[gi["archivo"]]
        if not subs:
            continue
        a, b, c, d, e, f = matriz_imagen(pz, gi, alto, espejo)

        def p(q):
            return f"{a * q[0] + c * q[1] + e:.{nd}f},{b * q[0] + d * q[1] + f:.{nd}f}"

        partes = []
        for sub in subs:
            for s in sub:
                partes.append(f"{s[0]} " + " ".join(p(q) for q in s[1:]))
            partes.append("Z")
        lineas.append(f'<path data-capa="grabado" data-pieza="{pz["id"]}" fill-rule="evenodd" '
                      f'd="{" ".join(partes)}"/>')
    lineas.append("</g>")
    return "\n".join(lineas)


def escribir_vectorial(archivo, capa, dir_svg, dir_vectorial):
    """Copia `archivo` de dir_svg a dir_vectorial cambiando la capa `grabado` por `capa`."""
    with open(os.path.join(dir_svg, archivo), encoding="utf-8") as f:
        svg = f.read()
    svg, n = re.subn(r'<g id="grabado".*?</g>\n', lambda _: capa + "\n", svg, count=1, flags=re.S)
    if n != 1:
        raise SystemExit(f"{archivo}: no tiene capa de grabado")
    with open(os.path.join(dir_vectorial, archivo), "w", encoding="utf-8") as f:
        f.write(svg)


def insertar_capa(ruta, capa, ident="grabado"):
    with open(ruta, encoding="utf-8") as f:
        svg = f.read()
    svg = re.sub(rf'<g id="{ident}".*?</g>\n', "", svg, flags=re.S)
    if 'xmlns:xlink' not in svg:
        svg = svg.replace('<svg xmlns="http://www.w3.org/2000/svg" ',
                          '<svg xmlns="http://www.w3.org/2000/svg" '
                          'xmlns:xlink="http://www.w3.org/1999/xlink" ', 1)
    # debajo de las demás capas: se graba antes de cortar
    if capa:
        svg = re.sub(r"(</title>\n)", lambda mt: mt.group(1) + capa + "\n", svg, count=1)
    with open(ruta, "w", encoding="utf-8") as f:
        f.write(svg)


# --- cara B: primera pasada con el tablero boca abajo ---------------------

def puntos_registro(ruta, p):
    """Sitios libres (coordenadas de hoja, y hacia arriba) para los agujeros de registro.

    Lejos de toda línea de corte (`SeparacionPiezas` + radio), dentro del
    área útil y repartidos: el primero el más cercano a la esquina de arriba
    a la izquierda, luego los más alejados entre sí.
    """
    ancho, alto, trs = comun.parsear_svg(ruta)
    ocupado = Image.new("L", (math.ceil(ancho), math.ceil(alto)), 0)
    d = ImageDraw.Draw(ocupado)
    for t in trs:
        pts = [(x, alto - y) for x, y in t["puntos"]]
        if t["cerrada"] and len(pts) > 2:
            d.polygon(pts, fill=255, outline=255)
        elif len(pts) > 1:
            d.line(pts, fill=255, width=1)
    sep = max(p["SeparacionPiezas"], comun.SEPARACION_MINIMA) + RADIO_REGISTRO
    ocupado = ocupado.filter(ImageFilter.MaxFilter(2 * math.ceil(sep) + 1))
    borde = p["MargenHoja"] + RADIO_REGISTRO + 1
    libres = [(x, y) for x in range(math.ceil(borde), math.floor(ancho - borde), 5)
              for y in range(math.ceil(borde), math.floor(alto - borde), 5)
              if ocupado.getpixel((x, y)) == 0]
    if len(libres) < N_REGISTRO:
        return None
    elegidos = [min(libres, key=lambda q: q[0] ** 2 + q[1] ** 2)]
    while len(elegidos) < N_REGISTRO:
        elegidos.append(max(libres, key=lambda q: min(math.dist(q, e) for e in elegidos)))
    return [[float(x), float(alto - y)] for x, y in elegidos]


def capa_registro(puntos, alto):
    """Marcas verdes (no se cortan ni se graban) donde deben quedar los agujeros de la cara B."""
    r = RADIO_REGISTRO
    lineas = ['<g id="registro" inkscape:label="registro (alinear, no cortar)" inkscape:groupmode="layer" '
              f'fill="none" stroke="{COLOR_REGISTRO}" stroke-width="0.2">']
    for x, y in puntos:
        y = alto - y
        lineas.append(f'<circle data-capa="registro" cx="{x:.2f}" cy="{y:.2f}" r="{r:g}"/>')
        lineas.append(f'<line x1="{x - 2 * r:.2f}" y1="{y:.2f}" x2="{x + 2 * r:.2f}" y2="{y:.2f}"/>')
        lineas.append(f'<line x1="{x:.2f}" y1="{y - 2 * r:.2f}" x2="{x:.2f}" y2="{y + 2 * r:.2f}"/>')
    lineas.append("</g>")
    return "\n".join(lineas)


def svg_cara_b(h, piezas, p, puntos):
    """SVG de la primera pasada: sillería/madera de la cara B y los agujeros de registro."""
    ancho, alto = h["ancho"], h["alto"]
    r = RADIO_REGISTRO
    agujeros = "\n".join(f'<circle data-capa="corte" data-tipo="registro" cx="{ancho - x:.2f}" '
                         f'cy="{alto - y:.2f}" r="{r:g}"/>' for x, y in puntos)
    return (f'<?xml version="1.0" encoding="UTF-8"?>\n'
            f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
            f'xmlns:inkscape="http://www.inkscape.org/namespaces/inkscape" '
            f'width="{ancho:g}mm" height="{alto:g}mm" viewBox="0 0 {ancho:g} {alto:g}">\n'
            f'<title>Castillo Playmobil - {h["grosor"]:g} mm - hoja {h["indice"] + 1} - cara B '
            f'(primera pasada, tablero boca abajo)</title>\n'
            + capa_svg(h["archivo"], piezas, alto, "grabado_imagen_b", ancho) + "\n"
            f'<g id="corte" inkscape:label="corte" inkscape:groupmode="layer" fill="none" '
            f'stroke="{comun.COLOR_CORTE}" stroke-width="0.1">\n{agujeros}\n</g>\n</svg>\n')


# --- main -----------------------------------------------------------------

def guardar_imagen(pz, clave, im, caja, res, nombre, **extra):
    archivo = os.path.join("grabado", nombre + ".png")
    im.save(os.path.join(comun.OUT, archivo), optimize=True, transparency=1)
    pz[clave] = {"archivo": archivo, "px_mm": res, "origen": [caja[0], caja[3]],
                 "ancho_mm": im.width / res, "alto_mm": im.height / res, **extra}


def montar(grabadas, normales, especiales, sil, tarea, girar=False):
    """Hiladas de dibujos con sorpresas en `grabadas` [(pid, pz, clave del plano, cs, cz)].

    Devuelve ({pid: (imagen, caja, nº normales, nº especiales)}, sorpresas
    colocadas [(pid, hilada, s0, s1, id)], {pid: área grabada en mm²}).
    """
    planos = {}
    for _, _, clave, _, _ in grabadas:
        planos.setdefault(clave, Plano(clave, sil, len(normales)))
    areas = {}
    for pid, pz, _, _, _ in grabadas:
        m = mascara_zona(pz["zona_grabado"], caja_zona(pz["zona_grabado"]), RES_SORPRESAS)
        areas[pid] = m.histogram()[255] / RES_SORPRESAS ** 2
    ids = [d.id for d in especiales]
    colocadas = elegir_sorpresas(grabadas, planos, sil, ids, areas) if ids else []
    hechas = {}
    for pid, pz, clave, cs, cz in comun.progreso(grabadas, tarea, detalle=lambda g: g[1]["nombre"]):
        hechas[pid] = imagen_pieza(pz, planos[clave], cs, cz, sil, normales, especiales, girar)
    return hechas, colocadas, areas


def silleria(grabadas, dibujos, sil, avisos):
    """Piedras en las piezas de sillería. Devuelve (resumen, {clave atlas: imagen})."""
    hechas, colocadas, areas = montar(grabadas, dibujos["piedras"], dibujos["sorpresas"], sil, "Sillería")
    total, imagenes = 0, {}
    for pid, pz, _, _, _ in grabadas:
        im, caja, n_p, n_s = hechas[pid]
        guardar_imagen(pz, "grabado_imagen", im, caja, sil["Resolucion"], pid, piedras=n_p, sorpresas=n_s)
        total += n_p
        imagenes[pid] = im
    ids_sorpresas = [d.id for d in dibujos["sorpresas"]]
    vistas = {c[4] for c in colocadas}
    if len(vistas) < len(ids_sorpresas):
        avisos.append(f"solo caben {len(vistas)} de las {len(ids_sorpresas)} piedras sorpresa")
    por_id = {pz["id"]: pz for _, pz, _, _, _ in grabadas}
    resumen = {
        "piezas": len(grabadas), "piedras": total, "area_mm2": round(sum(areas.values())),
        "sorpresas": [{"pieza": pid, "nombre": por_id[pid]["nombre"], "dibujo": ident,
                       "z": round(k * sil["AltoHilada"], 1), "s": round(s0, 1)}
                      for pid, k, s0, _, ident in colocadas],
    }
    print(f"Sillería: {len(grabadas)} piezas, {resumen['area_mm2'] / 1e6:.2f} m², {total} piedras "
          f"({len(dibujos['piedras'])} dibujos) y {len(colocadas)} sorpresas "
          f"({len(vistas)}/{len(ids_sorpresas)} dibujos).")
    return resumen, imagenes


def madera(piezas, dibujos, tab, res, centro):
    """Tablones, bandas y adornos en puertas, puente y trancas (las dos caras si DosCaras)."""
    imagenes, dibujados, caras_b = {}, 0, 0
    for pz in comun.progreso(piezas, "Madera", detalle=lambda pz: pz["nombre"]):
        im, caja, n = imagen_madera(pz, pz["zona_grabado"], False, tab, res, dibujos, centro)
        guardar_imagen(pz, "grabado_imagen", im, caja, res, pz["id"], dibujos=n)
        imagenes[pz["id"]] = im
        dibujados += n
        if pz.get("dos_caras") and pz.get("zona_grabado_b"):
            im, caja, n = imagen_madera(pz, pz["zona_grabado_b"], True, tab, res, dibujos, centro)
            guardar_imagen(pz, "grabado_imagen_b", im, caja, res, pz["id"] + "_b", dibujos=n)
            imagenes[pz["id"] + "_b"] = im
            dibujados += n
            caras_b += 1
    print(f"Madera: {len(piezas)} piezas ({caras_b} por las dos caras), {dibujados} dibujos "
          f"({len(dibujos['tablones'])} tablones, {len(dibujos['bandas'])} bandas y "
          f"{len(dibujos['adornos'])} adornos dibujados).")
    return {"piezas": len(piezas), "dos_caras": caras_b, "dibujos": dibujados}, imagenes


def generar(man):
    """Despiece: imágenes de grabado de cada pieza y sus trazos vectoriales. Devuelve el resumen."""
    sil = man.get("silleria") or {k: v for k, (v, _, _) in comun.PARAMETROS_SILLERIA.items()}
    tab = man.get("tablazon") or {k: v for k, (v, _, _) in comun.PARAMETROS_TABLAZON.items()}
    sue = man.get("suelos") or {k: v for k, (v, _, _) in comun.PARAMETROS_SUELOS.items()}
    os.makedirs(DIR_GRABADO, exist_ok=True)
    for f in os.listdir(DIR_GRABADO):
        os.remove(os.path.join(DIR_GRABADO, f))
    for pz in man["piezas"]:
        pz.pop("grabado_imagen", None)
        pz.pop("grabado_imagen_b", None)

    avisos = []
    grabadas, de_madera, de_suelo = [], [], []
    for pz in man["piezas"]:
        if not pz["grabado"] or not pz.get("zona_grabado"):
            continue
        if pz.get("trama") in comun.TRAMAS_SUELO:
            de_suelo.append(pz)
            continue
        if (pz.get("trama") or "Silleria") != "Silleria":
            de_madera.append(pz)
            continue
        marco = marco_plano(pz)
        if marco is None:
            avisos.append(f"{pz['id']} ({pz['nombre']}): solo se graba sillería en piezas verticales")
            continue
        grabadas.append((pz["id"], pz) + marco)

    indice = piedras_al_dia()
    dibujos = dibujos_de(indice) if indice else {t: [] for t in plantilla_piedras.HOJAS}
    resumen = {"piezas": 0, "piedras": 0, "sorpresas": []}
    if grabadas and dibujos["piedras"]:
        resumen, _ = silleria(grabadas, dibujos, sil, avisos)
    elif grabadas:
        avisos.append("no hay piedras dibujadas (out/piedras): los SVG salen sin sillería")
    resumen["dibujos"] = {t: len(v) for t, v in dibujos.items()}
    if de_madera and dibujos["tablones"]:
        resumen["madera"], _ = madera(de_madera, dibujos, tab, sil["Resolucion"], man["castillo"]["centro"])
    elif de_madera:
        avisos.append(f"no hay tablones dibujados (out/piedras): {len(de_madera)} piezas de madera "
                      f"salen sin trama")
    if de_suelo:
        resumen["suelos"], _ = suelos(de_suelo, dibujos, sil, sue, avisos)

    trazos = trazar_todo(man["piezas"])
    comun.escribir_json(os.path.join(DIR_GRABADO, "trazos.json"),
                        {k: [[[s[0]] + [list(q) for q in s[1:]] for s in sub] for sub in v]
                         for k, v in trazos.items()})
    resumen["contornos"] = sum(len(t) for t in trazos.values())
    resumen["avisos"] = avisos
    return resumen


def leer_trazos(ruta, prefijo=""):
    """{prefijo + archivo de imagen: subtrayectorias} de un grabado/trazos.json."""
    if not os.path.exists(ruta):
        return {}
    return {prefijo + k: [[(s[0],) + tuple(tuple(q) for q in s[1:]) for s in sub] for sub in v]
            for k, v in comun.leer_json(ruta).items()}


def imagenes_atlas(piezas):
    """{clave: imagen} de las imágenes de grabado de las piezas (clave = id, o id_b para la
    cara B), sin repetir las copias de una misma pieza (las que comparten archivo)."""
    imagenes, vistas = {}, {}
    for pz in piezas:
        for c, suf in (("grabado_imagen", ""), ("grabado_imagen_b", "_b")):
            gi = pz.get(c)
            if not gi:
                continue
            if gi["archivo"] not in vistas:
                vistas[gi["archivo"]] = pz["id"] + suf
                imagenes[pz["id"] + suf] = Image.open(os.path.join(comun.OUT, gi["archivo"])).convert("L")
    return imagenes, vistas


def poner_atlas(piezas, res, ruta):
    """Hace el atlas de todas las imágenes, lo guarda en `ruta` y anota en cada imagen su
    sitio (`atlas`). Devuelve el resumen para el manifiesto, o None si no hay imágenes."""
    imagenes, vistas = imagenes_atlas(piezas)
    if not imagenes:
        return None
    im_atlas, entradas = atlas(imagenes, res)
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    im_atlas.save(ruta, optimize=True)
    for pz in piezas:
        for c in ("grabado_imagen", "grabado_imagen_b"):
            gi = pz.get(c)
            if gi:
                gi["atlas"] = [round(v, 6) for v in entradas[vistas[gi["archivo"]]]]
    return {"archivo": os.path.relpath(ruta, comun.OUT), "px_mm": ATLAS_PX_MM,
            "ancho": im_atlas.width, "alto": im_atlas.height}


def capas_hojas(hojas, piezas, p, dir_svg, dir_vectorial, trazos, avisos):
    """Pone el grabado en los SVG de corte ya escritos en dir_svg (piezas con `hoja`).

    Capa `grabado` con las imágenes; primera pasada (cara B) con sus agujeros de registro
    si alguna pieza de la hoja se graba por las dos caras (anota `cara_b` y `registro` en
    la hoja); y la copia de cada SVG en dir_vectorial con el grabado en vectores (`trazos`:
    {archivo de imagen: subtrayectorias}; sin ella si dir_vectorial es None). Devuelve el resumen.
    """
    if dir_vectorial is not None:
        os.makedirs(dir_vectorial, exist_ok=True)
    caras_b = []
    for h in hojas:
        h.pop("cara_b", None)
        h.pop("registro", None)
        ruta = os.path.join(dir_svg, h["archivo"])
        insertar_capa(ruta, capa_svg(h["archivo"], piezas, h["alto"]))
        insertar_capa(ruta, "", "registro")
        if not any(pz.get("grabado_imagen_b") and pz["hoja"]["archivo"] == h["archivo"] for pz in piezas):
            continue
        puntos = puntos_registro(ruta, p)
        if puntos is None:
            avisos.append(f"{h['archivo']}: no hay sitio para los agujeros de registro de la cara B")
            continue
        insertar_capa(ruta, capa_registro(puntos, h["alto"]), "registro")
        h["cara_b"] = h["archivo"][:-4] + SUFIJO_CARA_B
        h["registro"] = puntos
        with open(os.path.join(dir_svg, h["cara_b"]), "w", encoding="utf-8") as f:
            f.write(svg_cara_b(h, piezas, p, puntos))
        caras_b.append(h["cara_b"])
    if dir_vectorial is None:
        return {"caras_b": caras_b}
    sin_trazo = sorted({gi["archivo"] for pz in piezas for c in ("grabado_imagen", "grabado_imagen_b")
                        for gi in [pz.get(c)] if gi and gi["archivo"] not in trazos})
    if sin_trazo:
        raise SystemExit(f"faltan los trazos vectoriales de {len(sin_trazo)} imágenes de grabado "
                         f"(p. ej. {sin_trazo[0]}): vuelve a hacer el despiece")
    for h in hojas:
        escribir_vectorial(h["archivo"], capa_svg_vectorial(h["archivo"], piezas, h["alto"], trazos),
                           dir_svg, dir_vectorial)
        if h.get("cara_b"):
            escribir_vectorial(h["cara_b"], capa_svg_vectorial(h["archivo"], piezas, h["alto"], trazos,
                                                               "grabado_imagen_b", h["ancho"]),
                               dir_svg, dir_vectorial)
    archivos = [a for h in hojas for a in (h["archivo"], h.get("cara_b")) if a]
    mb = sum(os.path.getsize(os.path.join(dir_vectorial, a)) for a in archivos) / 1e6
    usadas = {gi["archivo"] for pz in piezas for c in ("grabado_imagen", "grabado_imagen_b")
              for gi in [pz.get(c)] if gi}
    return {"caras_b": caras_b,
            "vectorial": {"carpeta": os.path.relpath(dir_vectorial, comun.OUT), "archivos": len(archivos),
                          "contornos": sum(len(trazos[a]) for a in usadas), "mb": round(mb, 1)}}


def main():
    man = comun.leer_manifiesto()
    man["grabado"] = resumen = generar(man)
    sil = man.get("silleria") or {k: v for k, (v, _, _) in comun.PARAMETROS_SILLERIA.items()}
    atlas_ = poner_atlas(man["piezas"], sil["Resolucion"], os.path.join(DIR_GRABADO, "atlas.png"))
    if atlas_:
        resumen["atlas"] = atlas_      # para los renders de las instrucciones del elemento
    comun.escribir_manifiesto(man)
    print(f"Trazos vectoriales: {resumen['contornos']} contornos.")
    for a in resumen["avisos"]:
        print("AVISO:", a)


if __name__ == "__main__":
    main()
