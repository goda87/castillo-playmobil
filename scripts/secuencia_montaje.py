"""Paso `montaje` del despiece de cada elemento: secuencia de montaje, subconjuntos y
trayectorias (las usan sus instrucciones y su vídeo).

Planifica el montaje (planificador.py) sobre la geometría final, con sus
juntas, y vuelve a comprobar cada movimiento con la geometría exacta
(perfiles.py). Si alguna pieza no se puede montar el paso falla: juntas.py
ya ha dejado a tope las uniones necesarias para que sea posible.

Escribe en el manifiesto del elemento (out/elementos/<elemento>/manifest.json), en "montaje":
  movimientos   en orden de montaje. Cada uno mueve una pieza, o un
                subconjunto ya montado, dentro de su contexto (el castillo o
                el subconjunto que se está montando aparte). `vectores` son
                los tramos rectos (mm) que lo sacan desde su posición
                montada; se monta recorriéndolos al revés.
  pasos         agrupación para las instrucciones: piezas del mismo objeto
                que entran igual, seguidas.
  subconjuntos  piezas, contexto donde se colocan y `desplazamiento`: dónde
                se montan aparte (sobre la mesa, a la derecha del castillo)
                respecto de su posición final.
  zona          espacio que ocupa cada contexto con sus movimientos y altura
                segura para los vuelos de la animación.
y en cada pieza "montaje" (paso, movimiento, contexto, trayectoria).

Uso (lo lanza despiece.py): CASTILLO_ELEMENTO=silla CASTILLO_OUT=out/elementos/silla freecadcmd scripts/secuencia_montaje.py
"""

import os
import string
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import numpy as np  # noqa: E402

import comun  # noqa: E402
import fc_comun  # noqa: E402
import perfiles  # noqa: E402
import planificador  # noqa: E402

MAX_POR_PASO = 12
HUECO_ZONAS = 150.0     # mm entre el castillo y las zonas de montaje aparte
MARGEN_VUELO = 60.0     # mm por encima de todo lo que hay en la mesa


def tray_json(tr):
    return {"tramos": [[d, float(largo)] for d, largo in tr[0]], "salida": tr[1]}


def caja_union(cajas):
    return [min(c[0] for c in cajas), min(c[1] for c in cajas), min(c[2] for c in cajas),
            max(c[3] for c in cajas), max(c[4] for c in cajas), max(c[5] for c in cajas)]


def caja_ids(perf, ids, desp=(0, 0, 0)):
    return caja_union([[perf[i].bb[0][0] + desp[0], perf[i].bb[1][0] + desp[1], perf[i].bb[2][0] + desp[2],
                        perf[i].bb[0][1] + desp[0], perf[i].bb[1][1] + desp[1], perf[i].bb[2][1] + desp[2]]
                       for i in ids])


class Secuencia:
    def __init__(self, pl, perf):
        self.pl, self.perf = pl, perf
        self.movimientos = []
        self.subconjuntos = {}

    def expandir(self, plan, contexto, ids_contexto):
        caja = self.pl.caja_mm(ids_contexto)
        for item in reversed(plan):
            if item["tipo"] == "pieza":
                ids = [item["id"]]
                mov = {"tipo": "pieza"}
            else:
                ids = list(item["ids"])
                sid = string.ascii_uppercase[len(self.subconjuntos)]
                self.subconjuntos[sid] = {"id": sid, "piezas": ids, "contexto": contexto}
                self.expandir(item["plan"], sid, ids)
                mov = {"tipo": "subconjunto", "subconjunto": sid}
            mov.update({
                "indice": len(self.movimientos), "ids": ids, "contexto": contexto,
                "tray": tray_json(item["tray"]),
                "vectores": [[float(c) for c in v]
                             for v in self.pl.vectores(tuple(ids), item["tray"], caja)],
            })
            self.movimientos.append(mov)


def comprobar(movimientos, perf, nombres):
    """Repite la comprobación exacta de cada movimiento en su contexto."""
    presentes = {}
    errores = []
    for m in comun.progreso(movimientos, "Comprobando cada movimiento"):
        ctx = presentes.setdefault(m["contexto"], set())
        choques = perfiles.choques_trayectoria(perf, m["ids"], m["vectores"], ctx)
        if choques:
            errores.append(f"movimiento {m['indice']} ({', '.join(nombres[i] for i in m['ids'])}) "
                           f"choca con {', '.join(sorted(nombres[i] for i in choques))}")
        ctx.update(m["ids"])
    return errores


def region(perf, movimientos, ids_contexto, contexto):
    """Caja del contexto más todo lo que recorren sus movimientos."""
    cajas = [caja_ids(perf, ids_contexto)]
    for m in movimientos:
        if m["contexto"] != contexto:
            continue
        desp = np.zeros(3)
        cajas.append(caja_ids(perf, m["ids"]))
        for v in m["vectores"]:
            desp = desp + v
            cajas.append(caja_ids(perf, m["ids"], desp))
    return caja_union(cajas)


def agrupar_pasos(movimientos, por_id):
    pasos = []
    for m in movimientos:
        firma = (m["contexto"], m["tipo"], m.get("subconjunto"),
                 por_id[m["ids"][0]]["objeto"] if m["tipo"] == "pieza" else None,
                 tuple(map(tuple, m["tray"]["tramos"])), m["tray"]["salida"])
        ultimo = pasos[-1] if pasos else None
        if (ultimo and m["tipo"] == "pieza" and ultimo["_firma"] == firma
                and len(ultimo["movimientos"]) < MAX_POR_PASO):
            ultimo["movimientos"].append(m["indice"])
            ultimo["piezas"] += m["ids"]
            continue
        pasos.append({"_firma": firma, "numero": len(pasos) + 1, "contexto": m["contexto"],
                      "tipo": m["tipo"], "subconjunto": m.get("subconjunto"),
                      "movimientos": [m["indice"]], "piezas": list(m["ids"]),
                      "objeto": por_id[m["ids"][0]]["objeto"],
                      "titulo": (f"Subconjunto {m['subconjunto']}" if m["tipo"] == "subconjunto"
                                 else por_id[m["ids"][0]]["label"]),
                      "tray": m["tray"], "direccion": m["tray"]["salida"]})
    for p in pasos:
        del p["_firma"]
    return pasos


def eje_salida(v):
    """Vector → dirección de salida (+x, -y…) del eje dominante."""
    k = max(range(3), key=lambda i: abs(v[i]))
    return ("+" if v[k] > 0 else "-") + "xyz"[k]


def pasos_comprados(pasos, comprados, por_id):
    """Intercala los pasos de los elementos comprados (imanes, bisagras…).

    Cada elemento va en cuanto están colocadas todas sus piezas anfitrionas:
    justo después del último paso que coloca una de ellas. Los del mismo
    objeto que caen en el mismo sitio forman un paso.
    """
    paso_de = {pid: k for k, paso in enumerate(pasos) if paso["tipo"] == "pieza"
               for pid in paso["piezas"]}
    grupos = {}
    for c in comprados:
        k = max(paso_de[a] for a in c["anfitriones"])
        grupos.setdefault((k, c["objeto"]), []).append(c)
    nuevos = {}
    for (k, objeto), cs in sorted(grupos.items()):
        anfitriones = sorted({a for c in cs for a in c["anfitriones"]})
        salida = eje_salida(cs[0]["direccion"])
        nombre = {"Iman": "Imanes", "Bisagra": "Bisagras"}.get(cs[0]["tipo"], cs[0]["label"])
        lugares = sorted({por_id[a]["label"] for a in anfitriones})
        nuevos.setdefault(k, []).append({
            "contexto": pasos[k]["contexto"], "tipo": "comprado", "subconjunto": None,
            "movimientos": [], "piezas": [], "comprados": [c["id"] for c in cs],
            "anfitriones": anfitriones, "objeto": objeto,
            "titulo": f"{nombre}: {' + '.join(lugares)}",
            "articulo": cs[0]["articulo"],
            "tray": {"tramos": [], "salida": salida}, "direccion": salida,
            "notas": sorted({c["nota"] for c in cs if c["nota"]}),
        })
    resultado = []
    for k, paso in enumerate(pasos):
        resultado.append(paso)
        resultado += nuevos.get(k, [])
    for n, paso in enumerate(resultado, 1):
        paso["numero"] = n
    return resultado


def notas_pasos(pasos, movimientos, por_id, a_tope, subconjuntos):
    presentes = {}
    nombre = {pid: p["nombre"] for pid, p in por_id.items()}
    for paso in pasos:
        if paso["tipo"] == "comprado":
            continue
        ctx = presentes.setdefault(paso["contexto"], set())
        notas = []
        if paso["tipo"] == "subconjunto":
            s = subconjuntos[paso["subconjunto"]]
            notas.append(f"Coloca el subconjunto {s['id']} entero, tal como lo has montado.")
        nuevas = [] if paso["tipo"] == "subconjunto" else paso["piezas"]
        for pid in nuevas:
            tope = sorted(nombre[q] for q in ctx if frozenset((pid, q)) in a_tope)
            if tope:
                notas.append(f"{nombre[pid]} va a tope con {', '.join(tope)} (sin lengüetas): "
                             "encola esa unión.")
        if any(por_id[i]["desmontable"] for i in nuevas):
            notas.append("Pieza desmontable: no se pega.")
        notas += sorted({por_id[i]["nota"] for i in nuevas if por_id[i]["nota"]})
        paso["notas"] = notas
        for i in paso["movimientos"]:
            ctx.update(movimientos[i]["ids"])


def main():
    man = comun.leer_manifiesto()
    formas = fc_comun.cargar_piezas_locales(man)
    piezas = man["piezas"]
    por_id = {p["id"]: p for p in piezas}
    nombres = {p["id"]: p["nombre"] for p in piezas}
    perf = {p["id"]: perfiles.Perfil(fc_comun.a_global(formas[p["id"]],
                                                        fc_comun.placement_de_lista(p["colocacion"])))
            for p in comun.progreso(piezas, "Perfiles de colisión", detalle=lambda p: p["nombre"])}

    contactos, lenguetas = {}, {}
    for j in man["juntas"]:
        k = frozenset((j["A"], j["B"]))
        lenguetas[k] = lenguetas.get(k, 0) + j["lenguetas"]
    a_tope = {frozenset((j["A"], j["B"])) for j in man.get("juntas_a_tope", [])}
    for a, b in [tuple(k) for k in lenguetas] + [tuple(x) for x in man["pegadas"]] + \
            [tuple(k) for k in a_tope]:
        contactos.setdefault(a, set()).add(b)
        contactos.setdefault(b, set()).add(a)

    def verificar(ids, vectores, presentes, _pares):
        return not perfiles.choques_trayectoria(perf, ids, vectores, presentes)

    pl = planificador.Planificador({k: v.mascara() for k, v in perf.items()}, contactos, lenguetas,
                                   None, verificar, nombres,
                                   precedencias=fc_comun.precedencias(piezas))
    ids = [p["id"] for p in piezas]
    explicito = all(p["paso_modelo"] > 0 for p in piezas)
    orden = sorted(ids, key=lambda i: (por_id[i]["paso_modelo"], i)) \
        if explicito else None
    try:
        plan = pl.planificar(ids, orden)
    except planificador.Atasco as e:
        raise RuntimeError("Estas piezas no se pueden montar: "
                           + ", ".join(sorted(nombres[i] for i in e.ids)))

    sec = Secuencia(pl, perf)
    sec.expandir(plan, None, ids)
    movs, subs = sec.movimientos, sec.subconjuntos
    errores = comprobar(movs, perf, nombres)
    if errores:
        raise RuntimeError("Trayectorias de montaje con choques:\n  " + "\n  ".join(errores))

    # Dónde se monta cada subconjunto: en fila a la derecha del castillo.
    regiones = {"castillo": region(perf, movs, ids, None)}
    z_mesa = man["castillo"]["bbox"][2]
    y_centro = man["castillo"]["centro"][1]
    x = regiones["castillo"][3] + HUECO_ZONAS
    for sid, s in subs.items():
        r = region(perf, movs, s["piezas"], sid)
        c = caja_ids(perf, s["piezas"])
        d = [x - r[0], y_centro - (c[1] + c[4]) / 2, z_mesa - c[2]]
        s["desplazamiento"] = d
        s["caja"] = c
        regiones[sid] = [r[0] + d[0], r[1] + d[1], r[2] + d[2], r[3] + d[0], r[4] + d[1], r[5] + d[2]]
        x = regiones[sid][3] + HUECO_ZONAS
        s["nombre"] = f"Subconjunto {sid}"
        s["pieza_principal"] = max(s["piezas"], key=lambda i: perf[i].area)
    for m in movs:
        if m["tipo"] == "subconjunto":
            subs[m["subconjunto"]]["movimiento"] = m["indice"]

    pasos = agrupar_pasos(movs, por_id)
    notas_pasos(pasos, movs, por_id, a_tope, subs)
    comprados = man.get("comprados", [])
    pasos = pasos_comprados(pasos, comprados, por_id)
    for paso in pasos:
        for cid in paso.get("comprados", []):
            next(c for c in comprados if c["id"] == cid)["paso"] = paso["numero"]
    for paso in pasos:
        for i in paso["movimientos"]:
            movs[i]["paso"] = paso["numero"]
    for m in movs:
        if m["tipo"] == "pieza":
            pid = m["ids"][0]
            por_id[pid]["montaje"] = {"paso": m["paso"], "movimiento": m["indice"],
                                      "contexto": m["contexto"], "tray": m["tray"],
                                      "vectores": m["vectores"], "direccion": m["tray"]["salida"]}
    for s in subs.values():
        s["paso"] = movs[s["movimiento"]]["paso"]

    man["montaje"] = {
        "explicito": explicito, "resolucion": planificador.RESOLUCION,
        "movimientos": movs, "pasos": pasos, "subconjuntos": list(subs.values()),
        "zona": {"regiones": regiones, "z_mesa": z_mesa,
                 "z_seguro": max(r[5] for r in regiones.values()) + MARGEN_VUELO},
    }
    comun.escribir_manifiesto(man)
    n_tramos = {}
    for m in movs:
        k = len(m["tray"]["tramos"]) + 1
        n_tramos[k] = n_tramos.get(k, 0) + 1
    print(f"{len(pasos)} pasos ({sum(p['tipo'] == 'comprado' for p in pasos)} de elementos "
          f"comprados), {len(movs)} movimientos ({len(subs)} subconjuntos montados aparte); "
          "trayectorias: " + ", ".join(f"{n} de {k} tramo{'s' if k > 1 else ''}"
                                       for k, n in sorted(n_tramos.items())) + ".")
    for s in subs.values():
        print(f"Subconjunto {s['id']} ({len(s['piezas'])} piezas, se coloca en "
              f"{'el castillo' if s['contexto'] is None else 'el subconjunto ' + s['contexto']}): "
              + ", ".join(sorted(nombres[i] for i in s["piezas"])))
    print("Todas las trayectorias comprobadas sin choques (geometría exacta).")


if fc_comun.es_script_principal(__file__):
    fc_comun.ejecutar(main)
