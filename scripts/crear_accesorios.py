"""Accesorios sueltos en madera de 3 mm (banco, abrevadero, mesa y silla) y figuras
Playmobil de referencia.

Cada accesorio es un modelo propio (modelos/banco.FCStd, mesa, silla,
abrevadero) con **una sola unidad**, apoyada en la mesa (z = 0) en el origen:
cuántos se cortan lo dice el pedido (ver cortar.py). Solo llevan juntas entre
sus propias piezas.

Todo es paramétrico: medidas en el VarSet del accesorio (`Banco`,
`Abrevadero`, `Mesa`, `Silla`); el grosor sale de `Madera.GrosorNormal`. Cada
pieza es un sketch extruido (más una simetría para la pieza gemela).

Banco y mesa llevan un travesaño entre las patas (`TravesanoBanco`,
`TravesanoMesa`): una placa vertical a lo largo, centrada en el ancho de las
patas, entre el hueco de los pies y el tablero. `juntas.py` le pone lengüetas
que atraviesan las patas (junta en T): así las patas no se doblan a lo largo
del tablero.

Idempotente: crea las piezas que falten (también el travesaño de un banco o
una mesa que ya existían) y añade los parámetros que falten al VarSet, sin
cambiar los valores que ya existen (y quita los que ya no se usan: `Copias`,
`PosX`, `PosY`, `Separacion`). Falla con un error claro si el travesaño no
cabe en la parte maciza de las patas. Lo llama `preparar.py`, que crea el
fichero si no existe.

Figuras Playmobil de referencia (no se fabrican, para comprobar la escala):
`PlaymobilDePie` en el castillo, de pie sobre la mesa a su izquierda, y
`PlaymobilSentado` en la silla (sigue al VarSet `Silla`; las piernas de un
Playmobil no doblan la rodilla: al sentarse giran 90° en la cadera). Se
modelan con primitivas desde el VarSet `Playmobil` (medidas aproximadas de la
figura adulta de 75 mm: conviene medir una real), que se edita en el castillo
y `preparar.py` copia a la silla. Llevan `Fabricacion = Referencia`: el build
las ignora.

Uso: CASTILLO_ELEMENTO=silla freecadcmd scripts/crear_accesorios.py (crea lo que
falte del elemento: sus piezas y, en el castillo y la silla, la figura)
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
MESA_Z = "0 mm"   # la mesa de juego (en el castillo es la cara de abajo de la base)

# Orientaciones de los sketches: (u, v) del sketch → ejes globales.
PLANO_XY = App.Rotation()                      # u→X, v→Y, normal +Z
PLANO_YZ = App.Rotation(90, 0, 90)             # u→Y, v→Z, normal +X
PLANO_XZ = App.Rotation(V(1, 0, 0), 90)        # u→X, v→Z, normal −Y

# Parámetros por accesorio: nombre → (valor, ayuda). `Copias` es entero.
BANCO = {
    "Largo": (80, "Largo del asiento"),
    "Fondo": (18, "Fondo del asiento y ancho de las patas"),
    "Alto": (22, "Altura total (cara superior del asiento)"),
    "RecesoPata": (8, "Distancia del extremo del asiento a la pata"),
    "AnchoPie": (5, "Ancho de cada pie de la pata"),
    "AltoHueco": (6, "Altura del hueco entre los pies"),
    "AlturaTravesano": (9, "Altura de la cara de abajo del travesaño entre las patas"),
    "AltoTravesano": (6, "Alto del travesaño entre las patas"),
}
ABREVADERO = {
    "Largo": (70, "Largo exterior"),
    "Ancho": (28, "Ancho exterior"),
    "Alto": (22, "Altura exterior"),
}
MESA = {
    "Largo": (90, "Largo del tablero"),
    "Fondo": (45, "Fondo del tablero y ancho de las patas"),
    "Alto": (40, "Altura total (cara superior del tablero)"),
    "RecesoPata": (10, "Distancia del extremo del tablero a la pata"),
    "AnchoPie": (6, "Ancho de cada pie de la pata"),
    "AltoHueco": (10, "Altura del hueco entre los pies"),
    "AlturaTravesano": (13, "Altura de la cara de abajo del travesaño entre las patas"),
    "AltoTravesano": (12, "Alto del travesaño entre las patas"),
}
SILLA = {
    "Largo": (24, "Ancho del asiento"),
    "Fondo": (20, "Fondo del asiento y ancho de las patas"),
    "Alto": (14, "Altura del asiento (cara superior)"),
    "AltoRespaldo": (47, "Altura total del respaldo"),
    "RecesoPata": (0, "Distancia del lado del asiento a la pata"),
    "AnchoPie": (4, "Ancho de cada pie de la pata"),
    "AltoHueco": (5, "Altura del hueco entre los pies"),
}


OBSOLETOS = ("Copias", "PosX", "PosY", "Separacion")   # de cuando iban todos en el castillo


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
        tipo = {"PosX": "App::PropertyDistance", "PosY": "App::PropertyDistance"}.get(
            prop, "App::PropertyLength")
        vs.addProperty(tipo, prop, "Base", ayuda)
        setattr(vs, prop, valor)
        nuevos += 1
    for prop in OBSOLETOS:
        if prop not in params and prop in vs.PropertiesList:
            nuevos += bool(vs.removeProperty(prop))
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
        if expr and expr not in ("0", "0 mm"):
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


def tablero_con_patas(doc, vs, tablero, pata):
    """Tablero horizontal sobre dos patas verticales con pies (banco, mesa, silla).

    `tablero` = nombre de la pieza; `pata` = (pata izquierda, simétrica).
    """
    B = f"<<{vs}>>"
    asiento = extruir(doc, tablero, sketch_poligono(
        doc, tablero, PLANO_XY, ("0", "0", f"{MESA_Z} + {B}.Alto - {G}"),
        [("0", "0"), (f"{B}.Largo", "0"), (f"{B}.Largo", f"{B}.Fondo"), ("0", f"{B}.Fondo")]))
    alto_pata = f"{B}.Alto - {G}"
    izq = extruir(doc, pata[0], sketch_poligono(
        doc, pata[0], PLANO_YZ, (f"{B}.RecesoPata", "0", MESA_Z),
        [("0", "0"), (f"{B}.AnchoPie", "0"), (f"{B}.AnchoPie", f"{B}.AltoHueco"),
         (f"{B}.Fondo - {B}.AnchoPie", f"{B}.AltoHueco"), (f"{B}.Fondo - {B}.AnchoPie", "0"),
         (f"{B}.Fondo", "0"), (f"{B}.Fondo", alto_pata), ("0", alto_pata)]))
    der = simetria(doc, pata[1], izq, V(1, 0, 0), "x", f"{B}.Largo / 2")
    return [asiento, izq, der]


def travesano(doc, vs, nombre):
    """Travesaño entre las dos patas de `tablero_con_patas`, centrado en su ancho.

    Placa vertical (normal −Y: el sketch va en su cara de detrás) que va de la
    cara interior de una pata a la de la otra; las lengüetas que las atraviesan
    las pone juntas.py.
    """
    B = f"<<{vs}>>"
    x0, x1 = f"{B}.RecesoPata + {G}", f"{B}.Largo - {B}.RecesoPata - {G}"
    z0, z1 = f"{B}.AlturaTravesano", f"{B}.AlturaTravesano + {B}.AltoTravesano"
    return [extruir(doc, nombre, sketch_poligono(
        doc, nombre, PLANO_XZ, ("0", f"({B}.Fondo + {G}) / 2", MESA_Z),
        [(x0, z0), (x1, z0), (x1, z1), (x0, z1)]))]


def comprobar_travesano(doc, vs):
    """El travesaño debe ir en la parte maciza de las patas.

    Entre la mortaja y el hueco de los pies, y entre la mortaja y el tablero,
    deja al menos un grosor de madera: un puente más fino se rompe.
    """
    obj = fc_comun.varset(doc, vs)
    grosor = valor(obj, G)
    v = {p: float(getattr(obj, p)) for p in ("Alto", "AltoHueco", "AlturaTravesano", "AltoTravesano")}
    abajo, arriba = v["AlturaTravesano"], v["AlturaTravesano"] + v["AltoTravesano"]
    minimo, maximo = v["AltoHueco"] + grosor, v["Alto"] - 2 * grosor
    if v["AltoTravesano"] <= 0 or abajo < minimo - 1e-6 or arriba > maximo + 1e-6:
        raise RuntimeError(
            f"{vs}: el travesaño (de {abajo:g} a {arriba:g} mm) debe ir entre {minimo:g} y "
            f"{maximo:g} mm de altura (un grosor de madera por encima del hueco de los pies y "
            f"por debajo del tablero): cambia AlturaTravesano o AltoTravesano")


def crear_banco(doc):
    return tablero_con_patas(doc, "Banco", "AsientoBanco", ("PataBanco", "PataBancoDer"))


def crear_travesano_banco(doc):
    return travesano(doc, "Banco", "TravesanoBanco")


def crear_mesa(doc):
    return tablero_con_patas(doc, "Mesa", "TableroMesa", ("PataMesa", "PataMesaDer"))


def crear_travesano_mesa(doc):
    return travesano(doc, "Mesa", "TravesanoMesa")


def crear_silla(doc):
    S = "<<Silla>>"
    objs = tablero_con_patas(doc, "Silla", "AsientoSilla", ("PataSilla", "PataSillaDer"))
    # Respaldo detrás del asiento y de las patas, desde la mesa. Normal −Y:
    # el sketch va en su cara trasera.
    respaldo = extruir(doc, "RespaldoSilla", sketch_poligono(
        doc, "RespaldoSilla", PLANO_XZ, ("0", f"{S}.Fondo + {G}", MESA_Z),
        [("0", "0"), (f"{S}.Largo", "0"), (f"{S}.Largo", f"{S}.AltoRespaldo"),
         ("0", f"{S}.AltoRespaldo")]))
    return objs + [respaldo]


def crear_abrevadero(doc):
    A = "<<Abrevadero>>"
    fondo = extruir(doc, "FondoAbrevadero", sketch_poligono(
        doc, "FondoAbrevadero", PLANO_XY, ("0", "0", MESA_Z),
        [("0", "0"), (f"{A}.Largo", "0"), (f"{A}.Largo", f"{A}.Ancho"), ("0", f"{A}.Ancho")]))
    # La normal del plano XZ es −Y: el sketch va en la cara interior.
    lateral = extruir(doc, "LateralAbrevadero", sketch_poligono(
        doc, "LateralAbrevadero", PLANO_XZ, ("0", G, MESA_Z),
        [("0", G), (f"{A}.Largo", G), (f"{A}.Largo", f"{A}.Alto"), ("0", f"{A}.Alto")]))
    extremo = extruir(doc, "ExtremoAbrevadero", sketch_poligono(
        doc, "ExtremoAbrevadero", PLANO_YZ, ("0", "0", MESA_Z),
        [(G, G), (f"{A}.Ancho - {G}", G), (f"{A}.Ancho - {G}", f"{A}.Alto"),
         (G, f"{A}.Alto")]))
    lateral_2 = simetria(doc, "LateralAbrevaderoDetras", lateral, V(0, 1, 0), "y", f"{A}.Ancho / 2")
    extremo_2 = simetria(doc, "ExtremoAbrevaderoDer", extremo, V(1, 0, 0), "x", f"{A}.Largo / 2")
    return [fondo, lateral, extremo, lateral_2, extremo_2]


# elemento → (VarSet, parámetros, [(pieza que indica si ya existe, función que la crea)])
ACCESORIOS = {
    "banco": ("Banco", BANCO, [("AsientoBanco", crear_banco),
                               ("TravesanoBanco", crear_travesano_banco)]),
    "abrevadero": ("Abrevadero", ABREVADERO, [("FondoAbrevadero", crear_abrevadero)]),
    "mesa": ("Mesa", MESA, [("TableroMesa", crear_mesa), ("TravesanoMesa", crear_travesano_mesa)]),
    "silla": ("Silla", SILLA, [("AsientoSilla", crear_silla)]),
}


def actualizar(doc, elemento, log=print):
    """Crea las piezas del accesorio que falten. Devuelve el nº de cambios."""
    nombre, params, partes = ACCESORIOS[elemento]
    cambios = asegurar_varset(doc, nombre, params)
    doc.recompute()
    if "AlturaTravesano" in params:
        comprobar_travesano(doc, nombre)
    objs = [o for testigo, crear in partes if doc.getObject(testigo) is None for o in crear(doc)]
    if not objs:
        return cambios
    doc.recompute()
    log(f"  {nombre}: creadas {sum(o.TypeId != 'Sketcher::SketchObject' for o in objs)} piezas.")
    etiquetar.etiquetar(doc)
    doc.recompute()
    sketches = [o.Base for o in objs if o.TypeId == "Part::Extrusion"]
    malos = [o.Label for o in sketches if o.solve() != 0]
    invalidos = [o.Label for o in objs if not o.isValid() or o.Shape.isNull()]
    if malos or invalidos:
        raise RuntimeError(f"Sketches con problemas: {malos}; objetos inválidos: {invalidos}")
    return cambios + len(objs)


# --- Figuras Playmobil de referencia ------------------------------------------------

P = "<<Playmobil>>"

COLOR_GUI = (0.95, 0.80, 0.55)   # color piel, solo al crearlas desde la GUI

PLAYMOBIL = {
    "AltoTotal": (75, "Altura total de pie, con el pelo"),
    "AltoPiernas": (27, "De la suela a la cintura (bloque de las piernas)"),
    "AltoCadera": (23, "De la suela al eje de giro de las piernas"),
    "AnchoPiernas": (20, "Ancho de las dos piernas juntas"),
    "FondoPiernas": (12, "Fondo de las piernas"),
    "LargoPie": (16, "Fondo de los pies (sobresalen por delante)"),
    "AltoPie": (5, "Altura de los pies"),
    "AltoTorso": (22, "De la cintura a los hombros"),
    "AnchoTorso": (22, "Ancho del torso"),
    "FondoTorso": (12, "Fondo del torso"),
    "AnchoBrazo": (5, "Ancho de cada brazo"),
    "FondoBrazo": (8, "Fondo de cada brazo"),
    "LargoBrazo": (22, "Del hombro a la punta de la mano"),
    "AltoCuello": (2, "Altura del cuello"),
    "DiametroCabeza": (19, "Diámetro de la cabeza"),
    "PosX": (-170, "X de la figura de pie (centro)"),
    "PosY": (20, "Y de la figura de pie (centro)"),
}


def primitiva(doc, tipo, nombre, expresiones):
    o = doc.addObject(tipo, nombre)
    o.Label = nombre
    for prop, expr in expresiones.items():
        o.setExpression(prop, expr)
    o.Visibility = False
    return o


def caja(doc, nombre, largo, ancho, alto, x, y, z):
    """Caja con Length/Width/Height en X/Y/Z y esquina en (x, y, z)."""
    return primitiva(doc, "Part::Box", nombre, {
        "Length": largo, "Width": ancho, "Height": alto,
        ".Placement.Base.x": x, ".Placement.Base.y": y, ".Placement.Base.z": z})


def cilindro(doc, nombre, radio, alto, z):
    return primitiva(doc, "Part::Cylinder", nombre, {
        "Radius": radio, "Height": alto, ".Placement.Base.z": z})


def compuesto(doc, nombre, hijos, visible=False):
    c = doc.addObject("Part::Compound", nombre)
    c.Label = nombre
    c.Links = hijos
    c.Visibility = visible
    return c


def etiquetar_referencia(obj):
    obj.addProperty("App::PropertyEnumeration", "Fabricacion", "Fabricacion",
                    "Cómo se fabrica la pieza")
    obj.Fabricacion = ["Laser", "Impresion3D", "Comprado", "Referencia"]
    obj.Fabricacion = "Referencia"


def crear_figura(doc, sentado):
    """Figura de pie (castillo) o sentada en la silla. Devuelve los objetos creados."""
    # Coordenadas locales: origen en el suelo, centrado en las piernas; la
    # figura mira hacia −Y.
    cintura = f"{P}.AltoPiernas"
    hombros = f"{P}.AltoPiernas + {P}.AltoTorso"
    cuello = f"{hombros} + {P}.AltoCuello"
    piernas = [
        caja(doc, "PlaymobilPiernas", f"{P}.AnchoPiernas", f"{P}.FondoPiernas",
             f"{P}.AltoPiernas", f"-{P}.AnchoPiernas / 2", f"-{P}.FondoPiernas / 2", "0"),
        caja(doc, "PlaymobilPies", f"{P}.AnchoPiernas", f"{P}.LargoPie", f"{P}.AltoPie",
             f"-{P}.AnchoPiernas / 2", f"{P}.FondoPiernas / 2 - {P}.LargoPie", "0"),
    ]
    cuerpo = [
        caja(doc, "PlaymobilTorso", f"{P}.AnchoTorso", f"{P}.FondoTorso", f"{P}.AltoTorso",
             f"-{P}.AnchoTorso / 2", f"-{P}.FondoTorso / 2", cintura),
        caja(doc, "PlaymobilBrazoIzq", f"{P}.AnchoBrazo", f"{P}.FondoBrazo", f"{P}.LargoBrazo",
             f"-{P}.AnchoTorso / 2 - {P}.AnchoBrazo", f"-{P}.FondoBrazo / 2",
             f"{hombros} - {P}.LargoBrazo"),
        caja(doc, "PlaymobilBrazoDer", f"{P}.AnchoBrazo", f"{P}.FondoBrazo", f"{P}.LargoBrazo",
             f"{P}.AnchoTorso / 2", f"-{P}.FondoBrazo / 2", f"{hombros} - {P}.LargoBrazo"),
        cilindro(doc, "PlaymobilCuello", f"{P}.DiametroCabeza / 4", f"{P}.AltoCuello", hombros),
        cilindro(doc, "PlaymobilCabeza", f"{P}.DiametroCabeza / 2",
                 f"{P}.AltoTotal - ({cuello})", cuello),
    ]
    cuerpo_c = compuesto(doc, "PlaymobilCuerpo", cuerpo)
    if not sentado:
        piernas_pie = compuesto(doc, "PlaymobilPiernasDePie", piernas)
        figura = compuesto(doc, "PlaymobilDePie", [piernas_pie, cuerpo_c], True)
        figura.setExpression(".Placement.Base.x", f"{P}.PosX")
        figura.setExpression(".Placement.Base.y", f"{P}.PosY")
        figura.setExpression(".Placement.Base.z", MESA_CASTILLO)
        etiquetar_referencia(figura)
        return piernas + cuerpo + [piernas_pie, cuerpo_c, figura]
    # Sentado: las piernas giran −90° alrededor del eje X por la cadera
    # (Base = C − R·C con C = (0, 0, AltoCadera)).
    piernas_sentado = compuesto(doc, "PlaymobilPiernasSentado", piernas)
    piernas_sentado.Placement.Rotation = App.Rotation(V(1, 0, 0), -90)
    piernas_sentado.setExpression(".Placement.Base.y", f"-{P}.AltoCadera")
    piernas_sentado.setExpression(".Placement.Base.z", f"{P}.AltoCadera")
    # Espalda contra el respaldo y la parte baja de las piernas (ya
    # horizontales) apoyada en el asiento. La silla está en el origen, sobre z = 0.
    S = "<<Silla>>"
    figura = compuesto(doc, "PlaymobilSentado", [piernas_sentado, cuerpo_c], True)
    figura.setExpression(".Placement.Base.x", f"{S}.Largo / 2")
    figura.setExpression(".Placement.Base.y", f"{S}.Fondo - {P}.FondoTorso / 2")
    figura.setExpression(".Placement.Base.z", f"{S}.Alto - ({P}.AltoCadera - {P}.FondoPiernas / 2)")
    etiquetar_referencia(figura)
    return piernas + cuerpo + [piernas_sentado, cuerpo_c, figura]


MESA_CASTILLO = "-<<Madera>>.GrosorBase"   # en el castillo, la mesa es la cara de abajo de la base


def actualizar_figura(doc, elemento, log=print):
    """Crea la figura del elemento (de pie en el castillo, sentada en la silla) si falta."""
    sentado = elemento == "silla"
    nombre = "PlaymobilSentado" if sentado else "PlaymobilDePie"
    if doc.getObject(nombre) is not None:
        return 0
    if sentado and fc_comun.varset(doc, "Silla") is None:
        raise RuntimeError("Falta el VarSet Silla: crea antes la silla")
    asegurar_varset(doc, "Playmobil", PLAYMOBIL)
    doc.recompute()
    objs = crear_figura(doc, sentado)
    grupo = doc.getObject("Referencias") or doc.addObject("App::DocumentObjectGroup", "Referencias")
    for o in objs:
        grupo.addObject(o)
    doc.recompute()
    invalidos = [o.Label for o in objs if not o.isValid() or o.Shape.isNull()]
    if invalidos:
        raise RuntimeError(f"Objetos inválidos: {invalidos}")
    if App.GuiUp:
        objs[-1].ViewObject.ShapeColor = COLOR_GUI
    log(f"  {nombre}: figura de referencia creada.")
    return len(objs)


def main():
    con_figura = ("castillo", "silla")
    if comun.ELEMENTO not in ACCESORIOS and comun.ELEMENTO not in con_figura:
        raise SystemExit(f"CASTILLO_ELEMENTO debe ser uno de {', '.join(list(ACCESORIOS) + ['castillo'])}")
    doc = fc_comun.abrir_documento()
    cambios = actualizar(doc, comun.ELEMENTO) if comun.ELEMENTO in ACCESORIOS else 0
    cambios += actualizar_figura(doc, comun.ELEMENTO) if comun.ELEMENTO in con_figura else 0
    if not cambios:
        print("Sin cambios.")
        return
    fc_comun.guardar_conservando_gui(doc, comun.FCSTD)
    print(f"Guardado {comun.FCSTD}.")


if fc_comun.es_script_principal(__file__):
    fc_comun.ejecutar(main)
