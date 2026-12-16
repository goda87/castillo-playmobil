"""Utilidades comunes sin dependencias de FreeCAD.

Se importan desde FreeCAD (freecadcmd), Blender y Python del sistema, así
que aquí solo hay rutas, parámetros, JSON, parseo de los SVG generados y
el contador de progreso de los bucles largos.
"""

import json
import os
import re
import time

RAIZ = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
DIR_MODELOS = os.path.join(RAIZ, "modelos")
DIR_PEDIDOS = os.path.join(RAIZ, "pedidos")

# Elementos: cada uno es un modelo de FreeCAD propio (modelos/<nombre>.FCStd) con su
# despiece (out/elementos/<nombre>/). El castillo lleva puertas, puente y torno; los
# demás son juguetes sueltos, una unidad por fichero (cuántos se cortan lo dice el
# pedido, ver cortar.py). `prefijo`: letras delante del número grabado en cada pieza,
# para no confundir la pieza 3 del castillo con la 3 de la silla (solo A–Z).
ELEMENTOS = {
    "castillo": {"prefijo": "", "titulo": "Castillo", "titulo_en": "Castle"},
    "banco": {"prefijo": "B", "titulo": "Banco", "titulo_en": "Bench"},
    "mesa": {"prefijo": "M", "titulo": "Mesa", "titulo_en": "Table"},
    "silla": {"prefijo": "S", "titulo": "Silla", "titulo_en": "Chair"},
    "abrevadero": {"prefijo": "AB", "titulo": "Abrevadero", "titulo_en": "Water trough"},
    "parapeto": {"prefijo": "P", "titulo": "Parapeto", "titulo_en": "Mantlet"},
    "ariete": {"prefijo": "AR", "titulo": "Ariete", "titulo_en": "Battering ram"},
    "belen": {"prefijo": "BE", "titulo": "Belén", "titulo_en": "Nativity ornament"},
    "arbol": {"prefijo": "AN", "titulo": "Árbol de Navidad", "titulo_en": "Christmas tree"},
}
# VarSets que comparten todos los modelos: se editan en el castillo y `preparar.py`
# los copia a los demás (añade lo que falte y sobrescribe los valores).
COMPARTIDOS = ["Madera", "Laser", "Silleria", "Tablazon", "Suelos", "Hembrilla", "Bisagra", "Playmobil"]
# Los que lleva todo modelo aunque no los use su geometría (juntas, corte y tramas).
COMPARTIDOS_SIEMPRE = ["Madera", "Laser", "Silleria", "Tablazon", "Suelos"]
PEDIDO_COMPLETO = os.path.join(DIR_PEDIDOS, "completo.txt")


def fcstd_elemento(nombre):
    return os.path.join(DIR_MODELOS, nombre + ".FCStd")


# Elemento que procesan los pasos del despiece (los lanza despiece.py con estas variables).
ELEMENTO = os.environ.get("CASTILLO_ELEMENTO", "castillo")
FCSTD = os.environ.get("CASTILLO_FCSTD", fcstd_elemento(ELEMENTO))
# OUT_RAIZ: carpeta de todo lo generado. OUT: la de este proceso (la de un elemento en
# los pasos del despiece; la raíz en el corte y en la documentación).
OUT_RAIZ = os.environ.get("CASTILLO_OUT_RAIZ", os.path.join(RAIZ, "out"))
OUT = os.environ.get("CASTILLO_OUT", OUT_RAIZ)
DIR_ELEMENTOS = os.path.join(OUT_RAIZ, "elementos")


def dir_elemento(nombre):
    return os.path.join(DIR_ELEMENTOS, nombre)


def titulo_en_frase(elemento):
    """Título del elemento en medio de una frase: «castillo», «árbol de Navidad»."""
    titulo = ELEMENTOS[elemento]["titulo"]
    return titulo[:1].lower() + titulo[1:]


def clave_numero(n):
    """Orden natural de los números de pieza ("3" < "12" < "B1" < "B10" < "S2")."""
    s = str(n)
    letras = s.rstrip("0123456789")
    cifras = s[len(letras):]
    return (letras, int(cifras) if cifras else -1)


# Opciones del corte en un pedido (una por línea, `opción valor`). `madera` y `tablero` pueden ir
# varias veces (una madera por grosor, los tableros que haya de cada uno): quedan en una lista.
OPCIONES_PEDIDO = ("madera", "tablero", "margen", "separacion", "juego", "corte_comun", "registro", "vectorial",
                   "capas", "nombre")
OPCIONES_REPETIBLES = ("madera", "tablero")
# Opciones que ya no existen: ahora van en la madera y los tableros de cada grosor.
OPCIONES_RETIRADAS = {"hoja": "tablero 900x600 (para todos) o tablero 3: 600x600",
                      "kerf": "madera 3: kerf 0.15 (o madera kerf 0.15, para todas)",
                      "grosor": "madera 3: real 3.2"}


def leer_pedido(lineas, opciones=None):
    """[(elemento, cantidad)] de líneas `elemento [cantidad]`, `elemento=cantidad` o
    `elemento:cantidad` (# empieza un comentario). Un elemento repetido suma. Las líneas
    `opción valor` (OPCIONES_PEDIDO: `juego 0, 0.05, 0.1`, `tablero 3: 600x600`…) van a
    `opciones` (dict; las de OPCIONES_REPETIBLES, en una lista); sin él, son un error."""
    import re as _re
    pedido = {}
    for linea in lineas:
        linea = linea.split("#", 1)[0].strip()
        if not linea:
            continue
        m = _re.fullmatch(r"([A-Za-z_]+)\s*[=:\s]\s*(.+)", linea)
        if m and m.group(1).lower() in OPCIONES_RETIRADAS:
            raise ValueError(f"«{linea}»: la opción {m.group(1).lower()} ya no existe; ahora va en la madera "
                             f"o los tableros: {OPCIONES_RETIRADAS[m.group(1).lower()]}")
        if m and m.group(1).lower() in OPCIONES_PEDIDO:
            if opciones is None:
                raise ValueError(f"«{linea}»: las opciones del corte solo valen en un fichero de pedido")
            clave = m.group(1).lower()
            if clave in OPCIONES_REPETIBLES:
                opciones.setdefault(clave, []).append(m.group(2).strip())
            else:
                opciones[clave] = m.group(2).strip()
            continue
        for trozo in linea.split(","):
            trozo = trozo.strip()
            if not trozo:
                continue
            m = _re.fullmatch(r"([A-Za-z_]\w*)\s*(?:[=:\s]\s*(\d+))?", trozo)
            if not m:
                raise ValueError(f"no entiendo «{trozo}» (usa elemento=cantidad)")
            nombre, n = m.group(1).lower(), int(m.group(2) or 1)
            if nombre not in ELEMENTOS:
                raise ValueError(f"elemento desconocido «{nombre}»; hay: {', '.join(ELEMENTOS)}")
            pedido[nombre] = pedido.get(nombre, 0) + n
    return [(k, v) for k, v in pedido.items() if v > 0]
DIR_PIEZAS = os.path.join(OUT, "piezas")
DIR_SVG = os.path.join(OUT, "svg")
DIR_SVG_VECTORIAL = os.path.join(OUT, "svg_vectorial")  # los mismos SVG con el grabado en vectores
DIR_SVG_CAPAS = os.path.join(OUT, "svg_capas")  # los mismos por capas, para Rhino (svg_capas.py)
DIR_PDF = os.path.join(OUT, "pdf")
DIR_VIDEO = os.path.join(OUT, "video")
DIR_TMP = os.path.join(OUT, "tmp")
DIR_WEB = os.path.join(OUT, "web")
DIR_IN = os.path.join(RAIZ, "in")   # generados a mano que sí se versionan (plantillas)
MANIFIESTO = os.path.join(OUT, "manifest.json")
# Fuentes de la web que no genera el build (textos, estilo y fotos reales).
FUENTE_WEB = os.path.join(RAIZ, "web")
DIR_GALERIA = os.environ.get("CASTILLO_GALERIA", os.path.join(FUENTE_WEB, "galeria"))

# Valores por defecto del VarSet `Laser` (se crean en el modelo si faltan): lo que
# cambia el diseño de las juntas y de los números. Lo que solo cambia el corte
# (kerf, juego de las juntas, tablero) está en laser.ini.
PARAMETROS_LASER = {
    "Holgura": (0.0, "Holgura de las mortajas en el diseño (mm). Normalmente 0: el juego de las "
                     "juntas lo da `juego` en laser.ini, al cortar"),
    "AnchoDiente": (15.0, "Ancho objetivo de cada diente de la junta (mm)"),
    "DienteMin": (4.0, "Ancho mínimo de diente (mm)"),
    "AlturaTexto": (4.0, "Altura de los números de pieza grabados (mm)"),
}
# Corte común (bordes compartidos) de cada elemento, [corte_comun] de laser.ini:
# "no" (todas las piezas sueltas), "parejas" (dos piezas por borde compartido, cada pieza
# en una pareja como mucho) o "racimos" (grupos de piezas desplegados, como el
# desarrollo de una caja). Este, para los elementos que no salen allí.
MODOS_CORTE_COMUN = ("no", "parejas", "racimos")
CORTE_COMUN_POR_DEFECTO = "racimos"
# Parámetros que estaban en el VarSet `Laser` y ahora están en laser.ini: preparar.py
# los quita de los modelos.
OBSOLETOS_LASER = ["Kerf", "AnchoHoja", "AltoHoja", "MargenHoja", "SeparacionPiezas", "CorteComun"]

# Cortadora y tablero (laser.ini): no cambian ningún despiece, solo los SVG de corte.
LASER_INI = os.path.join(RAIZ, "laser.ini")
PARAMETROS_CORTE = {          # nombre en el manifiesto: (sección, clave, por defecto)
    "Kerf": ("corte", "kerf", 0.15),
    "Juego": ("corte", "juego", 0.1),
    "AnchoHoja": ("tablero", "ancho", 900.0),
    "AltoHoja": ("tablero", "alto", 600.0),
    "MargenHoja": ("tablero", "margen", 5.0),
    "SeparacionPiezas": ("tablero", "separacion", 5.0),
}
# Kerf máximo admitido: los números de pieza se colocan a ≥ 1 mm + KERF_MAX/2 de la
# pieza a su medida, así quedan a ≥ 1 mm del corte con cualquier kerf hasta este.
KERF_MAX = 0.5
JUEGO_MAX = 1.0
REAL_MAX = 1.0      # lo que puede diferir el grosor real de una madera del del modelo (mm)
TABLERO_MIN = 10.0  # mm
# Cada grosor de madera del modelo tiene su madera (lo que mide de verdad, el kerf del láser en
# ella y el juego de las juntas) y su lista de tableros (medidas y cuántos hay; sin cantidad, los
# que hagan falta), que se empiezan en ese orden. En un pedido: `madera 3: real 3.2, kerf 0.15,
# juego 0.1` y `tablero 3: 600x600, cantidad 2`; en laser.ini, [madera 3] y [tablero 3 …].
CAMPOS_MADERA = ("real", "kerf", "juego")
CAMPOS_TABLERO = ("ancho", "alto", "cantidad")


def comprobar_campos(campos, grosor=None, donde=""):
    """Error (ValueError) si algún campo de una madera o de un tablero está fuera de rango."""
    for campo, v in campos.items():
        if campo not in CAMPOS_MADERA + CAMPOS_TABLERO:
            raise ValueError(f"{donde}{campo}: no es un campo de la madera ni del tablero "
                             f"({', '.join(CAMPOS_MADERA + CAMPOS_TABLERO)})")
        if campo in ("ancho", "alto") and v < TABLERO_MIN:
            raise ValueError(f"{donde}{campo} {v:g}: el tablero tiene que medir al menos {TABLERO_MIN:g} mm")
        if campo == "cantidad" and (v != int(v) or v < 1):
            raise ValueError(f"{donde}cantidad {v:g}: tiene que ser un número entero de tableros (1 o más)")
        if campo == "kerf" and not 0 <= v <= KERF_MAX:
            raise ValueError(f"{donde}kerf {v:g}: tiene que estar entre 0 y {KERF_MAX:g} mm")
        if campo == "juego" and not 0 <= v <= JUEGO_MAX:
            raise ValueError(f"{donde}juego {v:g}: tiene que estar entre 0 y {JUEGO_MAX:g} mm")
        if campo == "real":
            if grosor is None:
                raise ValueError(f"{donde}real: el grosor real va en la madera de su grosor (madera 3: real 3.2)")
            if abs(v - grosor) > REAL_MAX + 1e-9:
                raise ValueError(f"{donde}real {v:g}: no puede diferir más de {REAL_MAX:g} mm de {grosor:g}")
    if ("ancho" in campos) != ("alto" in campos):
        raise ValueError(f"{donde}un tablero lleva ancho y alto (600x600)")


def madera_de(laser, grosor, pedido=None):
    """La madera de `grosor` mm del modelo: {real, kerf, juego, tableros: [{ancho, alto,
    cantidad (None = los que hagan falta)}]}. Grosor real, kerf y juego, de menos a más
    prioridad: los generales de laser.ini ([corte]), su [madera <grosor>], el pedido sin grosor
    (`madera kerf 0.15`, para todas) y el pedido con él. Los tableros, la primera lista que
    haya: la del pedido para ese grosor, la del pedido para todos (`tablero 300x200`), la de
    laser.ini para ese grosor ([tablero <grosor> …]) o el [tablero] general. `pedido`:
    {"*": {…}, "3": {campo: valor, "tableros": […]}} (ver cortar.leer_material)."""
    g = f"{grosor:g}"
    capas = [laser.get("Maderas", {}).get(g, {})] + [(pedido or {}).get(k, {}) for k in ("*", g)]
    m = {"real": float(grosor), "kerf": laser["Kerf"], "juego": laser["Juego"]}
    for capa in capas:
        m.update({k: v for k, v in capa.items() if k in CAMPOS_MADERA})
    tableros = next((c["tableros"] for c in reversed(capas) if c.get("tableros")),
                    [{"ancho": laser["AnchoHoja"], "alto": laser["AltoHoja"]}])
    m["tableros"] = [{"ancho": t["ancho"], "alto": t["alto"],
                      "cantidad": int(t["cantidad"]) if t.get("cantidad") else None} for t in tableros]
    return m


def si_no(texto, donde=""):
    """True/False de «sí», «si», «no»…; ValueError si no es ninguno."""
    t = str(texto).strip().lower()
    if t in ("sí", "si", "s", "yes", "true", "1"):
        return True
    if t in ("no", "n", "false", "0"):
        return False
    raise ValueError(f"{donde}«{texto}»: tiene que ser sí o no")


def modo_corte_comun(texto, donde=""):
    """«no», «parejas» o «racimos» («sí» = «racimos»); ValueError si no es ninguno."""
    t = str(texto).strip().lower()
    if t in ("parejas", "pareja"):
        return "parejas"
    if t in ("racimos", "racimo"):
        return "racimos"
    try:
        return "racimos" if si_no(t) else "no"
    except ValueError:
        raise ValueError(f"{donde}«{texto}»: tiene que ser no, parejas o racimos")


def leer_corte_comun(texto, base, elementos=None):
    """`base` ({elemento: modo}) cambiado según `texto`: un modo (no, parejas, racimos)
    para todos los `elementos` (por defecto, todos), o «abrevadero=no, ariete=parejas»
    para cada uno."""
    salida = dict(base)
    texto = str(texto).strip()
    try:
        valor = modo_corte_comun(texto)
    except ValueError:
        valor = None
    if valor is not None:
        salida.update({e: valor for e in (elementos or ELEMENTOS)})
        return salida
    for trozo in texto.split(","):
        if not trozo.strip():
            continue
        m = re.fullmatch(r"\s*([A-Za-z_]\w*)\s*[=:\s]\s*(\S+)\s*", trozo)
        if not m:
            raise ValueError(f"corte común «{trozo.strip()}»: usa no, parejas, racimos o elemento=modo")
        nombre = m.group(1).lower()
        if nombre not in ELEMENTOS:
            raise ValueError(f"corte común: elemento desconocido «{nombre}»; hay: {', '.join(ELEMENTOS)}")
        salida[nombre] = modo_corte_comun(m.group(2), f"corte común de {nombre}: ")
    return salida


def leer_laser(ruta=None):
    """Parámetros del corte de laser.ini: Kerf, Juego, AnchoHoja, AltoHoja, MargenHoja,
    SeparacionPiezas, Registro (bool: agujeros y marcas de registro de la cara B, para una
    cortadora con cámara o puntero), CorteComun ({elemento: "no" | "parejas" | "racimos"}) y Maderas
    ({"3": {real, kerf, juego, tableros: [{ancho, alto, cantidad}]}}, lo que dicen sus
    secciones [madera 3] y [tablero 3 …], en su orden; ver madera_de)."""
    import configparser
    ruta = ruta or LASER_INI
    nombre_ini = os.path.relpath(ruta, RAIZ)
    ini = configparser.ConfigParser(inline_comment_prefixes=("#", ";"))
    if os.path.exists(ruta):
        ini.read(ruta, encoding="utf-8")

    def numero(seccion, clave, texto):
        try:
            return float(texto.replace(",", "."))
        except ValueError:
            raise SystemExit(f"{nombre_ini}: [{seccion}] {clave} = {texto} no es un número")

    p = {}
    for nombre, (seccion, clave, defecto) in PARAMETROS_CORTE.items():
        texto = ini.get(seccion, clave, fallback=None)
        p[nombre] = numero(seccion, clave, texto) if texto else defecto
    if not 0 <= p["Kerf"] <= KERF_MAX:
        raise SystemExit(f"{nombre_ini}: kerf {p['Kerf']:g} fuera de 0–{KERF_MAX:g} mm")
    if not 0 <= p["Juego"] <= JUEGO_MAX:
        raise SystemExit(f"{nombre_ini}: juego {p['Juego']:g} fuera de 0–{JUEGO_MAX:g} mm")
    try:
        p["Registro"] = si_no(ini.get("corte", "registro", fallback="sí"), "[corte] registro = ")
    except ValueError as e:
        raise SystemExit(f"{nombre_ini}: {e}")
    p["Maderas"] = {}
    for seccion in ini.sections():
        # [madera 3]; [tablero 3], [tablero 3 retal]… (un tablero cada una; detrás del grosor,
        # cualquier nombre para distinguirlas). Un [tablero 3] con real, kerf o juego los pone
        # en la madera de 3 mm.
        m = re.fullmatch(r"(madera|tablero)\s+(\d+(?:[.,]\d+)?)\s*(?:mm)?(?:\s+.*)?", seccion.strip().lower())
        if not m:
            continue
        g = float(m.group(2).replace(",", "."))
        campos = {k: numero(seccion, k, v) for k, v in ini.items(seccion)}
        try:
            comprobar_campos(campos, g)
            if m.group(1) == "madera" and set(campos) - set(CAMPOS_MADERA):
                raise ValueError(f"la madera lleva {', '.join(CAMPOS_MADERA)}; las medidas van en [tablero {g:g}]")
        except ValueError as e:
            raise SystemExit(f"{nombre_ini}: [{seccion}] {e}")
        madera = p["Maderas"].setdefault(f"{g:g}", {})
        for k in CAMPOS_MADERA:
            if k in campos:
                if k in madera and madera[k] != campos[k]:
                    raise SystemExit(f"{nombre_ini}: [{seccion}] {k} = {campos[k]:g}, y otra sección de la "
                                     f"madera de {g:g} mm dice {madera[k]:g}: va una vez, en [madera {g:g}]")
                madera[k] = campos[k]
        if "ancho" in campos:
            madera.setdefault("tableros", []).append({k: campos[k] for k in CAMPOS_TABLERO if k in campos})
    p["CorteComun"] = {e: CORTE_COMUN_POR_DEFECTO for e in ELEMENTOS}
    if ini.has_section("corte_comun"):
        try:
            p["CorteComun"] = leer_corte_comun(", ".join(f"{k}={v}" for k, v in ini.items("corte_comun")),
                                               p["CorteComun"])
        except ValueError as e:
            raise SystemExit(f"{nombre_ini}: [corte_comun] {e}")
    return p


def desplazamiento(kerf, juego):
    """Cuánto se desplaza cada contorno al cortar (mm; hacia fuera de la pieza): kerf/2
    para que salga a su medida, menos juego/4 para que cada lengüeta adelgace juego/4 por
    lado y cada mortaja engorde otro tanto: juego total = `juego`."""
    return kerf / 2 - juego / 4


def texto_tableros(p, juego=True, hojas=None):
    """[«madera de 3 mm: grosor real 3.2 mm, kerf 0.15 mm, juego 0.1 mm», «    tablero 600 × 600
    mm, sin límite: 2 usados»…] de las maderas del corte (p["Maderas"]; con `hojas`, cuántos
    se usan de cada tablero) y, si hay, el juego de cada elemento."""
    lineas = []
    for g, m in sorted(p["Maderas"].items(), key=lambda gm: float(gm[0])):
        lineas.append(f"madera de {g} mm: grosor real {m['real']:g} mm, kerf {m['kerf']:g} mm"
                      + (f", juego {m['juego']:g} mm" if juego else ""))
        for i, t in enumerate(m["tableros"]):
            n = sum(1 for h in hojas or [] if f"{h['grosor']:g}" == g and h.get("tablero") == i)
            lineas.append(f"    tablero {t['ancho']:g} × {t['alto']:g} mm, "
                          + (f"hay {t['cantidad']}" if t["cantidad"] else "sin límite")
                          + (f": {n} {'usado' if n == 1 else 'usados'}" if hojas is not None else ""))
    if juego and p.get("JuegoElemento"):
        lineas.append("juego por elemento: " + ", ".join(f"{e} {v:g} mm" for e, v in p["JuegoElemento"].items()))
    return lineas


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
# Mínimo obligatorio entre piezas que no comparten línea de corte: si laser.ini
# o el pedido dicen menos, se usa este.
SEPARACION_MINIMA = 5.0

COLOR_CORTE = "#FF0000"
COLOR_MARCADO = "#0000FF"
COLOR_GRABADO = "#000000"
COLOR_AREA = "#FFFFFF"     # contorno del tablero en svg_capas/: para alinear, no se corta


def asegurar_dirs():
    # en el despiece de un elemento solo hacen falta su carpeta y sus piezas
    dirs = (OUT, DIR_PIEZAS) if OUT != OUT_RAIZ else \
        (OUT, DIR_PIEZAS, DIR_SVG, DIR_SVG_VECTORIAL, DIR_PDF, DIR_VIDEO, DIR_TMP, DIR_WEB)
    for d in dirs:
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


# --- SVG ---------------------------------------------------------------------
# Los SVG que genera cortar.py (nesting.escribir_svg) usan solo trayectorias "M x,y L x,y ... Z"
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
