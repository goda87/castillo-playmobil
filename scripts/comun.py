"""Utilidades comunes sin dependencias de FreeCAD.

Se importan desde FreeCAD (freecadcmd), Blender y Python del sistema, así
que aquí solo hay rutas, parámetros, JSON, parseo de los SVG generados y
el contador de progreso de los bucles largos.
"""

import configparser
import json
import os
import re
import time

RAIZ = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
FCSTD = os.environ.get(
    "CASTILLO_FCSTD", os.path.join(RAIZ, "Castillo-playmobil-constraints.FCStd"))
OUT = os.environ.get("CASTILLO_OUT", os.path.join(RAIZ, "out"))
DIR_PIEZAS = os.path.join(OUT, "piezas")
DIR_SVG = os.path.join(OUT, "svg")
DIR_SVG_VECTORIAL = os.path.join(OUT, "svg_vectorial")  # los mismos SVG con el grabado en vectores
DIR_PDF = os.path.join(OUT, "pdf")
DIR_VIDEO = os.path.join(OUT, "video")
DIR_TMP = os.path.join(OUT, "tmp")
DIR_WEB = os.path.join(OUT, "web")
DIR_IN = os.path.join(RAIZ, "in")   # generados a mano que sí se versionan (plantillas)
MANIFIESTO = os.path.join(OUT, "manifest.json")
# Fuentes de la web que no genera el build (textos, estilo y fotos reales).
FUENTE_WEB = os.path.join(RAIZ, "web")
DIR_GALERIA = os.environ.get("CASTILLO_GALERIA", os.path.join(FUENTE_WEB, "galeria"))

# Valores por defecto del VarSet `Laser` (se crean en el modelo si faltan).
PARAMETROS_LASER = {
    "Kerf": (0.15, "Ancho del corte del láser (mm)"),
    "Holgura": (0.1, "Holgura total de las mortajas respecto a la lengüeta (mm)"),
    "AnchoDiente": (15.0, "Ancho objetivo de cada diente de la junta (mm)"),
    "DienteMin": (4.0, "Ancho mínimo de diente (mm)"),
    "AnchoHoja": (900.0, "Ancho del tablero (mm)"),
    "AltoHoja": (600.0, "Alto del tablero (mm)"),
    "MargenHoja": (5.0, "Margen mínimo al borde del tablero (mm)"),
    "SeparacionPiezas": (5.0, "Separación mínima entre piezas que no comparten corte (mm)"),
    "AlturaTexto": (4.0, "Altura de los números de pieza grabados (mm)"),
}
CORTE_COMUN_POR_DEFECTO = True

# Valores por defecto del VarSet `Silleria` (trama de piedra grabada, tarea 8):
# nombre: (valor, tipo de propiedad, ayuda).
PARAMETROS_SILLERIA = {
    "AltoHilada": (10.5, "App::PropertyLength", "Alto de cada hilada de sillares (mm)"),
    "LargoSillar": (21.0, "App::PropertyLength", "Largo medio de un sillar (mm)"),
    "VariacionLargo": (0.3, "App::PropertyFloat",
                       "Variación de las llagas, en fracción del largo (0 = todas iguales)"),
    "Junta": (0.0, "App::PropertyLength",
              "Junta grabada entre piedras además del contorno dibujado (mm; 0 = los contornos "
              "de piedras vecinas se solapan y forman una sola línea)"),
    "MargenBorde": (1.5, "App::PropertyLength", "Margen sin grabar junto a los cortes (mm)"),
    "MargenContacto": (0.5, "App::PropertyLength",
                       "Margen sin grabar alrededor de las piezas que tocan la cara grabada (mm)"),
    "SorpresasPorM2": (25.0, "App::PropertyFloat",
                       "Piedras sorpresa por m² de cara grabada (como mínimo, una de cada dibujo)"),
    "Semilla": (1, "App::PropertyInteger", "Semilla del reparto de piedras (mismo valor = misma trama)"),
    "Resolucion": (10.0, "App::PropertyFloat", "Resolución del grabado raster (px/mm)"),
}

# Trama de cada pieza con `Grabado` (propiedad `Trama` del modelo):
#   Silleria  piedras dibujadas en hiladas (muros, torres, marcos)
#   Puerta    tablones dibujados de pie, dos bandas de hierro y un adorno
#   Tablones  tablones de pie, todos del mismo ancho, y dos bandas (parapetos: los escalones
#             de su silueta caen en las juntas de los tablones)
#   Tablero   tablones atravesados (perpendiculares al lado largo) y dos bandas
#   Viga      un solo tablón a lo largo de la pieza (trancas)
#   Losas     losas de piedra dibujadas, a matajunta, con alguna especial (suelos exteriores)
#   Tarima    tablones dibujados a lo largo del suelo, a matajunta (suelos interiores)
TRAMAS = ["Silleria", "Puerta", "Tablero", "Viga", "Losas", "Tarima", "Tablones"]
# Suelos: siempre se graba la cara de arriba (la que pisan las figuras).
TRAMAS_SUELO = ("Losas", "Tarima")
# Hoja de la plantilla con los dibujos que necesita cada trama
DIBUJOS_TRAMA = {"Silleria": "piedras", "Puerta": "tablones", "Tablero": "tablones",
                 "Viga": "tablones", "Losas": "losas", "Tarima": "tablones", "Tablones": "tablones"}

# VarSet `Tablazon`: trama de madera de puertas, puente y trancas (tarea 8)
PARAMETROS_TABLAZON = {
    "AnchoTablon": (8.0, "App::PropertyLength", "Ancho medio de cada tablón (mm)"),
    "VariacionAncho": (0.3, "App::PropertyFloat",
                       "Variación del ancho de los tablones, en fracción (0 = todos iguales)"),
    "AltoBanda": (6.0, "App::PropertyLength", "Alto de las bandas de hierro (mm)"),
    "PosicionBandas": (0.2, "App::PropertyFloat",
                       "Distancia de cada banda a su extremo, en fracción del largo de los tablones"),
    "LadoAdorno": (16.0, "App::PropertyLength", "Lado máximo del adorno de las puertas (mm)"),
    "AlturaAdorno": (0.5, "App::PropertyFloat",
                     "Altura del adorno, en fracción del largo de los tablones (desde abajo)"),
    "Semilla": (1, "App::PropertyInteger", "Semilla del reparto de dibujos (mismo valor = misma trama)"),
}
# VarSet `Suelos`: losas y tarima de los suelos (tarea 8)
PARAMETROS_SUELOS = {
    "LadoLosa": (21.0, "App::PropertyLength", "Lado medio de cada losa (mm)"),
    "VariacionLosa": (0.25, "App::PropertyFloat",
                      "Variación del largo de las losas, en fracción (0 = todas cuadradas)"),
    "EspecialesPorM2": (6.0, "App::PropertyFloat",
                        "Losas especiales (2 × 2 losas) por m² (como mínimo, una de cada dibujo)"),
    "AnchoTabla": (8.0, "App::PropertyLength", "Ancho de las tablas de la tarima (mm)"),
    "LargoTabla": (64.0, "App::PropertyLength", "Largo medio de las tablas de la tarima (mm)"),
    "VariacionTabla": (0.3, "App::PropertyFloat",
                       "Variación del largo de las tablas, en fracción (0 = todas iguales)"),
    "Semilla": (1, "App::PropertyInteger", "Semilla del reparto de dibujos (mismo valor = misma trama)"),
}
# Mínimo obligatorio entre piezas que no comparten línea de corte: si el
# VarSet tiene un valor menor, se usa este.
SEPARACION_MINIMA = 5.0

COLOR_CORTE = "#FF0000"
COLOR_MARCADO = "#0000FF"
COLOR_GRABADO = "#000000"


def youtube_video():
    """Identificador del vídeo de YouTube de web/web.ini, o None si no hay."""
    ini = configparser.ConfigParser()
    ini.read(os.path.join(FUENTE_WEB, "web.ini"), encoding="utf-8")
    enlace = ini.get("video", "youtube", fallback="").strip()
    if not enlace:
        return None
    m = re.search(r"(?:v=|youtu\.be/|shorts/|embed/|live/)([\w-]{11})", enlace) \
        or re.fullmatch(r"([\w-]{11})", enlace)
    if not m:
        raise ValueError(f"web/web.ini: enlace de YouTube no reconocido: {enlace}")
    return m.group(1)


def video_web_max_mb():
    """Tamaño máximo (MB) del vídeo de la portada de la web (web/web.ini)."""
    ini = configparser.ConfigParser()
    ini.read(os.path.join(FUENTE_WEB, "web.ini"), encoding="utf-8")
    return ini.getfloat("video", "max_mb", fallback=20.0)


def asegurar_dirs():
    for d in (OUT, DIR_PIEZAS, DIR_SVG, DIR_SVG_VECTORIAL, DIR_PDF, DIR_VIDEO, DIR_TMP, DIR_WEB):
        os.makedirs(d, exist_ok=True)


def leer_json(ruta):
    with open(ruta, encoding="utf-8") as f:
        return json.load(f)


def escribir_json(ruta, datos):
    tmp = ruta + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(datos, f, ensure_ascii=False, indent=1)
    os.replace(tmp, ruta)


def leer_manifiesto():
    return leer_json(MANIFIESTO)


def escribir_manifiesto(m):
    escribir_json(MANIFIESTO, m)


def mat_aplicar(m, p):
    """Aplica una matriz 4x4 (lista de filas) a un punto 3D."""
    x, y, z = p
    return tuple(m[i][0] * x + m[i][1] * y + m[i][2] * z + m[i][3] for i in range(3))


def mat_mult(a, b):
    return [[sum(a[i][k] * b[k][j] for k in range(4)) for j in range(4)] for i in range(4)]


# --- SVG ---------------------------------------------------------------------
# Los SVG que genera exportar_svg.py usan solo trayectorias "M x,y L x,y ... Z"
# en mm, con el eje Y hacia abajo (convención SVG). Cada <path> lleva
# data-orden (orden de corte), data-pieza y data-tipo.

_RE_PATH = re.compile(r"<path\b([^>]*)/>")
_RE_ATTR = re.compile(r'([\w:-]+)="([^"]*)"')


def parsear_svg(ruta):
    """Devuelve (ancho, alto, lista de trayectorias) de un SVG generado.

    Cada trayectoria es un dict con capa, orden, pieza, tipo, cerrada y
    puntos [(x, y), ...] en coordenadas de hoja (Y hacia arriba).
    """
    with open(ruta, encoding="utf-8") as f:
        texto = f.read()
    m = re.search(r'viewBox="0 0 ([\d.]+) ([\d.]+)"', texto)
    ancho, alto = float(m.group(1)), float(m.group(2))
    trayectorias = []
    for pm in _RE_PATH.finditer(texto):
        attrs = dict(_RE_ATTR.findall(pm.group(1)))
        d = attrs["d"]
        cerrada = d.strip().endswith("Z")
        nums = [float(v) for v in re.findall(r"-?[\d.]+", d)]
        pts = [(nums[i], alto - nums[i + 1]) for i in range(0, len(nums), 2)]
        trayectorias.append({
            "capa": attrs.get("data-capa", ""),
            "orden": int(attrs.get("data-orden", "0")),
            "pieza": attrs.get("data-pieza", ""),
            "tipo": attrs.get("data-tipo", ""),
            "cerrada": cerrada,
            "puntos": pts,
        })
    trayectorias.sort(key=lambda t: t["orden"])
    return ancho, alto, trayectorias


def archivos_svg(man):
    """SVG de corte de todas las hojas, con su primera pasada (cara B) detrás si la tiene."""
    return [a for h in man["hojas"] for a in (h["archivo"], h.get("cara_b")) if a]


def longitud(puntos, cerrada=False):
    total = 0.0
    pts = list(puntos) + ([puntos[0]] if cerrada and puntos else [])
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        total += ((x1 - x0) ** 2 + (y1 - y0) ** 2) ** 0.5
    return total


# --- Progreso ----------------------------------------------------------------------

PREFIJO_PROGRESO = "[progreso] "
RE_PROGRESO = re.compile(r"^\[progreso\] (?P<tarea>.+?): (?P<hecho>\d+)/(?P<total>\d+)\b(?P<resto>.*)$")


def _mmss(s):
    s = int(round(s))
    return f"{s // 3600}:{s // 60 % 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60}:{s % 60:02d}"


class Progreso:
    """Avance de un bucle largo, para ver que el script sigue trabajando.

    Cada `cada` segundos (y al empezar y al acabar) escribe una línea
    `[progreso] tarea: hecho/total (x %) · transcurrido · quedan ~…`. Queda en
    el registro del paso y build.py la convierte en una barra. Sirve igual en
    python3, freecadcmd y Blender (solo usa print).
    """

    def __init__(self, tarea, total, cada=3.0, mudo=False):
        """`mudo`: no escribe nada si la tarea acaba antes de `cada` segundos
        (para tareas que se repiten muchas veces y solo a veces tardan)."""
        self.tarea, self.total, self.cada = tarea, max(0, int(total)), cada
        self.hecho = 0
        self.inicio = self.ultima = time.time()
        self._impreso = None
        if not mudo:
            self._escribir("")

    def __call__(self, n=1, detalle=""):
        """Avanza `n` (o fija el avance con `hecho=`) y escribe si toca."""
        self.hecho = min(self.total, self.hecho + n) if self.total else self.hecho + n
        ahora = time.time()
        if ahora - self.ultima >= self.cada:
            self.ultima = ahora
            self._escribir(detalle)

    def fijar(self, hecho, detalle=""):
        self(hecho - self.hecho, detalle)

    def fin(self, detalle=""):
        self.hecho = self.total
        if self._impreso is not None and (self._impreso != self.hecho or detalle):
            self._escribir(detalle)

    def _escribir(self, detalle):
        t = time.time() - self.inicio
        linea = f"{PREFIJO_PROGRESO}{self.tarea}: {self.hecho}/{self.total}"
        if self.total:
            linea += f" ({100 * self.hecho // self.total} %)"
        linea += f" · {_mmss(t)}"
        if 0 < self.hecho < self.total and t > 5:
            linea += f" · quedan ~{_mmss(t * (self.total - self.hecho) / self.hecho)}"
        if detalle:
            linea += f" · {detalle}"
        self._impreso = self.hecho
        print(linea, flush=True)


def progreso(iterable, tarea, total=None, cada=3.0, detalle=None, mudo=False):
    """Recorre `iterable` informando del avance. `detalle(x)`: texto de cada elemento."""
    if total is None:
        total = len(iterable)
    pr = Progreso(tarea, total, cada, mudo)
    for x in iterable:
        yield x
        pr(1, detalle(x) if detalle else "")
    pr.fin()
