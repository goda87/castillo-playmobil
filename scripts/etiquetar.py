"""Etiqueta cada pieza del castillo con su tipo de fabricación.

Añade a cada objeto con forma (extrusiones, simetrías y arrays) las
propiedades del grupo ``Fabricacion`` descritas en AGENTS.md (tarea 1).
Es idempotente: solo crea las propiedades que faltan y nunca sobrescribe
valores ya existentes, así que se puede volver a ejecutar tras modificar
el diseño.

Uso:
  - Sin GUI (abre, etiqueta y guarda el fichero):
        freecadcmd scripts/etiquetar.py
    Otro fichero: variable de entorno CASTILLO_FCSTD=/ruta/al.FCStd
  - Desde la GUI con el documento abierto: Macro > Macros... > ejecutar
    este fichero. Etiqueta el documento activo y NO guarda; guarda tú.
"""

import os
import sys
import zipfile

import FreeCAD as App

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comun  # noqa: E402

GRUPO = "Fabricacion"
TIPOS = ["Laser", "Impresion3D", "Comprado", "Referencia"]
TIPO_POR_DEFECTO = "Laser"
DESMONTABLES = {"FachadaIzquierda"}

RUTA_POR_DEFECTO = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "..",
    "Castillo-playmobil-constraints.FCStd",
)


def es_array(obj):
    proxy = getattr(obj, "Proxy", None)
    return proxy is not None and type(proxy).__name__ == "Array"


def es_pieza(obj):
    return obj.TypeId in ("Part::Extrusion", "Part::Mirroring") or es_array(obj)


def expresion_grosor(obj):
    if obj.TypeId == "Part::Extrusion":
        return "abs(LengthFwd) + abs(LengthRev)"
    if obj.TypeId == "Part::Mirroring":
        return obj.Source.Name + ".Grosor"
    return obj.Base.Name + ".Grosor"


def anadir(obj, tipo, nombre, doc, valor, opciones=TIPOS):
    if nombre in obj.PropertiesList:
        # una enumeración ya creada recibe las opciones nuevas (p. ej. tramas nuevas)
        if tipo == "App::PropertyEnumeration" and obj.getEnumerationsOfProperty(nombre) != opciones:
            actual = getattr(obj, nombre)
            setattr(obj, nombre, opciones)
            setattr(obj, nombre, actual if actual in opciones else valor)
            return True
        return False
    obj.addProperty(tipo, nombre, GRUPO, doc)
    if tipo == "App::PropertyEnumeration":
        setattr(obj, nombre, opciones)
    setattr(obj, nombre, valor)
    return True


def etiquetar(doc):
    piezas = [o for o in doc.Objects if es_pieza(o)]
    nuevas = []
    anadidas = 0   # propiedades añadidas a piezas ya etiquetadas
    for obj in piezas:
        creada = anadir(obj, "App::PropertyEnumeration", "Fabricacion",
                        "Cómo se fabrica la pieza", TIPO_POR_DEFECTO)
        anadir(obj, "App::PropertyLength", "Grosor",
               "Grosor del material (mm)", 0)
        anadir(obj, "App::PropertyBool", "Grabado",
               "La cara exterior lleva trama de piedra", False)
        anadidas += anadir(obj, "App::PropertyEnumeration", "Trama",
               "Trama grabada (si Grabado): Silleria, Puerta, Tablero, Viga, Losas, Tarima o Tablones", "Silleria",
               comun.TRAMAS)
        anadidas += anadir(obj, "App::PropertyBool", "DosCaras",
               "Se graban las dos caras (segunda pasada del láser con el tablero volteado)", False)
        anadir(obj, "App::PropertyBool", "Desmontable",
               "La pieza no se pega (se sujeta con imanes)",
               obj.Name in DESMONTABLES)
        anadir(obj, "App::PropertyInteger", "PasoMontaje",
               "Paso de montaje (0 = sin asignar)", 0)
        anadir(obj, "App::PropertyString", "NotaMontaje",
               "Nota para las instrucciones de montaje", "")
        if creada:
            nuevas.append(obj)

    # Las expresiones se asignan después: las simetrías y arrays leen el
    # Grosor de su origen, que debe existir ya.
    for obj in piezas:
        if not any(path == "Grosor" for path, _ in obj.ExpressionEngine):
            obj.setExpression("Grosor", expresion_grosor(obj))
    doc.recompute()

    for obj in piezas:
        marca = "+" if obj in nuevas else " "
        print(f"{marca} {obj.Name:28} {obj.Label:28} {obj.Fabricacion:11} "
              f"{obj.Grosor.Value:4.1f} mm"
              f"{'  desmontable' if obj.Desmontable else ''}")
    print(f"{len(piezas)} piezas, {len(nuevas)} etiquetadas ahora.")
    return len(nuevas) + anadidas


def guardar_conservando_gui(doc, ruta):
    # Sin GUI, FreeCAD guarda el .FCStd sin GuiDocument.xml y se pierden
    # colores, visibilidad y cámara: se reinserta el original.
    with zipfile.ZipFile(ruta) as z:
        gui = z.read("GuiDocument.xml") if "GuiDocument.xml" in z.namelist() else None
    doc.save()
    if gui is None:
        return
    with zipfile.ZipFile(ruta, "a", zipfile.ZIP_DEFLATED) as z:
        if "GuiDocument.xml" not in z.namelist():
            z.writestr("GuiDocument.xml", gui)


def main():
    gui = App.GuiUp and App.ActiveDocument is not None
    if gui:
        etiquetar(App.ActiveDocument)
        print("Documento etiquetado; recuerda guardarlo.")
        return
    ruta = os.path.abspath(os.environ.get("CASTILLO_FCSTD", RUTA_POR_DEFECTO))
    doc = App.openDocument(ruta)
    etiquetar(doc)
    guardar_conservando_gui(doc, ruta)
    App.closeDocument(doc.Name)
    print(f"Guardado {ruta}")


if __name__ == "__main__" or any(
        os.path.abspath(a) == os.path.abspath(__file__) for a in __import__("sys").argv[1:]):
    main()
