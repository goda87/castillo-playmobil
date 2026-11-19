r"""Árbol de Navidad para las figuras Playmobil: árbol en su peana, bolas, estrella y regalos.

Juguete suelto como los accesorios: un modelo propio (modelos/arbol.FCStd) con una
sola unidad sobre la mesa (z = 0), el árbol en el origen; cuántos se cortan lo dice el
pedido. Se genera a partir del VarSet `Arbol` (más `Madera` y `Laser`, que se editan en
el castillo); `preparar.py` lo regenera en cada build. No editar a mano los objetos del
grupo `Arbol`: se sobrescriben.

Visto de frente (−Y) y desde arriba:

             ★        estrella                            │   mitad B (ranura abajo, plano YZ)
            /|\                                   ────────┼────────   mitad A (ranura arriba,
           /_|_\      pisos de ramas, con                ┌┼┐               plano XZ)
          /o |  \     bolas pegadas en las               └┼┘ peana
         /___|__o\    puntas                    mediano   │ pequeño   grande
             ▐▌       tronco                     ▢▢       │   ▢▢       ▢▢▢    regalos, en los huecos
          ┌──┴┴──┐    peana (un cajón)           ▢▢           ▢▢       ▢▢▢    de delante
          └──────┘

- **Árbol**: dos siluetas iguales de 3 mm encajadas en cruz a media madera, sin cola
  (se desmonta para guardarlo plano): la mitad A (plano XZ) tiene la ranura desde arriba
  y la B (plano YZ), desde abajo, hasta la misma altura. A se recorta arriba donde sus
  dos puntas quedarían más finas que `AnchoMinimo`; la punta de B sigue hasta la estrella.
  Los troncos atraviesan la tapa de la peana por un agujero en cruz y apoyan en su fondo.
- **Peana**: un cajón cuadrado con juntas de peine (las hace juntas.py).
- **Bolas**: discos con su asa, pegados de plano en las puntas de las ramas de las dos caras
  de cada mitad, a pisos alternos (en cada hueco de la cruz se ve una cara con bolas en los
  pisos pares y otra en los impares). Lejos de la ranura: la otra mitad tiene que pasar.
- **Estrella**: de cinco puntas, en el plano de A, con una ranura desde abajo que abraza la
  punta de B. Sin cola.
- **Regalos**: tres cajas con juntas de peine (las hace juntas.py; un objeto por caja, así
  se monta una entera cada vez) y una tapa que se quita (`Desmontable`): debajo lleva
  pegado un tapón que entra en la boca de la caja con `HolguraTapa`, y encima un lazo con
  una espiga en una ranura de la tapa. Van en los huecos de delante entre las ramas, sin
  tocar el árbol, la peana ni las bolas y con sitio alrededor para montarlos.

Las mitades del árbol, la estrella y las tapas son `Desmontable`, así que juntas.py no
les hace juntas: sus encajes (media madera, agujero en cruz, ranuras) están dibujados
aquí, a su medida (el juego lo pone el corte). Las piezas se pintan (`Pintura`,
`Pinturas` una por pieza y `PinturaEntera`): solo lo ven los renders.

El script falla con un error claro si alguna silueta se parte o queda más fina que
`AnchoMinimo`, si una bola no apoya en su rama o choca, si la estrella toca la mitad A o
si un regalo toca algo.

Uso: CASTILLO_ELEMENTO=arbol freecadcmd scripts/crear_arbol.py   (o desde preparar.py)
"""

import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import FreeCAD as App  # noqa: E402
import Part  # noqa: E402
from shapely import affinity  # noqa: E402
from shapely.geometry import LineString, Polygon, box  # noqa: E402
from shapely.ops import unary_union  # noqa: E402

import belen_escena  # noqa: E402
import comun  # noqa: E402
import crear_puertas  # noqa: E402
import fc_comun  # noqa: E402

V = App.Vector
GRUPO = "Arbol"
ELEMENTO = "arbol"
VARSET = "Arbol"
LONGITUD, ENTERO = "App::PropertyLength", "App::PropertyInteger"
PARAMETROS = {
    "Alto": (110, LONGITUD, "De la tapa de la peana a la punta del árbol (sin la estrella)"),
    "Ancho": (84, LONGITUD, "Ancho del piso de ramas de abajo, de punta a punta"),
    "Pisos": (4, ENTERO, "Pisos de ramas"),
    "AltoTronco": (10, LONGITUD, "Tronco que se ve entre la peana y las puntas de las ramas de abajo"),
    "AnchoTronco": (14, LONGITUD, "Ancho del tronco, que entra en la peana por un agujero en cruz"),
    "LadoPeana": (46, LONGITUD, "Lado de la peana (un cajón cuadrado)"),
    "AltoPeana": (22, LONGITUD, "Alto de la peana"),
    "RadioEstrella": (12, LONGITUD, "Radio de las puntas de la estrella"),
    "DiametroBola": (9, LONGITUD, "Diámetro de las bolas que se pegan en las puntas de las ramas"),
    "LadoRegalo": (24, LONGITUD, "Lado del regalo mediano; el grande y el pequeño salen de él"),
    "HolguraTapa": (0.3, LONGITUD, "Holgura por cada lado entre el tapón de la tapa de un regalo y la caja"),
    "AnchoMinimo": (2, LONGITUD, "Lo más fino que puede quedar un trozo de pieza (puntas del árbol, "
                                 "lazos…): el script falla si algo es más fino"),
}

# Forma del árbol (proporciones; las medidas salen del VarSet)
RATIO_PISO = 1.6      # alto de cada piso / distancia entre las puntas de dos pisos
CIMA = 0.42           # ancho del piso de arriba / ancho del de abajo
CAIDA = 0.1           # cuánto sube el borde de abajo de un piso en el centro (× su alto)
REDONDEO = 0.6        # mm: puntas romas en las siluetas (árbol, estrella, bolas, lazos)
ANCHO_PUNTA = 2.0     # × grosor: ancho de la punta de B en la que se encaja la estrella
SUBE_ESTRELLA = -0.1  # × radio: centro de la estrella por encima de la punta del árbol
RATIO_ESTRELLA = 0.45  # radio interior / radio de las puntas
# Bolas: el asa encima del disco y cuánto cuelgan del borde de la rama
ASA = (0.4, 0.22)     # ancho y alto del asa (× diámetro)
CUELGA = (0.1, 0.2, 0.3, 0.4)   # alturas del centro de la bola sobre el borde de abajo de la rama
                                # (× diámetro) que se prueban, de más a menos colgada
APOYO_BOLA = 0.55     # parte de la bola que tiene que apoyar en la rama (área)
HOLGURA = 0.5         # mm entre piezas que no se tocan (estrella y mitad A, bolas, regalos)
SEPARACION_REGALOS = 6.0   # mm de los regalos a la peana, a las bolas y entre sí: más que el
                           # grosor, para que cada costado pueda soltarse de sus lengüetas
# Regalos: (nombre, (largo X, ancho Y, alto) × LadoRegalo, eje del lazo, color caja, color lazo)
REGALOS = [
    ("Grande", (1.33, 1.08, 1.0), "x", "#c62828", "#f2c14e"),
    ("Mediano", (1.0, 1.0, 0.83), "y", "#1f5fbf", "#f4f4f4"),
    ("Pequeno", (0.65, 0.8, 0.75), "y", "#7b1fa2", "#f2c14e"),
]
LAZO = {"ancho": 0.75, "alto": 0.5, "espiga": 0.3}   # × lado de la tapa en su eje; × ancho; × ancho
VERDE, DORADO = "#2e7d32", "#f2c14e"
COLORES_BOLAS = ["#d32f2f", "#f2c14e", "#1e6fd9"]   # rojo, dorado, azul

# Partes en orden de montaje (es el de los objetos en el modelo: los números de pieza siguen
# ese orden, AN1 = el fondo de la peana). parte → (fabricación, desmontable)
PARTES = {
    "PeanaFondo": ("Laser", False),
    "PeanaFrentes": ("Laser", False),
    "PeanaCostados": ("Laser", False),
    "PeanaTapa": ("Laser", False),
    "RanuraArriba": ("Laser", True),
    "RanuraAbajo": ("Laser", True),
    "BolasDelante": ("Laser", False),
    "BolasDetras": ("Laser", False),
    "BolasIzquierda": ("Laser", False),
    "BolasDerecha": ("Laser", False),
    "Estrella": ("Laser", True),
    "RegaloGrande": ("Laser", False),
    "RegaloMediano": ("Laser", False),
    "RegaloPequeno": ("Laser", False),
    "RegalosTapones": ("Laser", False),
    "RegalosTapas": ("Laser", True),
    "RegalosLazos": ("Laser", False),
}
# Bolas: objeto → (mitad, cara: signo de la normal hacia la que miran)
BOLAS = {"BolasDelante": ("A", -1), "BolasDetras": ("A", 1),
         "BolasIzquierda": ("B", -1), "BolasDerecha": ("B", 1)}
NOTA_BOLAS = ("Pega las bolas en las puntas de las ramas, con poca cola. Es más fácil con la mitad "
              "del árbol tumbada: sácala de la peana, pega las bolas de una cara, deja secar, dale la "
              "vuelta, pega las de la otra y vuelve a montarla. No pongas bolas junto a la ranura: por ahí "
              "pasa la otra mitad.")
NOTA_CAJAS = ("Tres regalos para poner debajo del árbol, en los huecos entre las ramas. Cada caja se "
              "monta como la peana: el fondo, los frentes y los costados; las tapas, al final.")
NOTAS = {
    # Las notas de un paso caben en 4 líneas (instrucciones.py), con «Encola las juntas…» delante.
    "PeanaFondo": "Antes de montar, pinta las piezas (acrílico, dos manos finas): el árbol de verde, la "
                  "estrella de dorado, las bolas de colores y los regalos como más te guste. No pintes "
                  "las ranuras ni el agujero de la peana: la pintura engorda la madera y luego no "
                  "encajan. La peana puede quedar de madera.",
    "PeanaTapa": "La tapa lleva el agujero en cruz por el que entra el tronco del árbol: que no le "
                 "llegue la cola.",
    "RanuraArriba": "El árbol son dos mitades que se encajan en cruz, sin cola: así se desmonta y se "
                    "guarda plano. Mete primero la mitad con la ranura arriba en el agujero de la peana, "
                    "hasta que el tronco toque el fondo.",
    "RanuraAbajo": "Baja la otra mitad, con la ranura abajo, por la ranura de la primera, hasta que su "
                   "tronco entre en la peana. Si queda flojo, una gota de cola en la peana (ya no se "
                   "podrá desmontar).",
    "BolasDelante": NOTA_BOLAS, "BolasDetras": NOTA_BOLAS, "BolasIzquierda": NOTA_BOLAS,
    "BolasDerecha": NOTA_BOLAS,
    "Estrella": "La estrella va arriba del todo: su ranura abraza la punta de la mitad con la ranura "
                "abajo. Sin cola, para poder desmontar el árbol.",
    "RegaloGrande": NOTA_CAJAS, "RegaloMediano": NOTA_CAJAS, "RegaloPequeno": NOTA_CAJAS,
    "RegalosTapones": "El tapón va pegado debajo de la tapa, no en la caja: ponlo sin cola en la boca "
                      "de la caja y pega la tapa encima, centrada. Cuando seque, la tapa sale con su "
                      "tapón.",
    "RegalosTapas": "La tapa no se pega a la caja: así el regalo se abre y se puede esconder dentro algo "
                    "pequeño.",
    "RegalosLazos": "Pega cada lazo en la ranura de su tapa.",
}
# Orden de montaje: el planificador lo deduce casi todo de la geometría, pero no sabe que las
# bolas van pegadas en el árbol (son piezas sueltas) ni el orden de las partes de un regalo.
DESPUES = {"RanuraAbajo": ["RanuraArriba"],
           **{b: ["RanuraAbajo"] for b in BOLAS},
           "Estrella": list(BOLAS),
           "RegaloGrande": ["Estrella"], "RegaloMediano": ["RegaloGrande"], "RegaloPequeno": ["RegaloMediano"],
           "RegalosTapones": ["RegaloGrande", "RegaloMediano", "RegaloPequeno"],
           "RegalosTapas": ["RegalosTapones"], "RegalosLazos": ["RegalosTapas"]}


def nombre_objeto(parte):
    return GRUPO + parte


def asegurar_parametros(doc):
    """Crea el VarSet `Arbol`, le añade los parámetros que falten y quita los que ya no se usan."""
    cambios = 0
    vs = fc_comun.varset(doc, VARSET)
    if vs is None:
        vs = doc.addObject("App::VarSet", "VarSet" + VARSET)
        vs.Label = VARSET
        cambios += 1
    for prop, (valor, tipo, ayuda) in PARAMETROS.items():
        if not hasattr(vs, prop):
            vs.addProperty(tipo, prop, "Base", ayuda)
            setattr(vs, prop, valor)
            cambios += 1
    for prop in vs.PropertiesList:
        if vs.getGroupOfProperty(prop) == "Base" and prop not in PARAMETROS:
            cambios += bool(vs.removeProperty(prop))
    return cambios


def leer(doc):
    vs = fc_comun.varset(doc, VARSET)
    p = {}
    for k in PARAMETROS:
        val = getattr(vs, k)
        p[k] = float(val.Value) if hasattr(val, "Value") else int(val)
    p["G"] = float(fc_comun.varset(doc, "Madera").GrosorNormal.Value)
    p["DienteMin"] = fc_comun.parametros_laser(doc)["DienteMin"]
    return p


# --- 2D (shapely): siluetas en (u, z), u = 0 en el eje del árbol, z desde la mesa ---------

def romo(g):
    """Puntas romas (redondea las esquinas salientes; las entrantes quedan vivas). Se recorta
    con la silueta: los arcos en cuerdas dejarían en las esquinas entrantes unas milésimas
    de más, y una espiga no entraría en su ranura."""
    return g.buffer(-REDONDEO, quad_segs=6).buffer(REDONDEO, quad_segs=6).intersection(g)


def semiancho(g, z):
    """Lo más lejos del eje que llega la silueta a la altura z."""
    corte = g.intersection(LineString([(-1e4, z), (1e4, z)]))
    if corte.is_empty:
        return 0.0
    minx, _, maxx, _ = corte.bounds
    return max(abs(minx), abs(maxx))


def piso(w, z0, h, c):
    """Un piso de ramas: costados cóncavos que acaban en dos puntas (±w, z0) y el borde de
    abajo, que sube hasta z0 + c en el centro."""
    costado = belen_escena.bezier((0, z0 + h), (0.45 * w, z0 + 0.47 * h), (w, z0))
    abajo = belen_escena.bezier((w, z0), (0.6 * w, z0 + c), (0, z0 + c))[1:]
    mitad = costado + abajo
    return Polygon(mitad + [(-u, z) for u, z in reversed(mitad)][1:-1]).buffer(0)


def arbol(p):
    """Silueta común de las dos mitades y la forma de cada piso: (silueta, [(w, z0, h, piso)])."""
    G, n = p["G"], p["Pisos"]
    z_ramas = p["AltoPeana"] + p["AltoTronco"]
    alto = p["AltoPeana"] + p["Alto"] - z_ramas
    paso = alto / (n - 1 + RATIO_PISO)
    h = RATIO_PISO * paso
    pisos = []
    for i in range(n):
        w = p["Ancho"] / 2 * (1 - (1 - CIMA) * (i / (n - 1) if n > 1 else 0))
        z0 = z_ramas + i * paso
        pisos.append((w, z0, h, piso(w, z0, h, CAIDA * h)))
    tronco = box(-p["AnchoTronco"] / 2, G, p["AnchoTronco"] / 2, z_ramas + CAIDA * h + 2)
    return unary_union([tronco] + [x[3] for x in pisos]), pisos


def estrella(radio, zc):
    pts = []
    for k in range(10):
        a = math.pi / 2 + k * math.pi / 5
        r = radio if k % 2 == 0 else radio * RATIO_ESTRELLA
        pts.append((r * math.cos(a), zc + r * math.sin(a)))
    return Polygon(pts)


def mitades(p):
    """Siluetas de las dos mitades y de la estrella, y las cotas del encaje."""
    G, minimo = p["G"], p["AnchoMinimo"]
    sil, pisos = arbol(p)
    z_cima = p["AltoPeana"] + p["Alto"]
    R = p["RadioEstrella"]
    zc = z_cima + SUBE_ESTRELLA * R
    # Punta de B: el piso de arriba se estrecha hasta ANCHO_PUNTA × grosor y sigue recta hasta
    # el centro de la estrella, que se encaja en ella con una ranura desde abajo.
    ancho_punta = ANCHO_PUNTA * G
    z_cuello = z_cima
    while semiancho(sil, z_cuello) < ancho_punta / 2 and z_cuello > pisos[-1][1]:
        z_cuello -= 0.05
    punta = box(-ancho_punta / 2, z_cuello - 0.5, ancho_punta / 2, zc)
    sil_b = unary_union([sil.intersection(box(-1e4, -1e4, 1e4, z_cuello)), punta])
    est = estrella(R, zc).difference(box(-G / 2, zc - 2 * R, G / 2, zc))
    est = romo(est)
    # A se corta arriba donde sus dos puntas (a los lados de la ranura) quedarían más finas que
    # AnchoMinimo o tocarían la estrella, que va en su mismo plano.
    z_corte = zc
    while z_corte > pisos[-1][1]:
        if semiancho(sil, z_corte) >= G / 2 + minimo + REDONDEO:
            cortada = sil.intersection(box(-1e4, -1e4, 1e4, z_corte))
            if cortada.distance(est) >= HOLGURA + 0.05:
                break
        z_corte -= 0.25
    else:
        raise RuntimeError("no queda sitio para la punta de la mitad A bajo la estrella: aumenta "
                           "Arbol.Alto o reduce Arbol.RadioEstrella")
    # Las dos ranuras llegan a la misma altura, a medio camino entre el fondo de la peana y el
    # corte de A.
    z_medio = (G + z_corte) / 2
    sil_a = sil.intersection(box(-1e4, -1e4, 1e4, z_corte)).difference(box(-G / 2, z_medio, G / 2, 1e4))
    sil_b = sil_b.difference(box(-G / 2, 0, G / 2, z_medio))
    return {"A": romo(sil_a), "B": romo(sil_b), "estrella": est, "pisos": pisos,
            "z_medio": z_medio, "z_corte": z_corte, "z_cuello": z_cuello, "zc": zc,
            "silueta": sil}


def bola(d, u, z):
    """Disco de diámetro d con su asa encima, centrado en (u, z)."""
    asa_w, asa_h = ASA[0] * d, ASA[1] * d
    asa = box(u - asa_w / 2, z + d / 2 - 0.3 * asa_h, u + asa_w / 2, z + d / 2 + asa_h)
    return romo(unary_union([belen_escena.circulo(u, z, d / 2), asa]))


def borde_abajo(piso_, u):
    """Altura del borde de abajo de un piso en u."""
    corte = piso_.intersection(LineString([(u, -1e4), (u, 1e4)]))
    return corte.bounds[1]


def bolas(p, sil_mitad, pisos, mitad, cara):
    """[(u, z, silueta)] de las bolas de una cara de una mitad: en las puntas de las ramas, en
    los pisos pares o impares según el hueco de la cruz al que da cada lado."""
    d = p["DiametroBola"]
    lejos = 1.5 * p["G"] + HOLGURA     # de la ranura: la otra mitad y sus bolas
    salida = []
    for lado in (1, -1):
        # A cada hueco de la cruz dan dos alas: una con bolas en los pisos pares y otra en los impares.
        paridad = int((cara * lado > 0) == (mitad == "A"))
        for i, (w, _, _, piso_) in enumerate(pisos):
            if (i + paridad) % 2:
                continue
            # Lo más cerca de la punta que se pueda, colgando del borde de la rama lo más que se pueda.
            for u, z in ((w - (0.5 + 0.1 * k) * d, None) for k in range(16)):
                for sube in CUELGA:
                    z = borde_abajo(piso_, u) + sube * d
                    g = bola(d, u, z)
                    if g.intersection(sil_mitad).area >= APOYO_BOLA * g.area:
                        break
                else:
                    continue
                break
            else:
                raise RuntimeError(f"una bola del piso {i + 1} no apoya en la rama: reduce "
                                   "Arbol.DiametroBola")
            if u - d / 2 < lejos:
                raise RuntimeError(f"una bola del piso {i + 1} queda a menos de {lejos:g} mm de la "
                                   "ranura del árbol: reduce Arbol.DiametroBola o aumenta Arbol.Ancho")
            salida.append((lado * u, z, affinity.scale(g, lado, 1, origin=(0, 0))))
    return salida


def lazo(ancho, alto, espiga, G, minimo):
    """Lazo de pie sobre la tapa, en (a, z) con a = 0 en su centro y z = 0 en la tapa: dos
    lazadas (con agujero si cabe), el nudo, la base y una espiga que entra en la tapa."""
    base = Polygon([(-0.2 * ancho, 0), (0.2 * ancho, 0), (0.1 * ancho, 0.35 * alto),
                    (-0.1 * ancho, 0.35 * alto)])
    nudo = belen_escena.circulo(0, 0.42 * alto, 0.14 * ancho)
    partes = [base, nudo]
    huecos = []
    for s in (1, -1):
        cx, cz, a, b = s * 0.27 * ancho, 0.62 * alto, 0.24 * ancho, 0.15 * ancho
        partes.append(belen_escena.elipse(cx, cz, a, b, s * 28))
        m = minimo + 0.4
        if b - m >= 1.0:
            huecos.append(belen_escena.elipse(cx, cz, a - m, b - m, s * 28))
    g = unary_union(partes).difference(unary_union(huecos)) if huecos else unary_union(partes)
    g = g.intersection(box(-1e4, 0, 1e4, 1e4))
    return romo(unary_union([g, box(-espiga / 2, -(G - 0.5), espiga / 2, 0.5)]))


# --- 3D ------------------------------------------------------------------------------

def placa(g, plano, desde, t):
    """Placa a partir de un polígono de shapely (a, b): en el plano XZ (y en [desde, desde + t]),
    YZ (x en [desde, desde + t]) o XY (z en [desde, desde + t])."""
    punto = {"XZ": lambda a, b: V(a, desde, b), "YZ": lambda a, b: V(desde, a, b),
             "XY": lambda a, b: V(a, b, desde)}[plano]
    hacia = {"XZ": V(0, t, 0), "YZ": V(t, 0, 0), "XY": V(0, 0, t)}[plano]
    hilos = [Part.makePolygon([punto(a, b) for a, b in anillo.coords])
             for anillo in [g.exterior] + list(g.interiors)]
    solido = Part.makeFace(hilos, "Part::FaceMakerBullseye").extrude(hacia)
    return Part.Solid(solido.Solids[0]).removeSplitter() if solido.Solids else solido


def cajon(x0, y0, lx, ly, alto, G):
    """Caja con fondo, dos frentes (a lo largo de X, enteros) y dos costados (entre ellos), sin
    la tapa: {fondo, frentes, costados} (las juntas de peine las hace juntas.py)."""
    z0, z1 = G, alto - G
    return {
        "fondo": placa(box(x0, y0, x0 + lx, y0 + ly), "XY", 0, G),
        "frentes": [placa(box(x0, z0, x0 + lx, z1), "XZ", y, G) for y in (y0, y0 + ly - G)],
        "costados": [placa(box(y0 + G, z0, y0 + ly - G, z1), "YZ", x, G) for x in (x0, x0 + lx - G)],
    }


def regalos(p):
    """[{nombre, x0, y0, lx, ly, alto, eje, caja, lazo}] de los tres regalos: en los huecos de
    la cruz de delante, junto a la peana y lejos de las ramas y de sus bolas, con sitio
    alrededor para montarlos."""
    G, S = p["G"], p["LadoRegalo"]
    lejos = 1.5 * G + SEPARACION_REGALOS          # de los planos del árbol y sus bolas
    peana = p["LadoPeana"] / 2 + SEPARACION_REGALOS
    medidas = {nombre: (fx * S, fy * S, fz * S) for nombre, (fx, fy, fz), *_ in REGALOS}
    lx, ly, _ = medidas["Pequeno"]
    sitio = {"Pequeno": (lejos, -peana - ly)}               # delante de la peana, a la derecha del tronco
    lx_g, ly_g, _ = medidas["Grande"]                         # a la derecha, delante de la rama
    sitio["Grande"] = (max(peana, lejos + lx + SEPARACION_REGALOS), -lejos - ly_g)
    lx_m, ly_m, _ = medidas["Mediano"]                        # a la izquierda
    sitio["Mediano"] = (-peana - lx_m, -lejos - ly_m)
    return [{"nombre": nombre, "x0": sitio[nombre][0], "y0": sitio[nombre][1], "lx": medidas[nombre][0],
             "ly": medidas[nombre][1], "alto": medidas[nombre][2], "eje": eje, "caja": color,
             "lazo": color_lazo}
            for nombre, _, eje, color, color_lazo in REGALOS]


def disenar(p):
    """({parte: [sólidos]}, {parte: [colores]}, extra)."""
    G = p["G"]
    m = mitades(p)
    formas, colores = {}, {}
    lp, hp = p["LadoPeana"], p["AltoPeana"]
    peana = cajon(-lp / 2, -lp / 2, lp, lp, hp, G)
    cruz = unary_union([box(-p["AnchoTronco"] / 2, -G / 2, p["AnchoTronco"] / 2, G / 2),
                        box(-G / 2, -p["AnchoTronco"] / 2, G / 2, p["AnchoTronco"] / 2)])
    formas["PeanaFondo"] = [peana["fondo"]]
    formas["PeanaFrentes"] = peana["frentes"]
    formas["PeanaCostados"] = peana["costados"]
    formas["PeanaTapa"] = [placa(box(-lp / 2, -lp / 2, lp / 2, lp / 2).difference(cruz), "XY", hp - G, G)]
    formas["RanuraArriba"] = [placa(m["A"], "XZ", -G / 2, G)]
    formas["RanuraAbajo"] = [placa(m["B"], "YZ", -G / 2, G)]
    colores["RanuraArriba"] = colores["RanuraAbajo"] = [VERDE]
    todas = []
    for parte, (mitad, cara) in BOLAS.items():
        lista = bolas(p, m[mitad], m["pisos"], mitad, cara)
        desde = G / 2 if cara > 0 else -1.5 * G
        formas[parte] = [placa(g, "XZ" if mitad == "A" else "YZ", desde, G) for _, _, g in lista]
        colores[parte] = [COLORES_BOLAS[(len(todas) + k) % len(COLORES_BOLAS)] for k in range(len(lista))]
        todas += [(parte, u, z) for u, z, _ in lista]
    formas["Estrella"] = [placa(m["estrella"], "XZ", -G / 2, G)]
    colores["Estrella"] = [DORADO]
    regs = regalos(p)
    for k in ("RegalosTapones", "RegalosTapas", "RegalosLazos"):
        formas[k], colores[k] = [], []
    for r in regs:
        x0, y0, lx, ly, alto = r["x0"], r["y0"], r["lx"], r["ly"], r["alto"]
        caja = cajon(x0, y0, lx, ly, alto, G)
        formas["Regalo" + r["nombre"]] = [caja["fondo"]] + caja["frentes"] + caja["costados"]
        colores["Regalo" + r["nombre"]] = [r["caja"]] * 5
        h = p["HolguraTapa"]
        formas["RegalosTapones"].append(placa(box(x0 + G + h, y0 + G + h, x0 + lx - G - h, y0 + ly - G - h),
                                              "XY", alto - 2 * G, G))
        colores["RegalosTapones"].append(r["caja"])
        # El lazo, de pie a lo largo de su eje, centrado en la tapa; su espiga entra en una
        # ranura de la tapa (no llega al tapón: 0,5 mm más corta que el grosor).
        xc, yc = x0 + lx / 2, y0 + ly / 2
        lado = lx if r["eje"] == "x" else ly
        ancho = LAZO["ancho"] * lado
        espiga = max(LAZO["espiga"] * ancho, 2 * p["AnchoMinimo"])
        g = lazo(ancho, LAZO["alto"] * ancho, espiga, G, p["AnchoMinimo"])
        if r["eje"] == "x":
            ranura = box(xc - espiga / 2, yc - G / 2, xc + espiga / 2, yc + G / 2)
            pieza = placa(affinity.translate(g, xc, alto), "XZ", yc - G / 2, G)
        else:
            ranura = box(xc - G / 2, yc - espiga / 2, xc + G / 2, yc + espiga / 2)
            pieza = placa(affinity.translate(g, yc, alto), "YZ", xc - G / 2, G)
        formas["RegalosTapas"].append(placa(box(x0, y0, x0 + lx, y0 + ly).difference(ranura),
                                            "XY", alto - G, G))
        colores["RegalosTapas"].append(r["caja"])
        formas["RegalosLazos"].append(pieza)
        colores["RegalosLazos"].append(r["lazo"])
        r["silueta_lazo"] = g
    extra = {"mitades": m, "regalos": regs, "bolas": todas,
             "alto": m["zc"] + p["RadioEstrella"]}
    return formas, colores, extra


def comprobar(doc, p, formas, extra, propios, log):
    """Cada silueta es una pieza y nada es más fino que AnchoMinimo; las cajas tienen alto para
    sus juntas; nada se toca salvo lo que encaja y no hay nada más en el modelo."""
    G, minimo = p["G"], p["AnchoMinimo"]
    m = extra["mitades"]
    siluetas = [("RanuraArriba", m["A"]), ("RanuraAbajo", m["B"]), ("Estrella", m["estrella"])]
    siluetas += [(f"RegalosLazos ({r['nombre']})", r["silueta_lazo"]) for r in extra["regalos"]]
    for nombre, g in siluetas:
        if not belen_escena.unica(g):
            raise RuntimeError(f"{GRUPO}{nombre} se parte en trozos: revisa el VarSet Arbol")
        finas = belen_escena.partes_finas(g, minimo)
        if finas:
            donde = ", ".join(f"({u:.0f}, {z:.0f})" for _, (u, z) in finas[:3])
            raise RuntimeError(f"{GRUPO}{nombre} tiene trozos más finos que Arbol.AnchoMinimo "
                               f"({minimo:g} mm) en {donde}: revisa el VarSet Arbol")
    todas = [(f"{nombre_objeto(k)}#{i}", s) for k, ss in formas.items() for i, s in enumerate(ss)]
    for nombre, s in todas:
        if not s.isValid() or len(s.Solids) != 1:
            raise RuntimeError(f"{nombre} no es un sólido válido")
    # Los encajes (media madera, espigas) están dibujados a su medida: nada se mete en nada.
    for i, (n1, s1) in enumerate(todas):
        for n2, s2 in todas[i + 1:]:
            if s1.BoundBox.intersect(s2.BoundBox) and s1.common(s2).Volume > 1e-4:
                raise RuntimeError(f"{n1} y {n2} se meten una en otra: revisa el VarSet Arbol")
    if m["z_corte"] - m["z_medio"] < 2 * minimo:
        raise RuntimeError("la ranura de la mitad A no tiene sitio: aumenta Arbol.Alto")
    if p["AnchoTronco"] > p["LadoPeana"] - 4 * G:
        raise RuntimeError("el tronco no cabe en la peana: aumenta Arbol.LadoPeana")
    if p["AltoPeana"] < 2 * G + 3 * p["DienteMin"]:
        raise RuntimeError(f"la peana es demasiado baja para sus juntas: Arbol.AltoPeana ≥ "
                           f"{2 * G + 3 * p['DienteMin']:g}")
    for r in extra["regalos"]:
        if r["alto"] < 3 * G + p["DienteMin"]:
            raise RuntimeError(f"el regalo {r['nombre'].lower()} es demasiado bajo: aumenta Arbol.LadoRegalo")
    # Nada se toca salvo lo que va junto: bolas, regalos y estrella, con holgura.
    sueltas = ([("Estrella", s) for s in formas["Estrella"]]
               + [(k, s) for k in BOLAS for s in formas[k]])
    grupos_regalo = []
    for i, _ in enumerate(extra["regalos"]):
        grupos_regalo.append(Part.makeCompound(formas["Regalo" + extra["regalos"][i]["nombre"]]
                                               + [formas[k][i] for k in ("RegalosTapones", "RegalosTapas",
                                                                         "RegalosLazos")]))
    arbol_ = Part.makeCompound([s for k in ("PeanaFondo", "PeanaFrentes", "PeanaCostados", "PeanaTapa",
                                            "RanuraArriba", "RanuraAbajo") for s in formas[k]])
    for i, g in enumerate(grupos_regalo):
        nombre = extra["regalos"][i]["nombre"].lower()
        otros = [arbol_] + [s for _, s in sueltas] + [x for j, x in enumerate(grupos_regalo) if j != i]
        for o in otros:
            if g.BoundBox.intersect(o.BoundBox) and g.distToShape(o)[0] < SEPARACION_REGALOS - 0.01:
                raise RuntimeError(f"el regalo {nombre} queda a menos de {SEPARACION_REGALOS:g} mm de "
                                   "otra pieza: aumenta Arbol.LadoPeana o reduce Arbol.LadoRegalo")
    for i, (parte, s) in enumerate(sueltas):
        for parte2, s2 in sueltas[i + 1:]:
            if s.BoundBox.intersect(s2.BoundBox) and s.distToShape(s2)[0] < HOLGURA:
                raise RuntimeError(f"{nombre_objeto(parte)} y {nombre_objeto(parte2)} se tocan: "
                                   "reduce Arbol.DiametroBola")
    for o in fc_comun.objetos_fabricables(doc):
        if o.Name in propios or o.Fabricacion not in ("Laser", "Comprado"):
            continue
        for parte, ss in formas.items():
            for s in ss:
                if s.BoundBox.intersect(o.Shape.BoundBox) and s.distToShape(o.Shape)[0] < 1e-3:
                    raise RuntimeError(f"{nombre_objeto(parte)} toca {o.Label}: este modelo solo debe "
                                       "tener el árbol")
    log(f"  árbol: {extra['alto']:.0f} mm de alto con la estrella, {p['Pisos']} pisos, "
        f"{len(extra['bolas'])} bolas, encaje a media madera a {m['z_medio']:.0f} mm; "
        f"{len(extra['regalos'])} regalos")


# --- objetos del modelo ------------------------------------------------------------

def anadir_propiedades(obj, parte, colores):
    """Pone las propiedades de fabricación; devuelve True si ha cambiado alguna."""
    fabricacion, desmontable = PARTES[parte]
    valores = {"Fabricacion": fabricacion, "Desmontable": desmontable, "NotaMontaje": NOTAS.get(parte, ""),
               "MontarDespues": [nombre_objeto(d) for d in DESPUES.get(parte, [])],
               "Grabado": False, "Trama": "Silleria", "DosCaras": False}
    props = list(crear_puertas.PROPIEDADES)
    if colores:
        # Se pinta la pieza entera (las dos caras y los cantos): un color por pieza.
        valores.update(Pinturas=list(colores), PinturaEntera=True)
        props += [("App::PropertyStringList", "Pinturas",
                   "Color de cada pieza (#rrggbb, una por sólido; solo lo ven los renders)"),
                  ("App::PropertyBool", "PinturaEntera",
                   "Se pinta la pieza entera, no solo la cara de CaraPintada")]
    for tipo_prop, nombre, ayuda in props:
        if nombre not in obj.PropertiesList:
            obj.addProperty(tipo_prop, nombre, "Fabricacion", ayuda)
            if nombre == "Fabricacion":
                obj.Fabricacion = ["Laser", "Impresion3D", "Comprado", "Referencia"]
        if nombre == "Trama" and obj.getEnumerationsOfProperty("Trama") != comun.TRAMAS:
            obj.Trama = comun.TRAMAS
    for nombre in ("Pinturas", "PinturaEntera"):
        if not colores and nombre in obj.PropertiesList:
            obj.removeProperty(nombre)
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
    """Crea o regenera el árbol. Devuelve el nº de objetos cambiados."""
    cambios = asegurar_parametros(doc)
    doc.recompute()
    p = leer(doc)
    grupo = doc.getObject(GRUPO) or doc.addObject("App::DocumentObjectGroup", GRUPO)
    propios = {o.Name for o in grupo.Group} | {nombre_objeto(k) for k in PARTES}
    formas, colores, extra = disenar(p)
    comprobar(doc, p, formas, extra, propios, log)
    vistos = set()
    for parte in PARTES:
        nombre = nombre_objeto(parte)
        vistos.add(nombre)
        forma = formas[parte][0] if len(formas[parte]) == 1 else Part.makeCompound(formas[parte])
        obj = doc.getObject(nombre)
        cambio = obj is None
        if obj is None:
            obj = doc.addObject("Part::Feature", nombre)
            obj.Label = nombre
            grupo.addObject(obj)
        if cambio or crear_puertas.firma(obj.Shape) != crear_puertas.firma(forma):
            obj.Shape = forma
            cambio = True
        cambio |= anadir_propiedades(obj, parte, colores.get(parte))
        if cambio:
            cambios += 1
            n = len(formas[parte])
            log(f"  {nombre}: {n} pieza{'s' if n > 1 else ''}")
    for obj in list(grupo.Group):
        if obj.Name not in vistos:
            log(f"  {obj.Name}: ya no existe, se borra")
            doc.removeObject(obj.Name)
            cambios += 1
    doc.recompute()
    return cambios


def main():
    if comun.ELEMENTO != ELEMENTO:
        raise SystemExit("CASTILLO_ELEMENTO debe ser arbol")
    doc = fc_comun.abrir_documento()
    cambios = actualizar(doc)
    if not cambios:
        print("Árbol al día; sin cambios.")
        return
    fc_comun.guardar_conservando_gui(doc, comun.FCSTD)
    print(f"Árbol actualizado ({cambios} cambios); guardado {comun.FCSTD}.")


if fc_comun.es_script_principal(__file__):
    fc_comun.ejecutar(main)
