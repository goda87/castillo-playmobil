"""Añade figuras Playmobil de referencia (no se fabrican) para comprobar la escala.

La figura se modela con primitivas (cajas y cilindros) a partir de las
medidas del VarSet `Playmobil`, aproximadas para la figura adulta estándar
de 75 mm. Conviene medir una figura real y corregirlas.

Se crean dos figuras que comparten las mismas piezas:
  - `PlaymobilDePie`: de pie sobre la mesa, entre los accesorios.
  - `PlaymobilSentado`: sentado en la primera silla (sigue al VarSet
    `Silla`). Las piernas de un Playmobil no doblan la rodilla: al sentarse
    giran 90° en la cadera y quedan horizontales.

Ambas llevan `Fabricacion = Referencia`: los scripts de build las ignoran.
Idempotente: si ya existe el VarSet `Playmobil` no hace nada.
Uso (después de crear_accesorios.py):
  - Sin GUI (abre, crea y guarda): freecadcmd scripts/crear_playmobil.py
  - Desde la GUI con el documento abierto: Macro > Macros... > ejecutar este
    fichero. Crea las figuras en el documento activo y NO guarda.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import FreeCAD as App  # noqa: E402

import comun  # noqa: E402
import fc_comun  # noqa: E402
from crear_accesorios import MESA_Z, asegurar_varset  # noqa: E402

V = App.Vector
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


def crear(doc):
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
    piernas_pie = compuesto(doc, "PlaymobilPiernasDePie", piernas)
    # Sentado: las piernas giran −90° alrededor del eje X por la cadera
    # (Base = C − R·C con C = (0, 0, AltoCadera)).
    piernas_sentado = compuesto(doc, "PlaymobilPiernasSentado", piernas)
    piernas_sentado.Placement.Rotation = App.Rotation(V(1, 0, 0), -90)
    piernas_sentado.setExpression(".Placement.Base.y", f"-{P}.AltoCadera")
    piernas_sentado.setExpression(".Placement.Base.z", f"{P}.AltoCadera")
    cuerpo_c = compuesto(doc, "PlaymobilCuerpo", cuerpo)

    de_pie = compuesto(doc, "PlaymobilDePie", [piernas_pie, cuerpo_c], True)
    de_pie.setExpression(".Placement.Base.x", f"{P}.PosX")
    de_pie.setExpression(".Placement.Base.y", f"{P}.PosY")
    de_pie.setExpression(".Placement.Base.z", MESA_Z)

    # En la primera silla: espalda contra el respaldo y la parte baja de las
    # piernas (ya horizontales) apoyada en el asiento.
    S = "<<Silla>>"
    sentado = compuesto(doc, "PlaymobilSentado", [piernas_sentado, cuerpo_c], True)
    sentado.setExpression(".Placement.Base.x", f"{S}.PosX + {S}.Largo / 2")
    sentado.setExpression(".Placement.Base.y", f"{S}.PosY + {S}.Fondo - {P}.FondoTorso / 2")
    sentado.setExpression(".Placement.Base.z",
                          f"{MESA_Z} + {S}.Alto - ({P}.AltoCadera - {P}.FondoPiernas / 2)")
    for o in (de_pie, sentado):
        etiquetar_referencia(o)
    return piernas + cuerpo + [piernas_pie, piernas_sentado, cuerpo_c, de_pie, sentado]


def main():
    gui = App.GuiUp and App.ActiveDocument is not None
    doc = App.ActiveDocument if gui else fc_comun.abrir_documento()
    if fc_comun.varset(doc, "Playmobil") is not None:
        print("Playmobil: ya existe, sin cambios.")
        return
    if fc_comun.varset(doc, "Silla") is None:
        raise RuntimeError("Falta el VarSet Silla: ejecuta antes crear_accesorios.py")
    asegurar_varset(doc, "Playmobil", PLAYMOBIL)
    doc.recompute()
    objs = crear(doc)
    grupo = doc.addObject("App::DocumentObjectGroup", "Referencias")
    for o in objs:
        grupo.addObject(o)
    doc.recompute()
    invalidos = [o.Label for o in objs if not o.isValid() or o.Shape.isNull()]
    if invalidos:
        raise RuntimeError(f"Objetos inválidos: {invalidos}")
    if gui:
        for o in objs[-2:]:
            o.ViewObject.ShapeColor = COLOR_GUI
        print("Figuras de referencia creadas; recuerda guardar el documento.")
        return
    fc_comun.guardar_conservando_gui(doc, comun.FCSTD)
    print(f"Creadas las figuras de referencia ({len(objs)} objetos); guardado {comun.FCSTD}.")


if App.GuiUp:
    main()
elif fc_comun.es_script_principal(__file__):
    fc_comun.ejecutar(main)
