"""Paso 0: prepara el modelo para el build.

- Etiqueta las piezas nuevas (ver etiquetar.py).
- Crea los VarSets `Laser` (parámetros de corte) y `Silleria` (trama de
  piedra) si no existen, o añade los parámetros que falten.
- Regenera las puertas a partir de los huecos actuales (crear_puertas.py).
- Regenera el puente levadizo y su torno (crear_puente.py).
- Regenera las máquinas de asedio: parapetos y ariete (crear_asedio.py).

Solo guarda el .FCStd si ha cambiado algo. Uso: freecadcmd scripts/preparar.py
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import comun  # noqa: E402
import crear_asedio  # noqa: E402
import crear_puente  # noqa: E402
import crear_puertas  # noqa: E402
import etiquetar  # noqa: E402
import fc_comun  # noqa: E402


def asegurar_varset_laser(doc):
    cambios = 0
    vs = fc_comun.varset(doc, "Laser")
    if vs is None:
        vs = doc.addObject("App::VarSet", "VarSetLaser")
        vs.Label = "Laser"
        cambios += 1
    for nombre, (valor, ayuda) in comun.PARAMETROS_LASER.items():
        if not hasattr(vs, nombre):
            vs.addProperty("App::PropertyLength", nombre, "Laser", ayuda)
            setattr(vs, nombre, valor)
            cambios += 1
    if not hasattr(vs, "CorteComun"):
        vs.addProperty("App::PropertyBool", "CorteComun", "Laser",
                       "Cortar una sola vez los bordes compartidos por juntas de peine")
        vs.CorteComun = comun.CORTE_COMUN_POR_DEFECTO
        cambios += 1
    return cambios


def asegurar_varset(doc, nombre_vs, parametros):
    """Crea el VarSet `nombre_vs` y le añade los parámetros que falten (no toca los demás)."""
    cambios = 0
    vs = fc_comun.varset(doc, nombre_vs)
    if vs is None:
        vs = doc.addObject("App::VarSet", "VarSet" + nombre_vs)
        vs.Label = nombre_vs
        cambios += 1
    for nombre, (valor, tipo, ayuda) in parametros.items():
        if not hasattr(vs, nombre):
            vs.addProperty(tipo, nombre, nombre_vs, ayuda)
            setattr(vs, nombre, valor)
            cambios += 1
    return cambios


def main():
    doc = fc_comun.abrir_documento()
    cambios = etiquetar.etiquetar(doc) + asegurar_varset_laser(doc)
    cambios += asegurar_varset(doc, "Silleria", comun.PARAMETROS_SILLERIA)
    cambios += asegurar_varset(doc, "Tablazon", comun.PARAMETROS_TABLAZON)
    cambios += asegurar_varset(doc, "Suelos", comun.PARAMETROS_SUELOS)
    cambios += crear_puertas.actualizar(doc)
    cambios += crear_puente.actualizar(doc)
    cambios += crear_asedio.actualizar(doc)
    if cambios:
        doc.recompute()
        fc_comun.guardar_conservando_gui(doc, comun.FCSTD)
        print(f"Modelo actualizado ({cambios} cambios) y guardado.")
    else:
        print("Modelo ya preparado; sin cambios.")


if fc_comun.es_script_principal(__file__):
    fc_comun.ejecutar(main)
