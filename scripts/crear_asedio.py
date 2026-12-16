"""Máquinas de asedio sueltas, en madera de 3 mm: parapetos y ariete.

Son juguetes sueltos, como los accesorios: cada uno es un modelo propio
(modelos/parapeto.FCStd y modelos/ariete.FCStd) con una sola unidad sobre la
mesa (z = 0), en el origen; cuántos se cortan lo dice el pedido (cortar.py).
Se generan a partir de los VarSets `Parapeto` y `Ariete` (más `Madera`,
`Tablazon`, `Hembrilla`, `Bisagra` y `Playmobil`, que se editan en el castillo); `preparar.py` los
regenera en cada build. No editar a mano los objetos del grupo `Asedio`: se
sobrescriben.

Parapeto (mantelete), visto por detrás y de lado (delante, a la izquierda):

     _   _ _                       __
    | |_| | |_      tablones      / /_
    |    _    |     de distinta  / /| \\     jabalcón (uno en cada extremo)
    |   |_|   |     altura y    / / |  \\
    ||_______||     una tronera/_/__|___\\

- Panel de `Tablones` tablones de `Tablazon.AnchoTablon`, inclinado hacia
  atrás `Inclinacion` grados (de pie se volcaba hacia delante): apoya en la
  mesa por su canto de abajo, por detrás. Los escalones de arriba caen justo
  en las juntas de los tablones grabados (trama `Tablones`, por las dos
  caras). La silueta sale de `Semilla` (todas las copias de un pedido son
  iguales). Las medidas del panel (alturas de los tablones, de la tronera y
  del jabalcón) van a lo largo del panel. La tronera queda a la altura de los
  brazos de una figura y el panel le tapa la cabeza.
- Dos jabalcones triangulares huecos, uno en cada extremo, enrasados con los
  lados del panel: el panel lleva en cada extremo, hasta lo alto del
  jabalcón, una muesca del grosor de la madera donde entra el jabalcón, y
  sus lengüetas entran en las muescas del canto delantero del jabalcón
  (peine de esquina). Así se encajan a lo largo de X (el planificador solo
  mueve las piezas a lo largo de los ejes); en el panel inclinado unas
  lengüetas del jabalcón entrarían inclinadas. Por encima del jabalcón el
  tablón del extremo sigue entero y se apoya en él. En el tablero, los
  jabalcones van con la cara de fuera arriba (`CarasArriba`), como el panel
  con la de delante: así cada uno puede ir en corte común con el panel.

Ariete, visto de frente y de lado:

            /\               _____________________   tejado: dos placas unidas por
           //\\             /                     \  bisagras en la cumbre
          // ||\\  pórtico |      cumbrera         |
         /  \||/ \         |  --:-----------:--    |  correas (cuelgan el tronco)
        /    ()   \        | ===:===========:======|> tronco, colgado de 4 cadenas en V
       /__________ \       |____:___________:______|  suelo (tarima)
      o|          |o         (o)     (o)     (o)     ruedas en ejes de varilla

- Suelo sobre dos largueros que llevan los ejes (varilla comprada); las
  ruedas (discos pegados entre sí y a la varilla) giran con el eje.
- Madera grabada con los dibujos de la tarea 8: tarima en el suelo, una
  viga en cumbrera, correas y largueros, tablones con bandas de hierro en
  el disco de fuera de cada rueda y en el tejado (bajando por la pendiente).
- Dos pórticos en A sobre el suelo, unidos por la cumbrera y dos correas.
  Las figuras van de pie a los lados del tronco, bajo el tejado.
- El tronco es un palo redondo comprado con dos hembrillas; de cada una
  salen dos cadenas en V, una a cada correa: se balancea de verdad hacia
  delante y hacia atrás, pero no se va de lado. Las cadenas pasan por
  encima de la cabeza de las figuras (`HolguraCabeza`): lo comprueban dos
  figuras de referencia de pie junto al tronco (`ArieteFiguras`, no se
  fabrican).
- Tejado de quita y pon que llega casi hasta el suelo (`AlturaAlero`): dos
  placas apoyadas en las barras de los pórticos y unidas por dentro, en la
  cumbre, por bisagras compradas (VarSet `Bisagra`). Las figuras se meten
  levantando una mitad, que gira en las bisagras, o quitándolo. Son las únicas piezas inclinadas: solo giran alrededor de X,
  así que siguen siendo prismas a lo largo de X para el planificador
  (perfiles.py), y no llevan juntas.

Uso: CASTILLO_ELEMENTO=ariete freecadcmd scripts/crear_asedio.py   (o desde preparar.py)
"""

import math
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import FreeCAD as App  # noqa: E402
import Part  # noqa: E402

import comun  # noqa: E402
import crear_accesorios  # noqa: E402
import crear_puente  # noqa: E402
import crear_puertas  # noqa: E402
import fc_comun  # noqa: E402

V = App.Vector
X, Y, Z = V(1, 0, 0), V(0, 1, 0), V(0, 0, 1)
GRUPO = "Asedio"
ENTEROS = {"Tablones", "VentanaTablones", "Semilla", "RuedasPorLado", "DiscosPorRueda", "BisagrasTejado"}
DISTANCIAS = set()      # pueden ser negativas
ANGULOS = {"Inclinacion"}

PARAMETROS = {
    "Parapeto": {
        "Tablones": (10, "Tablones de cada parapeto (su ancho es Tablones × Tablazon.AnchoTablon)"),
        "Inclinacion": (12, "Cuánto se inclina el panel hacia atrás desde la vertical, en grados "
                            "(de pie se vuelca hacia delante con facilidad)"),
        "Alto": (92, "Largo del tablón más alto, a lo largo del panel (una figura mide 75)"),
        "VariacionAlto": (12, "Cuánto puede bajar como mucho cada tablón respecto de Alto"),
        "Semilla": (1, "Semilla de la silueta de los tablones"),
        "VentanaTablones": (2, "Ancho de la tronera, en tablones"),
        "AlturaVentana": (40, "Altura del borde inferior de la tronera a lo largo del panel "
                              "(brazos de la figura)"),
        "AltoVentana": (22, "Alto de la tronera"),
        "FondoJabalcon": (40, "Cuánto se abre el jabalcón sobre la mesa por detrás del panel"),
        "AltoJabalcon": (60, "Hasta dónde sube el jabalcón por el extremo del panel, a lo largo "
                             "del panel"),
        "AnchoJabalcon": (8, "Ancho de las barras del jabalcón (detrás de las muescas de su canto "
                             "delantero)"),
    },
    "Ariete": {
        "Largo": (200, "Largo del suelo"),
        "Ancho": (140, "Ancho del suelo y de la base de los pórticos"),
        "Alto": (180, "Altura de los pórticos sobre el suelo"),
        "AnchoBarra": (12, "Ancho de las barras de los pórticos"),
        "RecesoPortico": (10, "Distancia del extremo del suelo a cada pórtico"),
        "AltoCumbrera": (24, "Alto de la viga cumbrera"),
        "AltoCorrea": (18, "Alto de las correas de los lados"),
        "AlturaCorrea": (115, "Altura del centro de las correas sobre el suelo: de ellas cuelgan "
                              "las cadenas en V del tronco, por encima de la cabeza de las figuras"),
        "AlturaAlero": (15, "Altura del borde de abajo del tejado sobre el suelo: llega casi hasta "
                            "él (las figuras se meten levantando un lado del tejado)"),
        "VueloTejado": (5, "Cuánto sobresale el tejado por delante y por detrás del suelo"),
        "BisagrasTejado": (2, "Bisagras que unen las dos mitades del tejado"),
        "MargenBisagraTejado": (30, "Distancia de las bisagras del tejado a sus extremos"),
        "HolguraCabeza": (5, "Hueco mínimo entre la cabeza de una figura de pie junto al tronco y "
                             "las cadenas, las correas o el tejado"),
        "RadioRueda": (18, "Radio de las ruedas"),
        "RuedasPorLado": (3, "Ruedas (y ejes) por lado"),
        "DiscosPorRueda": (2, "Discos pegados que forman cada rueda"),
        "DiametroAgujeroRueda": (5, "Diámetro de los dos agujeros de adorno de cada rueda (0 = sin ellos)"),
        "MargenRueda": (4, "Distancia de las ruedas de los extremos al extremo del suelo"),
        "DiametroEje": (5, "Diámetro de la varilla de los ejes"),
        "HolguraEje": (0.4, "Holgura del eje en los largueros, donde gira (diámetro)"),
        "MargenEje": (4, "Madera que queda por encima y por debajo del eje en los largueros"),
        "Juego": (0.5, "Separación entre las ruedas y los largueros"),
        "DiametroTronco": (20, "Diámetro del palo redondo que hace de tronco"),
        "LargoTronco": (240, "Largo del tronco"),
        "VueloTronco": (10, "Cuánto asoma el tronco por detrás del suelo"),
        "AlturaTronco": (40, "Altura del centro del tronco sobre el suelo (manos de la figura)"),
        "SeparacionCadenas": (100, "Distancia entre las dos V de cadenas de las que cuelga el tronco"),
        "GrosorCadena": (2, "Grosor de las cadenas de las que cuelga el tronco (agujeros de las correas)"),
    },
}


VARSET = {"parapeto": "Parapeto", "ariete": "Ariete"}
# VarSets compartidos que usa el ariete: se editan en el castillo y preparar.py los copia;
# si falta alguno (este script lanzado sin el castillo), se crea con estos valores.
COMPARTIDOS_ARIETE = {
    "Hembrilla": crear_puente.PARAMETROS["Hembrilla"],
    "Bisagra": crear_puertas.PARAMETROS["Bisagra"],
    "Playmobil": crear_accesorios.PLAYMOBIL,
}


def asegurar_parametros(doc, que):
    """Crea el VarSet del elemento, añade los parámetros que falten y quita los que ya
    no se usan. El ariete lleva además `Hembrilla`, `Bisagra` y `Playmobil` (se editan
    en el castillo)."""
    cambios = 0
    for nombre, params in (COMPARTIDOS_ARIETE.items() if que == "ariete" else ()):
        if fc_comun.varset(doc, nombre) is not None:
            continue
        vs = doc.addObject("App::VarSet", "VarSet" + nombre)
        vs.Label = nombre
        for prop, (valor, ayuda) in params.items():
            vs.addProperty("App::PropertyDistance", prop, "Base", ayuda)
            setattr(vs, prop, valor)
        cambios += 1
    for nombre, params in [(VARSET[que], PARAMETROS[VARSET[que]])]:
        vs = fc_comun.varset(doc, nombre)
        if vs is None:
            vs = doc.addObject("App::VarSet", "VarSet" + nombre)
            vs.Label = nombre
            cambios += 1
        for prop, (valor, ayuda) in params.items():
            if not hasattr(vs, prop):
                tipo = ("App::PropertyInteger" if prop in ENTEROS else
                        "App::PropertyAngle" if prop in ANGULOS else
                        "App::PropertyDistance" if prop in DISTANCIAS else "App::PropertyLength")
                vs.addProperty(tipo, prop, "Base", ayuda)
                setattr(vs, prop, valor)
                cambios += 1
        for prop in vs.PropertiesList:
            if vs.getGroupOfProperty(prop) == "Base" and prop not in params:
                # las propiedades propias del VarSet (Label…) también están en «Base»
                # y no se pueden quitar: removeProperty devuelve False
                cambios += bool(vs.removeProperty(prop))
    return cambios


def leer(doc, que):
    p = {}
    nombre = VARSET[que]
    vs = fc_comun.varset(doc, nombre)
    p[nombre] = {k: (getattr(vs, k) if k in ENTEROS else float(getattr(vs, k).Value))
                 for k in PARAMETROS[nombre]}
    madera = fc_comun.varset(doc, "Madera")
    p["G"] = float(madera.GrosorNormal.Value)
    p["mesa"] = 0.0          # la mesa de juego
    p["tablon"] = fc_comun.parametros_tablazon(doc)["AnchoTablon"]
    if que == "ariete":
        for compartido, params in COMPARTIDOS_ARIETE.items():
            vs = fc_comun.varset(doc, compartido)
            p[compartido] = {k: float(getattr(vs, k).Value) for k in params}
        p["cadena"] = p["Ariete"]["GrosorCadena"]
    return p


# --- geometría -----------------------------------------------------------------

def cara(puntos, huecos=()):
    f = Part.Face(Part.makePolygon(list(puntos) + [puntos[0]]))
    for h in huecos:
        f = f.cut(Part.Face(Part.makePolygon(list(h) + [h[0]])))
    return f


def placa_x(contorno, x0, t, huecos=()):
    """Placa perpendicular a X: polígonos (y, z) en x0, grosor t hacia +X."""
    return cara([V(x0, y, z) for y, z in contorno],
                [[V(x0, y, z) for y, z in h] for h in huecos]).extrude(X * t)


def caja(x0, x1, y0, y1, z0, z1):
    return Part.makeBox(x1 - x0, y1 - y0, z1 - z0, V(x0, y0, z0))


def cilindro(a, b, r):
    d = b - a
    return Part.makeCylinder(r, d.Length, a, d)


def hueco_interior(contorno, barra, techo=None):
    """Hueco que deja un marco de ancho `barra` dentro del contorno (y por debajo de
    `techo`): lista de puntos, o None si no queda sitio."""
    from shapely.geometry import Polygon, box
    dentro = Polygon(contorno).buffer(-barra, join_style=2)
    if techo is not None:
        x0, y0, x1, _ = Polygon(contorno).bounds
        dentro = dentro.intersection(box(x0, y0, x1, techo))
    if dentro.is_empty or dentro.geom_type != "Polygon" or dentro.area < 4 * barra:
        return None
    return [(float(a), float(b)) for a, b in list(dentro.exterior.coords)[:-1]]


# --- parapetos -------------------------------------------------------------------

def alturas_tablones(P, i):
    """Altura de cada tablón del parapeto i: silueta irregular, reproducible."""
    azar = random.Random(f"{P['Semilla']}:{i}")
    hs = [P["Alto"] - round(azar.uniform(0, P["VariacionAlto"])) for _ in range(P["Tablones"])]
    hs[azar.randrange(len(hs))] = P["Alto"]            # al menos uno llega arriba del todo
    return hs


def parapeto(p, i):
    """(panel, [jabalcón izquierdo, jabalcón derecho]) del parapeto i.

    El panel está inclinado hacia atrás alrededor de su canto de abajo por detrás, que
    apoya en la mesa en y = G. (x, t, w) son coordenadas del panel: x a lo ancho, t hacia
    atrás, perpendicular a sus caras, desde la de delante, y w hacia arriba a lo largo del
    panel, desde su canto de abajo; de pie, su cara de delante estaría en y = 0.
    """
    P, G, zm, a = p["Parapeto"], p["G"], p["mesa"], p["tablon"]
    n, nv = P["Tablones"], P["VentanaTablones"]
    th = math.radians(P["Inclinacion"])
    ancho = n * a
    k0 = (n - nv) // 2                                   # primer tablón de la tronera
    z_ventana = P["AlturaVentana"] + P["AltoVentana"]
    f, hj, b = P["FondoJabalcon"], P["AltoJabalcon"], P["AnchoJabalcon"]
    if not 0 <= P["Inclinacion"] < 45:
        raise RuntimeError("Parapeto.Inclinacion debe estar entre 0 y 45 grados")
    if P["Alto"] - P["VariacionAlto"] < z_ventana + a:
        raise RuntimeError("la tronera del parapeto no cabe bajo los tablones más bajos: revisa "
                           "Parapeto.Alto, VariacionAlto, AlturaVentana y AltoVentana")
    if hj + G > P["Alto"] - P["VariacionAlto"]:
        raise RuntimeError("el jabalcón llega casi tan alto como los tablones más bajos del "
                           "parapeto: baja Parapeto.AltoJabalcon")
    if nv < 1 or k0 < 1:
        raise RuntimeError("la tronera del parapeto llega a los extremos, donde van los "
                           "jabalcones: reduce Parapeto.VentanaTablones o pon más tablones")
    hs = alturas_tablones(P, i)
    yf, zf = G * (1 - math.cos(th)), zm + G * math.sin(th)   # canto de abajo, por delante
    atras = V(0, math.cos(th), -math.sin(th))                 # t

    def punto(t, w):
        """(y, z) del punto (t, w) del panel."""
        return (yf + t * math.cos(th) + w * math.sin(th), zf - t * math.sin(th) + w * math.cos(th))

    def cara_panel(pts):
        return [V(x, *punto(0, w)) for x, w in pts]

    # Su cara de delante, en (x, w): en cada extremo, hasta lo alto del jabalcón, la muesca
    # donde entra.
    contorno = [(G, 0), (ancho - G, 0), (ancho - G, hj), (ancho, hj)]
    for k in reversed(range(n)):
        contorno += [((k + 1) * a, hs[k]), (k * a, hs[k])]
    contorno += [(0, hj), (G, hj)]
    contorno = [q for k, q in enumerate(contorno) if q != contorno[k - 1]]
    ventana = [(k0 * a, P["AlturaVentana"]), ((k0 + nv) * a, P["AlturaVentana"]),
               ((k0 + nv) * a, z_ventana), (k0 * a, z_ventana)]
    panel = cara(cara_panel(contorno), [cara_panel(ventana)]).extrude(atras * G).removeSplitter()

    # Jabalcón: triángulo hueco con el pie romo, en (y, z). Su canto delantero es la cara de
    # delante del panel desde la mesa hasta lo alto del jabalcón, y su lado de arriba es
    # perpendicular al panel: ahí se apoya el tablón del extremo.
    perfil = [punto(0, -G * math.tan(th)), (G + f, zm), (G + f, zm + b / 2), punto(G + b, hj), punto(0, hj)]
    # el hueco deja `b` de madera por detrás de las muescas (el grosor del panel)
    hueco = hueco_interior([(G, zm), (G + f, zm), (G + f, zm + b / 2), punto(G + b, hj), punto(G, hj)], b)
    jabalcones = [placa_x(perfil, x, G, [hueco] if hueco else []) for x in (0.0, ancho - G)]
    return panel, jabalcones


def vuelco(formas, zm):
    """Ángulos (grados) que hay que ladear la pieza para que vuelque hacia delante (−Y) y
    hacia atrás, con todas sus piezas de la misma madera (densidad uniforme)."""
    solidos = [x for ss in formas for s in ss for x in s.Solids]
    volumen = sum(s.Volume for s in solidos)
    cdm = sum((s.CenterOfMass * s.Volume for s in solidos), V()) * (1 / volumen)
    apoyo = [v.Point.y for s in solidos for v in s.Vertexes if abs(v.Point.z - zm) < 1e-6]
    delante, detras = min(apoyo), max(apoyo)
    if not delante < cdm.y < detras:
        raise RuntimeError(f"el parapeto se vuelca solo: su centro de masas (y = {cdm.y:.1f}) no "
                           f"cae sobre su apoyo en la mesa ({delante:.1f} a {detras:.1f})")
    alto = cdm.z - zm
    return math.degrees(math.atan2(cdm.y - delante, alto)), math.degrees(math.atan2(detras - cdm.y, alto))


# --- ariete ----------------------------------------------------------------------

def disco_y(x, z, r, y0, t, agujeros=()):
    """Disco perpendicular a Y con agujeros [(x, z, r)]."""
    f = Part.Face(Part.Wire(Part.makeCircle(r, V(x, y0, z), Y)))
    for ax, az, ar in agujeros:
        f = f.cut(Part.Face(Part.Wire(Part.makeCircle(ar, V(ax, y0, az), Y))))
    return f.extrude(Y * t)


def ariete(p):
    """({parte: [sólidos]}, extra) del ariete."""
    A, G, zm, H = p["Ariete"], p["G"], p["mesa"], p["Hembrilla"]
    B, F = p["Bisagra"], p["Playmobil"]
    x0, x1 = 0.0, A["Largo"]
    y0, y1 = 0.0, A["Ancho"]
    xc, yc = (x0 + x1) / 2, (y0 + y1) / 2
    R, re, j = A["RadioRueda"], A["DiametroEje"] / 2, A["Juego"]
    z_eje = zm + R
    z_l0, z_s0 = z_eje - re - A["MargenEje"], z_eje + re + A["MargenEje"]
    z_s1 = z_s0 + G                                      # cara de arriba del suelo
    if z_l0 < zm + 2:
        raise RuntimeError("los largueros del ariete rozan la mesa: aumenta Ariete.RadioRueda")

    suelo = caja(x0, x1, y0, y1, z_s0, z_s1)

    # Ejes, largueros y ruedas.
    nr = A["RuedasPorLado"]
    if nr < 2:
        raise RuntimeError("el ariete necesita al menos 2 ruedas por lado")
    xa, xb = x0 + A["MargenRueda"] + R, x1 - A["MargenRueda"] - R
    xs_eje = [xa + k * (xb - xa) / (nr - 1) for k in range(nr)]
    if xs_eje[1] - xs_eje[0] < 2 * R + 2:
        raise RuntimeError("las ruedas del ariete se tocan: reduce RuedasPorLado o RadioRueda")
    largueros = []
    for ya in (y0, y1 - G):
        larguero = caja(x0, x1, ya, ya + G, z_l0, z_s0)
        for x in xs_eje:
            larguero = larguero.cut(cilindro(V(x, ya - 1, z_eje), V(x, ya + G + 1, z_eje),
                                             re + A["HolguraEje"] / 2))
        largueros.append(larguero)
    nd = A["DiscosPorRueda"]
    ra, rc_ag = A["DiametroAgujeroRueda"] / 2, (R + re) / 2
    if ra and (rc_ag - ra < re + 2 or rc_ag + ra > R - 2):
        raise RuntimeError("los agujeros de adorno no caben en la rueda: reduce "
                           "Ariete.DiametroAgujeroRueda (0 los quita)")
    ruedas, ruedas_int, ejes = [], [], []      # el disco de fuera de cada rueda y los demás
    for x in xs_eje:
        agujeros = [(x, z_eje, re)] + ([(x - rc_ag, z_eje, ra), (x + rc_ag, z_eje, ra)] if ra else [])
        for lado, fuera in ((y0 - j - nd * G, 0), (y1 + j, nd - 1)):
            for d in range(nd):
                (ruedas if d == fuera else ruedas_int).append(
                    disco_y(x, z_eje, R, lado + d * G, G, agujeros))
        ejes.append(cilindro(V(x, y0 - j - nd * G, z_eje), V(x, y1 + j + nd * G, z_eje), re))

    # Pórticos en A: contorno (y, z) sobre el suelo, con la punta chata para la cumbrera.
    alto, barra, medio = A["Alto"], A["AnchoBarra"], A["Ancho"] / 2
    pie, punta = barra / 2, barra                        # alto del pie y media anchura de la punta
    z_c1 = z_s1 + alto - barra / 2                       # cumbrera: cara de arriba
    z_c0 = z_c1 - A["AltoCumbrera"]
    perfil = [(yc - medio, z_s1), (yc + medio, z_s1), (yc + medio, z_s1 + pie),
              (yc + punta, z_s1 + alto), (yc - punta, z_s1 + alto), (yc - medio, z_s1 + pie)]
    hueco = hueco_interior(perfil, barra, z_c0 - barra)
    if hueco is None:
        raise RuntimeError("el pórtico del ariete no deja hueco: revisa Ariete.Ancho, Alto y AnchoBarra")
    xp0, xp1 = x0 + A["RecesoPortico"], x1 - A["RecesoPortico"] - G
    porticos = [placa_x(perfil, x, G, [hueco]) for x in (xp0, xp1)]

    def media_anchura(z):
        """Media anchura exterior del pórtico a la altura z."""
        return medio - (z - z_s1 - pie) * (medio - punta) / (alto - pie)

    # Cumbrera y una correa en cada lado, centrada en la barra; las correas llevan cerca del
    # canto de abajo los agujeros de las cadenas.
    rc = p["cadena"] / 2
    xs_cad = [xc - A["SeparacionCadenas"] / 2, xc + A["SeparacionCadenas"] / 2]
    cumbrera = caja(xp0 + G, xp1, yc - G / 2, yc + G / 2, z_c0, z_c1)
    z_co = z_s1 + A["AlturaCorrea"]
    z_ag = z_co - A["AltoCorrea"] / 2 + 5
    inclinacion = math.atan2(alto - pie, medio - punta)
    ancho_barra_h = barra / math.sin(inclinacion)        # ancho de la barra medido en horizontal
    y_co = media_anchura(z_co) - ancho_barra_h / 2
    if z_co + A["AltoCorrea"] / 2 > z_c0 - 2 or y_co < G:
        raise RuntimeError("las correas del ariete chocan con la cumbrera: baja Ariete.AlturaCorrea")
    if ancho_barra_h < G + 6:
        raise RuntimeError("las barras del pórtico son estrechas para las correas: aumenta "
                           "Ariete.AnchoBarra")
    if media_anchura(z_co + A["AltoCorrea"] / 2) - (y_co + G / 2) < 0.5:
        raise RuntimeError("las correas asoman por fuera de los pórticos y tocarían el tejado: "
                           "aumenta Ariete.AnchoBarra o reduce AltoCorrea")
    if not (xp0 + G + 10 < xs_cad[0] and xs_cad[1] < xp1 - 10):
        raise RuntimeError("las cadenas del ariete caen fuera de las correas: reduce "
                           "Ariete.SeparacionCadenas")
    correas = []
    for s in (-1, 1):
        y = yc + s * y_co
        correa = caja(xp0 + G, xp1, y - G / 2, y + G / 2,
                      z_co - A["AltoCorrea"] / 2, z_co + A["AltoCorrea"] / 2)
        for x in xs_cad:
            correa = correa.cut(cilindro(V(x, y - G, z_ag), V(x, y + G, z_ag), rc + 0.25))
        correas.append(correa)

    # Tronco: palo redondo con la punta en cono. Cuelga de dos hembrillas y de cada una
    # salen dos cadenas en V, una a cada correa: no se va de lado y solo se balancea
    # hacia delante y hacia atrás.
    rt, z_t = A["DiametroTronco"] / 2, z_s1 + A["AlturaTronco"]
    xt0 = x0 - A["VueloTronco"]
    xt1 = xt0 + A["LargoTronco"]
    cono = min(1.2 * rt, A["LargoTronco"] / 4)
    tronco = cilindro(V(xt0, yc, z_t), V(xt1 - cono, yc, z_t), rt).fuse(
        Part.makeCone(rt, rt * 0.35, cono, V(xt1 - cono, yc, z_t), X)).removeSplitter()
    from shapely.geometry import Point, Polygon
    if not Polygon(hueco).contains(Point(yc, z_t).buffer(rt + 5)):
        raise RuntimeError("el tronco no pasa con holgura por el hueco de los pórticos: revisa "
                           "Ariete.DiametroTronco y AlturaTronco")
    ri, rw = H["DiametroInterior"] / 2, H["GrosorAlambre"] / 2
    z_anilla = z_t + rt + 2 + ri + rw                    # centro de la anilla
    if z_anilla + ri + 2 * rw + 10 > z_ag:
        raise RuntimeError("no queda sitio para las cadenas entre el tronco y las correas: baja "
                           "Ariete.AlturaTronco o sube AlturaCorrea")
    anillas, cadenas, largos = [], [], []
    for x in xs_cad:
        anilla = Part.makeTorus(ri + rw, rw, V(x, yc, z_anilla), X)
        cuello = cilindro(V(x, yc, z_anilla - ri - rw), V(x, yc, z_t + rt), rw)
        rosca = cilindro(V(x, yc, z_t + rt), V(x, yc, z_t + rt - min(H["LargoRosca"], 1.6 * rt)),
                         H["DiametroTaladro"] / 2)
        anillas.append(anilla.fuse([cuello, rosca]).removeSplitter())
        for s in (-1, 1):
            # de la anilla al agujero de la correa, sin rozar su cara de dentro, y a través
            puntos = [V(x, yc, z_anilla + ri), V(x, yc + s * (y_co - G / 2 - rc - 0.2), z_ag),
                      V(x, yc + s * (y_co + G / 2 + rc + 0.2), z_ag)]
            cadenas.append(crear_puente.cadena(puntos, rc))
            largos.append(sum((b - a).Length for a, b in zip(puntos, puntos[1:])))
    angulo_v = math.degrees(math.atan2(y_co - G / 2, z_ag - z_anilla - ri))

    # Tejado de quita y pon: dos placas apoyadas en las barras de los pórticos y unidas en
    # la cumbre por bisagras, por dentro. El eje de las bisagras queda a `c` de la cara de
    # dentro de las dos placas y cada placa acaba en la perpendicular a ella por el eje:
    # es como atornillar las bisagras con las placas planas y a tope, y doblarlas.
    # Las placas solo giran alrededor de X: son prismas a lo largo de X (perfiles.py).
    dy, dz = medio - punta, alto - pie
    faldon = math.hypot(dy, dz)
    rn, gb = B["DiametroNudo"] / 2, B["Grosor"]
    c = rn + gb / 2                                      # el nudo, a gb/2 de la madera
    z_bis = z_s1 + pie + (medio * dz - c * faldon) / dy  # eje de las bisagras
    alero = A["AlturaAlero"]
    if not pie < alero < alto - 20:
        raise RuntimeError(f"el tejado del ariete no apoya en los pórticos: Ariete.AlturaAlero debe "
                           f"quedar entre {pie:g} y {alto - 20:g} mm")

    def mas(q, a, v):
        return (q[0] + a * v[0], q[1] + a * v[1])

    xr0, xr1 = x0 - A["VueloTejado"], x1 + A["VueloTejado"]
    tejados, caras_tejado, alas = {}, {}, {}
    for s, parte in ((1, "TejadoIzquierdo"), (-1, "TejadoDerecho")):   # mirando hacia el tronco
        u = (-s * dy / faldon, dz / faldon)                # hacia la cumbre
        n = (s * dz / faldon, dy / faldon)                 # hacia fuera
        arriba = mas((yc, z_bis), c, n)                    # canto de arriba, cara de dentro
        abajo = mas(arriba, (z_s1 + alero - arriba[1]) / u[1], u)
        tejados[parte] = placa_x([abajo, arriba, mas(arriba, G, n), mas(abajo, G, n)], xr0, xr1 - xr0)
        caras_tejado[parte] = [V(0, n[0], n[1])]
        bajo_ala = mas(arriba, -B["Largo"] / 2, u)
        alas[s] = [arriba, bajo_ala, mas(bajo_ala, -gb, n), mas(arriba, -gb, n)]
    nb = A["BisagrasTejado"]
    xa = xr0 + A["MargenBisagraTejado"] + B["Alto"] / 2
    xb = xr1 - A["MargenBisagraTejado"] - B["Alto"] / 2
    xs_bis = [(xa + xb) / 2] if nb == 1 else [xa + k * (xb - xa) / (nb - 1) for k in range(nb)]
    if nb < 1 or xb < xa or (nb > 1 and xs_bis[1] - xs_bis[0] < B["Alto"] + 2):
        raise RuntimeError("las bisagras no caben en el tejado del ariete: revisa "
                           "Ariete.BisagrasTejado y MargenBisagraTejado")
    bisagras = []
    for x in xs_bis:
        x_ini = x - B["Alto"] / 2
        nudo = cilindro(V(x_ini, yc, z_bis), V(x_ini + B["Alto"], yc, z_bis), rn)
        bisagras.append(placa_x(alas[1], x_ini, B["Alto"]).fuse(
            [placa_x(alas[-1], x_ini, B["Alto"]), nudo]).removeSplitter())

    # Figuras de referencia (no se fabrican): de pie, con el brazo junto al tronco y debajo
    # de una V de cadenas, que es donde más cerca tienen la cabeza de las cadenas.
    junto = rt + 1 + F["AnchoBrazo"] + F["AnchoTorso"] / 2
    figuras = [figura_de_pie(F, x, yc + s * junto, z_s1) for s, x in ((1, xs_cad[0]), (-1, xs_cad[1]))]

    formas = {
        "Suelo": [suelo], "Largueros": largueros, "Porticos": porticos, "Cumbrera": [cumbrera],
        "Correas": correas, "Ruedas": ruedas, "RuedasInteriores": ruedas_int, "Ejes": ejes, "Tronco": [tronco],
        "TroncoAnillas": anillas, "TroncoCadenas": cadenas,
        "TejadoIzquierdo": [tejados["TejadoIzquierdo"]], "TejadoBisagras": bisagras,
        "TejadoDerecho": [tejados["TejadoDerecho"]], "Figuras": [f for f, _ in figuras],
    }
    # cara vista de las piezas grabadas por una cara: la de fuera del ariete
    caras = {parte: [V(0, 1 if s.BoundBox.Center.y > yc else -1, 0) for s in formas[parte]]
             for parte in ("Largueros", "Correas", "Cumbrera", "Ruedas")}
    caras.update(caras_tejado)
    extra = {"largo_eje": ejes[0].BoundBox.YLength, "largo_cadena": max(largos), "caras": caras,
             "alto_total": max(t.BoundBox.ZMax for t in tejados.values()) - zm, "alto_suelo": z_s1 - zm,
             "paso_libre": z_co - A["AltoCorrea"] / 2 - z_s1, "angulo_cadenas": angulo_v,
             "cabezas": [cab for _, cab in figuras], "holgura_cabeza": A["HolguraCabeza"]}
    return formas, extra


def figura_de_pie(F, x, y, z):
    """Figura Playmobil de pie (VarSet `Playmobil`, como la del castillo) con los pies en
    (x, y, z), mirando hacia +X. Devuelve (figura, cabeza)."""
    hombros = F["AltoPiernas"] + F["AltoTorso"]
    cuello = hombros + F["AltoCuello"]
    fp, ap = F["FondoPiernas"] / 2, F["AnchoPiernas"] / 2
    ft, at, fb = F["FondoTorso"] / 2, F["AnchoTorso"] / 2, F["FondoBrazo"] / 2
    partes = [caja(x - fp, x + fp, y - ap, y + ap, z, z + F["AltoPiernas"]),
              caja(x - fp, x - fp + F["LargoPie"], y - ap, y + ap, z, z + F["AltoPie"]),
              caja(x - ft, x + ft, y - at, y + at, z + F["AltoPiernas"], z + hombros),
              Part.makeCylinder(F["DiametroCabeza"] / 4, F["AltoCuello"], V(x, y, z + hombros))]
    for s in (-1, 1):
        y0, y1 = sorted((y + s * at, y + s * (at + F["AnchoBrazo"])))
        partes.append(caja(x - fb, x + fb, y0, y1, z + hombros - F["LargoBrazo"], z + hombros))
    cabeza = Part.makeCylinder(F["DiametroCabeza"] / 2, F["AltoTotal"] - cuello, V(x, y, z + cuello))
    return partes[0].fuse(partes[1:] + [cabeza]).removeSplitter(), cabeza


# --- objetos del modelo ----------------------------------------------------------

# parte → (prefijo del objeto, fabricación, desmontable, (trama, dos caras) o None)
PARTES = {
    "Panel": ("Parapeto", "Laser", False, ("Tablones", True)),
    "Jabalcones": ("Parapeto", "Laser", False, None),
    "Suelo": ("Ariete", "Laser", False, ("Tarima", False)),
    "Largueros": ("Ariete", "Laser", False, ("Viga", False)),
    "Porticos": ("Ariete", "Laser", False, None),
    "Cumbrera": ("Ariete", "Laser", False, ("Viga", False)),
    "Correas": ("Ariete", "Laser", False, ("Viga", False)),
    # el disco de fuera de cada rueda: tablones atravesados y dos bandas de hierro
    "Ruedas": ("Ariete", "Laser", False, ("Tablero", False)),
    "RuedasInteriores": ("Ariete", "Laser", False, None),
    "Ejes": ("Ariete", "Comprado", False, None),
    # El orden alfabético de estos tres es su orden de montaje (van en el mismo paso).
    "Tronco": ("Ariete", "Comprado", False, None),
    "TroncoAnillas": ("Ariete", "Comprado", False, None),
    "TroncoCadenas": ("Ariete", "Comprado", False, None),
    # Tejado de quita y pon (no se pega): tablones bajando por la pendiente y dos bandas.
    "TejadoIzquierdo": ("Ariete", "Laser", True, ("Tablones", False)),
    "TejadoBisagras": ("Ariete", "Comprado", False, None),
    "TejadoDerecho": ("Ariete", "Laser", True, ("Tablones", False)),
    "Figuras": ("Ariete", "Referencia", False, None),
}
NOTAS = {
    "Panel": "Parapeto para los soldados, inclinado hacia atrás para que no se vuelque: la tronera "
             "queda a la altura de los brazos de la figura. Sus lengüetas entran de lado en las "
             "muescas de los jabalcones. Lija bien las puntas de los tablones.",
    "Jabalcones": "Los jabalcones van en los extremos del panel, con el pie hacia atrás: las lengüetas "
                  "del panel entran de lado en las muescas de su canto delantero y el tablón del "
                  "extremo apoya encima. Encólalos a escuadra.",
    "Suelo": "Suelo del ariete, con la tarima grabada hacia arriba.",
    "Largueros": "Debajo del suelo, uno a cada lado, con los agujeros de los ejes alineados.",
    "Porticos": "Monta aparte los dos pórticos con la cumbrera y las correas y encaja el conjunto "
                "en el suelo.",
    "Cumbrera": "Entre las puntas de los dos pórticos.",
    "Correas": "Una a cada lado, entre los pórticos, con los agujeros de las cadenas abajo.",
    "Ruedas": "El disco grabado de cada rueda va por fuera, pegado a los demás con los agujeros "
              "alineados. No pegues las ruedas a los largueros.",
    "RuedasInteriores": "Cada rueda son {discos} discos pegados entre sí: estos van por dentro, "
                        "junto al larguero (sin pegarlos a él).",
    "Ejes": "Pasa cada varilla por los dos largueros (sin cola: tiene que girar) y pega una rueda "
            "en cada punta, dejando un poco de juego con el larguero.",
    "Tronco": "Mete el tronco por el hueco de los pórticos, con la punta hacia delante. Afila la "
              "punta con un sacapuntas grande o con lija, y redondea los cantos.",
    "TroncoAnillas": "Enrosca las dos hembrillas en el lomo del tronco, a la altura de los agujeros "
                     "de las correas (haz antes un agujero guía de Ø{taladro:g} mm); una gota de "
                     "epoxi en la rosca.",
    "TroncoCadenas": "De cada hembrilla salen dos cadenas en V, una a cada correa: pásala por el "
                     "agujero de la correa y ciérrala por fuera con una anilla o un alambre. Las "
                     "cuatro igual de largas: el tronco debe colgar horizontal, a la altura de las "
                     "manos de las figuras, y balancearse hacia delante y hacia atrás sin tocar "
                     "los pórticos.",
    "TejadoIzquierdo": "El tejado no se pega: para meter las figuras, levanta una mitad (gira en las "
                       "bisagras) o quítalo entero. "
                       "Lo más fácil es unir antes las dos mitades con las bisagras (paso "
                       "siguiente) y ponerlo entero, doblado, sobre las barras de los pórticos, "
                       "con los tablones grabados por fuera.",
    "TejadoBisagras": "Por dentro, en la cumbre. Pon las dos mitades del tejado planas sobre la "
                      "mesa, con la cara lisa hacia arriba y los cantos de arriba a tope, y fija "
                      "cada bisagra con un ala en cada mitad y el nudo justo sobre la junta (sus "
                      "clavitos y una gota de epoxi). Comprueba que el tejado se dobla sin rozar.",
    "TejadoDerecho": "La otra mitad del tejado, unida a la primera por las bisagras.",
}
# Orden de montaje que el planificador no puede deducir (las ruedas van en los ejes, que no ve).
# El tejado, de quita y pon, va lo último; las bisagras se dibujan entre sus dos mitades
# (sus anfitrionas son las de la primera).
DESPUES = {"RuedasInteriores": ["Suelo", "Largueros"], "Ruedas": ["Suelo", "Largueros", "RuedasInteriores"],
           "TejadoIzquierdo": ["Ruedas"], "TejadoDerecho": ["TejadoIzquierdo"]}
# Dirección por la que se saca cada elemento comprado (se coloca al revés).
DIRECCIONES = {"Ejes": V(0, -1, 0), "Tronco": V(1, 0, 0), "TroncoAnillas": V(0, 0, 1),
               "TroncoCadenas": V(0, 0, 1), "TejadoBisagras": V(0, -1, 0)}
# Piezas donde va cada comprado que no las toca (el tronco cuelga en el aire), o las que se
# eligen (las bisagras del tejado: se ven antes de poner la segunda mitad).
ANFITRIONES = {parte: ["Porticos", "Correas", "Suelo"]
               for parte in ("Tronco", "TroncoAnillas", "TroncoCadenas")}
ANFITRIONES["TejadoBisagras"] = ["TejadoIzquierdo"]


def nombre_objeto(parte):
    return PARTES[parte][0] + parte


def articulo(parte, p, extra):
    A, H, B = p["Ariete"], p["Hembrilla"], p["Bisagra"]
    if parte == "Ejes":
        return "Varilla", f"Varilla de madera Ø{A['DiametroEje']:g} mm, {math.ceil(extra['largo_eje'])} mm"
    if parte == "Tronco":
        return "Tronco", (f"Palo redondo de madera Ø{A['DiametroTronco']:g} mm, "
                          f"{A['LargoTronco']:g} mm (tronco del ariete)")
    if parte == "TroncoAnillas":
        return "Hembrilla", (f"Hembrilla cerrada de rosca, anilla Ø{H['DiametroInterior']:g} mm "
                             f"interior, alambre {H['GrosorAlambre']:g} mm, rosca "
                             f"Ø{H['DiametroRosca']:g} × {H['LargoRosca']:g} mm (tronco del ariete)")
    if parte == "TejadoBisagras":
        return "Bisagra", f"Bisagra de latón en miniatura {B['Largo']:g} × {B['Alto']:g} mm (tejado del ariete)"
    largo = math.ceil((extra["largo_cadena"] + 20) / 10) * 10
    return "Cadena", f"Cadena fina de latón (eslabón ≤ {p['cadena']:g} mm), {largo:.0f} mm"


def anadir_propiedades(obj, parte, p, extra, partes):
    """Pone las propiedades de fabricación; devuelve True si ha cambiado alguna."""
    _, fabricacion, desmontable, trama = PARTES[parte]
    if fabricacion == "Referencia":      # figuras: el build no las lee
        if "Fabricacion" not in obj.PropertiesList:
            obj.addProperty("App::PropertyEnumeration", "Fabricacion", "Fabricacion", "Cómo se fabrica la pieza")
            obj.Fabricacion = ["Laser", "Impresion3D", "Comprado", "Referencia"]
        cambio = obj.Fabricacion != "Referencia"
        obj.Fabricacion = "Referencia"
        return cambio
    nota = NOTAS.get(parte, "")
    if "Ariete" in p:
        nota = nota.format(discos=p["Ariete"]["DiscosPorRueda"], taladro=p["Hembrilla"]["DiametroTaladro"])
    valores = {"Fabricacion": fabricacion, "Desmontable": desmontable, "NotaMontaje": nota,
               "MontarDespues": [nombre_objeto(d) for d in DESPUES.get(parte, []) if d in partes]}
    if fabricacion == "Laser":
        valores.update(Grabado=trama is not None, Trama=trama[0] if trama else "Silleria",
                       DosCaras=bool(trama and trama[1]),
                       CarasGrabado=extra.get("caras", {}).get(parte, []),
                       CarasArriba=extra.get("arriba", {}).get(parte, []))
    props = list(crear_puertas.PROPIEDADES)
    if fabricacion == "Laser":
        props.append(("App::PropertyVectorList", "CarasGrabado",
                      "Normal de la cara que se graba, una por pieza (vacío: la elige juntas.py)"))
        props.append(("App::PropertyVectorList", "CarasArriba",
                      "Sin grabado ni pintura, normal de la cara que va arriba en el tablero, una por "
                      "pieza (vacío: la interior)"))
    if fabricacion == "Comprado":
        tipo, texto = articulo(parte, p, extra)
        valores.update(Tipo=tipo, Articulo=texto, Direccion=DIRECCIONES[parte],
                       AnfitrionesPorContacto=parte not in ANFITRIONES,
                       Anfitriones=[nombre_objeto(a) for a in ANFITRIONES.get(parte, [])])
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


def disenar(p, que):
    if que == "ariete":
        formas, extra = ariete(p)
    else:
        panel, jabalcones = parapeto(p, 0)
        formas = {"Panel": [panel], "Jabalcones": jabalcones}
        xc = panel.BoundBox.Center.x
        # Los jabalcones, con la cara de fuera arriba en el tablero, como la de delante del panel
        # (la grabada): con la interior arriba, para encajar su borde con el del panel uno de los
        # dos tendría que ir boca abajo y no habría corte común.
        arriba = {"Jabalcones": [V(1 if s.BoundBox.Center.x > xc else -1, 0, 0) for s in jabalcones]}
        extra = {"vuelco": vuelco(formas.values(), p["mesa"]), "alto_parapeto": panel.BoundBox.ZMax - p["mesa"],
                 "inclinacion": p["Parapeto"]["Inclinacion"], "arriba": arriba}
    return {k: v for k, v in formas.items() if v}, extra


def choca(a, b):
    return a.BoundBox.intersect(b.BoundBox) and a.common(b).Volume > 1e-3


def comprobar(doc, formas, extra, propios, log):
    """Nada se solapa: ni las piezas entre sí ni con el resto del modelo."""
    nuevos = [(parte, s) for parte, ss in formas.items() for s in ss]
    for i, (pa, a) in enumerate(comun.progreso(nuevos, "Comprobando choques", mudo=True)):
        for pb, b in nuevos[i + 1:]:
            # un comprado puede entrar en otro (la rosca de la hembrilla en el tronco)
            if PARTES[pa][1] == PARTES[pb][1] == "Comprado":
                continue
            if choca(a, b):
                raise RuntimeError(f"{nombre_objeto(pa)} choca con {nombre_objeto(pb)}")
    for o in fc_comun.objetos_fabricables(doc):
        if o.Name in propios or o.Fabricacion not in ("Laser", "Comprado"):
            continue
        for parte, s in nuevos:
            if choca(s, o.Shape):
                raise RuntimeError(f"{nombre_objeto(parte)} choca con {o.Label}")
            if s.BoundBox.intersect(o.Shape.BoundBox) and s.distToShape(o.Shape)[0] < 1e-3:
                raise RuntimeError(f"{nombre_objeto(parte)} toca {o.Label}: este modelo solo "
                                   f"debe tener la máquina de asedio")
    hueco = None
    for cabeza in extra.get("cabezas", []):
        for parte, s in nuevos:
            if PARTES[parte][1] == "Referencia":
                continue
            d = cabeza.distToShape(s)[0]
            if d < extra["holgura_cabeza"]:
                raise RuntimeError(f"la cabeza de una figura de pie junto al tronco queda a {d:.1f} mm de "
                                   f"{nombre_objeto(parte)} (Ariete.HolguraCabeza = "
                                   f"{extra['holgura_cabeza']:g}): sube Ariete.Alto y AlturaCorrea")
            hueco = d if hueco is None else min(hueco, d)
    if "alto_total" in extra:
        log(f"  ariete: {extra['alto_total']:.0f} mm de alto, suelo a {extra['alto_suelo']:.1f} mm de la "
            f"mesa, {extra['paso_libre']:.0f} mm libres bajo las correas; cadenas en V a "
            f"±{extra['angulo_cadenas']:.0f}° de la vertical, a {hueco:.1f} mm de la cabeza de las "
            f"figuras; ejes de {extra['largo_eje']:.0f} mm, cadenas de {extra['largo_cadena']:.0f} mm")
    if "vuelco" in extra:
        log(f"  parapeto: inclinado {extra['inclinacion']:g}° hacia atrás, {extra['alto_parapeto']:.0f} mm de "
            f"alto; vuelca si se ladea {extra['vuelco'][0]:.0f}° hacia delante o {extra['vuelco'][1]:.0f}° "
            f"hacia atrás")


def actualizar(doc, que, log=print):
    """Crea o regenera el parapeto o el ariete (`que`). Devuelve el nº de objetos cambiados."""
    cambios = asegurar_parametros(doc, que)
    doc.recompute()
    p = leer(doc, que)
    grupo = doc.getObject(GRUPO) or doc.addObject("App::DocumentObjectGroup", GRUPO)
    propios = {o.Name for o in grupo.Group} | {nombre_objeto(k) for k in PARTES}
    formas, extra = disenar(p, que)
    comprobar(doc, formas, extra, propios, log)
    vistos = set()
    for parte, solidos in formas.items():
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
        cambio |= anadir_propiedades(obj, parte, p, extra, formas)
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
    if comun.ELEMENTO not in VARSET:
        raise SystemExit("CASTILLO_ELEMENTO debe ser parapeto o ariete")
    doc = fc_comun.abrir_documento()
    cambios = actualizar(doc, comun.ELEMENTO)
    if not cambios:
        print("Máquinas de asedio al día; sin cambios.")
        return
    fc_comun.guardar_conservando_gui(doc, comun.FCSTD)
    print(f"Máquinas de asedio actualizadas ({cambios} cambios); guardado {comun.FCSTD}.")


if fc_comun.es_script_principal(__file__):
    fc_comun.ejecutar(main)
