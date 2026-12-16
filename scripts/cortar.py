#!/usr/bin/env python3
"""Corte de un pedido: qué elementos, cuántos de cada uno y en qué tablero → SVG.

Se corta en la web, cortar.html, que ejecuta este módulo en el navegador
(cortar_texto, con Pyodide). El build lo usa para documentar el pedido completo
(main: el paso `corte`). Es el mismo código en los dos casos (ejecutar).

Un pedido (pedidos/*.txt, el formulario de cortar.html) lleva una línea
`elemento cantidad` por elemento (comun.ELEMENTOS) y, si hace falta, opciones
(comun.OPCIONES_PEDIDO, una por línea; por defecto las de laser.ini):
  madera 3: real 3.2, kerf 0.15, juego 0.1
                                         la madera de cada grosor del modelo (lo que
                                         no se diga, lo de laser.ini; sin «3:», para
                                         todas): grosor real (los huecos por los que
                                         entra se ensanchan y las lengüetas que la
                                         atraviesan se alargan: ajustes_grosor del
                                         despiece), kerf del láser y juego de las juntas
  tablero 3: 600x600, cantidad 2         un tablero de esa madera y cuántos hay (sin
                                         cantidad, los que hagan falta); uno por
                                         línea, se empiezan en ese orden (los retales
                                         primero para aprovecharlos)
  margen 5, separacion 5                 en todos los tableros (mm)
  juego silla=0.05                       juego de un elemento (manda sobre el de su
                                         madera); juego 0.1, el de todas; con varios
                                         valores (juego 0, 0.05, 0.1) es una prueba de
                                         encaje: el pedido se repite con cada uno y cada
                                         copia va junta con su juego grabado debajo (J0.05)
  corte_comun racimos                    bordes compartidos: racimos, parejas o no,
                                         para todo o por elemento (abrevadero=no, …)
  registro no                            sin los agujeros de registro de la cara B ni sus
                                         marcas verdes (para una cortadora sin cámara ni
                                         puntero; por defecto, el de laser.ini)
  vectorial sí                           copia con el grabado en vectores
  capas sí                               copia por capas para Rhino (svg_capas.py): contorno
                                         del tablero (blanco, para alinear), grabado (trama
                                         en vectores y números), registro y corte
  nombre …                               nombre del corte (por defecto, el pedido)

Usa el despiece ya calculado de cada elemento (out/elementos/<elemento>/, ver
despiece.py; el build mira antes que esté al día). Lo demás es Python puro y
tarda segundos: desplaza cada contorno kerf/2 − juego/4 (comun.desplazamiento),
coloca las piezas en los tableros (nesting MaxRects con giros de 90°, por grosor,
con el plan de corte común de cada elemento; lo que no cabe se parte), escribe
los SVG con su grabado y comprueba que todo queda dentro del área útil y que
cada pieza está una vez. Salida (el .zip de cortar.html):
  svg/<grosor>mm_hoja<N>.svg        corte (rojo), números (azul) y grabado (imagen)
  svg/<grosor>mm_hoja<N>_caraB.svg  primera pasada, tablero boca abajo (si hace falta)
  svg_vectorial/                    los mismos con el grabado en vectores
  svg_capas/                        los mismos por capas, para Rhino: area (blanco), grabado
                                    (trama y números, negro), registro y corte (rojo)
  instrucciones/                    el PDF de montaje de cada elemento del pedido
  corte.json, resumen.txt           pedido, tableros, piezas, corte común y comprados

Los números grabados son los del despiece de cada elemento, con su prefijo (S3 =
pieza 3 de la silla; el castillo no lleva): coinciden con los de las
instrucciones aunque se mezclen elementos en un tablero.

El paso `corte` del build (python3 scripts/cortar.py [pedido], por defecto
pedidos/completo.txt) escribe en out/ (svg/, svg_vectorial/, svg_capas/, pdf/ con las
instrucciones y los tutoriales de sus elementos, video/ con sus vídeos) y compone
out/manifest.json, out/piezas/ y out/grabado/atlas.png con todas las piezas del
pedido en una escena (el castillo y, a su izquierda, los demás elementos) para la
web y la validación.

El paso `tableros` del despiece de cada elemento (python3 scripts/cortar.py --video,
con CASTILLO_ELEMENTO) corta una unidad para su vídeo: tableros_video.
"""

import argparse
import copy
import math
import os
import re
import shutil
import sys
import time

DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, DIR)
import comun  # noqa: E402
import nesting  # noqa: E402
from nesting import T2  # noqa: E402

TIPO_CAPA = {"rotulo": "marcado", "numero": "marcado", "hueco": "corte", "compartido": "corte",
             "exterior": "corte"}
ORDEN_TIPO = ("rotulo", "numero", "hueco", "compartido", "exterior")
HUECO_ROTULO = 1.5       # mm entre el bloque de una prueba de encaje y su rótulo
HUECO_BLOQUE = 5.0       # mm libres alrededor de cada bloque (además de la separación): así
                         # está claro de qué bloque es cada rótulo
HUECO_CASTILLO = 80.0    # mm entre el castillo y los elementos sueltos de la escena
HUECO_ELEMENTOS = 30.0   # mm entre elementos sueltos
TOL = 1e-6


# --- pedido y despieces -----------------------------------------------------------

def nombre_pedido(pedido):
    return "-".join(e if n == 1 else f"{e}{n}" for e, n in pedido)


def asegurar_despieces(elementos):
    """Rehace el despiece de los elementos cuyo corte no está al día (el modelo ha cambiado):
    entero, instrucciones incluidas. Si solo están viejas las instrucciones (han cambiado sus
    scripts), no las rehace: se avisa al copiarlas."""
    import despiece
    viejos = [e for e in elementos if despiece.desfasados(e, despiece.PASOS_CORTE)]
    if not viejos:
        return
    print(f"Despiece pendiente de {', '.join(viejos)}: se rehace.", flush=True)
    despiece.actualizar(viejos)


def copiar_instrucciones(pedido, despieces, destino, avisos, obligatorio=False, comprobar=True):
    """Copia a `destino` el PDF de instrucciones de cada elemento del pedido (no se generan
    aquí: son parte del despiece). Sin `comprobar` (la web) copia los que haya, sin
    mirar si están al día ni avisar de los que falten. Devuelve [{elemento, archivo, paginas}]."""
    os.makedirs(destino, exist_ok=True)
    for f in os.listdir(destino):
        if f.startswith("instrucciones-") and f.endswith(".pdf"):
            os.remove(os.path.join(destino, f))
    copiados = []
    for elemento, _ in pedido:
        pdf = os.path.join(comun.dir_elemento(elemento), "pdf", f"instrucciones-{elemento}.pdf")
        if not comprobar:
            if os.path.exists(pdf):
                shutil.copyfile(pdf, os.path.join(destino, os.path.basename(pdf)))
                copiados.append({"elemento": elemento, "archivo": os.path.basename(pdf),
                                 "paginas": despieces[elemento].get("salidas", {}).get("pdf", {}).get("paginas")})
            continue
        import despiece
        if not os.path.exists(pdf):
            mensaje = (f"{elemento}: no hay instrucciones; hazlas con: "
                       f"python3 scripts/despiece.py {elemento}")
            if obligatorio:
                raise SystemExit(mensaje)
            avisos.append(mensaje)
            continue
        viejos = despiece.desfasados(elemento, despiece.PASOS_INSTRUCCIONES)
        if viejos:
            mensaje = (f"{elemento}: instrucciones desactualizadas ({', '.join(viejos)}); "
                       f"rehazlas con: python3 scripts/despiece.py {elemento}")
            if obligatorio:
                raise SystemExit(mensaje)
            avisos.append(mensaje)
        shutil.copyfile(pdf, os.path.join(destino, os.path.basename(pdf)))
        copiados.append({"elemento": elemento, "archivo": os.path.basename(pdf),
                         "paginas": despieces[elemento].get("salidas", {}).get("pdf", {}).get("paginas")})
    return copiados


def copiar_documentacion(pedido, despieces, avisos):
    """Documentación del pedido del build: el tutorial de cada elemento en out/pdf y su vídeo en
    out/video (son parte de su despiece). Falla si falta un tutorial o no está al día; un vídeo
    que falta o está viejo (build --sin-video) solo da un aviso. Devuelve (tutoriales, vídeos):
    [{elemento, archivo, paginas}] y [{elemento, archivo}]."""
    import despiece
    os.makedirs(comun.DIR_PDF, exist_ok=True)
    os.makedirs(comun.DIR_VIDEO, exist_ok=True)
    for d, prefijo, ext in ((comun.DIR_PDF, "tutorial-", ".pdf"), (comun.DIR_VIDEO, "", ".mp4")):
        for f in os.listdir(d):
            if f.startswith(prefijo) and f.endswith(ext):
                os.remove(os.path.join(d, f))
    tutoriales, videos = [], []
    for elemento, _ in pedido:
        pdf = despiece.pdf_tutorial(elemento)
        viejos = despiece.desfasados(elemento, despiece.PASOS_TUTORIAL)
        if not os.path.exists(pdf) or viejos:
            raise SystemExit(f"{elemento}: falta su tutorial o no está al día; hazlo con: "
                             f"python3 scripts/despiece.py {elemento}")
        shutil.copyfile(pdf, os.path.join(comun.DIR_PDF, os.path.basename(pdf)))
        tutoriales.append({"elemento": elemento, "archivo": os.path.basename(pdf),
                           "paginas": despieces[elemento].get("salidas", {}).get("tutorial", {}).get("paginas")})
        mp4 = despiece.video(elemento)
        if not os.path.exists(mp4):
            avisos.append(f"{elemento}: sin vídeo (python3 scripts/despiece.py {elemento})")
            continue
        viejos = despiece.desfasados(elemento, despiece.PASOS_VIDEO)
        if viejos:
            avisos.append(f"{elemento}: vídeo desactualizado ({', '.join(viejos)}); "
                          f"rehazlo con: python3 scripts/despiece.py {elemento}")
        shutil.copyfile(mp4, os.path.join(comun.DIR_VIDEO, os.path.basename(mp4)))
        videos.append({"elemento": elemento, "archivo": os.path.basename(mp4)})
    return tutoriales, videos


def cargar_despiece(elemento, vectorial=True):
    d = comun.dir_elemento(elemento)
    man = comun.leer_json(os.path.join(d, "manifest.json"))
    datos = comun.leer_json(os.path.join(d, "unidades.json"))
    man["unidades"], man["planes"] = datos["unidades"], datos["planes"]
    import grabado
    man["trazos"] = grabado.leer_trazos(os.path.join(d, "grabado", "trazos.json"),
                                        os.path.relpath(d, comun.OUT_RAIZ) + os.sep) if vectorial else {}
    return man


def numero(opciones, clave):
    try:
        return float(opciones[clave].replace(",", "."))
    except ValueError:
        raise SystemExit(f"{clave} {opciones[clave]}: tiene que ser un número (mm)")


def leer_linea(opcion, texto):
    """Una línea `madera` o `tablero` de un pedido → (grosor, {campo: valor}); grosor "*" si no
    lo lleva delante (vale para todos):
      madera 3: real 3.2, kerf 0.15, juego 0.1
      tablero 3: 600x600, cantidad 2      (sin cantidad, los que hagan falta)
      tablero 300x200
    Un `tablero` también puede llevar real, kerf y juego (son de su madera)."""
    m = re.fullmatch(r"\s*(?:(\d+(?:\.\d+)?)\s*(?:mm)?\s*:)?\s*(.*?)\s*", texto)
    g = float(m.group(1)) if m.group(1) else None
    campos = {}
    for trozo in m.group(2).replace(";", ",").split(","):
        trozo = trozo.strip()
        if not trozo:
            continue
        medida = re.fullmatch(r"(\d+(?:\.\d+)?)\s*[x×X*]\s*(\d+(?:\.\d+)?)\s*(?:mm)?", trozo)
        campo = re.fullmatch(r"(ancho|alto|cantidad|real|grosor|kerf|juego)\s*[=:\s]\s*(\d+(?:\.\d+)?)\s*(?:mm)?",
                             trozo, re.I)
        if medida and opcion == "tablero":
            campos["ancho"], campos["alto"] = float(medida.group(1)), float(medida.group(2))
        elif campo:
            nombre = campo.group(1).lower()
            campos["real" if nombre == "grosor" else nombre] = float(campo.group(2))
        else:
            raise SystemExit(f"{opcion} {texto}: no entiendo «{trozo}» (usa p. ej. madera 3: real 3.2, kerf 0.15, "
                             f"juego 0.1 y tablero 3: 600x600, cantidad 2; números con punto decimal)")
    try:
        comun.comprobar_campos(campos, g, f"{opcion} {texto}: ")
        if opcion == "madera" and set(campos) - set(comun.CAMPOS_MADERA):
            raise ValueError(f"madera {texto}: la madera lleva {', '.join(comun.CAMPOS_MADERA)}; "
                             f"las medidas van en un tablero (tablero 3: 600x600)")
        if opcion == "tablero" and "cantidad" in campos and "ancho" not in campos:
            raise ValueError(f"tablero {texto}: la cantidad va con las medidas (tablero 3: 600x600, cantidad 2)")
    except ValueError as e:
        raise SystemExit(str(e))
    return ("*" if g is None else f"{g:g}"), campos


def leer_material(opciones, elementos=None):
    """La madera, los tableros y el juego de un pedido, ya leídos:
      madera 3: real 3.2, kerf 0.15, juego 0.1
                         la madera de 3 mm del modelo: lo que mide de verdad, el kerf del láser
                         en ella y el juego de las juntas (lo que no se diga, lo de laser.ini;
                         sin «3:», para todas)
      tablero 3: 600x600, cantidad 2
                         un tablero de 3 mm, cuántos hay (sin cantidad, los que hagan falta):
                         uno por línea, se empiezan en ese orden (sin «3:», para todos)
      juego 0.1          el de todas las maderas
      juego silla=0.05   el de un elemento (manda sobre el de su madera)
      juego 0, 0.05, 0.1 varios valores: prueba de encaje (sin juegos por madera ni por elemento)
    → {"maderas": {"*": {…}, "3": {campo: valor, "tableros": [{ancho, alto, cantidad}]}},
       "juego": {"prueba": [x…], "elemento": {"silla": x}}}"""
    elementos = elementos or list(comun.ELEMENTOS)
    maderas = {}
    for opcion in ("madera", "tablero"):
        for linea in opciones.get(opcion) or []:
            g, campos = leer_linea(opcion, linea)
            m = maderas.setdefault(g, {})
            for k in comun.CAMPOS_MADERA:
                if k in campos:
                    if k in m and m[k] != campos[k]:
                        quien = "todas las maderas" if g == "*" else f"la madera de {g} mm"
                        raise SystemExit(f"{k} de {quien}: {m[k]:g} y {campos[k]:g}; va una vez (madera "
                                         f"{'' if g == '*' else g + ': '}{k} …), es el mismo en todos sus tableros")
                    m[k] = campos[k]
            if "ancho" in campos:
                m.setdefault("tableros", []).append({k: campos[k] for k in comun.CAMPOS_TABLERO if k in campos})
    generales, por_elemento = [], {}
    for trozo in (opciones.get("juego") or "").replace(";", ",").split(","):
        trozo = trozo.strip()
        if not trozo:
            continue
        clave, _, valor = trozo.rpartition("=") if "=" in trozo else ("", "", trozo)
        try:
            v = float(valor.strip())
        except ValueError:
            raise SystemExit(f"juego {opciones['juego']}: «{trozo}» no es un número (mm, con punto decimal)")
        if not 0 <= v <= comun.JUEGO_MAX:
            raise SystemExit(f"juego {v:g}: tiene que estar entre 0 y {comun.JUEGO_MAX:g} mm")
        clave = clave.strip().lower()
        if not clave:
            generales.append(v)
        elif clave in elementos:
            por_elemento[clave] = v
        else:
            raise SystemExit(f"juego «{trozo}»: elemento desconocido; hay: {', '.join(elementos)}")
    generales = list(dict.fromkeys(generales))
    prueba = generales if len(generales) > 1 else []
    if prueba and (por_elemento or any("juego" in m for m in maderas.values())):
        raise SystemExit("juego: una prueba de encaje (varios valores) no lleva juegos por elemento ni "
                         "en las maderas")
    if len(generales) == 1:
        maderas.setdefault("*", {}).setdefault("juego", generales[0])
    return {"maderas": maderas, "juego": {"prueba": prueba, "elemento": por_elemento}}


def juegos_de_prueba(opciones):
    """Los juegos de una prueba de encaje (la opción juego con varios valores), o []."""
    return leer_material(opciones)["juego"]["prueba"]


def parametros(despieces, opciones, avisos):
    """Parámetros del corte: los del diseño (VarSet Laser, del despiece) y los de la
    cortadora y los tableros (laser.ini), con las opciones del pedido. p["Maderas"]: la
    madera y los tableros de cada grosor del pedido (comun.madera_de)."""
    primero = despieces[next(iter(despieces))]
    p = dict(primero["parametros"])
    for e, man in despieces.items():
        for k in ("Holgura", "AlturaTexto"):
            if abs(man["parametros"][k] - p[k]) > 1e-9:
                avisos.append(f"{e}: {k} = {man['parametros'][k]:g} distinto de {p[k]:g} "
                              f"(rehaz su despiece: python3 scripts/despiece.py {e})")
    laser = comun.leer_laser()
    p.update(laser)
    if opciones.get("corte_comun"):
        try:
            p["CorteComun"] = comun.leer_corte_comun(opciones["corte_comun"], p["CorteComun"], list(despieces))
        except ValueError as e:
            raise SystemExit(f"corte_comun {opciones['corte_comun']}: {e}")
    material = leer_material(opciones, list(despieces))
    grosores = sorted({pz["grosor"] for man in despieces.values() for pz in man["piezas"]})
    for g in material["maderas"]:
        if g != "*" and g not in {f"{x:g}" for x in grosores}:
            avisos.append(f"madera de {g} mm: ninguna pieza del pedido es de ese grosor (se ignora)")
    # los generales de laser.ini quedan solo en p["Maderas"], ya resueltos por grosor
    for k in ("Kerf", "Juego", "AnchoHoja", "AltoHoja"):
        p.pop(k)
    p["Maderas"] = {f"{g:g}": comun.madera_de(laser, g, material["maderas"]) for g in grosores}
    if material["juego"]["prueba"]:
        p["Pruebas"] = material["juego"]["prueba"]
    p["JuegoElemento"] = material["juego"]["elemento"]
    if opciones.get("margen"):
        p["MargenHoja"] = numero(opciones, "margen")
    if opciones.get("separacion"):
        p["SeparacionPiezas"] = numero(opciones, "separacion")
    if opciones.get("registro"):
        try:
            p["Registro"] = comun.si_no(opciones["registro"], "registro ")
        except ValueError as e:
            raise SystemExit(str(e))
    if p["SeparacionPiezas"] < comun.SEPARACION_MINIMA:
        avisos.append(f"SeparacionPiezas = {p['SeparacionPiezas']:g} mm; se usa el mínimo de "
                      f"{comun.SEPARACION_MINIMA:g} mm")
        p["SeparacionPiezas"] = comun.SEPARACION_MINIMA
    return p


def nombre_salida(pedido, opciones):
    """Nombre del corte: `nombre`, o el pedido y los juegos de la prueba (silla-juego0-0.1)."""
    if opciones.get("nombre"):
        return re.sub(r"[^\w.-]+", "-", opciones["nombre"]).strip("-") or "corte"
    prueba = juegos_de_prueba(opciones)
    return nombre_pedido(pedido) + ("-juego" + "-".join(f"{v:g}" for v in prueba) if prueba else "")


def madera_de(p, grosor):
    """La madera de `grosor` mm: {real, kerf, juego, tableros: [{ancho, alto, cantidad}]}."""
    return p["Maderas"][f"{grosor:g}"]


def p_tablero(p, t):
    """`p` con el tamaño del tablero `t` (AnchoHoja, AltoHoja): lo que usa el nesting."""
    return dict(p, AnchoHoja=t["ancho"], AltoHoja=t["alto"])


def cabe(u, p, grosor):
    """¿Cabe la unidad (w × h) en alguno de los tableros de su grosor?"""
    return any(nesting.cabe(u, p_tablero(p, t)) for t in madera_de(p, grosor)["tableros"])


def anidar_tableros(unidades, p, tableros):
    """Coloca las `unidades` (todas de un grosor) en `tableros` ([{ancho, alto, cantidad}]:
    cantidad None = los que hagan falta). Cada unidad va a la hoja ya empezada donde mejor encaja
    (MaxRects) y, si no cabe en ninguna, a una nueva del primer tablero de la lista que quede y
    donde quepa: los tableros se empiezan en el orden de la lista. Prueba los órdenes de
    colocación de nesting.ORDENES y se queda con el que gasta menos tablero (área), luego menos
    hojas y la última lo más vacía posible. Escribe `hoja`, `x`, `y` y `giro` en cada unidad y
    devuelve el tablero (índice en `tableros`) de cada hoja. SystemExit si no hay tableros
    bastantes."""
    sep, margen = p["SeparacionPiezas"], p["MargenHoja"]

    def probar(orden):
        hojas, de_hoja, usados, colocacion = [], [], [0] * len(tableros), {}
        for k, u in sorted(enumerate(unidades), key=lambda ku: orden(ku[1])):
            w, h = u["w"] + sep, u["h"] + sep
            eleccion = None
            for i, hoja in enumerate(hojas):
                m = hoja.mejor(w, h)
                if m and (eleccion is None or m[:2] < eleccion[1][:2]):
                    eleccion = (i, m)
            for j, t in enumerate(tableros):
                if eleccion is not None:
                    break
                if t["cantidad"] is not None and usados[j] >= t["cantidad"]:
                    continue
                nueva = nesting.Hoja(t["ancho"] - 2 * margen + sep, t["alto"] - 2 * margen + sep)
                m = nueva.mejor(w, h)
                if m:
                    hojas.append(nueva)
                    de_hoja.append(j)
                    usados[j] += 1
                    eleccion = (len(hojas) - 1, m)
            if eleccion is None:
                return None
            i, (_, _, fy, fx, rw, rh, giro) = eleccion
            hojas[i].colocar(fx, fy, rw, rh)
            colocacion[k] = (i, fx + margen, fy + margen, giro)
        ocupacion = [sum(a * b for _, _, a, b in hoja.usados) for hoja in hojas]
        area = sum(tableros[j]["ancho"] * tableros[j]["alto"] for j in de_hoja)
        return (area, len(hojas), min(ocupacion) if ocupacion else 0), colocacion, de_hoja

    resultados = [r for r in (probar(o) for o in comun.progreso(nesting.ORDENES, "Nesting (órdenes)")) if r]
    if not resultados:
        hay = ", ".join(f"{t['cantidad'] or 'sin límite'} de {t['ancho']:g} × {t['alto']:g} mm" for t in tableros)
        raise SystemExit(f"✗ Faltan tableros de {unidades[0]['grosor']:g} mm: con los que hay ({hay}) no caben "
                         f"todas las piezas. Pon más o deja alguno sin cantidad (los que hagan falta).")
    _, colocacion, de_hoja = min(resultados, key=lambda r: r[0])
    for k, u in enumerate(unidades):
        u["hoja"], u["x"], u["y"], u["giro"] = colocacion[k]
    return de_hoja


# --- piezas e instancias ------------------------------------------------------------

def juego_de(p, elemento, grosor):
    """El juego de las juntas de `elemento` en la madera de `grosor` mm: el suyo, si el pedido
    lo dice, o el de su madera."""
    return p.get("JuegoElemento", {}).get(elemento, madera_de(p, grosor)["juego"])


def corte_por_copia(pedido, p):
    """(pedido del corte, corte(elemento, copia, grosor) → (kerf, juego)). En una prueba de
    encaje el pedido se repite con cada juego: las copias 1…n llevan el primero, n+1…2n el
    segundo…"""
    juegos = p.get("Pruebas")
    if not juegos:
        return pedido, lambda e, c, g: (madera_de(p, g)["kerf"], juego_de(p, e, g))
    cuantos = dict(pedido)
    return ([(e, n * len(juegos)) for e, n in pedido],
            lambda e, c, g: (madera_de(p, g)["kerf"], juegos[(c - 1) // cuantos[e]]))


def instancias(pedido, despieces, corte):
    """Piezas del pedido con id global (P001…): una por pieza de cada copia de cada elemento,
    con el kerf y el juego con los que se cortan.

    Devuelve (piezas, ids) con ids[(elemento, copia, id en el elemento)] = id global.
    """
    piezas, ids = [], {}
    for elemento, n in pedido:
        man = despieces[elemento]
        dir_rel = os.path.relpath(comun.dir_elemento(elemento), comun.OUT_RAIZ)
        for copia in range(1, n + 1):
            for pz in man["piezas"]:
                gid = f"P{len(piezas) + 1:03d}"
                ids[(elemento, copia, pz["id"])] = gid
                nuevo = copy.deepcopy(pz)
                nuevo.pop("montaje", None)      # el montaje es el de cada elemento, en su despiece
                nuevo.update(id=gid, elemento=elemento, copia=copia, pieza=pz["id"],
                             numero=pz.get("etiqueta", str(pz["numero"])),
                             numero_elemento=pz["numero"],
                             nombre=pz["nombre"] + (f"#{copia}" if n > 1 else ""))
                nuevo["kerf"], nuevo["juego"] = corte(elemento, copia, pz["grosor"])
                for c in ("grabado_imagen", "grabado_imagen_b"):
                    if nuevo.get(c):
                        nuevo[c]["archivo"] = os.path.join(dir_rel, nuevo[c]["archivo"])
                piezas.append(nuevo)
    return piezas, ids


def reglas_grosor(ajustes, reales, t=None):
    """[(p0, p1, (dx, dy))]: las líneas de una pieza que se mueven con el grosor real de la
    madera (`ajustes`: sus ajustes_grosor del despiece; `reales`: {"3": 3.2}, grosor del
    modelo → real) y cuánto, llevadas con `t` (T2) de la pieza a donde esté."""
    reglas = []
    for aj in ajustes:
        delta = (reales.get(f"{aj['grosor']:g}", aj["grosor"]) - aj["grosor"]) * aj["factor"]
        if abs(delta) < 1e-9:
            continue
        dx, dy = aj["dir"]
        if t is None:
            reglas.append((tuple(aj["linea"][0]), tuple(aj["linea"][1]), (round(dx * delta, 6), round(dy * delta, 6))))
        else:
            (a, b), (c, d) = t.r
            reglas.append((t(aj["linea"][0]), t(aj["linea"][1]), (round((a * dx + b * dy) * delta, 6),
                                                                  round((c * dx + d * dy) * delta, 6))))
    return reglas


def mover_grosor(pt, reglas):
    """`pt` movido por las reglas (reglas_grosor) de las líneas sobre las que está (el mismo
    movimiento, una vez: en el borde compartido de un racimo las dos piezas lo piden)."""
    def sobre(p0, p1):
        ab = (p1[0] - p0[0], p1[1] - p0[1])
        largo = math.hypot(*ab)
        s = ((pt[0] - p0[0]) * ab[0] + (pt[1] - p0[1]) * ab[1]) / largo
        return abs((pt[0] - p0[0]) * ab[1] - (pt[1] - p0[1]) * ab[0]) / largo < 2e-3 and -2e-3 <= s <= largo + 2e-3
    movs = {mov for p0, p1, mov in reglas if sobre(p0, p1)}
    return [round(pt[0] + sum(m[0] for m in movs), 4), round(pt[1] + sum(m[1] for m in movs), 4)]


def ajustar_grosor(u, piezas, reales):
    """La unidad `u` del despiece con sus piezas al grosor real de la madera (`reales`:
    {"3": 3.2}, grosor del modelo → real): cada ajuste de su despiece (ajustes_grosor) mueve
    los vértices de su línea, en coordenadas de la unidad: los huecos por los que entra una
    madera más gruesa se ensanchan y las lengüetas que atraviesan una más gruesa se alargan."""
    reglas = [r for q in u["piezas"]
              for r in reglas_grosor(piezas[q["id"]].get("ajustes_grosor", []), reales, T2.de_lista(q["t"]))]
    if not reglas:
        return u
    return dict(u, trayectorias=[tr if tr["tipo"] in ("numero", "rotulo") else
                                 dict(tr, puntos=[mover_grosor(q, reglas) for q in tr["puntos"]])
                                 for tr in u["trayectorias"]])


def compensar(u, desp, avisos, elemento):
    """La unidad `u` del despiece (piezas a su medida) con cada contorno desplazado `desp` mm
    hacia fuera de la pieza (comun.desplazamiento: kerf/2 − juego/4): el exterior crece y los
    huecos encogen (o al revés, si `desp` < 0). Las unidades de corte común (parejas y
    racimos) no se tocan (cada borde compartido se corta una vez: la junta queda floja en
    el kerf real y se encola).
    Caja recalculada."""
    trayectorias = []
    for tr in u["trayectorias"]:
        if abs(desp) > 1e-9 and not u["comun"] and tr["cerrada"] and tr["tipo"] in ("exterior", "hueco"):
            d = desp if tr["tipo"] == "exterior" else -desp
            lazos = nesting.desplazar(tr["puntos"], d)
            # El exterior que crece puede cerrar un paso más estrecho que el kerf (lo que queda
            # dentro, hueco) y el hueco que encoge, partirse; al revés, solo vale un lazo.
            if lazos is not None and (desp < 0 and len(lazos) > 1):
                lazos = None
            if lazos is None:
                avisos.append(f"{elemento}: {u['nombre']}: un {'contorno' if tr['tipo'] == 'exterior' else 'hueco'} "
                              f"sin compensar (no admite un desplazamiento de {desp:g} mm)")
                lazos = [tr["puntos"]]
            if tr["tipo"] == "exterior":
                trayectorias += [dict(tr, puntos=lazos[0])] + [dict(tr, tipo="hueco", puntos=lz) for lz in lazos[1:]]
            else:
                trayectorias += [dict(tr, puntos=lz) for lz in lazos]
            continue
        trayectorias.append(tr)
    xs = [q[0] for tr in trayectorias for q in tr["puntos"]]
    ys = [q[1] for tr in trayectorias for q in tr["puntos"]]
    return dict(u, trayectorias=trayectorias, caja=[min(xs), min(ys), max(xs), max(ys)])


def unidades_pedido(pedido, despieces, ids, p, avisos, corte, grupos=None):
    """Unidades de nesting de todas las copias, con su kerf y su juego: las del plan de corte
    común de cada elemento (p["CorteComun"]: no, parejas o racimos). Un racimo que no cabe
    en el tablero se cambia por sus parejas y una pareja, por sus piezas sueltas (`reserva`).
    En `grupos` ({elemento: [«4+9+12»…]}) deja los que van con corte común."""
    unidades = []
    compensadas = {}
    for elemento, n in pedido:
        por_id = {u["id"]: u for u in despieces[elemento]["unidades"]}
        etiqueta = {pz["id"]: pz.get("etiqueta", str(pz["numero"])) for pz in despieces[elemento]["piezas"]}
        modo = p.get("CorteComun", {}).get(elemento, comun.CORTE_COMUN_POR_DEFECTO)
        piezas_despiece = {pz["id"]: pz for pz in despieces[elemento]["piezas"]}
        usar = []

        def poner(uid):
            u = por_id[uid]
            x0, y0, x1, y1 = u["caja"]
            if u["comun"] and not cabe({"w": x1 - x0, "h": y1 - y0}, p, u["grosor"]):
                avisos.append(f"{elemento}: {'el racimo' if u['tipo'] == 'racimo' else 'la pareja'} "
                              f"{'+'.join(etiqueta[q['id']] for q in u['piezas'])} no cabe "
                              f"{'junto' if u['tipo'] == 'racimo' else 'junta'} en el "
                              f"tablero: se parte en {'parejas' if u['tipo'] == 'racimo' else 'piezas sueltas'}")
                for r in u["reserva"]:
                    poner(r)
                return
            usar.append(u)
            if u["comun"] and grupos is not None:
                grupos.setdefault(elemento, []).append("+".join(etiqueta[q["id"]] for q in u["piezas"]))

        for uid in despieces[elemento]["planes"][modo]:
            poner(uid)
        reales = {g: m["real"] for g, m in p["Maderas"].items()}
        for copia in range(1, n + 1):
            for u in usar:
                k, j = corte(elemento, copia, u["grosor"])
                desp = comun.desplazamiento(k, j)
                if (elemento, u["id"], desp) not in compensadas:
                    ajustada = ajustar_grosor(u, piezas_despiece, reales)
                    compensadas[(elemento, u["id"], desp)] = compensar(ajustada, desp, avisos, elemento)
                c = compensadas[(elemento, u["id"], desp)]
                x0, y0, x1, y1 = c["caja"]
                unidades.append({
                    "nombre": u["nombre"] + (f" ({elemento} {copia})" if n > 1 else f" ({elemento})"),
                    "elemento": elemento, "copia": copia, "grosor": u["grosor"], "comun": u["comun"],
                    "kerf": k, "juego": j, "caja": c["caja"], "w": x1 - x0, "h": y1 - y0,
                    "piezas": [(ids[(elemento, copia, q["id"])], T2.de_lista(q["t"])) for q in u["piezas"]],
                    "trayectorias": c["trayectorias"],
                    "mapa": {q["id"]: ids[(elemento, copia, q["id"])] for q in u["piezas"]},
                })
    return unidades


def bloque(us, p, rotulo, nombre):
    """Las unidades `us` (una copia de un elemento, un grosor) en una sola unidad, lo más
    compacta posible, con `rotulo` grabado debajo (pruebas de kerf o de juego)."""
    p = p_tablero(p, max(madera_de(p, us[0]["grosor"])["tableros"], key=lambda t: t["ancho"] * t["alto"]))
    sep, altura = p["SeparacionPiezas"], p["AlturaTexto"]
    util_w = p["AnchoHoja"] - 2 * p["MargenHoja"] - 2 * HUECO_BLOQUE
    util_h = p["AltoHoja"] - 2 * p["MargenHoja"] - altura - HUECO_ROTULO - 2 * HUECO_BLOQUE
    area = sum((u["w"] + sep) * (u["h"] + sep) for u in us)
    lado = max(min(u["w"], u["h"]) for u in us)
    anchos = sorted({min(util_w, max(lado, math.sqrt(area) * f - sep)) for f in (0.8, 1, 1.2, 1.5, 2, 3)}
                    | {util_w})
    mejor = None
    for ancho in anchos:
        pb = {"SeparacionPiezas": sep, "MargenHoja": 0.0, "AnchoHoja": ancho, "AltoHoja": util_h}
        for orden in nesting.ORDENES:
            try:
                (n_hojas, _), col = nesting.anidar_con_orden(us, pb, orden)
            except RuntimeError:
                break           # alguna unidad no cabe en este ancho
            if n_hojas != 1:
                continue
            w = max(col[i][1] + (u["h"] if col[i][3] else u["w"]) for i, u in enumerate(us))
            h = max(col[i][2] + (u["w"] if col[i][3] else u["h"]) for i, u in enumerate(us))
            if mejor is None or (max(w, h), w * h) < mejor[0]:     # lo más cuadrado posible
                mejor = ((max(w, h), w * h), col)
    if mejor is None:
        raise SystemExit(f"✗ Prueba: las piezas de {nombre} no caben juntas en el tablero útil de "
                         f"{util_w:g} × {util_h:g} mm (menos el rótulo). Prueba con elementos pequeños "
                         f"(silla, banco…), un tablero más grande o un solo valor.")
    col = mejor[1]
    piezas, trayectorias, comunes, mapa = [], [], set(), {}
    for i, u in enumerate(us):
        t = nesting.transformacion_unidad(dict(u, x=col[i][1], y=col[i][2], giro=col[i][3]))
        piezas += [(gid, t.compose(tp)) for gid, tp in u["piezas"]]
        if u["comun"]:
            comunes.update(gid for gid, _ in u["piezas"])
        mapa.update(u["mapa"])
        trayectorias += [dict(tr, puntos=[t(q) for q in tr["puntos"]]) for tr in u["trayectorias"]]
    x0 = min(q[0] for tr in trayectorias for q in tr["puntos"])
    y0 = min(q[1] for tr in trayectorias for q in tr["puntos"])
    trazos, _ = nesting.trazos_texto(rotulo, altura)
    base = y0 - HUECO_ROTULO - altura
    trayectorias = [{"tipo": "rotulo", "pieza": rotulo, "cerrada": False,
                     "puntos": [(x0 + a, base + b) for a, b in tr]} for tr in trazos] + trayectorias
    xs = [q[0] for tr in trayectorias for q in tr["puntos"]]
    ys = [q[1] for tr in trayectorias for q in tr["puntos"]]
    caja = [min(xs) - HUECO_BLOQUE, min(ys) - HUECO_BLOQUE, max(xs) + HUECO_BLOQUE, max(ys) + HUECO_BLOQUE]
    return {"nombre": nombre, "elemento": us[0]["elemento"], "copia": us[0]["copia"],
            "grosor": us[0]["grosor"], "comun": False, "ids_comun": comunes,
            "caja": caja, "w": caja[2] - caja[0], "h": caja[3] - caja[1],
            "piezas": piezas, "trayectorias": trayectorias, "mapa": mapa}


def bloques_pruebas(unidades):
    """En una prueba, cada copia de cada elemento (por grosor) en un bloque con su valor
    grabado debajo, para saber después con qué kerf o juego se cortó cada pieza."""
    grupos = {}
    for u in unidades:
        grupos.setdefault((u["elemento"], u["copia"], u["grosor"]), []).append(u)
    return [(clave, us) for clave, us in grupos.items()]


# --- tableros -------------------------------------------------------------------------

def tableros(unidades, piezas, p, dir_svg, titulo, arriba=False):
    """Nesting por grosor (en los tableros de su madera) y SVG de cada tablero. Anota `hoja` en
    cada pieza. Devuelve las hojas (con su `ancho`, su `alto` y su `tablero`: el índice en la
    lista de tableros de su madera). Con `arriba`, lo de cada hoja se sube junto a su borde de
    arriba (el vídeo: así queda junto al juguete, ver tableros_video)."""
    por_id = {pz["id"]: pz for pz in piezas}
    hojas = []
    p_general = p
    for grosor in sorted({u["grosor"] for u in unidades}):
        grupo = [u for u in unidades if u["grosor"] == grosor]
        tableros_g = madera_de(p_general, grosor)["tableros"]
        de_hoja = anidar_tableros(grupo, p_general, tableros_g)
        if arriba:
            for h in range(len(de_hoja)):
                us = [u for u in grupo if u["hoja"] == h]
                tope = max(u["y"] + (u["w"] if u["giro"] else u["h"]) for u in us)
                dy = tableros_g[de_hoja[h]]["alto"] - p_general["MargenHoja"] - tope
                for u in us:
                    u["y"] += dy
        for h in range(len(de_hoja)):
            p = p_tablero(p_general, tableros_g[de_hoja[h]])
            nombre = f"{grosor:g}mm_hoja{h + 1}.svg"
            por_tipo = {t: [] for t in ORDEN_TIPO}
            ids_hoja = []
            for u in (u for u in grupo if u["hoja"] == h):
                t_u = nesting.transformacion_unidad(u)
                for gid, t_p in u["piezas"]:
                    ids_hoja.append(gid)
                    por_id[gid]["hoja"] = {"archivo": nombre, "indice": len(hojas),
                                           "matriz": t_u.compose(t_p).matriz4(),
                                           "corte_comun": u["comun"] or gid in u.get("ids_comun", ())}
                for tr in u["trayectorias"]:
                    pieza = "+".join(u["mapa"].get(q, q) for q in tr["pieza"].split("+"))
                    por_tipo[tr["tipo"]].append({"pieza": pieza, "cerrada": tr["cerrada"],
                                                 "puntos": [t_u(q) for q in tr["puntos"]]})
            lista, orden = [], 0
            for tipo in ORDEN_TIPO:
                for tr in por_tipo[tipo]:
                    orden += 1
                    lista.append({"capa": TIPO_CAPA[tipo], "orden": orden, "tipo": tipo, **tr})
            m = p["MargenHoja"]
            for tr in lista:
                for x, y in tr["puntos"]:
                    if not (m - TOL <= x <= p["AnchoHoja"] - m + TOL and m - TOL <= y <= p["AltoHoja"] - m + TOL):
                        raise RuntimeError(f"{nombre}: geometría fuera del área útil ({x:.2f}, {y:.2f})")
            nesting.escribir_svg(os.path.join(dir_svg, nombre), p["AnchoHoja"], p["AltoHoja"],
                                 f"{titulo} - {grosor:g} mm - hoja {h + 1}", lista)
            corte = sum(comun.longitud(t["puntos"], t["cerrada"]) for t in lista if t["capa"] == "corte")
            marcado = sum(comun.longitud(t["puntos"], t["cerrada"]) for t in lista if t["capa"] == "marcado")
            hojas.append({"archivo": nombre, "grosor": grosor, "ancho": p["AnchoHoja"], "alto": p["AltoHoja"],
                          "tablero": de_hoja[h],
                          "indice": len(hojas), "piezas": ids_hoja,
                          "trayectorias": len(lista), "longitud_corte": corte, "longitud_marcado": marcado,
                          "ocupacion": sum(u["w"] * u["h"] for u in grupo if u["hoja"] == h)
                          / ((p["AnchoHoja"] - 2 * m) * (p["AltoHoja"] - 2 * m))})
            print(f"{nombre}: {len(ids_hoja)} piezas, {len(lista)} trayectorias, "
                  f"{corte / 1000:.2f} m de corte", flush=True)
    return hojas


def comprobar_corte(piezas, hojas, unidades, p):
    """Cada pieza en una sola hoja y las unidades de una hoja sin solaparse (con la separación)."""
    errores = []
    vistas = {}
    for h in hojas:
        for gid in h["piezas"]:
            vistas.setdefault(gid, []).append(h["archivo"])
    faltan = [pz["nombre"] for pz in piezas if pz["id"] not in vistas]
    repetidas = [gid for gid, hs in vistas.items() if len(hs) > 1]
    if faltan or repetidas:
        errores.append(f"piezas sin tablero: {faltan[:5]}; en varios: {repetidas[:5]}")
    sep = p["SeparacionPiezas"]
    cajas = {}
    for u in unidades:
        w, h = (u["h"], u["w"]) if u["giro"] else (u["w"], u["h"])
        cajas.setdefault((u["grosor"], u["hoja"]), []).append((u["x"], u["y"], u["x"] + w, u["y"] + h, u["nombre"]))
    for lista in cajas.values():
        for i, a in enumerate(lista):
            for b in lista[i + 1:]:
                if a[0] < b[2] + sep - 1e-6 and b[0] < a[2] + sep - 1e-6 and \
                        a[1] < b[3] + sep - 1e-6 and b[1] < a[3] + sep - 1e-6:
                    errores.append(f"{a[4]} y {b[4]} a menos de {sep:g} mm")
    return errores


# --- resumen ------------------------------------------------------------------------------

def comprados_pedido(pedido, despieces):
    """{artículo: cantidad} de los elementos comprados de todo el pedido."""
    cuenta = {}
    for elemento, n in pedido:
        for c in despieces[elemento].get("comprados", []):
            cuenta[c["articulo"]] = cuenta.get(c["articulo"], 0) + n
    return cuenta


def escribir_resumen(ruta, pedido, p, hojas, piezas, comprados, avisos, carpeta, instrucciones,
                     despieces, grupos, versiones=()):
    por_id = {pz["id"]: pz for pz in piezas}
    pruebas = p.get("Pruebas")
    lineas = [f"Pedido: {', '.join(f'{n} × {e}' for e, n in pedido)}"
              + (f", una vez con cada juego de prueba: {', '.join(f'{v:g}' for v in pruebas)} mm "
                 f"(cada copia va junta, con su juego grabado debajo: J{pruebas[0]:g}…)" if pruebas else ""),
              f"Maderas y tableros (margen {p['MargenHoja']:g} mm, separación {p['SeparacionPiezas']:g} mm):"]
    lineas += [f"    {t}" for t in comun.texto_tableros(p, juego=not pruebas, hojas=hojas)]
    lineas += [f"SVG en {carpeta}"] + [f"    {v}" for v in versiones]
    lineas += ["Instrucciones de montaje: " + (", ".join(f"instrucciones/{i['archivo']}" for i in instrucciones)
                                                or "ninguna"), ""]
    posibles = [e for e, _ in pedido
                if any(despieces[e]["planes"][m] != despieces[e]["planes"]["no"] for m in ("parejas", "racimos"))]
    if posibles:
        lineas.append("Corte común (piezas encajadas que comparten borde; esas juntas quedan flojas, "
                      "2 × kerf: encólalas):")
        copias = dict(pedido)
        for e in posibles:
            modo = p["CorteComun"].get(e, comun.CORTE_COMUN_POR_DEFECTO)
            usados = grupos.get(e, [])
            if modo == "no":
                lineas.append(f"    {e}: no (todas sus piezas van sueltas)")
            elif usados:
                lineas.append(f"    {e} ({modo}{', en cada copia' if copias[e] > 1 else ''}): {', '.join(usados)}")
            else:
                lineas.append(f"    {e} ({modo}): ninguno (no caben en el tablero)")
        lineas.append("")
    for h in hojas:
        lineas.append(f"{h['archivo']}" + (f" (+ {h['cara_b']}, primera pasada boca abajo"
                                            + (", con 3 agujeros de registro" if h.get("registro") else "") + ")"
                                            if h.get("cara_b") else "")
                      + f": {len(h['piezas'])} piezas, {h['longitud_corte'] / 1000:.1f} m de corte, "
                      f"{100 * h['ocupacion']:.0f} % ocupado")
        cuenta = {}
        for gid in h["piezas"]:
            pz = por_id[gid]
            clave = (comun.clave_numero(pz["numero"]), pz["numero"], pz["label"], pz["elemento"],
                     pz["juego"] if pruebas else None)
            cuenta[clave] = cuenta.get(clave, 0) + 1
        for (_, num, label, elemento, valor), k in sorted(cuenta.items()):
            lineas.append(f"    {num:>5}  {label} ({elemento})" + (f" J{valor:g}" if pruebas else "")
                          + (f" × {k}" if k > 1 else ""))
    if comprados:
        lineas += ["", "Elementos comprados:"]
        lineas += [f"    {k:>3} × {art}" for art, k in sorted(comprados.items())]
    if avisos:
        lineas += ["", "Avisos:"] + [f"    {a}" for a in avisos]
    with open(ruta, "w", encoding="utf-8") as f:
        f.write("\n".join(lineas) + "\n")


# --- escena para la documentación -------------------------------------------------------

def caja_stl(ruta):
    """[xmin, ymin, zmin, xmax, ymax, zmax] de un STL (binario o de texto)."""
    import struct
    with open(ruta, "rb") as f:
        datos = f.read()
    pts = []
    n = struct.unpack_from("<I", datos, 80)[0] if len(datos) >= 84 else 0
    if len(datos) == 84 + 50 * n:
        for i in range(n):
            v = struct.unpack_from("<12f", datos, 84 + 50 * i)
            pts += [v[3:6], v[6:9], v[9:12]]
    else:
        for linea in datos.decode("ascii", "replace").splitlines():
            linea = linea.strip()
            if linea.startswith("vertex"):
                pts.append(tuple(float(c) for c in linea.split()[1:4]))
    return [min(q[i] for q in pts) for i in range(3)] + [max(q[i] for q in pts) for i in range(3)]


def caja_elemento(elemento, man):
    """Caja del elemento montado: sus piezas y sus comprados (el tronco del ariete sobresale)."""
    caja = list(man["castillo"]["bbox"])
    for c in man.get("comprados", []):
        ruta = os.path.join(comun.dir_elemento(elemento), "piezas", c["id"] + ".stl")
        if os.path.exists(ruta):
            b = caja_stl(ruta)
            caja = [min(caja[i], b[i]) for i in range(3)] + [max(caja[i], b[i]) for i in range(3, 6)]
    return caja


def disposicion(pedido, despieces):
    """Traslación de cada copia en la escena: el castillo donde está y los demás elementos a
    su izquierda, apoyados en la misma mesa, en columnas tan largas como el castillo es de
    hondo (alineadas a la derecha). {(elemento, copia): (dx, dy, dz)}."""
    cajas = {e: caja_elemento(e, despieces[e]) for e, _ in pedido}
    hay_castillo = "castillo" in cajas
    ref = cajas["castillo"] if hay_castillo else [0.0] * 6
    alto_columna = max(ref[4] - ref[1], 300.0)
    tras = {}
    x_der = ref[0] - HUECO_CASTILLO if hay_castillo else 0.0   # borde derecho de la columna
    y, ancho_col = ref[1], 0.0
    for elemento, n in pedido:
        b = cajas[elemento]
        if elemento == "castillo":
            for copia in range(1, n + 1):   # más castillos: detrás del primero
                tras[(elemento, copia)] = (0.0, (ref[4] - ref[1] + 2 * HUECO_CASTILLO) * (copia - 1), 0.0)
            continue
        w, d = b[3] - b[0], b[4] - b[1]
        for copia in range(1, n + 1):
            if y + d > ref[1] + alto_columna and y > ref[1]:
                x_der -= ancho_col + HUECO_ELEMENTOS
                y, ancho_col = ref[1], 0.0
            tras[(elemento, copia)] = (x_der - b[3], y - b[1], ref[2] - b[2])
            y += d + HUECO_ELEMENTOS
            ancho_col = max(ancho_col, w)
    return tras


def mover_matriz(m, t):
    m = [list(f) for f in m]
    for i in range(3):
        m[i][3] += t[i]
    return m


def mover_junta(j, t, mapa):
    j = copy.deepcopy(j)
    j["A"], j["B"] = mapa[j["A"]], mapa[j["B"]]
    if "plano" in j:
        def pt(v):
            return sum(a * b for a, b in zip(t, v))
        j["plano"] += pt(j["m"])
        j["s0"] += pt(j["d"])
        j["s1"] += pt(j["d"])
        for k in ("u0", "u1", "u_borde", "u_interior"):
            if j.get(k) is not None:
                j[k] += pt(j["u"])
    return j


def enlazar(origen, destino):
    # copia, no enlace: si luego se rehace un despiece, out/piezas no cambia sin el manifiesto
    shutil.copyfile(origen, destino)


def componer(pedido, despieces, piezas, ids, hojas, unidades, p, avisos, resumen_grabado, instrucciones,
             tutoriales, videos):
    """out/manifest.json, out/piezas y out/grabado/atlas.png del pedido, para la documentación."""
    import grabado
    tras = disposicion(pedido, despieces)
    for d in (comun.DIR_PIEZAS,):
        shutil.rmtree(d, ignore_errors=True)
        os.makedirs(d)
    por_id = {pz["id"]: pz for pz in piezas}
    comprados, juntas, a_tope, pegadas = [], [], [], []
    avisos_j, errores, avisos_svg = [], [], []
    for elemento, n in pedido:
        man = despieces[elemento]
        d = comun.dir_elemento(elemento)
        for copia in range(1, n + 1):
            t = tras[(elemento, copia)]
            mapa = {pz["id"]: ids[(elemento, copia, pz["id"])] for pz in man["piezas"]}
            for pz in man["piezas"]:
                g = por_id[mapa[pz["id"]]]
                g["colocacion"] = mover_matriz(pz["colocacion"], t)
                g["despues_de"] = [mapa[i] for i in pz.get("despues_de", [])]
                g.pop("corte_comun", None)
                for ext in (".brep", ".stl"):
                    enlazar(os.path.join(d, "piezas", pz["id"] + ext), os.path.join(comun.DIR_PIEZAS, g["id"] + ext))
            for c in man.get("comprados", []):
                cid = f"C{len(comprados) + 1:03d}"
                nuevo = copy.deepcopy(c)
                nuevo.pop("paso", None)
                nuevo.update(id=cid, elemento=elemento, copia=copia,
                             nombre=c["nombre"] + (f"#{copia}" if n > 1 else ""),
                             anfitriones=[mapa[a] for a in c["anfitriones"]],
                             centro=[a + b for a, b in zip(c["centro"], t)],
                             colocacion=mover_matriz(c["colocacion"], t))
                enlazar(os.path.join(d, "piezas", c["id"] + ".stl"), os.path.join(comun.DIR_PIEZAS, cid + ".stl"))
                comprados.append(nuevo)
            juntas += [mover_junta(j, t, mapa) for j in man.get("juntas", [])]
            a_tope += [dict(j, A=mapa[j["A"]], B=mapa[j["B"]]) for j in man.get("juntas_a_tope", [])]
            pegadas += [[mapa[a], mapa[b]] for a, b in man.get("pegadas", [])]
        etiqueta = comun.titulo_en_frase(elemento)
        avisos_j += [f"{etiqueta}: {a}" for a in man.get("avisos", [])]
        errores += [f"{etiqueta}: {a}" for a in man.get("errores", [])]
        avisos_svg += [f"{etiqueta}: {a}" for a in man.get("avisos_svg", [])]

    cajas = []
    for pz in piezas:
        bl = pz["bbox_local"]
        esquinas = [comun.mat_aplicar(pz["colocacion"], (x, y, z)) for x in (bl[0], bl[3])
                    for y in (bl[1], bl[4]) for z in (bl[2], bl[5])]
        cajas.append([min(e[i] for e in esquinas) for i in range(3)] + [max(e[i] for e in esquinas) for i in range(3)])
    bbox = [min(c[i] for c in cajas) for i in range(3)] + [max(c[i] for c in cajas) for i in range(3, 6)]

    grupos = {}
    for pz in piezas:
        grupos.setdefault((pz["elemento"], pz["numero"]), []).append(pz["id"])
    base = despieces["castillo"] if "castillo" in despieces else despieces[pedido[0][0]]
    sil = base.get("silleria") or {k: v for k, (v, _, _) in comun.PARAMETROS_SILLERIA.items()}
    resumen = {"dibujos": base.get("grabado", {}).get("dibujos", {}), "avisos": []}
    for elemento, n in pedido:
        gr = {k: v for k, v in despieces[elemento].get("grabado", {}).items()
              if k not in ("dibujos", "avisos", "contornos", "atlas")}
        for copia in range(1, n + 1):
            sumar_resumen(resumen, gr, lambda pid: ids[(elemento, copia, pid)])
        resumen["avisos"] += [f"{elemento}: {a}" for a in despieces[elemento].get("grabado", {}).get("avisos", [])]
    resumen.update(resumen_grabado)
    atlas = grabado.poner_atlas(piezas, sil["Resolucion"], os.path.join(comun.OUT, "grabado", "atlas.png"))
    if atlas:
        resumen["atlas"] = atlas

    man = {
        "version": 2,
        "fcstd": os.path.relpath(comun.fcstd_elemento("castillo"), comun.RAIZ),
        "pedido": [{"elemento": e, "cantidad": n} for e, n in pedido],
        "escena": [{"elemento": e, "copia": c, "traslacion": list(t)} for (e, c), t in tras.items()],
        "parametros": p,
        "silleria": base.get("silleria"), "tablazon": base.get("tablazon"), "suelos": base.get("suelos"),
        "castillo": {"bbox": bbox, "centro": [(bbox[i] + bbox[i + 3]) / 2 for i in range(3)]},
        "piezas": piezas, "comprados": comprados, "juntas": juntas, "juntas_a_tope": a_tope,
        "pegadas": pegadas, "avisos": avisos_j, "errores": errores,
        "hojas": hojas,
        "corte_comun": [[gid for gid, _ in u["piezas"]] for u in unidades if u["comun"]],
        "grupos": [{"numero": num, "elemento": e, "piezas": gids, "grosor": por_id[gids[0]]["grosor"],
                    "nombre": por_id[gids[0]]["label"]}
                   for (e, num), gids in sorted(grupos.items(), key=lambda kv: (
                       [x for x, _ in pedido].index(kv[0][0]), comun.clave_numero(kv[0][1])))],
        "avisos_svg": avisos_svg + avisos,
        "grabado": resumen,
        "instrucciones": instrucciones, "tutoriales": tutoriales, "videos": videos,
    }
    comun.escribir_manifiesto(man)
    print(f"Escena para la documentación: {len(piezas)} piezas, {len(comprados)} comprados, "
          f"{len(juntas)} juntas → {os.path.relpath(comun.MANIFIESTO, comun.RAIZ)}", flush=True)


def sumar_resumen(acc, d, mapa):
    """Suma en `acc` el resumen de grabado `d` de una copia: cuentas sumadas, listas
    añadidas (con `pieza` cambiada al id del pedido con `mapa`)."""
    for k, v in d.items():
        if isinstance(v, bool) or isinstance(v, str):
            acc.setdefault(k, v)
        elif isinstance(v, (int, float)):
            acc[k] = acc.get(k, 0) + v
        elif isinstance(v, list):
            acc.setdefault(k, []).extend(dict(x, pieza=mapa(x["pieza"])) if isinstance(x, dict) and "pieza" in x
                                         else x for x in v)
        elif isinstance(v, dict):
            sumar_resumen(acc.setdefault(k, {}), v, mapa)


# --- main ---------------------------------------------------------------------------------

def comprobar_tamanos(unidades, p):
    """SystemExit si alguna unidad no cabe en ningún tablero de su grosor."""
    grandes = sorted({(u["grosor"], u["nombre"].rsplit(" (", 1)[0], u["elemento"], round(u["w"], 1),
                       round(u["h"], 1)) for u in unidades if not cabe(u, p, u["grosor"])})
    if grandes:
        raise SystemExit(f"✗ No caben en ningún tablero de su grosor (margen {p['MargenHoja']:g} mm):\n  "
                         + "\n  ".join(f"{n} ({e}): {w:g} × {h:g} mm; tableros de {g:g} mm: "
                                        + ", ".join(f"{t['ancho']:g} × {t['alto']:g}"
                                                    for t in madera_de(p, g)["tableros"])
                                        for g, n, e, w, h in grandes)
                         + "\nAñade un tablero más grande para ese grosor.")


def tableros_video(elemento, salida):
    """Una unidad de `elemento` en los tableros, para su vídeo (paso `tableros` del despiece):
    <salida>/svg/*.svg (corte y números; el grabado lo pinta la animación con el atlas) y
    <salida>/tableros.json (hojas y, por cada pieza del despiece, su hoja y su matriz).

    Los tableros, el margen, la separación y el corte común son los de laser.ini; el kerf y el
    juego no (0) y el grosor real es el del modelo: el vídeo enseña el diseño y no se vuelve a
    renderizar por ajustar la máquina. Lo de cada hoja va junto a su borde de arriba, el que
    la animación pone junto al juguete."""
    despieces = {elemento: cargar_despiece(elemento, vectorial=False)}
    grosores = sorted({pz["grosor"] for pz in despieces[elemento]["piezas"]})
    opciones = {"madera": [f"{g:g}: real {g:g}, kerf 0, juego 0" for g in grosores]}
    avisos = []
    p = parametros(despieces, opciones, avisos)
    pedido = [(elemento, 1)]
    pedido_corte, corte = corte_por_copia(pedido, p)
    piezas, ids = instancias(pedido_corte, despieces, corte)
    unidades = unidades_pedido(pedido_corte, despieces, ids, p, avisos, corte, {})
    comprobar_tamanos(unidades, p)
    dir_svg = os.path.join(salida, "svg")
    shutil.rmtree(dir_svg, ignore_errors=True)
    os.makedirs(dir_svg)
    hojas = tableros(unidades, piezas, p, dir_svg, f"Castillo Playmobil - {elemento}", arriba=True)
    errores = comprobar_corte(piezas, hojas, unidades, p)
    if errores:
        raise SystemExit("✗ El corte del vídeo no es correcto:\n  " + "\n  ".join(errores))
    claves = ("indice", "archivo", "grosor", "ancho", "alto", "tablero", "trayectorias", "longitud_corte")
    comun.escribir_json(os.path.join(salida, "tableros.json"), {
        "elemento": elemento, "margen": p["MargenHoja"], "separacion": p["SeparacionPiezas"],
        "corte_comun": p["CorteComun"].get(elemento, comun.CORTE_COMUN_POR_DEFECTO),
        "hojas": [{k: h[k] for k in claves} for h in hojas],
        "piezas": {pz["pieza"]: {k: pz["hoja"][k] for k in ("indice", "archivo", "matriz")} for pz in piezas}})
    print(f"✓ {elemento}: {len(piezas)} piezas en {len(hojas)} tableros para el vídeo", flush=True)
    for a in avisos:
        print("AVISO:", a)


_RE_CAPA_REGISTRO = re.compile(r'<g id="registro".*?</g>\n', re.S)
_RE_AGUJERO_REGISTRO = re.compile(r'<circle data-capa="corte" data-tipo="registro"[^>]*/>\n')


def quitar_registro(hojas, carpetas):
    """Sin registro (opción `registro no`): quita de los SVG de `carpetas` los agujeros de la
    cara B (su capa de corte queda vacía: la primera pasada solo graba) y la capa `registro`
    de los SVG normales, y `registro` de las hojas.

    Los pone grabado.capas_hojas; se quitan aquí y no allí porque grabado.py está en la
    huella del despiece (cambiarlo rehace el grabado, los renders y los vídeos de todos los
    elementos) y esto es del corte."""
    for h in hojas:
        if not h.pop("registro", None):
            continue
        for d in carpetas:
            for archivo, patron in ((h["archivo"], _RE_CAPA_REGISTRO), (h["cara_b"], _RE_AGUJERO_REGISTRO)):
                ruta = os.path.join(d, archivo)
                with open(ruta, encoding="utf-8") as f:
                    svg, n = patron.subn("", f.read())
                if not n:
                    raise SystemExit(f"{os.path.relpath(ruta, comun.RAIZ)}: no tiene el registro de la cara B")
                with open(ruta, "w", encoding="utf-8") as f:
                    f.write(svg)


def ejecutar(pedido, opciones, salida, comprobar=True, documentacion=False):
    """Corta `pedido` ([(elemento, cantidad)]) con `opciones` (las de un pedido) en `salida`.

    `comprobar`: mira si los despieces están al día y rehace los que no; sin él se usan tal
    como están (la web: no hay FreeCAD ni modelos). Devuelve {hojas, avisos}."""
    inicio = time.time()
    if documentacion and juegos_de_prueba(opciones):
        raise SystemExit("juego con varios valores es una prueba de encaje: no vale para la documentación")
    try:
        vectorial = comun.si_no(opciones.get("vectorial", "sí"), "vectorial ")
        capas = comun.si_no(opciones.get("capas", "sí"), "capas ")
    except ValueError as e:
        raise SystemExit(str(e))
    import svg_capas
    dir_svg, dir_vec = os.path.join(salida, "svg"), os.path.join(salida, "svg_vectorial")
    dir_capas = os.path.join(salida, svg_capas.CARPETA)
    if comprobar:
        asegurar_despieces([e for e, _ in pedido])
    despieces = {e: cargar_despiece(e, vectorial or capas) for e, _ in pedido}
    avisos = []
    p = parametros(despieces, opciones, avisos)
    print(f"Pedido: {', '.join(f'{n} × {e}' for e, n in pedido)}"
          + (f", con cada juego de prueba: {', '.join(f'{v:g}' for v in p['Pruebas'])} mm" if p.get("Pruebas")
             else "") + "".join(f"\n  {t}" for t in comun.texto_tableros(p, juego=not p.get("Pruebas"))),
          flush=True)
    pedido_corte, corte = corte_por_copia(pedido, p)
    piezas, ids = instancias(pedido_corte, despieces, corte)
    grupos = {}
    unidades = unidades_pedido(pedido_corte, despieces, ids, p, avisos, corte, grupos)
    if p.get("Pruebas"):
        unidades = [bloque(us, p, f"J{us[0]['juego']:g}", f"{e} {c} ({g:g} mm, juego {us[0]['juego']:g})")
                    for (e, c, g), us in bloques_pruebas(unidades)]

    comprobar_tamanos(unidades, p)
    for d, usar in ((dir_svg, True), (dir_vec, vectorial), (dir_capas, capas)):
        if usar:
            os.makedirs(d, exist_ok=True)
        for f in os.listdir(d) if os.path.isdir(d) else []:
            if f.endswith(".svg"):
                os.remove(os.path.join(d, f))
    titulo = "Castillo Playmobil" + ("" if documentacion else f" - {nombre_pedido(pedido)}")
    hojas = tableros(unidades, piezas, p, dir_svg, titulo)
    errores = comprobar_corte(piezas, hojas, unidades, p)
    if errores:
        raise SystemExit("✗ El corte no es correcto:\n  " + "\n  ".join(errores))

    import grabado
    trazos = {}
    for man in despieces.values():
        trazos.update(man["trazos"])
    resumen_grabado = grabado.capas_hojas(hojas, piezas, p, dir_svg, dir_vec if vectorial else None,
                                          trazos, avisos)
    if not p["Registro"]:
        quitar_registro(hojas, [dir_svg] + ([dir_vec] if vectorial else []))
    if capas:
        resumen_grabado["capas"] = svg_capas.escribir(hojas, piezas, dir_svg, dir_capas, trazos)

    comprados = comprados_pedido(pedido_corte, despieces)
    if documentacion:
        instrucciones = copiar_instrucciones(pedido, despieces, comun.DIR_PDF, avisos, obligatorio=True)
        tutoriales, videos = copiar_documentacion(pedido, despieces, avisos)
        componer(pedido, despieces, piezas, ids, hojas, unidades, p, avisos, resumen_grabado, instrucciones,
                 tutoriales, videos)
    else:
        instrucciones = copiar_instrucciones(pedido, despieces, os.path.join(salida, "instrucciones"), avisos,
                                             comprobar=comprobar)
        comun.escribir_json(os.path.join(salida, "corte.json"), {
            "pedido": [{"elemento": e, "cantidad": n} for e, n in pedido], "parametros": p, "hojas": hojas,
            "piezas": [{k: pz.get(k) for k in ("id", "elemento", "copia", "pieza", "numero", "nombre", "label",
                                               "grosor", "kerf", "juego", "hoja")} for pz in piezas],
            "corte_comun": grupos, "comprados": comprados, "instrucciones": instrucciones, "avisos": avisos})
        versiones = ((["svg_vectorial/: los mismos con el grabado en vectores"] if vectorial else [])
                     + (["svg_capas/: los mismos por capas, para Rhino: area (contorno del tablero, blanco: "
                         "para alinear, no se corta), grabado (trama y números, negro), registro (verde) "
                         "y corte (rojo)"] if capas else []))
        escribir_resumen(os.path.join(salida, "resumen.txt"), pedido, p, hojas, piezas, comprados, avisos,
                         os.path.relpath(dir_svg, comun.RAIZ), instrucciones, despieces, grupos, versiones)
    por_grosor = {}
    for h in hojas:
        por_grosor[h["grosor"]] = por_grosor.get(h["grosor"], 0) + 1
    print(f"✓ {len(piezas)} piezas en {len(hojas)} tableros ("
          + ", ".join(f"{n} de {g:g} mm" for g, n in sorted(por_grosor.items()))
          + f") en {time.time() - inicio:.0f} s → {os.path.relpath(salida, comun.RAIZ)}/", flush=True)
    for a in avisos:
        print("AVISO:", a)
    return {"hojas": hojas, "avisos": avisos}


def cortar_texto(texto, base=None, vectorial=None, capas=None):
    """Lo que hace cortar.html en el navegador (web/cortar.js, con Pyodide): corta el
    pedido `texto` (formato de pedidos/*.txt) en <base>/<nombre>/ con los despieces tal como
    están. `vectorial` y `capas`, si el pedido no lo dice. Devuelve {ok, error, nombre, carpeta,
    archivos (rutas relativas), zip (bytes con la carpeta)}."""
    import io
    import zipfile
    base = base or os.path.join(comun.OUT_RAIZ, "corte_web")
    try:
        opciones = {}
        pedido = comun.leer_pedido(texto.splitlines(), opciones)
        if not pedido:
            raise SystemExit("pedido vacío: pon al menos un elemento")
        if vectorial is not None:
            opciones.setdefault("vectorial", "sí" if vectorial else "no")
        if capas is not None:
            opciones.setdefault("capas", "sí" if capas else "no")
        nombre = nombre_salida(pedido, opciones)
        carpeta = os.path.join(base, nombre)
        shutil.rmtree(carpeta, ignore_errors=True)
        ejecutar(pedido, opciones, carpeta, comprobar=False)
    except (SystemExit, ValueError) as e:
        return {"ok": False, "error": str(e.code if isinstance(e, SystemExit) else e), "nombre": "",
                "carpeta": "", "archivos": [], "zip": b""}
    archivos = sorted(os.path.relpath(os.path.join(r, f), carpeta).replace(os.sep, "/")
                      for r, _, fs in os.walk(carpeta) for f in fs)
    datos = io.BytesIO()
    with zipfile.ZipFile(datos, "w", zipfile.ZIP_DEFLATED) as z:
        for a in archivos:
            z.write(os.path.join(carpeta, a), f"{nombre}/{a}")
    return {"ok": True, "error": "", "nombre": nombre, "carpeta": carpeta, "archivos": archivos,
            "zip": datos.getvalue()}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pedido", nargs="?", default=comun.PEDIDO_COMPLETO, help="pedido a documentar")
    ap.add_argument("--video", action="store_true",
                    help="corta una unidad de CASTILLO_ELEMENTO para su vídeo (paso tableros del despiece)")
    op = ap.parse_args(argv)
    if op.video:
        tableros_video(comun.ELEMENTO, os.path.join(comun.OUT, "video"))
        return 0
    opciones = {}
    with open(op.pedido, encoding="utf-8") as f:
        try:
            pedido = comun.leer_pedido(f.read().splitlines(), opciones)
        except ValueError as e:
            ap.error(str(e))
    if not pedido:
        ap.error(f"{op.pedido}: pedido vacío")
    ejecutar(pedido, opciones, comun.OUT_RAIZ, documentacion=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
