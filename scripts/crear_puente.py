"""Puente levadizo de la puerta principal y su torno (tarea 5).

Se genera a partir del diseño (boca del porche entre las torres, base,
suelo de la terraza, ménsulas y puertas), así que sigue al modelo: si
cambia algo, o un parámetro de los VarSets `PuenteLevadizo`, `Torno`,
`Hembrilla`, `Bisagra` o `Madera`, basta con volver a ejecutar este script;
`preparar.py` lo hace en cada build. No editar a mano los objetos del grupo
`PuenteLevadizo`: se sobrescriben.

Diseño (sección por una cadena, el exterior a la izquierda):

               ○ torno (terraza, sobre el porche)
    ═══════════║════════ suelo de la terraza (agujero)
               ║  porche (entre las ménsulas del matacán)
               ◯═ hembrilla en la pared, a la altura del puente subido
            ___/
    ‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾ base (entera bajo el porche)
    ═══════════════○ bisagras
    tablero + vigas (bajado: apoya en la mesa, enrasado con la base)

- Tablero de 3 mm con vigas de 3 mm por debajo hasta el grosor de la base:
  bajado apoya en la mesa (ese es su tope) y queda enrasado con la base.
  Si la base es menos de un grosor de madera más gruesa que el tablero (o
  `NumVigas = 0`) no lleva vigas: queda enrasado con la base, colgado de las
  bisagras a esa distancia de la mesa.
  Es `Solape` más ancho que la boca del porche por cada lado: subido cierra
  el porche apoyado en las caras de las torres.
- La base tiene que llegar entera hasta la boca del porche (sin muesca entre
  las torres): las bisagras apoyan en ella.
- Eje: dos bisagras compradas sobre la rendija entre la base y el tablero,
  como las de las puertas. Las hojas de la puerta principal abren por
  encima del puente bajado.
- Dos cadenas, cerca de los laterales del tablero: suben hasta una hembrilla
  cerrada comprada (VarSet `Hembrilla`) enroscada en cada pared del porche
  a la altura del puente subido, con la anilla horizontal; de ahí en
  vertical por un agujero del suelo de la terraza hasta los carretes del
  torno. El agujero guía de la hembrilla lo corta el láser en la pared.
  Quedan junto a las paredes, fuera del barrido de las hojas de la puerta
  principal.
- Torno en la terraza, sobre el porche: dos soportes en el centro (fuera del
  barrido de las puertas de las torres), eje de varilla comprada, un carrete
  en cada extremo (pestaña, núcleos, pestaña) encima de su cadena, volante
  en el centro y rueda de trinquete con un trinquete que cae por su peso:
  deja subir el puente y frena la bajada. Para bajarlo se levanta el
  trinquete. El eje queda sobre el parapeto delantero (los carretes,
  delante del barrido de las puertas de las torres) y tan alto como dejan
  las ménsulas de las torres; la cadena sale del carrete por detrás.
- Los agujeros del suelo de la terraza y los de las hembrillas en las paredes
  son los objetos `PuenteAgujerosSuelo` y `PuenteAgujerosPared`
  (`Fabricacion = Referencia`, propiedad `Taladra`): fc_comun.piezas_fisicas
  los resta de las piezas que nombran, sin tocar su sketch.

Uso: freecadcmd scripts/crear_puente.py   (o desde preparar.py)
"""

import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import FreeCAD as App  # noqa: E402
import Part  # noqa: E402

import comun  # noqa: E402
import crear_puertas  # noqa: E402
import fc_comun  # noqa: E402

V = App.Vector
X = V(1, 0, 0)
Z = V(0, 0, 1)
GRUPO = "PuenteLevadizo"
ENTEROS = {"NumVigas", "Dientes", "AgujerosVolante", "NucleosPorCarrete"}

PARAMETROS = {
    "PuenteLevadizo": {
        "Largo": (160, "Largo del tablero (bajado, desde la base hacia fuera)"),
        "Solape": (6, "Cuánto sobresale el tablero de la boca del porche por cada lado"),
        "Holgura": (1, "Rendija entre la base y el tablero (sobre ella va el nudo de la bisagra)"),
        "NumVigas": (3, "Vigas bajo el tablero"),
        "RecesoViga": (8, "Distancia del borde del tablero a las vigas de los lados"),
        "MargenBisagra": (3, "Distancia de la bisagra a la pared del porche (más HolguraLateral)"),
        "HolguraLateral": (0.5, "Separación de las piezas del puente y del torno a las paredes"),
        "SeparacionPared": (14, "Distancia de cada cadena a la pared del porche"),
        "SeparacionFrente": (7.5, "Distancia de la cadena vertical a la cara interior de la "
                                  "torre delantera (el eje del torno queda delante, sobre el "
                                  "parapeto, fuera del barrido de las puertas de las torres)"),
        "AnclajeCadena": (10, "Distancia del agujero de la cadena al extremo del tablero"),
        "GrosorCadena": (2, "Ancho de la cadena (eslabón)"),
        "HolguraAnclaje": (0.5, "Holgura de los agujeros de la cadena en el tablero (diámetro)"),
        "HolguraAgujeroSuelo": (2, "Holgura del agujero de la cadena en el suelo de la terraza "
                                   "(diámetro)"),
    },
    "Hembrilla": {
        "DiametroInterior": (5, "Diámetro interior de la anilla (por ella pasa la cadena)"),
        "GrosorAlambre": (1.2, "Grosor del alambre de la anilla y del cuello"),
        "LargoRosca": (6, "Largo de la parte roscada, que entra en la pared"),
        "DiametroRosca": (2, "Diámetro de la rosca"),
        "DiametroTaladro": (1.5, "Agujero guía en la pared para enroscarla (lo corta el láser)"),
    },
    "Torno": {
        "DiametroEje": (5, "Diámetro de la varilla del eje"),
        "HolguraEje": (0.4, "Holgura del eje en los soportes, donde gira (diámetro)"),
        "SeparacionSoportes": (54, "Distancia entre las caras interiores de los dos soportes"),
        "RadioNucleo": (7.5, "Radio del núcleo de los carretes, donde se enrolla la cadena"),
        "RadioPestana": (11, "Radio de las pestañas de los carretes"),
        "NucleosPorCarrete": (3, "Discos de núcleo de cada carrete"),
        "RadioVolante": (15, "Radio del volante"),
        "AgujerosVolante": (6, "Agujeros para el dedo en el volante"),
        "DiametroAgujeroVolante": (5, "Diámetro de los agujeros del volante"),
        "Dientes": (12, "Dientes de la rueda de trinquete"),
        "RadioTrinquete": (12, "Radio exterior de la rueda de trinquete"),
        "AltoDiente": (3, "Alto de los dientes de la rueda de trinquete"),
        "DiametroPasador": (3, "Diámetro de la varilla del pasador del trinquete"),
        "RadioArandela": (3, "Radio de la arandela que sujeta el trinquete"),
        "Juego": (0.5, "Separación entre las piezas que giran y las fijas"),
        "Margen": (8, "Distancia mínima del eje al borde de los soportes"),
        "HolguraTecho": (1, "Separación entre las pestañas y el tejado de las torres"),
    },
}


def asegurar_parametros(doc):
    """Crea los VarSets, añade los parámetros que falten y quita los que ya no se usan."""
    cambios = 0
    for nombre, params in PARAMETROS.items():
        vs = fc_comun.varset(doc, nombre)
        if vs is None:
            vs = doc.addObject("App::VarSet", "VarSet" + nombre)
            vs.Label = nombre
            cambios += 1
        for prop, (valor, ayuda) in params.items():
            if not hasattr(vs, prop):
                tipo = "App::PropertyInteger" if prop in ENTEROS else "App::PropertyLength"
                vs.addProperty(tipo, prop, "Base", ayuda)
                setattr(vs, prop, valor)
                cambios += 1
        for prop in vs.PropertiesList:
            if vs.getGroupOfProperty(prop) == "Base" and prop not in params:
                # las propiedades propias del VarSet (Label…) también están en «Base»
                # y no se pueden quitar: removeProperty devuelve False
                cambios += bool(vs.removeProperty(prop))
    return cambios


def leer(doc):
    p = {}
    for nombre, params in list(PARAMETROS.items()) + [("Bisagra", crear_puertas.PARAMETROS["Bisagra"])]:
        vs = fc_comun.varset(doc, nombre)
        p[nombre] = {k: (getattr(vs, k) if k in ENTEROS else float(getattr(vs, k).Value))
                     for k in params}
    madera = fc_comun.varset(doc, "Madera")
    p["G"] = float(madera.GrosorNormal.Value)
    p["GBase"] = float(madera.GrosorBase.Value)
    return p


# --- geometría -----------------------------------------------------------------

def poligono(puntos):
    return Part.Face(Part.makePolygon(puntos + [puntos[0]]))


def placa_yz(puntos_yz, x0, t):
    """Placa vertical perpendicular a X: polígono (y, z) en x0, grosor t hacia +X."""
    return poligono([V(x0, y, z) for y, z in puntos_yz]).extrude(X * t)


def circulo_yz(y, z, r, x0):
    return Part.Face(Part.Wire(Part.makeCircle(r, V(x0, y, z), X)))


def disco(y, z, r, x0, t, agujeros=()):
    """Disco perpendicular a X con agujeros [(y, z, r)]."""
    cara = circulo_yz(y, z, r, x0)
    for ay, az, ar in agujeros:
        cara = cara.cut(circulo_yz(ay, az, ar, x0))
    return cara.extrude(X * t)


def caja(x0, x1, y0, y1, z0, z1):
    return Part.makeBox(x1 - x0, y1 - y0, z1 - z0, V(x0, y0, z0))


def polar(yc, zc, r, ang):
    return (yc + r * math.cos(ang), zc + r * math.sin(ang))


def cilindro(a, b, r):
    d = b - a
    return Part.makeCylinder(r, d.Length, a, d)


def cadena(puntos, r):
    """Cadena de radio r por una polilínea (cilindros y esferas en los codos)."""
    forma = cilindro(puntos[0], puntos[1], r)
    for a, b in zip(puntos[1:], puntos[2:]):
        forma = forma.fuse([cilindro(a, b, r), Part.makeSphere(r, a)])
    return forma.removeSplitter()


ANGULO_CARA = math.radians(100)   # cara del diente donde apoya el trinquete


def rueda_trinquete(yc, zc, x0, t, T, agujero):
    """Rueda dentada de trinquete: deja girar el eje en +X (subir el puente: la cadena
    sale del carrete por detrás, hacia arriba) y frena en −X.

    Cada diente baja en rampa de RadioTrinquete a la raíz y sube de golpe
    (cara radial) en el ángulo de la cara siguiente; el trinquete apoya en
    esa cara por el lado de menor ángulo.
    """
    n = T["Dientes"]
    paso = 2 * math.pi / n
    ro, rr = T["RadioTrinquete"], T["RadioTrinquete"] - T["AltoDiente"]
    pts = []
    for k in range(n):
        a = ANGULO_CARA + k * paso
        pts += [polar(yc, zc, ro, a), polar(yc, zc, rr, a + paso)]
    cara = poligono([V(x0, y, z) for y, z in pts])
    return cara.cut(circulo_yz(yc, zc, agujero, x0)).extrude(X * t)


def pivote_trinquete(yc, zc, T):
    ro = T["RadioTrinquete"]
    return yc + ro + 3, zc + ro + 3


def trinquete(yc, zc, x0, t, T, agujero):
    """Trinquete (uñeta) que gira en su pivote y apoya la punta en la cara de un diente."""
    ro, rr = T["RadioTrinquete"], T["RadioTrinquete"] - T["AltoDiente"]
    rb = T["DiametroPasador"] / 2 + 2.5
    py, pz = pivote_trinquete(yc, zc, T)
    a = ANGULO_CARA
    pts = [polar(yc, zc, rr + 0.6, a - math.radians(1)),       # punta
           polar(yc, zc, ro + 1, a - math.radians(10))]         # canto inferior: sobre los dientes
    for k in range(13):                                         # contorno del pivote, por fuera
        ang = -math.pi / 2 - math.radians(10) + k * (math.pi + math.radians(20)) / 12
        pts.append((py + rb * math.cos(ang), pz + rb * math.sin(ang)))
    pts.append(polar(yc, zc, ro + 3, a - math.radians(0.5)))   # lomo, a lo largo de la cara
    cara = poligono([V(x0, y, z) for y, z in pts])
    return cara.cut(circulo_yz(py, pz, agujero, x0)).extrude(X * t)


# --- entorno -------------------------------------------------------------------

def entorno(doc):
    """Medidas del castillo de las que depende el puente."""
    def forma(label):
        objs = doc.getObjectsByLabel(label)
        if not objs:
            raise RuntimeError(f"no encuentro la pieza {label}")
        return objs[0].Shape

    base, fachada, torre = forma("Base"), forma("Fachada"), forma("TorreFachada")
    terraza = forma("SueloTerraza")
    return {
        "base": base,
        "base_z0": base.BoundBox.ZMin, "base_z1": base.BoundBox.ZMax,
        "frente": torre.BoundBox.YMin,                     # cara delantera de las torres
        "trasera_torre": torre.BoundBox.YMax,              # su cara interior
        "porche": (fachada.BoundBox.XMin, fachada.BoundBox.XMax),
        "fachada_y": (fachada.BoundBox.YMin, fachada.BoundBox.YMax),
        "terraza_z": terraza.BoundBox.ZMax,
    }


def techo_sobre(doc, x0, x1, y0, y1, z0, alto, ignorar=()):
    """Cara inferior de lo más alto que hay sobre z0 en la columna [x0, x1] × [y0, y1]
    (p. ej. el tejado de una torre), o None si encima solo hay cielo."""
    columna = caja(x0, x1, y0, y1, z0, z0 + alto)
    tramos = []
    for o in fc_comun.objetos_fabricables(doc):
        if o.Name in ignorar or o.Fabricacion not in ("Laser", "Comprado"):
            continue
        if o.Shape.BoundBox.intersect(columna.BoundBox):
            trozo = o.Shape.common(columna)
            if trozo.Volume > 1e-3:
                tramos.append((trozo.BoundBox.ZMin, trozo.BoundBox.ZMax))
    if not tramos:
        return None
    # el tramo más alto, con los que se solapan con él
    tramos.sort()
    techo = tramos[-1][0]
    for zmin, zmax in reversed(tramos[:-1]):
        if zmax >= techo - 1e-6:
            techo = min(techo, zmin)
    return techo


def disenar(doc, p, propios, log=print):
    """Formas del puente y del torno: ({parte: [sólidos]}, extra)."""
    P, T, B, G, GB = p["PuenteLevadizo"], p["Torno"], p["Bisagra"], p["G"], p["GBase"]
    H = p["Hembrilla"]
    e = entorno(doc)
    x0, x1 = e["porche"]
    xc = (x0 + x1) / 2
    zt, zm = e["base_z1"], e["base_z0"]                     # cara de arriba de la base y la mesa
    yb = e["frente"] - P["Holgura"]                         # borde interior del tablero
    yf = yb - P["Largo"]                                    # extremo del tablero
    tx0, tx1 = x0 - P["Solape"], x1 + P["Solape"]
    alto_viga = GB - G
    if alto_viga < -1e-6:
        raise RuntimeError("la base es más fina que el tablero: el puente bajado no queda "
                           "enrasado con ella sin atravesar la mesa")
    rc = P["GrosorCadena"] / 2
    xs_cad = [x0 + P["SeparacionPared"], x1 - P["SeparacionPared"]]
    ya = yf + P["AnclajeCadena"]
    anclaje = rc + P["HolguraAnclaje"] / 2

    # Las bisagras apoyan en la base: tiene que llegar entera hasta la boca del porche.
    fy0 = e["fachada_y"][0]
    if not e["base"].isInside(V(xc, (e["frente"] + fy0) / 2, zt - G / 2), 1e-6, True):
        raise RuntimeError("la base tiene una muesca delante de la puerta principal: el "
                           "puente levadizo necesita la base entera bajo el porche (edita "
                           "el sketch de Base)")

    # --- Tablero y vigas -----------------------------------------------------
    tablero = poligono([V(tx0, yf, zt - G), V(tx1, yf, zt - G), V(tx1, yb, zt - G),
                        V(tx0, yb, zt - G)])
    for x in xs_cad:
        tablero = tablero.cut(Part.Face(Part.Wire(Part.makeCircle(anclaje, V(x, ya, zt - G)))))
    tablero = tablero.extrude(V(0, 0, G))

    # Vigas de canto (placas de grosor G y alto `alto_viga`) bajo el tablero.
    # Si la base apenas es más gruesa que el tablero, la viga sería un listón
    # más bajo que el grosor de la madera (no es una placa cortable y no
    # aporta nada): no se ponen y el tablero queda colgado de las bisagras a
    # `alto_viga` de la mesa. Con NumVigas = 0 tampoco se ponen.
    n = P["NumVigas"]
    if n == 0 or alto_viga < G - 1e-6:
        if n:
            log(f"  puente: sin vigas (la base solo es {alto_viga:g} mm más gruesa que el "
                f"tablero, menos que el grosor de la madera); el tablero queda a "
                f"{alto_viga:g} mm de la mesa")
        n = 0
    elif n < 2:
        raise RuntimeError("hacen falta al menos 2 vigas (o NumVigas = 0 para no ponerlas)")
    v0, v1 = tx0 + P["RecesoViga"], tx1 - P["RecesoViga"] - G
    vigas = [caja(v0 + i * (v1 - v0) / (n - 1), v0 + i * (v1 - v0) / (n - 1) + G,
                  yf, yb, zm, zm + alto_viga) for i in range(n)]
    for x in xs_cad:
        if any(v.BoundBox.XMin - anclaje - 1 < x < v.BoundBox.XMax + anclaje + 1 for v in vigas):
            raise RuntimeError("un agujero de cadena cae sobre una viga: cambia "
                               "PuenteLevadizo.SeparacionPared o RecesoViga")

    # Bisagras: alas sobre la base y el tablero, nudo sobre la rendija.
    ye = (yb + e["frente"]) / 2
    ze = zt + B["DiametroNudo"] / 2
    bisagras = []
    for s in (-1, 1):
        borde = x0 if s < 0 else x1
        xh = borde - s * (P["MargenBisagra"] + P["HolguraLateral"] + B["Alto"] / 2)
        ala = caja(xh - B["Alto"] / 2, xh + B["Alto"] / 2, ye - B["Largo"] / 2, ye + B["Largo"] / 2,
                   zt, zt + B["Grosor"])
        nudo = Part.makeCylinder(B["DiametroNudo"] / 2, B["Alto"],
                                 V(xh - B["Alto"] / 2, ye, ze), X)
        bisagras.append(ala.fuse(nudo).removeSplitter())

    def subir(v, ang=90):
        """Punto del tablero bajado → su posición con el puente girado `ang`°."""
        rot = App.Rotation(X, -ang)
        return V(0, ye, ze) + rot.multVec(v - V(0, ye, ze))

    # --- Hembrillas: en las paredes del porche, a la altura del puente subido.
    # Anilla horizontal centrada en la cadena vertical; el cuello y la rosca
    # van en horizontal hasta la pared y entran en ella.
    z_subido = subir(V(xc, yf, zt)).z                      # cara de arriba del puente subido
    y_cad = e["trasera_torre"] + P["SeparacionFrente"]      # cadena vertical
    ri, rw = H["DiametroInterior"] / 2, H["GrosorAlambre"] / 2
    if ri - rw < rc + 0.5 or P["SeparacionPared"] < ri + 3 * rw:
        raise RuntimeError("la cadena no cabe por la anilla de la hembrilla o la anilla toca "
                           "la pared: revisa Hembrilla.DiametroInterior/GrosorAlambre y "
                           "PuenteLevadizo.SeparacionPared")
    hembrillas, agujeros_pared = [], []
    for x, pared, s in ((xs_cad[0], x0, 1), (xs_cad[1], x1, -1)):
        anilla = Part.makeTorus(ri + rw, rw, V(x, y_cad, z_subido), Z)
        cuello = cilindro(V(x - s * (ri + rw), y_cad, z_subido), V(pared, y_cad, z_subido), rw)
        rosca = cilindro(V(pared, y_cad, z_subido),
                         V(pared - s * H["LargoRosca"], y_cad, z_subido), H["DiametroTaladro"] / 2)
        hembrillas.append(anilla.fuse([cuello, rosca]).removeSplitter())
        # El agujero atraviesa la pared aunque la rosca sea más corta (el láser no hace
        # agujeros ciegos); solo se resta de las paredes donde entra la rosca.
        agujeros_pared.append((rosca, cilindro(V(pared + s, y_cad, z_subido),
                                               V(pared - s * 50, y_cad, z_subido),
                                               H["DiametroTaladro"] / 2)))

    # --- Torno ---------------------------------------------------------------
    re_ = T["DiametroEje"] / 2
    j = T["Juego"]
    rf, rn = T["RadioPestana"], T["RadioNucleo"]
    nn = T["NucleosPorCarrete"]
    ya_t = y_cad - rn - rc                                  # la cadena baja tangente por detrás
    ancho_carrete = (nn + 2) * G
    carretes = [(x - ancho_carrete / 2, x + ancho_carrete / 2) for x in xs_cad]
    # Altura del eje: bajo el tejado de las torres, sobre todo lo demás.
    zs = []
    for c0, c1 in carretes:
        techo = techo_sobre(doc, c0, c1, ya_t - rf, ya_t + rf, e["terraza_z"], 200, propios)
        zs.append((techo if techo is not None else e["terraza_z"] + 100) - rf - T["HolguraTecho"])
    za_t = min(zs)

    pestanas, nucleos = [], []
    for c0, _ in carretes:
        pestanas += [disco(ya_t, za_t, rf, c0, G, [(ya_t, za_t, re_)]),
                     disco(ya_t, za_t, rf, c0 + (nn + 1) * G, G, [(ya_t, za_t, re_)])]
        nucleos += [disco(ya_t, za_t, rn, c0 + (k + 1) * G, G, [(ya_t, za_t, re_)])
                    for k in range(nn)]

    # Soportes en el centro; entre ellos, rueda + trinquete (junto al izquierdo) y volante.
    xs0 = xc - T["SeparacionSoportes"] / 2 - G             # soporte izquierdo
    xs1 = xc + T["SeparacionSoportes"] / 2                 # soporte derecho
    if xs0 < carretes[0][1] + j or xs1 + G > carretes[1][0] - j:
        raise RuntimeError("los soportes del torno chocan con los carretes: reduce "
                           "Torno.SeparacionSoportes")
    xr = xs0 + G + j                                       # rueda de trinquete y trinquete
    pivote = pivote_trinquete(ya_t, za_t, T)
    rb = T["DiametroPasador"] / 2 + 2.5
    rp = T["DiametroPasador"] / 2
    rueda = rueda_trinquete(ya_t, za_t, xr, G, T, re_)
    una = trinquete(ya_t, za_t, xr, G, T, rp + T["HolguraEje"] / 2)
    arandela = disco(*pivote, T["RadioArandela"], xr + G + j, G, [(*pivote, rp)])
    r_ag = T["DiametroAgujeroVolante"] / 2
    r_c = (T["RadioVolante"] + re_) / 2
    agujeros = [(ya_t, za_t, re_)] + [
        (*polar(ya_t, za_t, r_c, 2 * math.pi * k / T["AgujerosVolante"]), r_ag)
        for k in range(T["AgujerosVolante"])]
    volante = disco(ya_t, za_t, T["RadioVolante"], xc - G / 2, G, agujeros)
    if xr + 2 * G + 2 * j > xc - G / 2 and math.hypot(pivote[0] - ya_t, pivote[1] - za_t) \
            < T["RadioVolante"] + T["RadioArandela"]:
        raise RuntimeError("el trinquete roza el volante: aumenta Torno.SeparacionSoportes")

    # Perfil de los soportes: del suelo de la terraza a por encima del pivote,
    # con el eje y el pivote a Margen de los bordes.
    m = T["Margen"]
    ys = [ya_t - m, ya_t + m, pivote[0] - rb - 2, pivote[0] + rb + 2]
    y_lo, y_hi = min(ys), max(ys)
    y_suelo = max(y_lo, e["trasera_torre"] + P["HolguraLateral"])
    z_top = max(za_t + m, pivote[1] + rb + 2)
    z_escalon = min(za_t - m, pivote[1] - rb - 2)
    perfil = [(y_suelo, e["terraza_z"]), (y_hi, e["terraza_z"]), (y_hi, z_top), (y_lo, z_top)]
    if y_lo < y_suelo:          # el pivote vuela por encima del parapeto
        perfil += [(y_lo, z_escalon), (y_suelo, z_escalon)]
    agujero_eje = re_ + T["HolguraEje"] / 2
    soporte_izq = placa_yz(perfil, xs0, G).cut(disco(ya_t, za_t, agujero_eje, xs0 - 1, G + 2))
    soporte_izq = soporte_izq.cut(disco(*pivote, rp, xs0 - 1, G + 2))
    soporte_der = placa_yz(perfil, xs1, G).cut(disco(ya_t, za_t, agujero_eje, xs1 - 1, G + 2))

    eje = Part.makeCylinder(re_, carretes[1][1] - carretes[0][0], V(carretes[0][0], ya_t, za_t), X)
    pasador = Part.makeCylinder(rp, xr + 2 * G + j - xs0, V(xs0, *pivote), X)

    # --- Cadenas: anclaje → hembrilla → (agujero del suelo) → carrete --------
    cadenas, largos, subidas, agujeros_suelo = [], [], [], []
    for x in xs_cad:
        a0, a1 = V(x, ya, zt - G), V(x, ya, zt + rc)
        codo = V(x, y_cad, z_subido)                        # en la anilla de la hembrilla
        tangente = V(x, y_cad, za_t)
        cadenas.append(cadena([a0, a1, codo, tangente], rc))
        largos.append((a1 - a0).Length + (codo - a1).Length + (tangente - codo).Length)
        subidas.append((a1 - a0).Length + (codo - subir(a1)).Length + (tangente - codo).Length)
        agujeros_suelo.append(Part.makeCylinder(rc + P["HolguraAgujeroSuelo"] / 2,
                                                za_t - z_subido, V(x, y_cad, z_subido), Z))

    # Piezas del castillo que atraviesan las cadenas verticales: los suelos se
    # taladran; cualquier otra cosa es un choque (lo detecta comprobar()).
    taladrados = sorted({o.Name for o in fc_comun.objetos_fabricables(doc)
                         if o.Name not in propios and o.Fabricacion == "Laser"
                         and abs(fc_comun.normal_placa(o.Shape.Solids[0]).z) > 0.99
                         and any(choca(o.Shape, h) for h in agujeros_suelo)})
    # Paredes en las que entra la rosca de las hembrillas.
    paredes = sorted({o.Name for o in fc_comun.objetos_fabricables(doc)
                      if o.Name not in propios and o.Fabricacion == "Laser"
                      and any(choca(o.Shape, rosca) for rosca, _ in agujeros_pared)})
    if not paredes:
        raise RuntimeError("las hembrillas no entran en ninguna pared del porche")
    asoma = 0.0
    for rosca, _ in agujeros_pared:
        dentro = sum(o.Shape.common(rosca).Volume for o in fc_comun.objetos_fabricables(doc)
                     if o.Name in paredes)
        asoma = max(asoma, H["LargoRosca"] * (1 - dentro / rosca.Volume))

    formas = {
        "Tablero": [tablero], "Vigas": vigas, "Bisagras": bisagras, "Cadenas": cadenas,
        "HembrillaIzq": hembrillas[:1], "HembrillaDer": hembrillas[1:],
        "AgujerosSuelo": agujeros_suelo if taladrados else [],
        "AgujerosPared": [h for _, h in agujeros_pared],
        "SoporteIzq": [soporte_izq], "SoporteDer": [soporte_der],
        "Pestanas": pestanas, "Nucleos": nucleos, "RuedaTrinquete": [rueda],
        "Trinquete": [una], "Arandela": [arandela], "Volante": [volante],
        "Eje": [eje], "Pasador": [pasador],
    }
    extra = {"eje_bisagra": (ye, ze), "largo_cadena": max(largos), "taladrados": taladrados,
             "paredes": paredes, "asoma": asoma,
             "largo_hembrilla": H["LargoRosca"] + P["SeparacionPared"] + ri + 2 * rw,
             "largo_eje": eje.BoundBox.XLength, "largo_pasador": pasador.BoundBox.XLength,
             "enrollar": max(a - b for a, b in zip(largos, subidas)), "z_eje": za_t}
    extra["partes"] = {k for k, v in formas.items() if v}
    return formas, extra


# Tipo de fabricación y si la pieza no se pega, por parte.
PARTES = {
    "Tablero": ("Laser", False),
    "Vigas": ("Laser", False),
    "SoporteIzq": ("Laser", False),
    "SoporteDer": ("Laser", False),
    "Pestanas": ("Laser", False),
    "Nucleos": ("Laser", False),
    "RuedaTrinquete": ("Laser", False),
    "Trinquete": ("Laser", True),
    "Arandela": ("Laser", False),
    "Volante": ("Laser", False),
    "Bisagras": ("Comprado", False),
    "Cadenas": ("Comprado", False),
    "HembrillaIzq": ("Comprado", False),
    "HembrillaDer": ("Comprado", False),
    "Eje": ("Comprado", False),
    "Pasador": ("Comprado", False),
    "AgujerosSuelo": ("Referencia", False),
    "AgujerosPared": ("Referencia", False),
}
NOTAS = {
    "Tablero": "Tablero del puente levadizo, con los agujeros de las cadenas hacia fuera.",
    "Vigas": "Van debajo del tablero; al bajar el puente apoyan en la mesa.",
    "Pestanas": "Cada carrete es pestaña + núcleos + pestaña, pegados entre sí y a la "
                "varilla del eje, en sus extremos.",
    "Nucleos": "Entre las dos pestañas de su carrete; aquí se enrolla la cadena.",
    "RuedaTrinquete": "Pégala a la varilla con los dientes como en el dibujo: al girar para "
                      "subir el puente el trinquete salta de diente en diente.",
    "Trinquete": "No se pega: gira libre en el pasador y cae por su peso sobre la rueda. "
                 "Para bajar el puente, levántalo con un dedo y sujeta el volante.",
    "Arandela": "Se pega a la punta del pasador (no al trinquete) para que no se salga.",
    "Volante": "Pégalo a la varilla en el centro, entre los soportes. Se gira con un dedo "
               "desde la terraza.",
    "Bisagras": "Con el puente bajado sobre la mesa y la rendija igual en todo el ancho: un "
                "ala sobre la base y otra sobre el tablero, con el nudo sobre la "
                "rendija. Clavitos y una gota de epoxi; comprueba que el puente sube hasta "
                "quedar vertical.",
    "Cadenas": "Pasa un extremo por el agujero del tablero y ciérralo por debajo con una "
               "anilla o un alambre. Súbela por la anilla de la hembrilla y por el agujero del "
               "suelo de la terraza (entre las ménsulas) y pega el otro extremo al núcleo de "
               "su carrete, por delante. Con el puente bajado debe quedar justa, sin enrollar.",
    "Eje": "Ensarta en la varilla, en este orden, un carrete, el soporte izquierdo, la rueda "
           "de trinquete, el volante, el soporte derecho y el otro carrete. Pega cada pieza "
           "a la varilla en su sitio; en los soportes no lleva cola: tiene que girar.",
    "Pasador": "Ensarta el trinquete y la arandela y pega el pasador en el agujero pequeño "
               "del soporte izquierdo; pega la arandela en su punta.",
    "AgujerosSuelo": "No es una pieza: los agujeros por los que bajan las cadenas, que el "
                     "build resta del suelo de la terraza.",
    "AgujerosPared": "No es una pieza: los agujeros guía de las hembrillas, que el build resta "
                     "de las paredes del porche.",
}
NOTA_HEMBRILLA = ("Enróscala en el agujero pequeño de la pared del porche, a la altura del "
                  "puente subido, hasta el fondo y con la anilla horizontal; una gota de "
                  "epoxi en la rosca. La cadena pasa por la anilla.")
# Orden de montaje que el planificador no puede deducir (lo que va en el eje
# y el pasador, que no ve). El puente se cuelga al final, con el torno ya
# puesto para poder atar las cadenas.
DESPUES = {
    "Nucleos": ["SoporteIzq", "SoporteDer"],
    "Pestanas": ["Nucleos"],
    "Volante": ["Pestanas"],
    "RuedaTrinquete": ["Pestanas"],
    "Trinquete": ["RuedaTrinquete", "Volante"],
    "Arandela": ["Trinquete"],
    "Vigas": ["Arandela"],
    "Tablero": ["Vigas"],
}


def despues(parte, partes):
    """DESPUES[parte] saltando las partes que no existen (p. ej. sin vigas el
    tablero va después de lo que iba antes de las vigas)."""
    res = []
    for d in DESPUES.get(parte, []):
        for x in ([d] if d in partes else despues(d, partes)):
            if x not in res:
                res.append(x)
    return res


# Dirección por la que se saca cada elemento comprado (se coloca al revés).
DIRECCIONES = {"Bisagras": V(0, 0, 1), "Cadenas": V(0, -1, 0), "Eje": V(1, 0, 0),
               "Pasador": V(-1, 0, 0), "HembrillaIzq": V(1, 0, 0), "HembrillaDer": V(-1, 0, 0)}


def articulo(parte, p, extra):
    if parte == "Bisagras":
        return crear_puertas.articulo("Bisagras", p)
    if parte == "Cadenas":
        largo = math.ceil((extra["largo_cadena"] + 30) / 10) * 10
        return "Cadena", (f"Cadena fina de latón (eslabón ≤ {p['PuenteLevadizo']['GrosorCadena']:g} mm), "
                          f"{largo:.0f} mm")
    if parte.startswith("Hembrilla"):
        h = p["Hembrilla"]
        return "Hembrilla", (f"Hembrilla cerrada de rosca, anilla Ø{h['DiametroInterior']:g} mm "
                             f"interior, alambre {h['GrosorAlambre']:g} mm, rosca "
                             f"Ø{h['DiametroRosca']:g} × {h['LargoRosca']:g} mm, "
                             f"~{extra['largo_hembrilla']:.0f} mm de largo")
    if parte == "Eje":
        largo = math.ceil(extra["largo_eje"])
        return "Varilla", f"Varilla de madera Ø{p['Torno']['DiametroEje']:g} mm, {largo} mm"
    largo = math.ceil(extra["largo_pasador"])
    return "Varilla", f"Varilla de madera Ø{p['Torno']['DiametroPasador']:g} mm (palillo), {largo} mm"


TORNO = {"SoporteIzq", "SoporteDer", "Pestanas", "Nucleos", "RuedaTrinquete", "Trinquete",
         "Arandela", "Volante", "Eje", "Pasador"}


def nombre_objeto(parte):
    return ("Torno" if parte in TORNO else "Puente") + parte


def anadir_propiedades(obj, parte, p, extra):
    """Pone las propiedades de fabricación; devuelve True si ha cambiado alguna."""
    fabricacion, desmontable = PARTES[parte]
    valores = {"Fabricacion": fabricacion, "Desmontable": desmontable,
               "NotaMontaje": NOTA_HEMBRILLA + (
                   f" La punta asoma {extra['asoma']:.1f} mm dentro de la torre: córtala o límala."
                   if extra["asoma"] > 0.05 else "")
               if parte.startswith("Hembrilla") else NOTAS.get(parte, ""),
               "MontarDespues": [nombre_objeto(d) for d in despues(parte, extra["partes"])]}
    if fabricacion == "Laser":
        # el tablero se ve por arriba (bajado) y por abajo (subido)
        valores.update(Grabado=parte == "Tablero", Trama="Tablero" if parte == "Tablero" else "Silleria",
                       DosCaras=parte == "Tablero")
    props = list(crear_puertas.PROPIEDADES)
    if fabricacion == "Comprado":
        tipo, texto = articulo(parte, p, extra)
        valores.update(Tipo=tipo, Articulo=texto, Direccion=DIRECCIONES[parte],
                       AnfitrionesPorContacto=True)
        props += crear_puertas.PROPIEDADES_COMPRADO + [
            ("App::PropertyBool", "AnfitrionesPorContacto",
             "Sus piezas anfitrionas son todas las que toca (juntas.py)")]
    if parte.startswith("Agujeros"):
        valores["Taladra"] = extra["taladrados" if parte == "AgujerosSuelo" else "paredes"]
        props.append(("App::PropertyStringList", "Taladra",
                      "Piezas de las que el build resta esta forma"))
    for tipo_prop, nombre, ayuda in props:
        if nombre not in obj.PropertiesList:
            obj.addProperty(tipo_prop, nombre, "Fabricacion", ayuda)
            if nombre == "Fabricacion":
                obj.Fabricacion = ["Laser", "Impresion3D", "Comprado", "Referencia"]
            if nombre == "Trama":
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


# --- comprobaciones ------------------------------------------------------------

def choca(a, b):
    return a.BoundBox.intersect(b.BoundBox) and a.common(b).Volume > 1e-3


def hojas_girando(doc, propios):
    """[(nombre, sólido de la hoja girado)] de cada hoja de puerta a 30°, 60° y 90°,
    en los dos sentidos, girando en el nudo de sus bisagras."""
    grupo = doc.getObject("Puertas")
    if grupo is None:
        return []
    objs = {o.Name: o for o in grupo.Group}
    resultado = []
    for nombre, o in objs.items():
        if not nombre.endswith("Hojas") or nombre in propios:
            continue
        bis = objs.get(nombre[:-len("Hojas")] + "Bisagras")
        if bis is None:
            continue
        for hoja in o.Shape.Solids:
            bb = hoja.BoundBox
            bb.enlarge(3)
            nudos = [b.BoundBox.Center for b in bis.Shape.Solids if bb.intersect(b.BoundBox)]
            if not nudos:
                continue
            eje = V(sum(c.x for c in nudos) / len(nudos), sum(c.y for c in nudos) / len(nudos), 0)
            for ang in (30, 60, 90, -30, -60, -90):
                g = hoja.copy()
                g.rotate(eje, Z, ang)
                resultado.append((f"{nombre} abierta {abs(ang)}°", g))
    return resultado


def comprobar(doc, formas, extra, propios, log):
    """Sin choques con el castillo (con el puente bajado o subiendo) ni con las puertas
    al abrirse."""
    otros = []
    for o in fc_comun.objetos_fabricables(doc):
        if o.Name in propios or o.Fabricacion not in ("Laser", "Comprado"):
            continue
        forma = o.Shape
        for parte, lista in (("AgujerosSuelo", "taladrados"), ("AgujerosPared", "paredes")):
            if o.Name in extra[lista]:
                for h in formas.get(parte, []):
                    forma = forma.cut(h)
        otros.append((o.Label, forma))
    nuevos = [(parte, s) for parte, ss in formas.items() if not parte.startswith("Agujeros")
              for s in ss]
    for parte, s in nuevos:
        for label, forma in otros:
            if choca(s, forma):
                raise RuntimeError(f"{nombre_objeto(parte)} choca con {label}")
    hojas = hojas_girando(doc, propios)
    for parte, s in nuevos:
        for label, g in hojas:
            if choca(s, g):
                raise RuntimeError(f"{label} choca con {nombre_objeto(parte)}")
    # Subiendo: tablero y vigas girados en el eje de las bisagras.
    ye, ze = extra["eje_bisagra"]
    for parte in ("Tablero", "Vigas"):
        for s in formas[parte]:
            for ang in (30, 60, 90):
                g = s.copy()
                g.rotate(V(0, ye, ze), X, -ang)
                for label, forma in otros:
                    if choca(g, forma):
                        raise RuntimeError(f"al subir el puente ({ang}°), {nombre_objeto(parte)} "
                                           f"choca con {label}")
    log(f"  puente: sube sin chocar y las puertas abren; cadena {extra['largo_cadena']:.0f} mm, "
        f"se enrollan {extra['enrollar']:.0f} mm al subirlo; eje del torno a "
        f"{extra['z_eje']:.1f} mm; suelos taladrados: {', '.join(extra['taladrados']) or '-'}; "
        f"hembrillas en {', '.join(extra['paredes'])} (asoman {extra['asoma']:.1f} mm por dentro)")


def actualizar(doc, log=print):
    """Crea o regenera el puente y el torno. Devuelve el nº de objetos cambiados."""
    cambios = asegurar_parametros(doc) + crear_puertas.asegurar_parametros(doc)
    doc.recompute()
    p = leer(doc)
    grupo = doc.getObject(GRUPO) or doc.addObject("App::DocumentObjectGroup", GRUPO)
    propios = {o.Name for o in grupo.Group} | {nombre_objeto(k) for k in PARTES}
    formas, extra = disenar(doc, p, propios, log)
    comprobar(doc, formas, extra, propios, log)
    vistos = set()
    for parte, solidos in formas.items():
        if not solidos:
            continue
        nombre = nombre_objeto(parte)
        vistos.add(nombre)
        forma = Part.makeCompound(solidos) if len(solidos) > 1 else solidos[0]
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
            log(f"  {nombre}: {len(solidos)} {'pieza' if len(solidos) == 1 else 'piezas'}")
    for obj in list(grupo.Group):
        if obj.Name not in vistos:
            log(f"  {obj.Name}: ya no existe, se borra")
            doc.removeObject(obj.Name)
            cambios += 1
    doc.recompute()
    return cambios


def main():
    doc = fc_comun.abrir_documento()
    cambios = actualizar(doc)
    if not cambios:
        print("Puente levadizo al día; sin cambios.")
        return
    fc_comun.guardar_conservando_gui(doc, comun.FCSTD)
    print(f"Puente levadizo actualizado ({cambios} cambios); guardado {comun.FCSTD}.")


if fc_comun.es_script_principal(__file__):
    fc_comun.ejecutar(main)
