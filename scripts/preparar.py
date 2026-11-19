"""Paso 0 del despiece: prepara el modelo de un elemento.

Elemento = CASTILLO_ELEMENTO (por defecto `castillo`), fichero modelos/<elemento>.FCStd.

- Si el fichero no existe (todos menos el castillo), lo crea desde cero.
- Copia los VarSets compartidos (`comun.COMPARTIDOS`: Madera, Laser, tramas…)
  desde el castillo: se editan allí. Añade lo que falte y sobrescribe los
  valores distintos (avisando).
- Quita del VarSet `Laser` los parámetros del corte que ahora están en
  laser.ini (`comun.OBSOLETOS_LASER`: kerf, tablero y corte común), avisando
  si su valor no era el de laser.ini.
- Etiqueta las piezas nuevas (ver etiquetar.py).
- Castillo: crea los VarSets `Laser`, `Silleria`, `Tablazon` y `Suelos` si no
  existen (o les añade los parámetros que falten), regenera las puertas a partir
  de los huecos actuales (crear_puertas.py) y el puente levadizo con su torno
  (crear_puente.py).
- Banco, mesa, silla y abrevadero: crea sus piezas si faltan (crear_accesorios.py);
  la silla lleva una figura Playmobil sentada de referencia.
- Parapeto y ariete: los regenera (crear_asedio.py).
- Belén (adorno de Navidad en capas): lo regenera (crear_belen.py).
- Árbol de Navidad (peana, bolas, estrella y regalos): lo regenera (crear_arbol.py).

Solo guarda el .FCStd si ha cambiado algo. Uso: [CASTILLO_ELEMENTO=silla] freecadcmd scripts/preparar.py
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import FreeCAD as App  # noqa: E402

import comun  # noqa: E402
import crear_accesorios  # noqa: E402
import crear_arbol  # noqa: E402
import crear_asedio  # noqa: E402
import crear_belen  # noqa: E402
import etiquetar  # noqa: E402
import fc_comun  # noqa: E402

# VarSets compartidos que necesita un elemento además de comun.COMPARTIDOS_SIEMPRE
EXTRA_COMPARTIDOS = {"silla": ["Playmobil"], "ariete": ["Hembrilla", "Bisagra", "Playmobil"]}


def quitar_obsoletos_laser(vs, log=print):
    """Quita del VarSet Laser lo que ahora está en laser.ini (no cambia el diseño)."""
    cambios = 0
    laser = None
    for nombre in comun.OBSOLETOS_LASER:
        if vs is None or nombre not in vs.PropertiesList:
            continue
        laser = laser or comun.leer_laser()
        val = getattr(vs, nombre)
        if nombre == "CorteComun":
            nuevo = laser["CorteComun"].get(comun.ELEMENTO, comun.CORTE_COMUN_POR_DEFECTO)
            if bool(val) != (nuevo != "no"):
                log(f"  AVISO: Laser.CorteComun = {bool(val)} ya no se usa: el corte usa [corte_comun] "
                    f"{comun.ELEMENTO} = {nuevo} de laser.ini (cámbialo allí si hace falta)")
            vs.removeProperty(nombre)
            cambios += 1
            continue
        val = float(val.Value) if hasattr(val, "Value") else float(val)
        seccion, clave, _ = comun.PARAMETROS_CORTE[nombre]
        if abs(val - laser[nombre]) > 1e-9:
            log(f"  AVISO: Laser.{nombre} = {val:g} ya no se usa: el corte usa [{seccion}] {clave} = "
                f"{laser[nombre]:g} de laser.ini (cámbialo allí si hace falta)")
        vs.removeProperty(nombre)
        cambios += 1
    return cambios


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
    return cambios + quitar_obsoletos_laser(vs)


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


def propiedades_propias(doc):
    """Propiedades que tiene todo VarSet (Label, Placement…): no se copian."""
    tmp = doc.addObject("App::VarSet", "VarSetTemporal")
    propias = set(tmp.PropertiesList)
    doc.removeObject(tmp.Name)
    return propias


def sincronizar_compartidos(doc, elemento, log=print):
    """Copia del castillo los VarSets compartidos que use este elemento."""
    if not os.path.exists(comun.fcstd_elemento("castillo")):
        raise RuntimeError(f"falta {comun.fcstd_elemento('castillo')}: los VarSets compartidos se leen de él")
    castillo = App.openDocument(comun.fcstd_elemento("castillo"), hidden=True)
    try:
        propias = propiedades_propias(doc)
        quiere = comun.COMPARTIDOS_SIEMPRE + EXTRA_COMPARTIDOS.get(elemento, [])
        cambios = 0
        for nombre in comun.COMPARTIDOS:
            src = fc_comun.varset(castillo, nombre)
            dst = fc_comun.varset(doc, nombre)
            if src is None or (dst is None and nombre not in quiere):
                continue
            if dst is None:
                dst = doc.addObject("App::VarSet", src.Name)
                dst.Label = nombre
                cambios += 1
            for prop in src.PropertiesList:
                if prop in propias or (nombre == "Laser" and prop in comun.OBSOLETOS_LASER):
                    continue
                valor = getattr(src, prop)
                if prop not in dst.PropertiesList:
                    dst.addProperty(src.getTypeIdOfProperty(prop), prop, src.getGroupOfProperty(prop),
                                    src.getDocumentationOfProperty(prop))
                    setattr(dst, prop, valor)
                    cambios += 1
                    continue
                actual = getattr(dst, prop)
                if str(actual) != str(valor):
                    log(f"  {nombre}.{prop}: {actual} → {valor} (se edita en castillo.FCStd)")
                    setattr(dst, prop, valor)
                    cambios += 1
        cambios += quitar_obsoletos_laser(fc_comun.varset(doc, "Laser"), log)
        return cambios
    finally:
        App.closeDocument(castillo.Name)


def main():
    elemento = comun.ELEMENTO
    if elemento not in comun.ELEMENTOS:
        raise SystemExit(f"elemento desconocido «{elemento}»; hay: {', '.join(comun.ELEMENTOS)}")
    nuevo = not os.path.exists(comun.FCSTD)
    if nuevo and elemento == "castillo":
        raise SystemExit(f"falta el modelo del castillo: {comun.FCSTD}")
    if nuevo:
        print(f"Creando {os.path.relpath(comun.FCSTD, comun.RAIZ)}...")
        os.makedirs(os.path.dirname(comun.FCSTD), exist_ok=True)
        doc = App.newDocument(elemento)
    else:
        doc = fc_comun.abrir_documento()
    cambios = 0
    if elemento == "castillo":
        import crear_puente
        import crear_puertas
        cambios += etiquetar.etiquetar(doc) + asegurar_varset_laser(doc)
        cambios += asegurar_varset(doc, "Silleria", comun.PARAMETROS_SILLERIA)
        cambios += asegurar_varset(doc, "Tablazon", comun.PARAMETROS_TABLAZON)
        cambios += asegurar_varset(doc, "Suelos", comun.PARAMETROS_SUELOS)
        cambios += crear_puertas.actualizar(doc)
        cambios += crear_puente.actualizar(doc)
        cambios += crear_accesorios.actualizar_figura(doc, elemento)
    else:
        cambios += sincronizar_compartidos(doc, elemento)
        doc.recompute()
        if elemento in crear_accesorios.ACCESORIOS:
            cambios += crear_accesorios.actualizar(doc, elemento)
        elif elemento in crear_asedio.VARSET:
            cambios += crear_asedio.actualizar(doc, elemento)
        elif elemento == crear_belen.ELEMENTO:
            cambios += crear_belen.actualizar(doc)
        elif elemento == crear_arbol.ELEMENTO:
            cambios += crear_arbol.actualizar(doc)
        elif nuevo:
            raise SystemExit(f"no sé crear el modelo de «{elemento}»: dibújalo en FreeCAD y guárdalo "
                             f"como {os.path.relpath(comun.FCSTD, comun.RAIZ)}")
        if elemento == "silla":
            cambios += crear_accesorios.actualizar_figura(doc, elemento)
        cambios += etiquetar.etiquetar(doc)
    if nuevo:
        doc.recompute()
        doc.saveAs(comun.FCSTD)
        print(f"Modelo creado: {os.path.relpath(comun.FCSTD, comun.RAIZ)}.")
    elif cambios:
        doc.recompute()
        fc_comun.guardar_conservando_gui(doc, comun.FCSTD)
        print(f"Modelo actualizado ({cambios} cambios) y guardado.")
    else:
        print("Modelo ya preparado; sin cambios.")


if fc_comun.es_script_principal(__file__):
    fc_comun.ejecutar(main)
