"""Planificación del montaje por desmontaje (solo numpy, sin FreeCAD).

Se "desmonta" el conjunto: en cada paso se retira una pieza que pueda salir
sin chocar con las que quedan; el montaje es el orden inverso. Cada salida
es una trayectoria de hasta tres tramos rectos a lo largo de los ejes:

    ((), d)                      salida recta hasta fuera del conjunto
    (((d1, L1),), d)             recorrido corto (soltar lengüetas) y salida
    (((d1, L1), (d2, L2)), d)    p. ej. separar de la pared, bajar y salir

La salida final nunca es hacia abajo (ahí está la mesa) y ningún tramo baja
de la cota de apoyo del conjunto.

Si ninguna pieza puede salir sola se busca un subconjunto: las piezas que
bloquean a una pieza en una trayectoria, cerradas por la misma relación,
forman un bloque que sale entero; si además están unidas por juntas y el
bloque se puede montar por sí mismo (recursivamente), se monta aparte y se
coloca de una vez.

Si tampoco hay subconjunto y se dispone de la geometría de las placas sin
juntas (`ocupacion_plana`), se busca la pieza que quedaría libre quitando
menos lengüetas: aquellas cuyo bloqueo se debe solo a las juntas con sus
vecinas. Esas parejas se marcan `a_tope` (juntas.py las regenera sin
lengüetas, se pegan) y se sigue.

Precedencias: `precedencias[p]` son piezas que deben estar montadas antes
que p (p. ej. la hoja de una puerta después de su marco, del que cuelga
con bisagras que el planificador no ve). Al desmontar, una pieza no sale
mientras quede alguna que deba montarse después de ella.

Piezas sueltas: los conjuntos que no están unidos al principal (el de más
piezas) y quedan fuera de su caja, p. ej. bancos o abrevaderos, se montan al final. Los conjuntos
iguales (mismos objetos) forman una familia que se monta seguida, de modo
que las piezas iguales de todas las copias entran juntas.

Colisiones: cada placa es un prisma a lo largo de un eje (perfiles.py),
muestreado en una rejilla de vóxeles (máscara 2D del perfil × intervalo), o
una sucesión de prismas (una placa inclinada con escalones), con sus vóxeles
en 3D:
- salida infinita: exacta con el mínimo/máximo de cada columna;
- recorrido finito: distancia exacta columna a columna con los vóxeles.
La rejilla está desplazada para que las piezas que se tocan no compartan
centros de celda (el contacto no es choque). La comprobación exacta final
(perfiles.py) la hace quien llama, mediante `verificar`.
"""

import os
import re
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comun  # noqa: E402

RESOLUCION = 0.5
DESFASE = 0.0123
DIRECCIONES = {"+z": (2, 1), "-z": (2, -1), "+x": (0, 1), "-x": (0, -1),
               "+y": (1, 1), "-y": (1, -1)}
SALIDAS = ("+z", "+x", "-x", "+y", "-y")
CARRERAS = (2, 4, 6, 10, 15, 25, 40)
CARRERAS_3 = (4, 10, 25)
TRAMOS_3 = (10, 30, 80, 150)
MARGEN_CELDAS = 2          # holgura mínima al final de un recorrido corto
MARGEN_SALIDA = 30.0       # mm fuera de la caja del conjunto al terminar
MAX_GRUPOS_PROBADOS = 6
MAX_NIVEL = 3
MAX_BLOQUEADORES_TOPE = 4
INF = 10 ** 9


def vector(d, largo):
    eje, signo = DIRECCIONES[d]
    v = np.zeros(3)
    v[eje] = signo * largo
    return v


def trayectorias():
    """Todas las trayectorias candidatas, de más simple a más compleja."""
    t = [((), d) for d in SALIDAS]
    for largo in CARRERAS:
        for d1, (e1, _) in DIRECCIONES.items():
            t += [(((d1, largo),), d2) for d2 in SALIDAS if DIRECCIONES[d2][0] != e1]
    simples = len(t)
    for l1 in CARRERAS_3:
        for d1, (e1, _) in DIRECCIONES.items():
            for l2 in TRAMOS_3:
                for d2, (e2, _) in DIRECCIONES.items():
                    if e2 == e1:
                        continue
                    salidas = sorted((d for d in SALIDAS if DIRECCIONES[d][0] != e2),
                                     key=lambda d: d != d1)
                    t += [(((d1, l1), (d2, l2)), d3) for d3 in salidas]
    return t, simples


def celdas(largo):
    return int(round(largo / RESOLUCION))


def desplazamientos(tr):
    """Desplazamiento (en celdas) antes de cada tramo y al final."""
    desp = [0, 0, 0]
    antes = []
    for d, largo in tr[0]:
        antes.append(tuple(desp))
        eje, signo = DIRECCIONES[d]
        desp[eje] += signo * celdas(largo)
    return antes, tuple(desp)


class Espacio:
    """Ocupación en vóxeles de un juego de piezas y consultas de choque."""

    def __init__(self, ocupacion):
        self.occ = ocupacion
        self._dist = {}
        self._bloq = {}
        for o in self.occ.values():
            o["rangos"] = self._rangos(o)

    @staticmethod
    def _rangos(o):
        """Por eje de movimiento: celdas (2 ejes) → primera y última ocupada."""
        if "voxeles" in o:
            return Espacio._rangos_voxeles(o)
        en, (pa, pb) = o["normal"], o["planos"]
        ks, m = o["ks"], o["mascara"]
        n0, n1 = ks[en]
        nn = n1 - n0 + 1
        r = {}
        mm = m if pa < pb else m.T
        r[en] = ((min(pa, pb), max(pa, pb)), (ks[min(pa, pb)][0], ks[max(pa, pb)][0]),
                 np.where(mm, n0, INF), np.where(mm, n1, -INF))
        for a, otro, ma in ((pa, pb, m), (pb, pa, m.T)):
            hay = ma.any(axis=0)
            prim = np.where(hay, ks[a][0] + np.argmax(ma, axis=0), INF)
            ult = np.where(hay, ks[a][0] + ma.shape[0] - 1 - np.argmax(ma[::-1], axis=0), -INF)
            mn = np.repeat(prim[:, None], nn, axis=1)
            mx = np.repeat(ult[:, None], nn, axis=1)
            if otro > en:
                mn, mx = mn.T, mx.T
            ejes = (min(otro, en), max(otro, en))
            r[a] = (ejes, (ks[ejes[0]][0], ks[ejes[1]][0]), mn, mx)
        return r

    @staticmethod
    def _rangos_voxeles(o):
        ks, vox = o["ks"], o["voxeles"]
        r = {}
        for eje in range(3):
            otros = tuple(a for a in range(3) if a != eje)
            col = np.moveaxis(vox, eje, -1)          # los otros dos ejes, en orden, y eje
            hay = col.any(-1)
            prim = np.where(hay, ks[eje][0] + np.argmax(col, axis=-1), INF)
            ult = np.where(hay, ks[eje][0] + col.shape[-1] - 1 - np.argmax(col[..., ::-1], axis=-1), -INF)
            r[eje] = (otros, (ks[otros[0]][0], ks[otros[1]][0]), prim, ult)
        return r

    def caja(self, pid, desp=(0, 0, 0)):
        ks = self.occ[pid]["ks"]
        return [(ks[a][0] + desp[a], ks[a][1] + desp[a]) for a in range(3)]

    def ocupacion(self, pid, reg, desp):
        o = self.occ[pid]
        ks = self.caja(pid, desp)
        forma = [reg[a][1] - reg[a][0] + 1 for a in range(3)]
        if "voxeles" in o:
            salida = np.zeros(forma, bool)
            dentro, fuente = [], []
            for a in range(3):
                lo, hi = max(ks[a][0], reg[a][0]), min(ks[a][1], reg[a][1])
                if hi < lo:
                    return salida
                dentro.append(slice(lo - reg[a][0], hi - reg[a][0] + 1))
                fuente.append(slice(lo - ks[a][0], hi - ks[a][0] + 1))
            salida[tuple(dentro)] = o["voxeles"][tuple(fuente)]
            return salida
        en, (pa, pb) = o["normal"], o["planos"]
        n = np.zeros(forma[en], bool)
        lo, hi = max(ks[en][0], reg[en][0]), min(ks[en][1], reg[en][1])
        if hi >= lo:
            n[lo - reg[en][0]:hi - reg[en][0] + 1] = True
        m = np.zeros((forma[pa], forma[pb]), bool)
        la, ha = max(ks[pa][0], reg[pa][0]), min(ks[pa][1], reg[pa][1])
        lb, hb = max(ks[pb][0], reg[pb][0]), min(ks[pb][1], reg[pb][1])
        if ha >= la and hb >= lb:
            m[la - reg[pa][0]:ha - reg[pa][0] + 1, lb - reg[pb][0]:hb - reg[pb][0] + 1] = \
                o["mascara"][la - ks[pa][0]:ha - ks[pa][0] + 1, lb - ks[pb][0]:hb - ks[pb][0] + 1]
        forma_n, forma_m = [1, 1, 1], [1, 1, 1]
        forma_n[en] = forma[en]
        forma_m[pa], forma_m[pb] = forma[pa], forma[pb]
        return n.reshape(forma_n) & m.reshape(forma_m)

    def distancia(self, pid, qid, d, desp=(0, 0, 0)):
        """Celdas que P (desplazada) avanza hacia d antes de tocar Q (INF: nunca)."""
        clave = (pid, qid, d, desp)
        if clave in self._dist:
            return self._dist[clave]
        eje, s = DIRECCIONES[d]
        kp, kq = self.caja(pid, desp), self.caja(qid)
        reg = []
        r = None
        for a in range(3):
            if a == eje:
                if (s > 0 and kq[a][1] < kp[a][0]) or (s < 0 and kq[a][0] > kp[a][1]):
                    r = INF
                    break
                lo, hi = (kp[a][0], max(kp[a][1], kq[a][1])) if s > 0 else \
                    (min(kp[a][0], kq[a][0]), kp[a][1])
            else:
                lo, hi = max(kp[a][0], kq[a][0]), min(kp[a][1], kq[a][1])
                if hi < lo:
                    r = INF
                    break
            reg.append((lo, hi))
        if r is None:
            p = np.moveaxis(self.ocupacion(pid, reg, desp), eje, -1)
            q = np.moveaxis(self.ocupacion(qid, reg, (0, 0, 0)), eje, -1)
            if s < 0:
                p, q = p[..., ::-1], q[..., ::-1]
            cols = p.any(-1) & q.any(-1)
            if not cols.any():
                r = INF
            else:
                p, q = p[cols], q[cols]
                n = p.shape[-1]
                idx = np.where(q, np.arange(n), INF)
                sig = np.minimum.accumulate(idx[:, ::-1], axis=1)[:, ::-1]
                m = int(np.where(p, sig - np.arange(n), INF).min())
                r = INF if m >= INF // 2 else m
        self._dist[clave] = r
        return r

    def bloquea_salida(self, pid, qid, d, desp):
        """¿Choca P (desplazada) con Q al salir indefinidamente hacia d?"""
        eje, s = DIRECCIONES[d]
        kp, kq = self.caja(pid, desp), self.caja(qid)
        for a in range(3):
            if a != eje and (kp[a][1] < kq[a][0] or kq[a][1] < kp[a][0]):
                return False
        if (s > 0 and kq[eje][1] < kp[eje][0]) or (s < 0 and kq[eje][0] > kp[eje][1]):
            return False
        (e0, e1), (i0p, j0p), mnp, mxp = self.occ[pid]["rangos"][eje]
        _, (i0q, j0q), mnq, mxq = self.occ[qid]["rangos"][eje]
        i0p += desp[e0]
        j0p += desp[e1]
        i0, j0 = max(i0p, i0q), max(j0p, j0q)
        i1 = min(i0p + mnp.shape[0], i0q + mnq.shape[0])
        j1 = min(j0p + mnp.shape[1], j0q + mnq.shape[1])
        if i1 <= i0 or j1 <= j0:
            return False
        sp = (slice(i0 - i0p, i1 - i0p), slice(j0 - j0p, j1 - j0p))
        sq = (slice(i0 - i0q, i1 - i0q), slice(j0 - j0q, j1 - j0q))
        if s > 0:
            return bool(np.any(mxq[sq] > mnp[sp] + desp[eje]))
        return bool(np.any(mnq[sq] < mxp[sp] + desp[eje]))

    def bloqueada(self, pid, tr, qid):
        """¿Q impide a P recorrer la trayectoria tr?"""
        clave = (pid, tr, qid)
        if clave not in self._bloq:
            antes, final = desplazamientos(tr)
            r = False
            for (d, largo), desp in zip(tr[0], antes):
                if self.distancia(pid, qid, d, desp) - MARGEN_CELDAS < celdas(largo):
                    r = True
                    break
            if not r:
                r = self.bloquea_salida(pid, qid, tr[1], final)
            self._bloq[clave] = r
        return self._bloq[clave]


class Atasco(Exception):
    def __init__(self, ids):
        super().__init__(f"{len(ids)} piezas sin forma de montarse")
        self.ids = set(ids)


class Planificador:
    """Planifica el montaje de un conjunto de piezas.

    ocupacion: {id: {"ks", "normal", "planos", "mascara", "bb"} o {"ks", "voxeles", "bb"}}
    (perfiles.py)
    contactos: {id: set(id)} piezas unidas (juntas, a tope o pegadas)
    lenguetas: {frozenset({a, b}): nº de lengüetas} parejas con juntas
    ocupacion_plana: la misma ocupación sin juntas (activa el modo a tope)
    verificar(ids, vectores, presentes, a_tope) -> bool: comprobación exacta
    (a_tope: parejas que se comprueban con las placas sin juntas)
    """

    def __init__(self, ocupacion, contactos, lenguetas=None, ocupacion_plana=None,
                 verificar=None, nombres=None, log=None, precedencias=None):
        self.real = Espacio(ocupacion)
        self.plano = Espacio(ocupacion_plana) if ocupacion_plana else None
        self.occ = ocupacion
        self.contactos = contactos
        self.lenguetas = lenguetas or {}
        self.verificar = verificar
        self.nombres = nombres or {pid: pid for pid in ocupacion}
        self.log = log or (lambda *a: None)
        self.a_tope = {}          # frozenset({a, b}) → motivo
        self.rechazadas = set()   # (ids, tr) descartadas por la comprobación exacta
        self._ultimo = {}
        self.prioridad = {}       # id → orden de retirada (0 = antes); ver familias()
        self.dependientes = {}    # id → piezas que se montan después de ella
        for p, antes in (precedencias or {}).items():
            for q in antes:
                self.dependientes.setdefault(q, set()).add(p)
        self.trs, self.n_simples = trayectorias()

    # --- consultas ------------------------------------------------------------------

    def bloqueada(self, pid, tr, qid):
        if frozenset((pid, qid)) in self.a_tope:
            return self.plano.bloqueada(pid, tr, qid)
        return self.real.bloqueada(pid, tr, qid)

    def bloqueador(self, ids, tr, presentes):
        q = self._ultimo.get((ids, tr))
        if q is not None and q in presentes and q not in ids and \
                any(self.bloqueada(p, tr, q) for p in ids):
            return q
        for pid in ids:
            for q in presentes:
                if q not in ids and self.bloqueada(pid, tr, q):
                    self._ultimo[ids, tr] = q
                    return q
        return None

    def zmin(self, ids):
        return min(self.occ[p]["bb"][2][0] for p in ids)

    def caja_mm(self, ids):
        bbs = [self.occ[p]["bb"] for p in ids]
        return [(min(b[a][0] for b in bbs), max(b[a][1] for b in bbs)) for a in range(3)]

    def apoyo_ok(self, ids, tr, suelo):
        z = self.zmin(ids)
        dz = 0.0
        for d, largo in tr[0]:
            dz += vector(d, largo)[2]
            if z + dz < suelo - 1e-6:
                return False
        return True

    def vectores(self, ids, tr, caja_contexto):
        """Tramos en mm; el último sale hasta quedar fuera de la caja del conjunto."""
        vs = [vector(d, largo) for d, largo in tr[0]]
        desp = sum(vs, np.zeros(3))
        bb = self.caja_mm(ids)
        eje, s = DIRECCIONES[tr[1]]
        if s > 0:
            largo = caja_contexto[eje][1] - (bb[eje][0] + desp[eje]) + MARGEN_SALIDA
        else:
            largo = (bb[eje][1] + desp[eje]) - caja_contexto[eje][0] + MARGEN_SALIDA
        vs.append(vector(tr[1], max(largo, MARGEN_SALIDA)))
        return vs

    def salida(self, ids, presentes, suelo, limite=None):
        for tr in self.trs[:limite]:
            if (ids, tr) in self.rechazadas or not self.apoyo_ok(ids, tr, suelo):
                continue
            if self.bloqueador(ids, tr, presentes) is None:
                return tr
        return None

    def verifica(self, ids, tr, presentes, caja):
        if self.verificar is None:
            return True
        if self.verificar(ids, self.vectores(ids, tr, caja), presentes - set(ids),
                          set(self.a_tope)):
            return True
        self.rechazadas.add((ids, tr))
        self.log(f"  trayectoria descartada por la comprobación exacta: "
                 f"{[self.nombres[i] for i in ids]} {tr}")
        return False

    # --- planificación ------------------------------------------------------------

    def planificar(self, conjunto, orden=None, nivel=0):
        """Lista de desmontaje: {"tipo": "pieza", "id", "tray"} o
        {"tipo": "grupo", "ids", "tray", "plan"}. `orden` fija el orden de
        montaje (se desmonta al revés)."""
        rest = set(conjunto)
        suelo = self.zmin(rest)
        caja = self.caja_mm(rest)
        plan = []
        forzado = list(reversed(orden)) if orden else None
        if nivel == 0 and not orden:
            self.prioridad = self.familias(rest)
            if len(set(self.prioridad.values())) > 1:
                self.log(f"{len(set(self.prioridad.values())) - 1} familias de piezas sueltas "
                         f"se montan al final")
        pr = comun.Progreso("Desmontando el castillo", len(rest)) if nivel == 0 else None
        while rest:
            if pr:
                pr.fijar(len(conjunto) - len(rest))
            elegido = self._mejor_pieza(rest, suelo, forzado)
            if elegido is not None:
                pid, tr = elegido
                if not self.verifica((pid,), tr, rest, caja):
                    continue
                plan.append({"tipo": "pieza", "id": pid, "tray": tr})
                rest.discard(pid)
                if forzado:
                    forzado.pop(0)
                continue
            if forzado is None and nivel < MAX_NIVEL:
                g = self._grupo(rest, suelo, caja, nivel)
                if g is not None:
                    plan.append(g)
                    rest -= set(g["ids"])
                    continue
            if self._quitar_lenguetas(rest, suelo, forzado):
                continue
            raise Atasco(rest)
        if pr:
            pr.fin()
        return plan

    def libre(self, pid, rest):
        """Sin piezas pendientes que deban montarse después de pid."""
        return not (self.dependientes.get(pid, set()) & rest)

    def _mejor_pieza(self, rest, suelo, forzado):
        candidatas = [forzado[0]] if forzado else [p for p in sorted(rest) if self.libre(p, rest)]
        mejor = None
        # la primera ronda calcula las salidas de todas las piezas y tarda minutos
        for pid in comun.progreso(candidatas, f"Buscando la pieza que sale ({len(rest)} quedan)", mudo=True):
            tr = self.salida((pid,), rest, suelo)
            if tr is None:
                continue
            bb = self.occ[pid]["bb"]
            # se retira antes lo más alto: el montaje va de abajo arriba
            clave = (self.prioridad.get(pid, 0), -round(bb[2][0] / 10), -round(bb[2][1] / 100), len(tr[0]),
                     self.trs.index(tr), self.nombres[pid])
            if mejor is None or clave < mejor[0]:
                mejor = (clave, pid, tr)
        return None if mejor is None else (mejor[1], mejor[2])

    def _componente(self, ini, ids):
        vistos, pila = {ini}, [ini]
        while pila:
            x = pila.pop()
            for y in self.contactos.get(x, ()):
                if y in ids and y not in vistos:
                    vistos.add(y)
                    pila.append(y)
        return vistos

    def _conexo(self, ids):
        ids = set(ids)
        return self._componente(next(iter(ids)), ids) == ids

    @staticmethod
    def _solapa(a, b, margen=1.0):
        return all(a[e][0] < b[e][1] + margen and b[e][0] < a[e][1] + margen for e in range(3))

    def familias(self, conjunto):
        """Prioridad de retirada: piezas sueltas antes que el conjunto principal.

        Son sueltos los conjuntos conexos fuera de la caja del principal (el de
        más piezas). Se agrupan por familia (mismos objetos, sin el sufijo #n
        de la copia). El principal se monta primero y las familias después,
        por orden de su primera pieza; como se desmonta al revés, la última
        familia es la primera que se retira.
        """
        resto, comps = set(conjunto), []
        while resto:
            c = self._componente(min(resto), resto)
            comps.append(c)
            resto -= c
        principal = max(comps, key=len)
        caja = self.caja_mm(principal)
        fams = {}
        for c in comps:
            # Sin juntas pero dentro del castillo (p. ej. piezas desmontables
            # o que solo se apoyan) no es una pieza suelta.
            if c is principal or self._solapa(self.caja_mm(c), caja):
                principal |= c
            else:
                firma = tuple(sorted({re.sub(r"#\d+$", "", self.nombres[i]) for i in c}))
                fams.setdefault(firma, set()).update(c)
        orden = [principal] + sorted(fams.values(), key=min)
        return {pid: len(orden) - 1 - k for k, ids in enumerate(orden) for pid in ids}

    def _cierre(self, pid, tr, rest):
        grupo, pila = {pid}, [pid]
        while pila:
            x = pila.pop()
            for q in rest:
                if q not in grupo and self.bloqueada(x, tr, q):
                    grupo.add(q)
                    pila.append(q)
                    if len(grupo) >= len(rest):
                        return None
        return frozenset(grupo)

    def _grupo(self, rest, suelo, caja, nivel):
        candidatos = {}
        for pid in sorted(rest):
            for i, tr in enumerate(self.trs[:self.n_simples]):
                g = self._cierre(pid, tr, rest)
                if g is None or len(g) < 2 or g in candidatos:
                    continue
                if (self.apoyo_ok(tuple(sorted(g)), tr, suelo) and self._conexo(g)
                        and all(not (self.dependientes.get(q, set()) & (rest - g)) for q in g)):
                    candidatos[g] = (i, tr)
        orden = sorted(candidatos.items(), key=lambda c: (len(c[0]), c[1][0], -self.zmin(c[0])))
        self.log("  " * nivel + f"sin pieza libre entre {len(rest)}: "
                 f"{len(candidatos)} subconjuntos candidatos")
        for g, (_, tr) in orden[:MAX_GRUPOS_PROBADOS]:
            ids = tuple(sorted(g))
            copia = dict(self.a_tope)
            try:
                sub = self.planificar(g, nivel=nivel + 1)
            except Atasco:
                self.a_tope = copia
                continue
            if not self.verifica(ids, tr, rest, caja):
                self.a_tope = copia
                continue
            self.log("  " * nivel + f"subconjunto {tr}: {sorted(self.nombres[i] for i in g)}")
            return {"tipo": "grupo", "ids": list(ids), "tray": tr, "plan": sub}
        return None

    def _cascada(self, rest, suelo):
        """Cuántas piezas salen una tras otra sin subconjuntos ni más cambios."""
        r = set(rest)
        n = 0
        while r:
            e = self._mejor_pieza(r, suelo, None)
            if e is None:
                break
            r.discard(e[0])
            n += 1
        return n

    def _quitar_lenguetas(self, rest, suelo, forzado):
        """Libera piezas convirtiendo juntas en contactos a tope.

        Opciones: una pieza y una trayectoria cuyos únicos obstáculos son
        vecinas unidas por juntas (con las placas sin juntas saldría). Se
        elige la que más piezas deja salir en cascada por lengüeta quitada:
        soltar una pieza clave (p. ej. un suelo que sujeta muchas ménsulas)
        es mejor que ir soltando una a una las que dependen de ella.
        """
        if self.plano is None:
            return False
        opciones = {}   # mejor opción de cada pieza atascada
        for pid in ([forzado[0]] if forzado else [p for p in sorted(rest) if self.libre(p, rest)]):
            for i, tr in enumerate(self.trs[:self.n_simples]):
                if not self.apoyo_ok((pid,), tr, suelo):
                    continue
                bloq = [q for q in rest if q != pid and self.bloqueada(pid, tr, q)]
                if not bloq or len(bloq) > MAX_BLOQUEADORES_TOPE:
                    continue
                pares = [frozenset((pid, q)) for q in bloq]
                if any(par not in self.lenguetas or par in self.a_tope for par in pares):
                    continue
                if any(self.plano.bloqueada(pid, tr, q) for q in bloq):
                    continue
                coste = sum(self.lenguetas[par] for par in pares)
                if pid not in opciones or (coste, i) < opciones[pid][:2]:
                    opciones[pid] = (coste, i, tr, bloq, pares)
        if not opciones:
            return False
        mejor = None
        for pid, (coste, i, tr, bloq, pares) in sorted(opciones.items(), key=lambda o: o[1][:2]):
            for par in pares:
                self.a_tope[par] = None
            libres = self._cascada(rest, suelo)
            for par in pares:
                del self.a_tope[par]
            # a igual proporción, mejor la que libera más piezas de golpe
            clave = (round(coste / max(1, libres), 1), -libres, coste, i)
            if mejor is None or clave < mejor[0]:
                mejor = (clave, pid, tr, bloq, libres)
        _, pid, tr, bloq, libres = mejor
        for q in bloq:
            self.a_tope[frozenset((pid, q))] = (f"{self.nombres[pid]} no puede salir {tr} "
                                                f"sin soltar sus lengüetas con {self.nombres[q]}")
        self.log(f"  juntas a tope para liberar {self.nombres[pid]} {tr} "
                 f"({libres} piezas libres después): {[self.nombres[q] for q in bloq]}")
        return True
