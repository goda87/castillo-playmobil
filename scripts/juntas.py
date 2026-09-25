"""Paso 1: juntas de peine entre placas cortadas con láser.

Lee el modelo (sin modificarlo), expande las piezas físicas (arrays y
simetrías), detecta qué placas se tocan canto contra cara y genera:

- en la placa de canto (B): lengüetas que entran en la otra placa;
- en la placa de cara (A): mortajas pasantes con holgura.

Si la unión está en el borde de A, las mortajas son muescas y queda un
peine de esquina; si está en medio, es una unión en T (tab-and-slot).
Cuando dos placas entran en A por caras opuestas en el mismo sitio, cada
lengüeta ocupa la mitad del grosor de A.

Salida:
  out/piezas/<id>.brep y .stl  pieza final en coordenadas locales (tumbada,
                               z en [0, grosor], cara interior en z = grosor)
  out/manifest.json            piezas, colocación, juntas y avisos

Uso: freecadcmd scripts/juntas.py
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
                    if a["solido"].isInside(c.CenterOfMass + m * 0.01, 1e-6, False):
                        m = -m
                    # Caras enrasadas (misma orientación) no son un contacto.
                    if not b["solido"].isInside(c.CenterOfMass + m * 0.01, 1e-6, False):
                        continue
                    resultado.append((c, m))
    return resultado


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
    for a_id, lista in por_a.items():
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
    for b_id, lista in por_b.items():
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


def vec(v):
    return [v.x, v.y, v.z]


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
    for i, a in enumerate(piezas):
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
    resolver_conflictos(juntas, por_id)
    finales = aplicar(piezas, juntas, p, avisos)

    datos_juntas = []
    for j in juntas:
        tipo, u_borde, u_int = tipo_junta(j, por_id[j["A"]]["solido"])
        segs = [s for s in j["segmentos"] if s["aceptado"]]
        datos_juntas.append({
            "A": j["A"], "B": j["B"], "tipo": tipo,
            "m": vec(j["m"]), "d": vec(j["d"]), "u": vec(j["u"]),
            "s0": j["s0"], "s1": j["s1"], "u0": j["u0"], "u1": j["u1"],
            "u_borde": u_borde, "u_interior": u_int, "plano": j["plano"],
            "segmentos": j["n"], "lenguetas": len(segs),
            "profundidades": sorted({round(s["profundidad"], 3) for s in segs}),
        })

    salida = []
    for x in piezas:
        final = finales[x["id"]]
        pl, n_int = fc_comun.marco_local(final, centro)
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
            "paso_modelo": x["paso"], "nota": x["nota"],
            "colocacion": fc_comun.matriz_lista(pl),
            "normal_interior": vec(n_int),
            "volumen_original": x["solido"].Volume, "volumen": final.Volume,
            "bbox_local": [lb.XMin, lb.YMin, lb.ZMin, lb.XMax, lb.YMax, lb.ZMax],
        })

    manifiesto = {
        "version": 1,
        "fcstd": os.path.basename(comun.FCSTD),
        "parametros": p,
        "castillo": {"bbox": [bb.XMin, bb.YMin, bb.ZMin, bb.XMax, bb.YMax, bb.ZMax],
                     "centro": vec(centro)},
        "piezas": salida,
        "juntas": datos_juntas,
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
