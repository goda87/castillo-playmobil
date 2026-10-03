"""Utilidades comunes que necesitan FreeCAD (ejecutar con freecadcmd)."""

import os
import subprocess
import sys
import zipfile

import FreeCAD as App
import Part

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comun  # noqa: E402

V = App.Vector
EPS = 1e-6


def es_script_principal(archivo):
    """freecadcmd no pone __name__ == "__main__": se compara con argv."""
    return any(os.path.abspath(a) == os.path.abspath(archivo) for a in sys.argv[1:])


def ejecutar(main):
    """Ejecuta main() y termina el proceso con código != 0 si falla.

    freecadcmd devuelve 0 aunque el script lance una excepción, así que se
    fuerza el código de salida para que build.py detecte los fallos.
    """
    import traceback
    try:
        codigo = main() or 0
    except SystemExit as e:
        codigo = e.code if isinstance(e.code, int) else 1
    except Exception:
        traceback.print_exc()
        codigo = 1
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(codigo)


def args_script():
    """Argumentos tras '--' en `freecadcmd script.py -- args`."""
    return sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []


def abrir_documento(ruta=comun.FCSTD):
    return App.openDocument(ruta, hidden=True)


def fichero_abierto_en_gui(ruta=comun.FCSTD):
    try:
        salida = subprocess.run(["pgrep", "-a", "-i", "freecad"], capture_output=True,
                                text=True).stdout
    except OSError:
        return False
    nombre = os.path.basename(ruta)
    return any(nombre in linea and "freecadcmd" not in linea for linea in salida.splitlines())


def guardar_conservando_gui(doc, ruta):
    """Guarda sin GUI reinsertando GuiDocument.xml (colores, visibilidad...)."""
    if fichero_abierto_en_gui(ruta):
        raise RuntimeError(f"{ruta} está abierto en FreeCAD; ciérralo antes de modificarlo.")
    with zipfile.ZipFile(ruta) as z:
        gui = z.read("GuiDocument.xml") if "GuiDocument.xml" in z.namelist() else None
    doc.save()
    if gui is None:
        return
    with zipfile.ZipFile(ruta, "a", zipfile.ZIP_DEFLATED) as z:
        if "GuiDocument.xml" not in z.namelist():
            z.writestr("GuiDocument.xml", gui)


def varset(doc, label):
    for o in doc.Objects:
        if o.TypeId == "App::VarSet" and o.Label == label:
            return o
    return None


def parametros_laser(doc):
    vs = varset(doc, "Laser")
    p = {k: v for k, (v, _) in comun.PARAMETROS_LASER.items()}
    p["CorteComun"] = comun.CORTE_COMUN_POR_DEFECTO
    if vs is not None:
        for k in list(p):
            if hasattr(vs, k):
                val = getattr(vs, k)
                p[k] = float(val.Value) if hasattr(val, "Value") else val
    return p


# --- Piezas físicas -----------------------------------------------------------

def es_array(obj):
    proxy = getattr(obj, "Proxy", None)
    return proxy is not None and type(proxy).__name__ == "Array"


def bases_de_arrays(doc):
    """Extrusiones base de un array: ya están incluidas en él."""
    return {o.Base.Name for o in doc.Objects if es_array(o) and o.Base is not None}


def objetos_fabricables(doc):
    excluir = bases_de_arrays(doc)
    return [o for o in doc.Objects
            if hasattr(o, "Fabricacion") and o.Name not in excluir and not o.Shape.isNull()]


def taladros(doc):
    """{nombre de objeto: [formas a restarle]} de los objetos con la propiedad `Taladra`
    (p. ej. los agujeros de las cadenas del puente levadizo en el suelo de la terraza)."""
    resultado = {}
    for o in objetos_fabricables(doc):
        for nombre in getattr(o, "Taladra", None) or []:
            resultado.setdefault(nombre, []).append(o.Shape)
    return resultado


def taladrar(solido, formas):
    for f in formas:
        if solido.BoundBox.intersect(f.BoundBox):
            resto = solido.cut(f).Solids
            if len(resto) != 1:
                raise RuntimeError("un taladro parte una pieza en dos")
            solido = resto[0]
    return solido


def piezas_fisicas(doc, tipo="Laser"):
    """Lista de dicts: una entrada por sólido físico a fabricar (ya taladrado)."""
    piezas = []
    agujeros = taladros(doc)
    for obj in objetos_fabricables(doc):
        if obj.Fabricacion != tipo:
            continue
        solidos = [taladrar(s, agujeros.get(obj.Name, [])) for s in obj.Shape.Solids]
        for i, s in enumerate(solidos):
            piezas.append({
                "objeto": obj.Name,
                "label": obj.Label,
                "indice": i,
                "nombre": obj.Label + (f"#{i}" if len(solidos) > 1 else ""),
                "grosor": float(obj.Grosor.Value),
                "desmontable": bool(obj.Desmontable),
                "grabado": bool(obj.Grabado),
                "paso": int(obj.PasoMontaje),
                "nota": obj.NotaMontaje,
                "despues": list(getattr(obj, "MontarDespues", [])),
                "solido": s.copy(),
            })
    for n, p in enumerate(piezas, 1):
        p["id"] = f"P{n:03d}"
        p["numero"] = n
    # MontarDespues (nombres de objeto) → ids de las piezas que van antes
    por_objeto = {}
    for p in piezas:
        por_objeto.setdefault(p["objeto"], []).append(p["id"])
    for p in piezas:
        p["despues_de"] = [i for o in p.pop("despues") for i in por_objeto.get(o, [])]
    return piezas


def precedencias(piezas):
    """{id: ids que deben estar montados antes} a partir de `despues_de`."""
    return {p["id"]: set(p["despues_de"]) for p in piezas if p.get("despues_de")}


def normal_placa(solido):
    """Normal de la placa: la de su mayor cara plana."""
    caras = [f for f in solido.Faces if f.Surface.TypeId == "Part::GeomPlane"]
    cara = max(caras, key=lambda f: f.Area)
    n = cara.normalAt(0, 0)
    n.normalize()
    return n


def espesor_segun(solido, n):
    ds = [v.Point.dot(n) for v in solido.Vertexes]
    return min(ds), max(ds)


def marco_local(solido, centro_castillo):
    """Placement local→global de una placa.

    z local = normal de la placa apuntando al interior del castillo (esa
    cara queda hacia arriba en el tablero y lleva el número de pieza).
    y local = vertical global proyectada (paredes "de pie" en el tablero).
    El origen deja la pieza en x, y >= 0 y z en [0, grosor].
    """
    n = normal_placa(solido)
    c = solido.BoundBox.Center
    if (centro_castillo - c).dot(n) < 0:
        n = -n
    ref = V(0, 0, 1)
    y = ref - n * ref.dot(n)
    if y.Length < 1e-6:
        y = V(0, 1, 0) - n * n.y
    y.normalize()
    x = y.cross(n)
    x.normalize()
    rot = App.Rotation(x, y, n, "ZXY")
    pl = App.Placement(V(), rot)
    bb = transformar(solido, pl.inverse()).BoundBox
    pl = App.Placement(rot.multVec(V(bb.XMin, bb.YMin, bb.ZMin)), rot)
    return pl, n


def matriz_lista(placement):
    m = placement.toMatrix()
    return [[m.A11, m.A12, m.A13, m.A14], [m.A21, m.A22, m.A23, m.A24],
            [m.A31, m.A32, m.A33, m.A34], [0.0, 0.0, 0.0, 1.0]]


def placement_de_lista(lst):
    m = App.Matrix(*[v for fila in lst for v in fila])
    return App.Placement(m)


def transformar(forma, placement):
    """Copia de la forma movida rígidamente (conserva tipos de superficie)."""
    f = forma.copy()
    f.transformShape(placement.toMatrix())
    return f


def a_global(forma_local, placement):
    return transformar(forma_local, placement)


def a_local(forma_global, placement):
    return transformar(forma_global, placement.inverse())


def cargar_piezas_locales(manifiesto):
    """Devuelve {id: forma local} leyendo out/piezas/<id>.brep."""
    formas = {}
    for p in manifiesto["piezas"]:
        s = Part.Shape()
        s.read(os.path.join(comun.DIR_PIEZAS, p["id"] + ".brep"))
        formas[p["id"]] = s
    return formas
