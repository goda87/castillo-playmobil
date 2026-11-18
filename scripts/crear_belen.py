"""Belén: adorno de Navidad en capas de madera de 3 mm, para colgar del árbol.

Juguete suelto como los accesorios: un modelo propio (modelos/belen.FCStd) con
una sola unidad de pie sobre la mesa (z = 0), en el origen, mirando hacia −Y;
cuántos se cortan lo dice el pedido. Se genera a partir del VarSet `Belen` (más
`Madera`, que se edita en el castillo); `preparar.py` lo regenera en cada build.
No editar a mano los objetos del grupo `Belen`: se sobrescriben.

Visto de frente y de lado:

            _O_                      lazo de cordel
          /     \                     |
        /  *  /\  \     estrella      |▌▌▌▌▌  cinco capas pegadas, de atrás
       | ¥¥  /__\  |    palmeras,      ▌▌▌▌▌  adelante: fondo (el cielo, se pinta
       | ¥ ^^|ºº|  |    establo,       ▌▌▌▌▌  de azul), lejos (+ estrella),
       |~~~~~~~~~~~|    Reyes y        ▌▌▌▌▌  establo, Reyes y frente
        \_________/     ovejas         ▌▌▌▌▌

- Cada capa es un disco de `Diametro` con la escena recortada dentro de un
  marco de `AnchoMarco`: las siluetas quedan unidas al marco y la capa es una
  sola pieza. Las siluetas (belen_escena.py) están dibujadas para Ø120 y se
  escalan con el diámetro; el marco y el colgador, no.
- La estrella es una pieza suelta pegada al fondo, al nivel de las palmeras.
- Todas las capas llevan arriba el colgador con su agujero; un cordel comprado
  pasa por él y hace el lazo.
- Las capas se pegan cara con cara: no llevan juntas (juntas.py las lista como
  «se pegan»). No hay trama grabada: la madera se pinta o se tiñe.

El script falla con un error claro si alguna silueta queda más fina que
`AnchoMinimo` (en un diámetro pequeño las patas de los animales no se pueden
cortar), si una capa se parte en trozos, si la estrella toca las palmeras o si
el cordel roza el agujero.

Uso: CASTILLO_ELEMENTO=belen freecadcmd scripts/crear_belen.py   (o desde preparar.py)
"""

import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import FreeCAD as App  # noqa: E402
import Part  # noqa: E402

import belen_escena  # noqa: E402
import comun  # noqa: E402
import crear_puertas  # noqa: E402
import fc_comun  # noqa: E402

V = App.Vector
GRUPO = "Belen"
ELEMENTO = "belen"
VARSET = "Belen"
PARAMETROS = {
    "Diametro": (120, "Diámetro del adorno: la escena se escala con él (el marco y el colgador, no)"),
    "AnchoMarco": (6, "Ancho del marco redondo que rodea la escena en todas las capas"),
    "AnchoMinimo": (2, "Lo más fino que puede quedar un trozo de silueta (patas, cayado…): "
                       "el script falla si la escena lleva algo más fino"),
    "DiametroAgujero": (4, "Diámetro del agujero del colgador, por el que pasa el cordel"),
    "MaderaAgujero": (3, "Madera que rodea el agujero del colgador"),
    "GrosorCordel": (1.5, "Grosor del cordel para colgarlo"),
    "AltoLazo": (60, "Alto del lazo de cordel por encima del agujero"),
}
HOLGURA_ESTRELLA = 0.5   # mm entre la estrella y las palmeras de su capa
HOLGURA_CORDEL = 0.2     # mm entre el cordel y el borde del agujero

# Partes: las capas de belen_escena.CAPAS, la estrella y el cordel, en orden de montaje (es
# el de los objetos en el modelo: los números de pieza siguen ese orden, BE1 = el fondo).
# parte → (fabricación, capa en la que va: 0 = la de delante)
PARTES = {
    "Fondo": ("Laser", 4),
    "Lejos": ("Laser", 3),
    "Estrella": ("Laser", 3),
    "Establo": ("Laser", 2),
    "Reyes": ("Laser", 1),
    "Frente": ("Laser", 0),
    "Cordel": ("Comprado", None),
}
NOTAS = {
    "Fondo": "El fondo es el cielo: antes de encolar nada, píntalo de azul oscuro por delante "
             "(acrílico, en dos manos finas) y deja que seque. Si quieres, tiñe las demás capas de "
             "tonos de madera distintos, más claras las de atrás: así se ven mejor los planos.",
    "Lejos": "Encola esta capa sobre el fondo con los marcos enrasados. Para alinearlas, pasa un "
             "palillo por el agujero del colgador. Poca cola y bien repartida por el marco y las dunas: "
             "lo que rebose se ve sobre el cielo.",
    "Estrella": "Pega la estrella en el cielo, entre las palmeras y el establo, con la punta larga "
                "hacia abajo, señalando el tejado del establo.",
    "Establo": "La capa del establo, con María, el pesebre y José. Pégala igual, con el palillo en el "
               "agujero del colgador.",
    "Reyes": "Los Reyes Magos en camello, camino del establo.",
    "Frente": "La capa de delante, con las ovejas y la mula. Deja el adorno bajo peso (unos libros) "
              "hasta que seque la cola.",
    "Cordel": "Pasa el cordel por el agujero del colgador y anúdalo haciendo un lazo para colgarlo "
              "del árbol. Si quieres, ensarta antes una cuenta de madera.",
}
# Orden de montaje: de atrás adelante (el planificador no lo deduce: todas las capas salen
# hacia delante o hacia atrás), la estrella sobre el fondo antes de tapar el cielo.
DESPUES = {"Lejos": ["Fondo"], "Estrella": ["Lejos"], "Establo": ["Estrella"],
           "Reyes": ["Establo"], "Frente": ["Reyes"]}
# Pintura o tinte de la cara de delante de cada pieza (la que mira a −Y), como lo propone la
# nota del fondo: el cielo azul y la madera más clara cuanto más lejos. Solo la ven los renders.
PINTURA = {"Fondo": "#1c2f6e", "Lejos": "#dcc8a0", "Estrella": "#f3ead2", "Establo": "#ead9b4",
           "Reyes": "#8a5a36", "Frente": "#c19a6b"}
CARA_PINTADA = V(0, -1, 0)
DIRECCION_CORDEL = V(0, -1, 0)       # se pasa por el agujero desde delante
ANFITRIONES_CORDEL = ["Frente"]      # no toca nada: va cuando están todas las capas


def nombre_objeto(parte):
    return GRUPO + parte


def asegurar_parametros(doc):
    """Crea el VarSet `Belen`, le añade los parámetros que falten y quita los que ya no se usan."""
    cambios = 0
    vs = fc_comun.varset(doc, VARSET)
    if vs is None:
        vs = doc.addObject("App::VarSet", "VarSet" + VARSET)
        vs.Label = VARSET
        cambios += 1
    for prop, (valor, ayuda) in PARAMETROS.items():
        if not hasattr(vs, prop):
            vs.addProperty("App::PropertyLength", prop, "Base", ayuda)
            setattr(vs, prop, valor)
            cambios += 1
    for prop in vs.PropertiesList:
        if vs.getGroupOfProperty(prop) == "Base" and prop not in PARAMETROS:
            cambios += bool(vs.removeProperty(prop))
    return cambios


def leer(doc):
    vs = fc_comun.varset(doc, VARSET)
    p = {k: float(getattr(vs, k).Value) for k in PARAMETROS}
    p["G"] = float(fc_comun.varset(doc, "Madera").GrosorNormal.Value)
    return p


# --- geometría -----------------------------------------------------------------

def placa(poligono, y0, t, radio):
    """Placa perpendicular a Y a partir de un polígono de shapely de la escena (x, altura;
    centro del adorno en el origen): el adorno queda con el centro en (radio, radio)."""
    hilos = [Part.makePolygon([V(x + radio, y0, z + radio) for x, z in anillo.coords])
             for anillo in [poligono.exterior] + list(poligono.interiors)]
    return Part.makeFace(hilos, "Part::FaceMakerBullseye").extrude(V(0, t, 0))


def disenar(p):
    """({parte: [sólidos]}, extra) del belén."""
    G, radio = p["G"], p["Diametro"] / 2
    capas, estrella = belen_escena.capas(p["Diametro"], p["AnchoMarco"], p["DiametroAgujero"],
                                         p["MaderaAgujero"], p["AnchoMinimo"])
    formas = {}
    for parte, (fabricacion, nivel) in PARTES.items():
        if fabricacion != "Laser":
            continue
        g = estrella if parte == "Estrella" else capas[parte]
        formas[parte] = [placa(g, nivel * G, G, radio)]
    # Cordel: un lazo vertical que entra por el agujero (a lo largo de Y) y sube por encima.
    _, agujero = belen_escena.colgador(radio, p["DiametroAgujero"], p["MaderaAgujero"])
    z_agujero = agujero.centroid.y + radio
    r_lazo = p["AltoLazo"] / 2
    cordel = Part.makeTorus(r_lazo, p["GrosorCordel"] / 2,
                            V(radio, len(belen_escena.CAPAS) * G / 2, z_agujero + r_lazo), V(1, 0, 0))
    formas["Cordel"] = [cordel]
    extra = {"capas": capas, "estrella": estrella, "largo_cordel": 2 * math.pi * r_lazo,
             "alto": z_agujero + 2 * r_lazo, "grueso": len(belen_escena.CAPAS) * G}
    return formas, extra


def comprobar(doc, p, formas, extra, propios, log):
    """Cada capa es una pieza, nada es más fino que AnchoMinimo, la estrella no toca su capa,
    el cordel no roza el agujero y no hay nada más en el modelo."""
    minimo = p["AnchoMinimo"]
    for parte, g in list(extra["capas"].items()) + [("Estrella", extra["estrella"])]:
        if not belen_escena.unica(g):
            raise RuntimeError(f"{nombre_objeto(parte)} se parte en {len(g.geoms)} trozos: "
                               f"revisa Belen.AnchoMarco")
        finas = belen_escena.partes_finas(g, minimo)
        if finas:
            radio = p["Diametro"] / 2
            donde = ", ".join(f"x {x + radio:.0f}, z {z + radio:.0f}" for _, (x, z) in finas[:3])
            raise RuntimeError(f"{nombre_objeto(parte)} tiene trozos más finos que Belen.AnchoMinimo "
                               f"({minimo:g} mm) en {donde}: aumenta Belen.Diametro")
    d = extra["estrella"].distance(extra["capas"]["Lejos"])
    if d < HOLGURA_ESTRELLA:
        raise RuntimeError(f"la estrella queda a {d:.2f} mm de las palmeras de su capa "
                           f"(mínimo {HOLGURA_ESTRELLA:g}): revisa belen_escena.escena")
    cordel = formas["Cordel"][0]
    for parte, ss in formas.items():
        if parte == "Cordel":
            continue
        holgura = cordel.distToShape(ss[0])[0]
        if holgura < HOLGURA_CORDEL:
            raise RuntimeError(f"el cordel roza el agujero del colgador de {nombre_objeto(parte)} "
                               f"({holgura:.2f} mm): aumenta Belen.DiametroAgujero o AltoLazo")
    for o in fc_comun.objetos_fabricables(doc):
        if o.Name in propios or o.Fabricacion not in ("Laser", "Comprado"):
            continue
        for parte, ss in formas.items():
            if ss[0].BoundBox.intersect(o.Shape.BoundBox) and ss[0].distToShape(o.Shape)[0] < 1e-3:
                raise RuntimeError(f"{nombre_objeto(parte)} toca {o.Label}: este modelo solo debe "
                                   f"tener el belén")
    log(f"  belén: Ø{p['Diametro']:g} mm, {extra['grueso']:g} mm de grueso, {extra['alto']:.0f} mm de "
        f"alto con el lazo; cordel de {extra['largo_cordel']:.0f} mm más el nudo")


# --- objetos del modelo ----------------------------------------------------------

def articulo(p, extra):
    largo = math.ceil((extra["largo_cordel"] + 60) / 10) * 10      # el nudo
    return "Cordel", (f"Cordel de yute o de algodón Ø{p['GrosorCordel']:g} mm, {largo} mm "
                      f"(para colgar el belén)")


def anadir_propiedades(obj, parte, p, extra):
    """Pone las propiedades de fabricación; devuelve True si ha cambiado alguna."""
    fabricacion = PARTES[parte][0]
    valores = {"Fabricacion": fabricacion, "Desmontable": False, "NotaMontaje": NOTAS[parte],
               "MontarDespues": [nombre_objeto(d) for d in DESPUES.get(parte, [])]}
    props = list(crear_puertas.PROPIEDADES)
    if fabricacion == "Laser":
        valores.update(Grabado=False, Trama="Silleria", DosCaras=False, Pintura=PINTURA[parte],
                       CaraPintada=CARA_PINTADA)
        props += [("App::PropertyString", "Pintura",
                   "Color de la cara pintada o teñida (#rrggbb; solo lo ven los renders)"),
                  ("App::PropertyVector", "CaraPintada", "Normal de la cara pintada")]
    else:
        tipo, texto = articulo(p, extra)
        valores.update(Tipo=tipo, Articulo=texto, Direccion=DIRECCION_CORDEL,
                       AnfitrionesPorContacto=False,
                       Anfitriones=[nombre_objeto(a) for a in ANFITRIONES_CORDEL])
        props += crear_puertas.PROPIEDADES_COMPRADO + [
            ("App::PropertyBool", "AnfitrionesPorContacto",
             "Sus piezas anfitrionas son todas las que toca (juntas.py)"),
            ("App::PropertyStringList", "Anfitriones",
             "Objetos en los que va, si no los toca (juntas.py)")]
    for tipo_prop, nombre, ayuda in props:
        if nombre not in obj.PropertiesList:
            obj.addProperty(tipo_prop, nombre, "Fabricacion", ayuda)
            if nombre == "Fabricacion":
                obj.Fabricacion = ["Laser", "Impresion3D", "Comprado", "Referencia"]
        if nombre == "Trama" and obj.getEnumerationsOfProperty("Trama") != comun.TRAMAS:
            obj.Trama = comun.TRAMAS
    cambio = False
    for nombre, valor in valores.items():
        if getattr(obj, nombre) != valor:
            setattr(obj, nombre, valor)
            cambio = True
    if not any(path == "Grosor" for path, _ in obj.ExpressionEngine):
        obj.setExpression("Grosor", "<<Madera>>.GrosorNormal")
        cambio = True
    return cambio


def actualizar(doc, log=print):
    """Crea o regenera el belén. Devuelve el nº de objetos cambiados."""
    cambios = asegurar_parametros(doc)
    doc.recompute()
    p = leer(doc)
    grupo = doc.getObject(GRUPO) or doc.addObject("App::DocumentObjectGroup", GRUPO)
    propios = {o.Name for o in grupo.Group} | {nombre_objeto(k) for k in PARTES}
    formas, extra = disenar(p)
    comprobar(doc, p, formas, extra, propios, log)
    vistos = set()
    for parte in PARTES:
        nombre = nombre_objeto(parte)
        vistos.add(nombre)
        forma = formas[parte][0]
        obj = doc.getObject(nombre)
        cambio = obj is None
        if obj is None:
            obj = doc.addObject("Part::Feature", nombre)
            obj.Label = nombre
            grupo.addObject(obj)
        if cambio or crear_puertas.firma(obj.Shape) != crear_puertas.firma(forma):
            obj.Shape = forma
            cambio = True
        cambio |= anadir_propiedades(obj, parte, p, extra)
        if cambio:
            cambios += 1
            log(f"  {nombre}: {'1 pieza' if PARTES[parte][0] == 'Laser' else 'comprado'}")
    for obj in list(grupo.Group):
        if obj.Name not in vistos:
            log(f"  {obj.Name}: ya no existe, se borra")
            doc.removeObject(obj.Name)
            cambios += 1
    doc.recompute()
    return cambios


def main():
    if comun.ELEMENTO != ELEMENTO:
        raise SystemExit("CASTILLO_ELEMENTO debe ser belen")
    doc = fc_comun.abrir_documento()
    cambios = actualizar(doc)
    if not cambios:
        print("Belén al día; sin cambios.")
        return
    fc_comun.guardar_conservando_gui(doc, comun.FCSTD)
    print(f"Belén actualizado ({cambios} cambios); guardado {comun.FCSTD}.")


if fc_comun.es_script_principal(__file__):
    fc_comun.ejecutar(main)
