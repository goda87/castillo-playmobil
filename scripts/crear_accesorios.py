"""Añade al modelo accesorios sueltos en madera de 3 mm: bancos, abrevaderos,
mesas y sillas.

Aprovechan el tablero de 3 mm, que el castillo apenas usa. Son juguetes
sueltos: se colocan sobre la mesa a la izquierda del castillo, sin tocar la
base, así que solo llevan juntas entre sus propias piezas.

Todo es paramétrico: medidas, posición y nº de copias (`Copias`) en
los VarSets `Banco`, `Abrevadero`, `Mesa` y `Silla`; el grosor sale de `Madera.GrosorNormal`. Cada
accesorio es un sketch extruido por pieza (más una simetría para la pieza
gemela) y un array de Draft de cada una para las copias; solo los arrays
son piezas físicas.

Idempotente: crea los accesorios que falten y añade los parámetros que
falten a los VarSets, sin cambiar los valores que ya existen.
Uso: freecadcmd scripts/crear_accesorios.py
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import FreeCAD as App  # noqa: E402
import Part  # noqa: E402,F401
import Sketcher  # noqa: E402

import comun  # noqa: E402
import etiquetar  # noqa: E402
import fc_comun  # noqa: E402

V = App.Vector
G = "<<Madera>>.GrosorNormal"
MESA_Z = "-<<Madera>>.GrosorBase"   # cara inferior de la base = mesa de juego

# Orientaciones de los sketches: (u, v) del sketch → ejes globales.
PLANO_XY = App.Rotation()                      # u→X, v→Y, normal +Z
PLANO_YZ = App.Rotation(90, 0, 90)             # u→Y, v→Z, normal +X
PLANO_XZ = App.Rotation(V(1, 0, 0), 90)        # u→X, v→Z, normal −Y

# Parámetros por accesorio: nombre → (valor, ayuda). `Copias` es entero.
BANCO = {
    "Copias": (6, "Número de bancos"),
    "Largo": (80, "Largo del asiento"),
    "Fondo": (18, "Fondo del asiento y ancho de las patas"),
    "Alto": (22, "Altura total (cara superior del asiento)"),
    "RecesoPata": (8, "Distancia del extremo del asiento a la pata"),
    "AnchoPie": (5, "Ancho de cada pie de la pata"),
    "AltoHueco": (6, "Altura del hueco entre los pies"),
    "PosX": (-140, "X del extremo izquierdo del primer banco"),
    "PosY": (0, "Y del primer banco"),
    "Separacion": (40, "Distancia entre bancos consecutivos (eje Y)"),
}
ABREVADERO = {
    "Copias": (4, "Número de abrevaderos"),
    "Largo": (70, "Largo exterior"),
    "Ancho": (28, "Ancho exterior"),
    "Alto": (22, "Altura exterior"),
    "PosX": (-135, "X del extremo izquierdo del primer abrevadero"),
    "PosY": (260, "Y del primer abrevadero"),
    "Separacion": (50, "Distancia entre abrevaderos consecutivos (eje Y)"),
}
MESA = {
    "Copias": (2, "Número de mesas"),
    "Largo": (90, "Largo del tablero"),
    "Fondo": (45, "Fondo del tablero y ancho de las patas"),
    "Alto": (40, "Altura total (cara superior del tablero)"),
    "RecesoPata": (10, "Distancia del extremo del tablero a la pata"),
    "AnchoPie": (6, "Ancho de cada pie de la pata"),
    "AltoHueco": (10, "Altura del hueco entre los pies"),
    "PosX": (-290, "X del extremo izquierdo de la primera mesa"),
    "PosY": (0, "Y de la primera mesa"),
    "Separacion": (80, "Distancia entre mesas consecutivas (eje Y)"),
}
SILLA = {
    "Copias": (8, "Número de sillas"),
    "Largo": (24, "Ancho del asiento"),
    "Fondo": (20, "Fondo del asiento y ancho de las patas"),
    "Alto": (14, "Altura del asiento (cara superior)"),
    "AltoRespaldo": (47, "Altura total del respaldo"),
    "RecesoPata": (0, "Distancia del lado del asiento a la pata"),
    "AnchoPie": (4, "Ancho de cada pie de la pata"),
    "AltoHueco": (5, "Altura del hueco entre los pies"),
    "PosX": (-270, "X del lado izquierdo de la primera silla"),
    "PosY": (170, "Y de la primera silla (delante del asiento)"),
    "Separacion": (35, "Distancia entre sillas consecutivas (eje Y)"),
}


def asegurar_varset(doc, nombre, params):
    """Crea el VarSet o le añade los parámetros que falten (sin tocar los demás)."""
    vs = fc_comun.varset(doc, nombre)
    if vs is None:
        vs = doc.addObject("App::VarSet", "VarSet" + nombre)
        vs.Label = nombre
    nuevos = 0
    for prop, (valor, ayuda) in params.items():
        if hasattr(vs, prop):
            continue
        tipo = {"Copias": "App::PropertyInteger",
                "PosX": "App::PropertyDistance"}.get(prop, "App::PropertyLength")
        vs.addProperty(tipo, prop, "Base", ayuda)
        setattr(vs, prop, valor)
        nuevos += 1
    return nuevos


def valor(obj, expr):
    return float(obj.evalExpression(expr)) if expr != "0" else 0.0


def sketch_poligono(doc, nombre, rotacion, origen, puntos):
    """Sketch con un polígono cerrado; cada vértice fijado por expresión.

    `origen` = expresiones (x, y, z) de la colocación; `puntos` = lista de
    expresiones (u, v). Mismo estilo que los sketches del modelo: cada
    vértice con DistanceX/DistanceY al origen y coincidencias entre lados.
    """
    sk = doc.addObject("Sketcher::SketchObject", "Sketch" + nombre)
    sk.Label = "Sketch" + nombre
    sk.Placement = App.Placement(V(), rotacion)
    for eje, expr in zip("xyz", origen):
        if expr:
            sk.setExpression(f".Placement.Base.{eje}", expr)
    doc.recompute()
    valores = [(valor(sk, u), valor(sk, v)) for u, v in puntos]
    n = len(puntos)
    for i in range(n):
        a, b = valores[i], valores[(i + 1) % n]
        sk.addGeometry(Part.LineSegment(V(a[0], a[1], 0), V(b[0], b[1], 0)), False)
    for i, (u, v) in enumerate(puntos):
        c = sk.addConstraint(Sketcher.Constraint("DistanceX", i, 1, valores[i][0]))
        if u != "0":
            sk.setExpression(f"Constraints[{c}]", u)
        c = sk.addConstraint(Sketcher.Constraint("DistanceY", i, 1, valores[i][1]))
        if v != "0":
            sk.setExpression(f"Constraints[{c}]", v)
        sk.addConstraint(Sketcher.Constraint("Coincident", i, 2, (i + 1) % n, 1))
    return sk


def extruir(doc, nombre, sk):
    ex = doc.addObject("Part::Extrusion", nombre)
    ex.Label = nombre
    ex.Base = sk
    ex.DirMode = "Normal"
    ex.Solid = True
    ex.setExpression("LengthFwd", G)
    sk.Visibility = False
    return ex


def simetria(doc, nombre, fuente, normal, eje, expr_plano):
    m = doc.addObject("Part::Mirroring", nombre)
    m.Label = nombre
    m.Source = fuente
    m.Normal = normal
    m.setExpression(f".Base.{eje}", expr_plano)
    return m


def array(doc, nombre, base, varset):
    import Draft
    arr = Draft.make_ortho_array(base, V(1, 0, 0), V(0, 1, 0), V(0, 0, 1),
                                 1, 1, 1, use_link=False)
    arr.Label = nombre
    arr.Fuse = False
    arr.setExpression(".IntervalY.y", f"<<{varset}>>.Separacion")
    arr.setExpression("NumberY", f"<<{varset}>>.Copias")
    base.Visibility = False
    return arr


def ligar_copias(doc, varset, arrays):
    """Arrays creados antes de existir `Copias`: su NumberY pasa a leerlo."""
    n = 0
    for label in arrays:
        arr = doc.getObjectsByLabel(label)[0]
        if not any(path == "NumberY" for path, _ in arr.ExpressionEngine):
            arr.setExpression("NumberY", f"<<{varset}>>.Copias")
            n += 1
    return n


def tablero_con_patas(doc, vs, tablero, pata):
    """Tablero horizontal sobre dos patas verticales con pies (banco, mesa, silla).

    `tablero` = (pieza, array); `pata` = (pieza, simétrica, array izq, array der).
    """
    B = f"<<{vs}>>"
    asiento = extruir(doc, tablero[0], sketch_poligono(
        doc, tablero[0], PLANO_XY,
        (f"{B}.PosX", f"{B}.PosY", f"{MESA_Z} + {B}.Alto - {G}"),
        [("0", "0"), (f"{B}.Largo", "0"), (f"{B}.Largo", f"{B}.Fondo"), ("0", f"{B}.Fondo")]))
    alto_pata = f"{B}.Alto - {G}"
    izq = extruir(doc, pata[0], sketch_poligono(
        doc, pata[0], PLANO_YZ,
        (f"{B}.PosX + {B}.RecesoPata", f"{B}.PosY", MESA_Z),
        [("0", "0"), (f"{B}.AnchoPie", "0"), (f"{B}.AnchoPie", f"{B}.AltoHueco"),
         (f"{B}.Fondo - {B}.AnchoPie", f"{B}.AltoHueco"), (f"{B}.Fondo - {B}.AnchoPie", "0"),
         (f"{B}.Fondo", "0"), (f"{B}.Fondo", alto_pata), ("0", alto_pata)]))
    der = simetria(doc, pata[1], izq, V(1, 0, 0), "x", f"{B}.PosX + {B}.Largo / 2")
    return [asiento, izq, der,
            array(doc, tablero[1], asiento, vs),
            array(doc, pata[2], izq, vs),
            array(doc, pata[3], der, vs)]


def crear_bancos(doc):
    return tablero_con_patas(doc, "Banco", ("AsientoBanco", "AsientosBancos"),
                             ("PataBanco", "PataBancoDer", "PatasBancosIzq", "PatasBancosDer"))


def crear_mesas(doc):
    return tablero_con_patas(doc, "Mesa", ("TableroMesa", "TablerosMesas"),
                             ("PataMesa", "PataMesaDer", "PatasMesasIzq", "PatasMesasDer"))


def crear_sillas(doc):
    S = "<<Silla>>"
    objs = tablero_con_patas(doc, "Silla", ("AsientoSilla", "AsientosSillas"),
                             ("PataSilla", "PataSillaDer", "PatasSillasIzq", "PatasSillasDer"))
    # Respaldo detrás del asiento y de las patas, desde la mesa. Normal −Y:
    # el sketch va en su cara trasera.
    respaldo = extruir(doc, "RespaldoSilla", sketch_poligono(
        doc, "RespaldoSilla", PLANO_XZ,
        (f"{S}.PosX", f"{S}.PosY + {S}.Fondo + {G}", MESA_Z),
        [("0", "0"), (f"{S}.Largo", "0"), (f"{S}.Largo", f"{S}.AltoRespaldo"),
         ("0", f"{S}.AltoRespaldo")]))
    return objs + [respaldo, array(doc, "RespaldosSillas", respaldo, "Silla")]


def crear_abrevaderos(doc):
    A = "<<Abrevadero>>"
    fondo = extruir(doc, "FondoAbrevadero", sketch_poligono(
        doc, "FondoAbrevadero", PLANO_XY, (f"{A}.PosX", f"{A}.PosY", MESA_Z),
        [("0", "0"), (f"{A}.Largo", "0"), (f"{A}.Largo", f"{A}.Ancho"), ("0", f"{A}.Ancho")]))
    # La normal del plano XZ es −Y: el sketch va en la cara interior.
    lateral = extruir(doc, "LateralAbrevadero", sketch_poligono(
        doc, "LateralAbrevadero", PLANO_XZ, (f"{A}.PosX", f"{A}.PosY + {G}", MESA_Z),
        [("0", G), (f"{A}.Largo", G), (f"{A}.Largo", f"{A}.Alto"), ("0", f"{A}.Alto")]))
    extremo = extruir(doc, "ExtremoAbrevadero", sketch_poligono(
        doc, "ExtremoAbrevadero", PLANO_YZ, (f"{A}.PosX", f"{A}.PosY", MESA_Z),
        [(G, G), (f"{A}.Ancho - {G}", G), (f"{A}.Ancho - {G}", f"{A}.Alto"),
         (G, f"{A}.Alto")]))
    lateral_2 = simetria(doc, "LateralAbrevaderoDetras", lateral, V(0, 1, 0), "y",
                         f"{A}.PosY + {A}.Ancho / 2")
    extremo_2 = simetria(doc, "ExtremoAbrevaderoDer", extremo, V(1, 0, 0), "x",
                         f"{A}.PosX + {A}.Largo / 2")
    return [fondo, lateral, extremo, lateral_2, extremo_2,
            array(doc, "FondosAbrevaderos", fondo, "Abrevadero"),
            array(doc, "LateralesAbrevaderosDelante", lateral, "Abrevadero"),
            array(doc, "LateralesAbrevaderosDetras", lateral_2, "Abrevadero"),
            array(doc, "ExtremosAbrevaderosIzq", extremo, "Abrevadero"),
            array(doc, "ExtremosAbrevaderosDer", extremo_2, "Abrevadero")]


ACCESORIOS = (
    # VarSet, parámetros, función, arrays (el primero indica si ya existe)
    ("Banco", BANCO, crear_bancos, ("AsientosBancos", "PatasBancosIzq", "PatasBancosDer")),
    ("Abrevadero", ABREVADERO, crear_abrevaderos,
     ("FondosAbrevaderos", "LateralesAbrevaderosDelante", "LateralesAbrevaderosDetras",
      "ExtremosAbrevaderosIzq", "ExtremosAbrevaderosDer")),
    ("Mesa", MESA, crear_mesas, ("TablerosMesas", "PatasMesasIzq", "PatasMesasDer")),
    ("Silla", SILLA, crear_sillas,
     ("AsientosSillas", "PatasSillasIzq", "PatasSillasDer", "RespaldosSillas")),
)


def main():
    doc = fc_comun.abrir_documento()
    grupo = doc.getObject("Accesorios")
    if grupo is None:
        grupo = doc.addObject("App::DocumentObjectGroup", "Accesorios")
    creados, cambios = [], 0
    for nombre, params, crear, arrays in ACCESORIOS:
        cambios += asegurar_varset(doc, nombre, params)
        doc.recompute()
        if doc.getObjectsByLabel(arrays[0]):
            cambios += ligar_copias(doc, nombre, arrays)
            print(f"{nombre}: ya existe.")
            continue
        objs = crear(doc)
        doc.recompute()
        for o in objs:
            grupo.addObject(o)
            if o.TypeId == "Part::Extrusion":
                grupo.addObject(o.Base)
        creados += objs
        print(f"{nombre}: creado.")
    if not creados and not cambios:
        print("Sin cambios.")
        return
    etiquetar.etiquetar(doc)
    doc.recompute()
    malos = [o.Label for o in grupo.Group
             if o.TypeId == "Sketcher::SketchObject" and o.solve() != 0]
    invalidos = [o.Label for o in grupo.Group
                 if o.TypeId != "Sketcher::SketchObject" and (not o.isValid() or o.Shape.isNull())]
    if malos or invalidos:
        raise RuntimeError(f"Sketches con problemas: {malos}; objetos inválidos: {invalidos}")
    fc_comun.guardar_conservando_gui(doc, comun.FCSTD)
    print(f"Creados {len(creados)} objetos, {cambios} parámetros/expresiones nuevos; "
          f"guardado {comun.FCSTD}.")


if fc_comun.es_script_principal(__file__):
    fc_comun.ejecutar(main)
