#!/usr/bin/env python3
"""SVG de corte de un pedido: qué elementos, cuántos de cada uno y en qué tablero.

    python3 scripts/cortar.py castillo silla=2 ariete=3
    python3 scripts/cortar.py silla=8 banco=6 --hoja 600x400
    python3 scripts/cortar.py --pedido pedidos/completo.txt --nombre feria
    python3 scripts/cortar.py --pedido pedidos/prueba-juego-silla.txt
    python3 scripts/cortar.py silla --juego 0,0.05,0.1,0.15 --hoja 300x200
    python3 scripts/cortar.py silla --kerf 0 --juego 0        # para medir el kerf

Elementos: castillo, banco, mesa, silla, abrevadero, parapeto y ariete (ver
comun.ELEMENTOS); `silla` solo es `silla=1`. Un fichero de pedido lleva una
línea `elemento cantidad` por elemento (# para comentarios) y, si hace falta,
las opciones del corte, una por línea: `juego 0, 0.05, 0.1`, `kerf 0.12`,
`hoja 300x200`, `margen 5`, `separacion 5`, `corte_comun abrevadero=parejas`,
`nombre …` (las de la línea de órdenes mandan). Sin --nombre, la carpeta se llama como el fichero.

Usa el despiece ya calculado de cada elemento (out/elementos/<elemento>/, ver
despiece.py): si falta o el modelo ha cambiado, lo rehace antes (solo el de
ese elemento; con --sin-actualizar, falla). No necesita FreeCAD ni recalcula
nada más: compensa el kerf y el juego, coloca las piezas en los tableros (nesting
MaxRects con giros de 90°, por grosor), escribe los SVG con su grabado y
comprueba que todo queda dentro del área útil y que cada pieza está una vez.

Kerf, juego y tablero salen de laser.ini (no del modelo: no cambian ningún
despiece). Cada contorno se desplaza kerf/2 − juego/4 hacia fuera de la pieza
(comun.desplazamiento): la pieza sale a su medida menos juego/4 por lado, así
que una lengüeta entra en su mortaja con `juego` mm de juego (el modelo no
lleva holgura). --kerf, --juego, --hoja, --margen y --separacion los cambian
para un corte. Con varios valores de --juego (o de --kerf) es una prueba: el
pedido se repite con cada uno y cada copia va junta en el tablero, con el
valor grabado debajo (J0.05, K0.15), para comparar cómo encajan.

Salida en out/corte/<nombre>/ (por defecto el nombre sale del pedido o de su fichero):
  svg/<grosor>mm_hoja<N>.svg        corte (rojo), números (azul) y grabado (imagen)
  svg/<grosor>mm_hoja<N>_caraB.svg  primera pasada, tablero boca abajo (si hace falta)
  svg_vectorial/                    los mismos con el grabado en vectores (Rhino)
  instrucciones/                    el PDF de montaje de cada elemento del pedido (copiado
                                    de su despiece: no se genera al cortar)
  corte.json                        pedido, tableros y dónde va cada pieza
  resumen.txt                       lo mismo para leerlo: tableros, piezas y comprados

Corte común, elemento por elemento ([corte_comun] de laser.ini; para un corte,
--corte-comun parejas o --corte-comun abrevadero=no): las piezas unidas por un
peine de esquina van encajadas y su borde común se corta una vez (juntas
flojas en 2 × kerf: se encolan), en racimos (desplegadas como el desarrollo de
una caja) o en parejas; con no, van sueltas. El despiece tiene los tres planes,
así que no se rehace nada; un racimo que no cabe en el tablero se parte en sus
parejas y una pareja que no cabe, en sus piezas. resumen.txt dice qué piezas
van juntas.

Los números grabados son los del despiece de cada elemento, con su prefijo
(S3 = pieza 3 de la silla; el castillo no lleva): coinciden con los de las
instrucciones aunque se mezclen elementos en un tablero.

--documentacion (lo usa build.py): escribe en out/ (svg/, svg_vectorial/, pdf/
con las instrucciones de cada elemento) y
además compone out/manifest.json, out/piezas/ y out/grabado/atlas.png con
todas las piezas del pedido colocadas en una escena (el castillo y, a su
izquierda, los demás elementos) para los pasos de montaje, el PDF, la
animación, la web y la validación.
"""

import argparse
import copy
import math
import os
import shutil
import sys
import time

DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, DIR)
import comun  # noqa: E402
import kerf  # noqa: E402
import nesting  # noqa: E402
from nesting import T2  # noqa: E402

TIPO_CAPA = {"rotulo": "marcado", "numero": "marcado", "hueco": "corte", "compartido": "corte",
             "exterior": "corte"}
ORDEN_TIPO = ("rotulo", "numero", "hueco", "compartido", "exterior")
HUECO_ROTULO = 1.5       # mm entre el bloque de una prueba de kerf y su rótulo
HUECO_BLOQUE = 5.0       # mm libres alrededor de cada bloque (además de la separación): así
                         # está claro de qué bloque es cada rótulo
HUECO_CASTILLO = 80.0    # mm entre el castillo y los elementos sueltos de la escena
HUECO_ELEMENTOS = 30.0   # mm entre elementos sueltos
TOL = 1e-6


# --- pedido y despieces -----------------------------------------------------------

def leer_pedido_args(op):
    """Pedido de la línea de órdenes y del fichero --pedido. Las opciones del corte que
    lleve el fichero (comun.OPCIONES_PEDIDO) se ponen en `op` si no se han dado en la
    línea de órdenes; sin --nombre, la carpeta se llama como el fichero."""
    pedido = comun.leer_pedido(op.elementos)
    if op.pedido:
        opciones = {}
        with open(op.pedido, encoding="utf-8") as f:
            pedido = comun.leer_pedido([f"{e} {n}" for e, n in pedido] + f.read().splitlines(), opciones)
        for clave, texto in opciones.items():
            if getattr(op, clave) is not None:
                continue            # la línea de órdenes manda
            if clave in ("margen", "separacion"):
                try:
                    texto = float(texto)
                except ValueError:
                    raise SystemExit(f"{op.pedido}: {clave} {texto}: tiene que ser un número (mm)")
            setattr(op, clave, texto)
        if op.nombre is None and not op.elementos:
            op.nombre = os.path.splitext(os.path.basename(op.pedido))[0]
    if not pedido:
        raise SystemExit("pedido vacío: di qué elementos cortar (p. ej. castillo silla=2)")
    return pedido


def nombre_pedido(pedido):
    return "-".join(e if n == 1 else f"{e}{n}" for e, n in pedido)


def asegurar_despieces(elementos, actualizar):
    """Rehace el despiece de los elementos cuyo corte no está al día (el modelo ha cambiado):
    entero, instrucciones incluidas. Si solo están viejas las instrucciones (han cambiado sus
    scripts), no las rehace: se avisa al copiarlas."""
    import despiece
    viejos = {e: despiece.desfasados(e, despiece.PASOS_CORTE) for e in elementos}
    viejos = {e: p for e, p in viejos.items() if p}
    if not viejos:
        return
    if not actualizar:
        raise SystemExit("despiece pendiente de " + "; ".join(f"{e} ({', '.join(p)})" for e, p in viejos.items())
                         + f". Hazlo con: python3 scripts/despiece.py {' '.join(viejos)}")
    print(f"Despiece pendiente de {', '.join(viejos)}: se rehace.", flush=True)
    despiece.actualizar(list(viejos))


def copiar_instrucciones(pedido, despieces, destino, avisos, obligatorio=False):
    """Copia a `destino` el PDF de instrucciones de cada elemento del pedido (no se generan
    aquí: son parte del despiece). Devuelve [{elemento, archivo, paginas}]."""
    import despiece
    os.makedirs(destino, exist_ok=True)
    for f in os.listdir(destino):
        if f.startswith("instrucciones-") and f.endswith(".pdf"):
            os.remove(os.path.join(destino, f))
    copiados = []
    for elemento, _ in pedido:
        pdf = despiece.pdf_instrucciones(elemento)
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


def cargar_despiece(elemento):
    d = comun.dir_elemento(elemento)
    man = comun.leer_json(os.path.join(d, "manifest.json"))
    datos = comun.leer_json(os.path.join(d, "unidades.json"))
    man["unidades"], man["planes"] = datos["unidades"], datos["planes"]
    import grabado
    man["trazos"] = grabado.leer_trazos(os.path.join(d, "grabado", "trazos.json"),
                                        os.path.relpath(d, comun.OUT_RAIZ) + os.sep)
    return man


LIMITES = {"kerf": comun.KERF_MAX, "juego": comun.JUEGO_MAX}
ROTULO = {"kerf": "K", "juego": "J"}


def leer_valores(texto, que):
    """Valores de --kerf o --juego («0.12» o «0,0.05,0.1»), sin repetir."""
    try:
        valores = [float(v) for v in texto.replace(";", ",").split(",") if v.strip()]
    except ValueError:
        valores = []
    if not valores or any(not 0 <= v <= LIMITES[que] for v in valores):
        raise SystemExit(f"--{que} {texto}: {que} en mm entre 0 y {LIMITES[que]:g}, con punto decimal y "
                         f"separados por comas (p. ej. 0.1 o 0,0.05,0.1)")
    return list(dict.fromkeys(valores))


def pruebas_pedidas(op):
    """{que: valores} de --kerf y --juego, y el que varía si es una prueba (o None)."""
    pedidos = {que: leer_valores(getattr(op, que), que) for que in ("kerf", "juego") if getattr(op, que)}
    varian = [que for que, v in pedidos.items() if len(v) > 1]
    if len(varian) > 1:
        raise SystemExit("prueba con varios kerf y varios juegos a la vez: varía uno solo")
    return pedidos, (varian[0] if varian else None)


def parametros(despieces, op, avisos):
    """Parámetros del corte: los del diseño (VarSet Laser, del despiece) y los de la
    cortadora y el tablero (laser.ini), con lo que se pida en la línea de órdenes."""
    primero = despieces[next(iter(despieces))]
    p = dict(primero["parametros"])
    for e, man in despieces.items():
        for k in ("Holgura", "AlturaTexto"):
            if abs(man["parametros"][k] - p[k]) > 1e-9:
                avisos.append(f"{e}: {k} = {man['parametros'][k]:g} distinto de {p[k]:g} "
                              f"(rehaz su despiece: python3 scripts/despiece.py {e})")
    p.update(comun.leer_laser())
    if op.corte_comun:
        try:
            p["CorteComun"] = comun.leer_corte_comun(op.corte_comun, p["CorteComun"], list(despieces))
        except ValueError as e:
            raise SystemExit(f"--corte-comun {op.corte_comun}: {e}")
    pedidos, varia = pruebas_pedidas(op)
    for que, valores in pedidos.items():
        clave = que.capitalize()
        if que == varia:
            p["Pruebas"] = {"parametro": que, "valores": valores}
        else:
            p[clave], p[clave + "Grosor"] = valores[0], {}
    if op.hoja:
        try:
            a, b = (float(v) for v in op.hoja.lower().replace("×", "x").split("x"))
        except ValueError:
            raise SystemExit(f"--hoja {op.hoja}: usa ANCHOxALTO en mm, p. ej. 900x600")
        p["AnchoHoja"], p["AltoHoja"] = a, b
    if op.margen is not None:
        p["MargenHoja"] = op.margen
    if op.separacion is not None:
        p["SeparacionPiezas"] = op.separacion
    if p["SeparacionPiezas"] < comun.SEPARACION_MINIMA:
        avisos.append(f"SeparacionPiezas = {p['SeparacionPiezas']:g} mm; se usa el mínimo de "
                      f"{comun.SEPARACION_MINIMA:g} mm")
        p["SeparacionPiezas"] = comun.SEPARACION_MINIMA
    return p


# --- piezas e instancias ------------------------------------------------------------

def corte_por_copia(pedido, p):
    """(pedido del corte, corte(elemento, copia, grosor) → (kerf, juego)). En una prueba el
    pedido se repite con cada valor: las copias 1…n llevan el primero, n+1…2n el segundo…"""
    pruebas = p.get("Pruebas")
    if not pruebas:
        return pedido, lambda e, c, g: (comun.kerf_de(p, g), comun.juego_de(p, g))
    cuantos, valores = dict(pedido), pruebas["valores"]

    def corte(e, c, g):
        v = valores[(c - 1) // cuantos[e]]
        return (v, comun.juego_de(p, g)) if pruebas["parametro"] == "kerf" else (comun.kerf_de(p, g), v)
    return [(e, n * len(valores)) for e, n in pedido], corte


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
                nuevo.pop("montaje", None)      # el montaje de la escena lo calcula secuencia_montaje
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
            lazos = kerf.desplazar(tr["puntos"], d)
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
        usar = []

        def poner(uid):
            u = por_id[uid]
            x0, y0, x1, y1 = u["caja"]
            if u["comun"] and not nesting.cabe({"w": x1 - x0, "h": y1 - y0}, p):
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
        for copia in range(1, n + 1):
            for u in usar:
                k, j = corte(elemento, copia, u["grosor"])
                desp = comun.desplazamiento(k, j)
                if (elemento, u["id"], desp) not in compensadas:
                    compensadas[(elemento, u["id"], desp)] = compensar(u, desp, avisos, elemento)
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

def tableros(unidades, piezas, p, dir_svg, titulo):
    """Nesting por grosor y SVG de cada tablero. Anota `hoja` en cada pieza. Devuelve las hojas."""
    por_id = {pz["id"]: pz for pz in piezas}
    hojas = []
    for grosor in sorted({u["grosor"] for u in unidades}):
        grupo = [u for u in unidades if u["grosor"] == grosor]
        n_hojas = nesting.anidar(grupo, p)
        for h in range(n_hojas):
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
            hojas.append({"archivo": nombre, "grosor": grosor, "indice": len(hojas), "piezas": ids_hoja,
                          "trayectorias": len(lista), "longitud_corte": corte, "longitud_marcado": marcado,
                          "ocupacion": sum(u["w"] * u["h"] for u in grupo if u["hoja"] == h)
                          / ((p["AnchoHoja"] - 2 * m) * (p["AltoHoja"] - 2 * m))})
            print(f"{nombre}: {len(ids_hoja)} piezas, {len(lista)} trayectorias, "
                  f"{corte / 1000:.2f} m de corte", flush=True)
    return hojas


def comprobar(piezas, hojas, unidades, p):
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
                     despieces, grupos):
    por_id = {pz["id"]: pz for pz in piezas}
    pruebas = p.get("Pruebas")
    que = pruebas["parametro"] if pruebas else None
    fijo = comun.texto_kerf(p, [x for x in ("kerf", "juego") if x != que])
    lineas = [f"Pedido: {', '.join(f'{n} × {e}' for e, n in pedido)}"
              + (f", una vez con cada {que} de prueba: {', '.join(f'{v:g}' for v in pruebas['valores'])} mm "
                 f"(cada copia va junta, con el valor grabado debajo: {ROTULO[que]}{pruebas['valores'][0]:g}…)"
                 if pruebas else ""),
              f"Tablero: {p['AnchoHoja']:g} × {p['AltoHoja']:g} mm, margen {p['MargenHoja']:g} mm, "
              f"separación {p['SeparacionPiezas']:g} mm, {fijo}",
              f"SVG en {carpeta}",
              "Instrucciones de montaje: " + (", ".join(f"instrucciones/{i['archivo']}" for i in instrucciones)
                                              or "ninguna (ver avisos)"), ""]
    for grosor in sorted({h["grosor"] for h in hojas}):
        n = sum(1 for h in hojas if h["grosor"] == grosor)
        lineas.append(f"Madera de {grosor:g} mm: {n} {'tablero' if n == 1 else 'tableros'}")
    lineas.append("")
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
        lineas.append(f"{h['archivo']}" + (f" (+ {h['cara_b']}, primera pasada boca abajo)" if h.get("cara_b") else "")
                      + f": {len(h['piezas'])} piezas, {h['longitud_corte'] / 1000:.1f} m de corte, "
                      f"{100 * h['ocupacion']:.0f} % ocupado")
        cuenta = {}
        for gid in h["piezas"]:
            pz = por_id[gid]
            clave = (comun.clave_numero(pz["numero"]), pz["numero"], pz["label"], pz["elemento"],
                     pz[que] if pruebas else None)
            cuenta[clave] = cuenta.get(clave, 0) + 1
        for (_, num, label, elemento, valor), k in sorted(cuenta.items()):
            lineas.append(f"    {num:>5}  {label} ({elemento})" + (f" {ROTULO[que]}{valor:g}" if pruebas else "")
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


def componer(pedido, despieces, piezas, ids, hojas, unidades, p, avisos, resumen_grabado, instrucciones):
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
        etiqueta = comun.ELEMENTOS[elemento]["titulo"].lower()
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
        "instrucciones": instrucciones,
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

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("elementos", nargs="*", help="elemento[=cantidad] … (p. ej. castillo silla=2)")
    ap.add_argument("--pedido", help="fichero con una línea «elemento cantidad» por elemento (y opciones "
                                     "del corte: «juego 0, 0.05», «hoja 300x200»…)")
    ap.add_argument("--hoja", help="tamaño del tablero ANCHOxALTO en mm (por defecto el de laser.ini)")
    ap.add_argument("--margen", type=float, help="margen libre en el borde del tablero (mm)")
    ap.add_argument("--separacion", type=float, help=f"separación entre piezas (mm, mínimo {comun.SEPARACION_MINIMA:g})")
    ap.add_argument("--kerf", help="kerf en mm para este corte (por defecto el de laser.ini); con varios "
                                   "separados por comas (0.10,0.15,0.20) es una prueba: el pedido se repite "
                                   "con cada uno y cada copia lleva su kerf grabado")
    ap.add_argument("--juego", help="juego de las juntas en mm para este corte (por defecto el de laser.ini); "
                                    "con varios (0,0.05,0.1) es una prueba de encaje, como --kerf")
    ap.add_argument("--corte-comun", dest="corte_comun",
                    help="bordes de corte compartidos en este corte: racimos, parejas o no (todos los "
                         "elementos del pedido) o elemento=modo,… (por defecto, [corte_comun] de laser.ini)")
    ap.add_argument("--nombre", help="carpeta de salida dentro de out/corte/ (por defecto, el pedido o el "
                                     "nombre de su fichero)")
    ap.add_argument("--salida", help="carpeta de salida (en lugar de out/corte/<nombre>)")
    ap.add_argument("--sin-actualizar", action="store_true",
                    help="no rehace los despieces pendientes: falla si alguno no está al día")
    ap.add_argument("--documentacion", action="store_true", help=argparse.SUPPRESS)
    op = ap.parse_args()
    inicio = time.time()
    try:
        pedido = leer_pedido_args(op)
    except ValueError as e:
        ap.error(str(e))
    pedidos, varia = pruebas_pedidas(op)
    if op.documentacion and varia:
        ap.error(f"--{varia} con varios valores es una prueba de corte: no vale con --documentacion")
    if op.documentacion:
        salida = comun.OUT_RAIZ
    else:
        sufijo = "".join(f"-{que}" + "-".join(f"{v:g}" for v in valores) for que, valores in pedidos.items())
        salida = op.salida or os.path.join(comun.DIR_CORTES, op.nombre or nombre_pedido(pedido) + sufijo)
    dir_svg, dir_vec = os.path.join(salida, "svg"), os.path.join(salida, "svg_vectorial")
    print(f"Pedido: {', '.join(f'{n} × {e}' for e, n in pedido)}"
          + "".join(f", con cada {que} de prueba: {', '.join(f'{v:g}' for v in valores)} mm" if que == varia
                    else f", {que} {valores[0]:g} mm" for que, valores in pedidos.items()), flush=True)

    asegurar_despieces([e for e, _ in pedido], not op.sin_actualizar)
    despieces = {e: cargar_despiece(e) for e, _ in pedido}
    avisos = []
    p = parametros(despieces, op, avisos)
    pedido_corte, corte = corte_por_copia(pedido, p)
    piezas, ids = instancias(pedido_corte, despieces, corte)
    grupos = {}
    unidades = unidades_pedido(pedido_corte, despieces, ids, p, avisos, corte, grupos)
    if varia:
        unidades = [bloque(us, p, f"{ROTULO[varia]}{us[0][varia]:g}", f"{e} {c} ({g:g} mm, {varia} {us[0][varia]:g})")
                    for (e, c, g), us in bloques_pruebas(unidades)]

    grandes = sorted({(u["nombre"].rsplit(" (", 1)[0], u["elemento"], round(u["w"], 1), round(u["h"], 1))
                      for u in unidades if not nesting.cabe(u, p)})
    if grandes:
        raise SystemExit(f"✗ No caben en el tablero útil de {p['AnchoHoja']:g} × {p['AltoHoja']:g} mm "
                         f"(margen {p['MargenHoja']:g} mm):\n  "
                         + "\n  ".join(f"{n} ({e}): {w:g} × {h:g} mm" for n, e, w, h in grandes)
                         + "\nUsa un tablero más grande (--hoja ANCHOxALTO).")
    for d in (dir_svg, dir_vec):
        os.makedirs(d, exist_ok=True)
        for f in os.listdir(d):
            if f.endswith(".svg"):
                os.remove(os.path.join(d, f))
    titulo = "Castillo Playmobil" + ("" if op.documentacion else f" - {nombre_pedido(pedido)}")
    hojas = tableros(unidades, piezas, p, dir_svg, titulo)
    errores = comprobar(piezas, hojas, unidades, p)
    if errores:
        raise SystemExit("✗ El corte no es correcto:\n  " + "\n  ".join(errores))

    import grabado
    trazos = {}
    for man in despieces.values():
        trazos.update(man["trazos"])
    resumen_grabado = grabado.capas_hojas(hojas, piezas, p, dir_svg, dir_vec, trazos, avisos)

    comprados = comprados_pedido(pedido_corte, despieces)
    if op.documentacion:
        instrucciones = copiar_instrucciones(pedido, despieces, comun.DIR_PDF, avisos, obligatorio=True)
        componer(pedido, despieces, piezas, ids, hojas, unidades, p, avisos, resumen_grabado, instrucciones)
    else:
        instrucciones = copiar_instrucciones(pedido, despieces, os.path.join(salida, "instrucciones"), avisos)
        comun.escribir_json(os.path.join(salida, "corte.json"), {
            "pedido": [{"elemento": e, "cantidad": n} for e, n in pedido], "parametros": p, "hojas": hojas,
            "piezas": [{k: pz.get(k) for k in ("id", "elemento", "copia", "pieza", "numero", "nombre", "label",
                                               "grosor", "kerf", "juego", "hoja")} for pz in piezas],
            "corte_comun": grupos, "comprados": comprados, "instrucciones": instrucciones, "avisos": avisos})
        escribir_resumen(os.path.join(salida, "resumen.txt"), pedido, p, hojas, piezas, comprados, avisos,
                         os.path.relpath(dir_svg, comun.RAIZ), instrucciones, despieces, grupos)
    por_grosor = {}
    for h in hojas:
        por_grosor[h["grosor"]] = por_grosor.get(h["grosor"], 0) + 1
    print(f"✓ {len(piezas)} piezas en {len(hojas)} tableros ("
          + ", ".join(f"{n} de {g:g} mm" for g, n in sorted(por_grosor.items()))
          + f") en {time.time() - inicio:.0f} s → {os.path.relpath(salida, comun.RAIZ)}/", flush=True)
    for a in avisos:
        print("AVISO:", a)
    return 0


if __name__ == "__main__":
    sys.exit(main())
