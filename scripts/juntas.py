"""Paso 1: juntas de peine entre placas cortadas con láser.

Lee el modelo (sin modificarlo), expande las piezas físicas (arrays y
simetrías), detecta qué placas se tocan canto contra cara y genera:

- en la placa de canto (B): lengüetas que entran en la otra placa;
- en la placa de cara (A): mortajas pasantes con holgura.

Si la unión está en el borde de A, las mortajas son muescas y queda un
peine de esquina; si está en medio, es una unión en T (tab-and-slot).
Cuando dos placas entran en A por caras opuestas en el mismo sitio, cada
lengüeta ocupa la mitad del grosor de A.

Paso 1 del despiece de un elemento (ver despiece.py). Salida, en la carpeta
del elemento (out/elementos/<elemento>/):
  piezas/<id>.brep y .stl  pieza final en coordenadas locales (tumbada,
                           z en [0, grosor], cara interior en z = grosor)
  manifest.json            piezas, colocación, juntas y avisos

Uso: CASTILLO_ELEMENTO=silla CASTILLO_OUT=out/elementos/silla freecadcmd scripts/juntas.py
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import FreeCAD as App  # noqa: E402
import MeshPart  # noqa: E402
import Part  # noqa: E402

import comun  # noqa: E402
import fc_comun  # noqa: E402
from fc_comun import V  # noqa: E402

TOL = 1e-4
AREA_MIN = 0.01
MAX_ITERACIONES = 6
GRANDE = 1e4


def caja_orientada(s_ini, s_fin, d, u, m):
    """Losa infinita en u y m, limitada a [s_ini, s_fin] a lo largo de d."""
    caja = Part.makeBox(s_fin - s_ini, 2 * GRANDE, 2 * GRANDE)
    rot = App.Rotation(d, u, m, "ZXY")
    base = d * s_ini - u * GRANDE - m * GRANDE
    caja.Placement = App.Placement(base, rot)
    return caja


def caras_cara(pieza):
    """Las dos caras grandes de la placa (normales paralelas a la normal)."""
    n = pieza["normal"]
    return [f for f in pieza["solido"].Faces
            if f.Surface.TypeId == "Part::GeomPlane" and abs(f.normalAt(0, 0).dot(n)) > 1 - TOL]


def caras_canto(pieza, n_ref):
    """Caras de canto de la pieza cuya normal es paralela a n_ref."""
    return [f for f in pieza["solido"].Faces
            if f.Surface.TypeId == "Part::GeomPlane" and abs(f.normalAt(0, 0).dot(n_ref)) > 1 - TOL]


def contactos_canto_cara(a, b):
    """Caras de contacto donde un canto de B apoya en una cara de A."""
    na = a["normal"]
    resultado = []
    for fa in caras_cara(a):
        plano = fa.Vertexes[0].Point.dot(na)
        for fb in caras_canto(b, na):
            if abs(fb.Vertexes[0].Point.dot(na) - plano) > TOL:
                continue
            if not fa.BoundBox.intersect(fb.BoundBox):
                continue
            comun_ = fa.common(fb)
            for c in comun_.Faces:
                if c.Area > AREA_MIN:
                    # m: normal exterior de A en el contacto (apunta hacia B).
                    m = V(na)
                    p = punto_interior(c)
                    if a["solido"].isInside(p + m * 0.01, 1e-6, False):
                        m = -m
                    # Caras enrasadas (misma orientación) no son un contacto.
                    if not b["solido"].isInside(p + m * 0.01, 1e-6, False):
                        continue
                    resultado.append((c, m))
    return resultado


def punto_interior(cara):
    """Un punto de la cara: su centro de masas si cae en ella; si no (una cara en anillo, como
    el marco de las capas del belén, lo tiene en el hueco), el centro del mayor triángulo de
    su teselado."""
    centro = cara.CenterOfMass
    if cara.isInside(centro, 1e-6, True):
        return centro
    pts, tris = cara.tessellate(0.1)
    i, j, k = max(tris, key=lambda t: (pts[t[1]] - pts[t[0]]).cross(pts[t[2]] - pts[t[0]]).Length)
    return (pts[i] + pts[j] + pts[k]) / 3


def numero_segmentos(largo, p):
    n = max(1, int(round(largo / p["AnchoDiente"])))
    if n % 2 == 0:
        n = n + 1 if largo / (n + 1) >= p["DienteMin"] else n - 1
    if n == 1 and largo >= 3 * p["DienteMin"]:
        n = 3
    return max(n, 1)


def intervalos_linea(cara, d, u, m, plano, uu):
    """Tramos (s_ini, s_fin) de la recta u = uu (en el plano) dentro de la cara."""
    p0 = d * -GRANDE + u * uu + m * plano
    linea = Part.makeLine(p0, p0 + d * 2 * GRANDE)
    tramos = []
    for e in cara.common(linea).Edges:
        ss = sorted(v.Point.dot(d) for v in e.Vertexes)
        tramos.append((ss[0], ss[-1]))
    return sorted(tramos)


def interseccion(t1, t2):
    salida = []
    for a0, a1 in t1:
        for b0, b1 in t2:
            lo, hi = max(a0, b0), min(a1, b1)
            if hi - lo > 1e-3:
                salida.append((lo, hi))
    return salida


def planificar(a, b, cara, m, p):
    """Juntas para un contacto: una por cada tramo rectangular completo.

    La lengüeta debe ser un prisma a través de todo el grosor de B, así que
    solo se usan los tramos donde el contacto cubre el grosor entero.
    """
    nb = b["normal"]
    d = m.cross(nb)
    d.normalize()
    u = m.cross(d)
    plano = cara.Vertexes[0].Point.dot(m)
    uu = [v.Point.dot(u) for v in cara.Vertexes]
    u0, u1 = min(uu), max(uu)
    if u1 - u0 < b["grosor"] - 0.01:
        return []
    tramos = interseccion(intervalos_linea(cara, d, u, m, plano, u0 + 0.01),
                          intervalos_linea(cara, d, u, m, plano, u1 - 0.01))
    planes = []
    for s0, s1 in tramos:
        largo = s1 - s0
        rect = Part.Face(Part.makePolygon([d * s + u * w + m * plano for s, w in
                                           ((s0, u0), (s1, u0), (s1, u1), (s0, u1), (s0, u0))]))
        n = numero_segmentos(largo, p)
        propios_b = range(1, n, 2) if n >= 3 else [0]
        segmentos = []
        for i in propios_b:
            losa = caja_orientada(s0 + i * largo / n, s0 + (i + 1) * largo / n, d, u, m)
            for f in rect.common(losa).Faces:
                if f.Area > AREA_MIN:
                    segmentos.append({"cara": f, "profundidad": a["grosor"], "aceptado": True})
        planes.append({
            "A": a["id"], "B": b["id"], "cara": rect, "m": m, "d": d, "u": u,
            "s0": s0, "s1": s1, "u0": u0, "u1": u1, "plano": plano,
            "n": n, "segmentos": segmentos,
        })
    return planes


def resolver_conflictos(juntas, por_id):
    """Lengüetas que entran en A por caras opuestas y se cruzarían dentro.

    Se comparan las lengüetas a profundidad completa; si chocan, cada una
    ocupa la mitad del grosor de A.
    """
    por_a = {}
    for j in juntas:
        ta = por_id[j["A"]]["grosor"]
        for s in j["segmentos"]:
            s["_solido"] = s["cara"].extrude(-j["m"] * ta)
            por_a.setdefault(j["A"], []).append((j, s))
    for a_id, lista in por_a.items():
        ta = por_id[a_id]["grosor"]
        for i, (j1, s1) in enumerate(lista):
            for j2, s2 in lista[i + 1:]:
                if j1 is j2 or j1["m"].dot(j2["m"]) > 0:
                    continue
                if not s1["_solido"].BoundBox.intersect(s2["_solido"].BoundBox):
                    continue
                if s1["_solido"].common(s2["_solido"]).Volume > 1e-3:
                    s1["profundidad"] = s2["profundidad"] = ta / 2 - 0.05


def mortaja(seg, j, ta, holgura):
    """Hueco pasante en A: el rectángulo del segmento más la holgura."""
    d, u, m = j["d"], j["u"], j["m"]
    ss = [v.Point.dot(d) for v in seg["cara"].Vertexes]
    uu = [v.Point.dot(u) for v in seg["cara"].Vertexes]
    h = holgura / 2
    caja = Part.makeBox(max(ss) - min(ss) + 2 * h, max(uu) - min(uu) + 2 * h, ta + 0.02)
    # Base ortonormal directa (d, -u, -m): la caja crece hacia dentro de A.
    base = d * (min(ss) - h) + u * (max(uu) + h) + m * (j["plano"] + 0.01)
    caja.Placement = App.Placement(base, App.Rotation(d, -u, -m, "ZXY"))
    return caja


def aplicar(piezas, juntas, p, avisos):
    por_id = {x["id"]: x for x in piezas}
    finales = {x["id"]: x["solido"] for x in piezas}
    # Mortajas en A, rechazando las que partirían la pieza en dos.
    por_a = {}
    for j in juntas:
        por_a.setdefault(j["A"], []).append(j)
    for a_id, lista in comun.progreso(list(por_a.items()), "Mortajas", detalle=lambda x: por_id[x[0]]["nombre"]):
        ta = por_id[a_id]["grosor"]
        segs = [(j, s) for j in lista for s in j["segmentos"]]
        herramientas = [mortaja(s, j, ta, p["Holgura"]) for j, s in segs]
        if not herramientas:
            continue
        resultado = finales[a_id].cut(Part.makeCompound(herramientas))
        if len(resultado.Solids) != 1:
            resultado = finales[a_id]
            for (j, s), h in zip(segs, herramientas):
                prueba = resultado.cut(h)
                if len(prueba.Solids) == 1:
                    resultado = prueba
                else:
                    s["aceptado"] = False
                    avisos.append(f"Mortaja descartada en {por_id[a_id]['nombre']} "
                                  f"(partiría la pieza) para {por_id[j['B']]['nombre']}")
        finales[a_id] = Part.Solid(resultado.Solids[0]).removeSplitter()
    # Lengüetas en B.
    por_b = {}
    for j in juntas:
        por_b.setdefault(j["B"], []).append(j)
    for b_id, lista in comun.progreso(list(por_b.items()), "Lengüetas", detalle=lambda x: por_id[x[0]]["nombre"]):
        lenguetas = [s["cara"].extrude(-j["m"] * s["profundidad"])
                     for j in lista for s in j["segmentos"] if s["aceptado"]]
        if not lenguetas:
            continue
        unido = finales[b_id].fuse(lenguetas).removeSplitter()
        if len(unido.Solids) != 1:
            raise RuntimeError(f"Las lengüetas de {por_id[b_id]['nombre']} no forman un sólido")
        finales[b_id] = unido.Solids[0]
    return finales


def tipo_junta(j, a_original):
    """'esquina' si la franja de contacto está en el borde de A; si no, 'T'.

    Se mira la pieza A original (sin mortajas) a ambos lados de la franja
    en varios puntos a lo largo de la junta.
    """
    ta = j["ta"]
    lados = []
    for u in (j["u0"] - 0.5, j["u1"] + 0.5):
        fuera = True
        for k in range(1, 6):
            s = j["s0"] + (j["s1"] - j["s0"]) * k / 6
            punto = j["d"] * s + j["u"] * u + j["m"] * (j["plano"] - ta / 2)
            if a_original.isInside(punto, 1e-6, True):
                fuera = False
                break
        lados.append(fuera)
    if lados[0] and not lados[1]:
        return "esquina", j["u0"], j["u1"]
    if lados[1] and not lados[0]:
        return "esquina", j["u1"], j["u0"]
    return "T", None, None


def direcciones_insercion(j):
    """Movimientos de B respecto de A con los que entran sus lengüetas.

    En T solo se entra por la normal de A (-m). En esquina la mortaja es una
    muesca abierta hacia el borde de A, así que B también puede deslizar
    desde fuera por ese lado.
    """
    dirs = [-j["m"]]
    if j["tipo"] == "esquina":
        dirs.append(j["u"] * (1 if j["u_interior"] > j["u_borde"] else -1))
    return dirs


def clave_dir(v):
    return tuple(int(round(c)) for c in (v.x, v.y, v.z))


def juntas_compatibles(juntas, por_id, avisos):
    """Deja en cada pareja de piezas solo juntas con una inserción común.

    Si dos placas tienen juntas que exigen moverse en direcciones distintas
    (p. ej. un suelo que mete lengüetas en una pared y esa pared otras
    hacia arriba en el suelo), no se pueden encajar en ningún orden. Se
    conserva la junta más larga y las compatibles con ella; las demás se
    quedan como contacto a tope (se pegan, sin lengüetas).
    """
    por_pareja = {}
    for j in juntas:
        por_pareja.setdefault(tuple(sorted((j["A"], j["B"]))), []).append(j)
    quedan, descartadas = [], []
    for (p, _), lista in por_pareja.items():
        def dirs_canon(j):
            # movimiento de la segunda pieza de la pareja respecto de la primera
            signo = 1 if j["A"] == p else -1
            return {clave_dir(v * signo) for v in direcciones_insercion(j)}
        lista.sort(key=lambda j: -(j["s1"] - j["s0"]) * (j["u1"] - j["u0"]))
        comunes = dirs_canon(lista[0])
        for j in lista:
            if comunes & dirs_canon(j):
                comunes &= dirs_canon(j)
                quedan.append(j)
            else:
                descartadas.append(j)
                avisos.append(f"Junta sin lengüetas entre {por_id[j['A']]['nombre']} y "
                              f"{por_id[j['B']]['nombre']}: su inserción es incompatible con la "
                              f"de otra junta de la misma pareja (se pega a tope)")
    return quedan, descartadas


def par(j):
    return frozenset((j["A"], j["B"]))


def contactos_y_lenguetas(juntas, pegadas, a_tope):
    contactos, lenguetas = {}, {}
    for j in juntas:
        n = sum(1 for s in j["segmentos"] if s["aceptado"])
        if n:
            lenguetas[par(j)] = lenguetas.get(par(j), 0) + n
    for a, b in [tuple(j) for j in lenguetas] + list(pegadas) + [tuple(x) for x in a_tope]:
        contactos.setdefault(a, set()).add(b)
        contactos.setdefault(b, set()).add(a)
    return contactos, lenguetas


def montaje_posible(piezas, finales, juntas, pegadas, a_tope, perfiles_planos):
    """Planifica el montaje con la geometría actual.

    Devuelve las parejas que además hay que dejar a tope (sin lengüetas)
    para que todo se pueda montar; vacío si ya se puede.
    """
    import perfiles
    import planificador
    fin = {x["id"]: perfiles.Perfil(finales[x["id"]]) for x in piezas}
    contactos, lenguetas = contactos_y_lenguetas(juntas, pegadas, a_tope)
    nombres = {x["id"]: x["nombre"] for x in piezas}

    def verificar(ids, vectores, presentes, pares_tope):
        return not perfiles.choques_trayectoria(fin, ids, vectores, presentes,
                                                perfiles_planos, pares_tope)

    pl = planificador.Planificador(
        {k: v.mascara() for k, v in fin.items()}, contactos, lenguetas,
        {k: v.mascara() for k, v in perfiles_planos.items()}, verificar, nombres,
        log=lambda m: print(m, flush=True), precedencias=fc_comun.precedencias(piezas))
    orden = None
    if all(x["paso"] > 0 for x in piezas):
        orden = [x["id"] for x in sorted(piezas, key=lambda x: (x["paso"], x["numero"]))]
    try:
        pl.planificar([x["id"] for x in piezas], orden)
    except planificador.Atasco as e:
        raise RuntimeError("No hay forma de montar estas piezas ni quitando lengüetas: "
                           + ", ".join(sorted(nombres[i] for i in e.ids)))
    return pl.a_tope


def comprados(doc, piezas, finales):
    """Elementos comprados (imanes, bisagras…): malla, colocación y piezas donde van.

    Van en coordenadas del castillo (colocación identidad). Sus anfitriones
    son las piezas cuya caja (crecida 1 mm) contiene su centro y que están a
    menos de 0,3 mm: el imán, en la pieza cuyo agujero ocupa; la bisagra, en
    la hoja y el marco sobre los que apoya. Con `AnfitrionesPorContacto`
    (cadenas, varillas de eje: su centro queda en el aire) son todas las
    piezas que toca. Con `Anfitriones` (nombres de objeto) son las piezas de
    esos objetos: para lo que no toca nada, como el tronco colgado del ariete.
    """
    lista = []
    for obj in fc_comun.objetos_fabricables(doc):
        if obj.Fabricacion != "Comprado":
            continue
        for i, s in enumerate(obj.Shape.Solids):
            cid = f"C{len(lista) + 1:03d}"
            centro = s.CenterOfMass
            anfitriones = []
            for x in piezas:
                bb = finales[x["id"]].BoundBox
                bb.enlarge(1.0)
                if bb.isInside(centro) and finales[x["id"]].distToShape(s)[0] < 0.3:
                    anfitriones.append(x["id"])
            if getattr(obj, "AnfitrionesPorContacto", False):
                anfitriones = [x["id"] for x in piezas
                               if finales[x["id"]].BoundBox.intersect(s.BoundBox)
                               and finales[x["id"]].distToShape(s)[0] < 0.3]
            if getattr(obj, "Anfitriones", None):
                anfitriones = [x["id"] for x in piezas if x["objeto"] in obj.Anfitriones]
            if not anfitriones:
                raise RuntimeError(f"{obj.Label}#{i}: no está sobre ninguna pieza")
            malla = MeshPart.meshFromShape(Shape=s, LinearDeflection=0.02,
                                           AngularDeflection=0.2, Relative=False)
            malla.write(os.path.join(comun.DIR_PIEZAS, cid + ".stl"))
            direccion = getattr(obj, "Direccion", V(0, 0, 1))
            lista.append({
                "id": cid, "objeto": obj.Name, "label": obj.Label, "indice": i,
                "nombre": obj.Label + (f"#{i}" if len(obj.Shape.Solids) > 1 else ""),
                "tipo": getattr(obj, "Tipo", ""), "articulo": getattr(obj, "Articulo", obj.Label),
                "nota": obj.NotaMontaje, "direccion": vec(direccion),
                "anfitriones": anfitriones, "centro": vec(centro),
                "colocacion": [[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]],
            })
    return lista


def vec(v):
    return [v.x, v.y, v.z]


def color_pintura(obj, indice):
    """Color (#rrggbb) de la pieza `indice` del objeto, o "" si no se pinta: el de su lugar en
    `Pinturas` (uno por sólido, p. ej. las bolas del árbol) o, si no, `Pintura`. Se pinta la
    cara de `CaraPintada` o, con `PinturaEntera`, la pieza entera (las dos caras y los cantos)."""
    pinturas = list(getattr(obj, "Pinturas", None) or [])
    if len(pinturas) == len(obj.Shape.Solids):
        return pinturas[indice]
    return getattr(obj, "Pintura", "")


def main():
    comun.asegurar_dirs()
    doc = fc_comun.abrir_documento()
    p = fc_comun.parametros_laser(doc)
    piezas = fc_comun.piezas_fisicas(doc, "Laser")
    avisos, errores = [], []

    bb = piezas[0]["solido"].BoundBox
    for x in piezas[1:]:
        bb.add(x["solido"].BoundBox)
    centro = bb.Center
    for x in piezas:
        x["normal"] = fc_comun.normal_placa(x["solido"])
        lo, hi = fc_comun.espesor_segun(x["solido"], x["normal"])
        if abs((hi - lo) - x["grosor"]) > 0.01:
            errores.append(f"{x['nombre']}: grosor real {hi - lo:.3f} ≠ Grosor {x['grosor']}")

    juntas, pegadas = [], []
    for i, a in enumerate(comun.progreso(piezas, "Contactos entre piezas", detalle=lambda x: x["nombre"])):
        for b in piezas[i + 1:]:
            if not a["solido"].BoundBox.intersect(b["solido"].BoundBox):
                continue
            if a["solido"].distToShape(b["solido"])[0] > TOL:
                continue
            if a["desmontable"] or b["desmontable"]:
                continue
            paralelas = abs(a["normal"].dot(b["normal"])) > 1 - TOL
            if paralelas:
                if contactos_canto_cara(a, b):
                    pegadas.append((a["id"], b["id"]))
                continue
            if abs(a["normal"].dot(b["normal"])) > TOL:
                avisos.append(f"{a['nombre']} y {b['nombre']} no son perpendiculares: sin junta")
                continue
            for cara_a, cara_b in ((a, b), (b, a)):
                for cara, m in contactos_canto_cara(cara_a, cara_b):
                    juntas.extend(planificar(cara_a, cara_b, cara, m, p))

    por_id = {x["id"]: x for x in piezas}
    for j in juntas:
        j["ta"] = por_id[j["A"]]["grosor"]
        j["tipo"], j["u_borde"], j["u_interior"] = tipo_junta(j, por_id[j["A"]]["solido"])
    juntas, descartadas = juntas_compatibles(juntas, por_id, avisos)
    for j in descartadas:
        j["motivo"] = "incompatible con otra junta de la misma pareja"

    # Juntas ↔ montaje: si con estas lengüetas no hay forma de montar el
    # castillo, el planificador indica qué parejas dejar a tope y se repite.
    import perfiles
    planos = {x["id"]: perfiles.Perfil(x["solido"]) for x in piezas}
    a_tope = {}
    todas = juntas
    for iteracion in range(1, MAX_ITERACIONES + 1):
        juntas = [j for j in todas if par(j) not in a_tope]
        for j in juntas:
            for sg in j["segmentos"]:
                sg["profundidad"], sg["aceptado"] = por_id[j["A"]]["grosor"], True
        resolver_conflictos(juntas, por_id)
        avisos_aplicar = []
        finales = aplicar(piezas, juntas, p, avisos_aplicar)
        print(f"Comprobando el montaje (iteración {iteracion}, "
              f"{len(a_tope)} parejas a tope)...", flush=True)
        nuevas = montaje_posible(piezas, finales, juntas, pegadas, a_tope, planos)
        nuevas = {k: v for k, v in nuevas.items() if k not in a_tope}
        if not nuevas:
            break
        a_tope.update(nuevas)
    else:
        raise RuntimeError(f"El montaje sigue sin ser posible tras {MAX_ITERACIONES} iteraciones")
    avisos += avisos_aplicar
    for j in todas:
        if par(j) in a_tope:
            j["motivo"] = "montaje: " + a_tope[par(j)]
            descartadas.append(j)
            avisos.append(f"Junta sin lengüetas entre {por_id[j['A']]['nombre']} y "
                          f"{por_id[j['B']]['nombre']} para poder montarlas (se pega a tope)")

    datos_juntas = []
    for j in juntas:
        segs = [s for s in j["segmentos"] if s["aceptado"]]
        datos_juntas.append({
            "A": j["A"], "B": j["B"], "tipo": j["tipo"],
            "m": vec(j["m"]), "d": vec(j["d"]), "u": vec(j["u"]),
            "s0": j["s0"], "s1": j["s1"], "u0": j["u0"], "u1": j["u1"],
            "u_borde": j["u_borde"], "u_interior": j["u_interior"], "plano": j["plano"],
            "segmentos": j["n"], "lenguetas": len(segs),
            "profundidades": sorted({round(s["profundidad"], 3) for s in segs}),
        })

    # Las piezas con sillería van en el tablero con la cara grabada arriba.
    rayos = fc_comun.malla_rayos(finales.values()) if any(x["grabado"] for x in piezas) else None
    salida = []
    for x in comun.progreso(piezas, "Exportando piezas (cara grabada, BREP, STL)", detalle=lambda x: x["nombre"]):
        final = finales[x["id"]]
        if x["grabado"] and x["trama"] in comun.TRAMAS_SUELO:
            n_grabado = V(0, 0, 1)   # los suelos, por arriba (por abajo, la base da a la mesa)
        elif x["grabado"] and x["cara_grabado"] is not None:
            n_grabado = x["cara_grabado"]   # la dice el modelo (p. ej. las ruedas del ariete)
        else:
            n_grabado = fc_comun.cara_grabada(final, centro, rayos) if x["grabado"] else None
        obj = doc.getObject(x["objeto"])
        pintura = color_pintura(obj, x["indice"])   # solo se ve en los renders
        entera = bool(pintura) and bool(getattr(obj, "PinturaEntera", False))
        cara_pintada = V(getattr(obj, "CaraPintada", V(0, 0, 1)))
        # Sin grabado, la cara de arriba en el tablero es la interior; la pintada si la hay (la
        # que se ve: las capas del belén salen sin espejar y con el canto limpio por delante), o
        # la de `CarasArriba` si el modelo la da (los jabalcones del parapeto, la de fuera, como
        # el panel: si no, no casan en corte común).
        arriba = n_grabado if n_grabado is not None else (cara_pintada if pintura and not entera else None)
        caras_arriba = list(getattr(obj, "CarasArriba", []))
        if arriba is None and len(caras_arriba) > x["indice"]:
            arriba = fc_comun.normal_placa(final)
            if arriba.dot(V(caras_arriba[x["indice"]])) < 0:
                arriba = -arriba
        pl, n_arriba = fc_comun.marco_local(final, centro, arriba)
        n_int = fc_comun.normal_interior(final, centro)
        local = fc_comun.a_local(final, pl)
        local.exportBrep(os.path.join(comun.DIR_PIEZAS, x["id"] + ".brep"))
        malla = MeshPart.meshFromShape(Shape=local, LinearDeflection=0.02,
                                       AngularDeflection=0.2, Relative=False)
        malla.write(os.path.join(comun.DIR_PIEZAS, x["id"] + ".stl"))
        lb = local.BoundBox
        salida.append({
            "id": x["id"], "numero": x["numero"], "nombre": x["nombre"],
            "objeto": x["objeto"], "label": x["label"], "indice": x["indice"],
            "fabricacion": "Laser", "grosor": x["grosor"],
            "desmontable": x["desmontable"], "grabado": x["grabado"],
            "trama": x["trama"] if x["grabado"] else None,
            "dos_caras": x["grabado"] and x["dos_caras"],
            "paso_modelo": x["paso"], "nota": x["nota"], "despues_de": x["despues_de"],
            "colocacion": fc_comun.matriz_lista(pl),
            "normal_interior": vec(n_int),
            "normal_grabado": vec(n_arriba) if x["grabado"] else None,
            "pintura": ({"color": pintura, "normal": vec(cara_pintada), "entera": entera}
                        if pintura else None),
            "volumen_original": x["solido"].Volume, "volumen": final.Volume,
            "bbox_local": [lb.XMin, lb.YMin, lb.ZMin, lb.XMax, lb.YMax, lb.ZMax],
        })

    manifiesto = {
        "version": 1,
        "elemento": comun.ELEMENTO,
        "fcstd": os.path.relpath(comun.FCSTD, comun.RAIZ),
        "parametros": p,
        "silleria": fc_comun.parametros_silleria(doc),
        "tablazon": fc_comun.parametros_tablazon(doc),
        "suelos": fc_comun.parametros_suelos(doc),
        "castillo": {"bbox": [bb.XMin, bb.YMin, bb.ZMin, bb.XMax, bb.YMax, bb.ZMax],
                     "centro": vec(centro)},
        "piezas": salida,
        "comprados": comprados(doc, piezas, finales),
        "juntas": datos_juntas,
        "juntas_a_tope": [{"A": j["A"], "B": j["B"], "m": vec(j["m"]), "motivo": j["motivo"]}
                          for j in descartadas],
        "pegadas": pegadas,
        "avisos": avisos,
        "errores": errores,
    }
    comun.escribir_manifiesto(manifiesto)
    esquinas = sum(1 for j in datos_juntas if j["tipo"] == "esquina")
    print(f"{len(salida)} piezas, {len(datos_juntas)} juntas "
          f"({esquinas} de esquina, {len(datos_juntas) - esquinas} en T), "
          f"{sum(j['lenguetas'] for j in datos_juntas)} lengüetas, "
          f"{len(pegadas)} contactos paralelos (se pegan).")
    for a in avisos:
        print("AVISO:", a)
    for e in errores:
        print("ERROR:", e)
    if errores:
        sys.exit(1)


if fc_comun.es_script_principal(__file__):
    fc_comun.ejecutar(main)
