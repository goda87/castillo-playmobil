"""Paso 3: orden de montaje y dirección de inserción de cada pieza.

Se planifica "desmontando" el castillo de arriba abajo (por la cota
inferior de cada pieza): en cada nivel se retira antes la pieza que pueda
salir en línea recta (±X, ±Y, ±Z) sin atravesar las que quedan. El montaje
es el orden inverso, de abajo arriba: cada pieza entra en línea recta por
su dirección de inserción.

Si todas las piezas tienen PasoMontaje > 0 en el modelo, se respeta ese
orden y solo se calculan las direcciones.

Colisiones: cada pieza (prisma) se muestrea en una rejilla global de
RESOLUCION mm. Para cada eje y cada celda del plano perpendicular se
guarda el mínimo y el máximo que ocupa la pieza; una pieza P que se
desplaza hacia +eje choca con Q si en alguna celda común Q está por
delante del punto más atrasado de P. Las piezas que se tocan no comparten
centros de celda (la rejilla está desplazada), así que el contacto no
cuenta como choque.

Si no existe ningún movimiento recto libre (p. ej. un suelo con lengüetas
hacia dos paredes opuestas), la pieza se marca como `forzada`: en la
realidad se monta inclinándola o abriendo ligeramente las paredes.

Uso: freecadcmd scripts/secuencia_montaje.py
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import numpy as np  # noqa: E402
from matplotlib.path import Path  # noqa: E402

import comun  # noqa: E402
import exportar_svg  # noqa: E402
import fc_comun  # noqa: E402

RESOLUCION = 0.5
DESFASE = 0.0123
DIRECCIONES = {"+z": (2, 1), "+x": (0, 1), "-x": (0, -1), "+y": (1, 1), "-y": (1, -1), "-z": (2, -1)}
MAX_POR_PASO = 12


def indices(lo, hi):
    """Índices de rejilla cuyos centros caen en [lo, hi]."""
    k0 = int(np.ceil((lo - DESFASE) / RESOLUCION - 0.5))
    k1 = int(np.floor((hi - DESFASE) / RESOLUCION - 0.5))
    return k0, k1


def centro(k):
    return (k + 0.5) * RESOLUCION + DESFASE


class Ocupacion:
    """Muestreo de una pieza: por eje, rangos min/max en cada celda."""

    def __init__(self, pieza, cara_local):
        pl = fc_comun.placement_de_lista(pieza["colocacion"])
        rot = pl.Rotation
        ejes = []
        for v in (rot.multVec(fc_comun.V(1, 0, 0)), rot.multVec(fc_comun.V(0, 1, 0)),
                  rot.multVec(fc_comun.V(0, 0, 1))):
            comp = [v.x, v.y, v.z]
            i = int(np.argmax(np.abs(comp)))
            if abs(abs(comp[i]) - 1) > 1e-6:
                raise RuntimeError(f"{pieza['nombre']}: placa no alineada con los ejes")
            ejes.append((i, 1 if comp[i] > 0 else -1))
        self.ejes = ejes  # eje global de x, y, z locales
        self.pl_inv = pl.inverse()
        ext, huecos = exportar_svg.poligonos(cara_local)
        self.ext = Path(np.array(ext))
        self.huecos = [Path(np.array(h)) for h in huecos]
        bb = fc_comun.a_global(cara_local.extrude(fc_comun.V(0, 0, pieza["grosor"])), pl).BoundBox
        self.bb = [(bb.XMin, bb.XMax), (bb.YMin, bb.YMax), (bb.ZMin, bb.ZMax)]
        self.rangos = {}
        self._muestrear()

    def _muestrear(self):
        # Puntos de rejilla global dentro de la caja de la pieza.
        ks = [indices(*self.bb[a]) for a in range(3)]
        coords = [centro(np.arange(k0, k1 + 1)) for k0, k1 in ks]
        eje_n = self.ejes[2][0]
        planos = [a for a in range(3) if a != eje_n]
        # Rejilla 2D en el plano de la placa (dos ejes globales).
        ga, gb = np.meshgrid(coords[planos[0]], coords[planos[1]], indexing="ij")
        pts = np.zeros((ga.size, 3))
        pts[:, planos[0]] = ga.ravel()
        pts[:, planos[1]] = gb.ravel()
        pts[:, eje_n] = (self.bb[eje_n][0] + self.bb[eje_n][1]) / 2
        m = self.pl_inv.toMatrix()
        mat = np.array([[m.A11, m.A12, m.A13, m.A14], [m.A21, m.A22, m.A23, m.A24],
                        [m.A31, m.A32, m.A33, m.A34]])
        loc = pts @ mat[:, :3].T + mat[:, 3]
        dentro = self.ext.contains_points(loc[:, :2])
        for h in self.huecos:
            dentro &= ~h.contains_points(loc[:, :2])
        mascara = dentro.reshape(ga.shape)
        kn0, kn1 = ks[eje_n]
        n_vals = centro(np.arange(kn0, kn1 + 1))
        if n_vals.size == 0:
            raise RuntimeError("placa más fina que la rejilla")
        for eje in range(3):
            if eje == eje_n:
                # celdas = plano de la placa; rango = grosor
                self.rangos[eje] = (ks[planos[0]][0], ks[planos[1]][0],
                                    np.where(mascara, n_vals[0], np.inf),
                                    np.where(mascara, n_vals[-1], -np.inf))
            else:
                # celdas = (el otro eje del plano, eje normal)
                a_eje = planos.index(eje)
                otro = planos[1 - a_eje]
                vals = coords[eje]
                masc = mascara if a_eje == 0 else mascara.T  # [eje, otro]
                hay = masc.any(axis=0)
                primero = np.where(hay, vals[np.argmax(masc, axis=0)], np.inf)
                ultimo = np.where(hay, vals[masc.shape[0] - 1 - np.argmax(masc[::-1], axis=0)], -np.inf)
                mn = np.repeat(primero[:, None], n_vals.size, axis=1)
                mx = np.repeat(ultimo[:, None], n_vals.size, axis=1)
                ejes_celda = sorted([otro, eje_n])
                if ejes_celda[0] != otro:
                    mn, mx = mn.T, mx.T
                self.rangos[eje] = (ks[ejes_celda[0]][0], ks[ejes_celda[1]][0], mn, mx)


def bloquea(p, q, eje, signo):
    """¿Choca P con Q al desplazarse indefinidamente hacia signo·eje?"""
    i0p, j0p, mnp, mxp = p.rangos[eje]
    i0q, j0q, mnq, mxq = q.rangos[eje]
    i0, j0 = max(i0p, i0q), max(j0p, j0q)
    i1 = min(i0p + mnp.shape[0], i0q + mnq.shape[0])
    j1 = min(j0p + mnp.shape[1], j0q + mnq.shape[1])
    if i1 <= i0 or j1 <= j0:
        return False
    sp = (slice(i0 - i0p, i1 - i0p), slice(j0 - j0p, j1 - j0p))
    sq = (slice(i0 - i0q, i1 - i0q), slice(j0 - j0q, j1 - j0q))
    if signo > 0:
        return bool(np.any(mxq[sq] > mnp[sp]))
    return bool(np.any(mnq[sq] < mxp[sp]))


def solapan_proyeccion(p, q, eje):
    """Descarte rápido: cajas que no se solapan en el plano perpendicular."""
    otros = [a for a in range(3) if a != eje]
    return all(p.bb[a][0] < q.bb[a][1] and q.bb[a][0] < p.bb[a][1] for a in otros)


def main():
    man = comun.leer_manifiesto()
    formas = fc_comun.cargar_piezas_locales(man)
    piezas = man["piezas"]
    ids = [p["id"] for p in piezas]
    por_id = {p["id"]: p for p in piezas}
    occ = {p["id"]: Ocupacion(p, exportar_svg.cara_perfil(formas[p["id"]], p["grosor"]))
           for p in piezas}

    # Bloqueadores estáticos por pieza y dirección.
    bloqueos = {}
    for pid in ids:
        for nombre, (eje, signo) in DIRECCIONES.items():
            b = set()
            for qid in ids:
                if qid == pid or not solapan_proyeccion(occ[pid], occ[qid], eje):
                    continue
                if bloquea(occ[pid], occ[qid], eje, signo):
                    b.add(qid)
            bloqueos[pid, nombre] = b

    centro_c = man["castillo"]["centro"]
    bb_c = man["castillo"]["bbox"]

    def preferencia(pid, nombre):
        eje, signo = DIRECCIONES[nombre]
        if nombre == "+z":
            return 0
        if nombre == "-z":
            return 3
        c = (occ[pid].bb[eje][0] + occ[pid].bb[eje][1]) / 2
        return 1 if (c - centro_c[eje]) * signo > 0 else 2

    def mejor_direccion(pid, presentes):
        libres = [n for n in DIRECCIONES if not (bloqueos[pid, n] & presentes)]
        if libres:
            return min(libres, key=lambda n: preferencia(pid, n)), set()
        n = min(DIRECCIONES, key=lambda n: (len(bloqueos[pid, n] & presentes), preferencia(pid, n)))
        return n, bloqueos[pid, n] & presentes

    explicito = all(p["paso_modelo"] > 0 for p in piezas)
    if explicito:
        orden = sorted(ids, key=lambda i: (por_id[i]["paso_modelo"], por_id[i]["numero"]))
        movimientos = []
        for k, pid in enumerate(orden):
            presentes = set(orden[:k])
            d, choques = mejor_direccion(pid, presentes)
            movimientos.append((pid, d, choques))
    else:
        restantes = set(ids)
        retiradas = []
        while restantes:
            candidatos = []
            for pid in restantes:
                d, choques = mejor_direccion(pid, restantes - {pid})
                o = occ[pid]
                # Se retira primero lo más alto (por su cota inferior): el
                # montaje resultante va de abajo arriba, como se construye.
                # (a igual cota inferior, lo que acaba más abajo va antes:
                # la base antes que las paredes que se apoyan en ella)
                candidatos.append(((-round(o.bb[2][0] / 10), -round(o.bb[2][1] / 100),
                                    len(choques), por_id[pid]["objeto"],
                                    por_id[pid]["numero"]), pid, d, choques))
            _, pid, d, choques = min(candidatos)
            retiradas.append((pid, d, choques))
            restantes.remove(pid)
        movimientos = list(reversed(retiradas))

    # Pasos: piezas consecutivas del mismo objeto y dirección.
    pasos = []
    for pid, d, choques in movimientos:
        p = por_id[pid]
        ultimo = pasos[-1] if pasos else None
        if (ultimo and ultimo["objeto"] == p["objeto"] and ultimo["direccion"] == d
                and len(ultimo["piezas"]) < MAX_POR_PASO):
            ultimo["piezas"].append(pid)
        else:
            pasos.append({"numero": len(pasos) + 1, "objeto": p["objeto"], "titulo": p["label"],
                          "direccion": d, "piezas": [pid]})
        eje, signo = DIRECCIONES[d]
        o = occ[pid]
        # distancia hasta salir de la caja del castillo (+ 40 mm)
        if signo > 0:
            dist = bb_c[3 + eje] - o.bb[eje][0] + 40
        else:
            dist = o.bb[eje][1] - bb_c[eje] + 40
        vec = [0.0, 0.0, 0.0]
        vec[eje] = float(signo)
        p["montaje"] = {
            "paso": pasos[-1]["numero"], "direccion": d, "vector_salida": vec,
            "distancia": float(dist), "forzada": bool(choques),
            "choques": sorted(choques),
        }
    for paso in pasos:
        notas = []
        pz = [por_id[i] for i in paso["piezas"]]
        if any(p["montaje"]["forzada"] for p in pz):
            notas.append("Encaje con holgura: inclina la pieza o separa ligeramente "
                         "las piezas vecinas para meter las lengüetas.")
        if any(p["desmontable"] for p in pz):
            notas.append("Pieza desmontable: no se pega.")
        notas += [p["nota"] for p in pz if p["nota"]]
        paso["notas"] = notas

    man["montaje"] = {"explicito": explicito, "pasos": pasos, "resolucion": RESOLUCION}
    comun.escribir_manifiesto(man)
    forzadas = [por_id[i]["nombre"] for i in ids if por_id[i]["montaje"]["forzada"]]
    print(f"{len(pasos)} pasos de montaje ({'orden del modelo' if explicito else 'orden automático'}), "
          f"{len(forzadas)} piezas sin trayectoria recta libre.")
    for n in forzadas:
        print("AVISO: montaje forzado:", n)


if fc_comun.es_script_principal(__file__):
    fc_comun.ejecutar(main)
