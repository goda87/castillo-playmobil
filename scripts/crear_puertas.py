"""Puertas practicables (tarea 6): hojas, marcos, tranca, imanes y bisagras.

Las puertas se generan a partir del hueco real de cada pared, así que siguen
al diseño: si cambia un hueco (o un parámetro de los VarSets `Puertas`,
`ImanPuerta`, `Bisagra` o `Madera`) basta con volver a ejecutar este script;
`preparar.py` lo hace en cada build. No editar a mano los objetos del grupo
`Puertas`: se sobrescriben.

Diseño (todas abren hacia fuera):

    pared │ contramarco │ hoja + marco │ bisagras / tranca       → exterior
          │    3 mm     │  3 mm, enrasados

- Contramarco: banda de 3 mm pegada a la cara exterior de la pared alrededor
  del hueco. Hace de tope de la hoja y aloja los imanes de la pared (quedan
  tapados por la pared: no se pueden sacar).
- Hoja: `Solape` mm mayor que el hueco por los lados y por arriba, así desde
  fuera no se ve rendija. Las puertas grandes tienen dos hojas.
- Marco: moldura de 3 mm alrededor de la hoja, enrasada con ella, con
  `HolguraMarco` de juego. Las bisagras (compradas) van por fuera sobre la
  hoja y el marco, con el nudo sobre la rendija: la hoja abre hasta 180°.
- Imanes de disco en la hoja (se ven como un clavo de forja) y en el
  contramarco, enfrentados: la puerta se queda cerrada.
- Puertas dobles: tranca exterior que descansa en dos soportes en U pegados
  al marco (soporte + tope delantero); se quita levantándola.

Hojas y tranca son `Desmontable` (no se pegan ni llevan juntas). Marcos y
soportes se pegan cara con cara (juntas.py los lista como «se pegan»).
Imanes y bisagras se modelan como `Comprado`.

Uso: freecadcmd scripts/crear_puertas.py   (o desde preparar.py)
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import FreeCAD as App  # noqa: E402
import Part  # noqa: E402

import comun  # noqa: E402
import fc_comun  # noqa: E402

V = App.Vector
Z = V(0, 0, 1)
GRANDE = 5000.0
GRUPO = "Puertas"

MG = "<<MedidasGlobales>>"
PLANTA_BAJA = "0 mm"
PRIMER_PISO = f"{MG}.AlturaPlantaBaja + <<Madera>>.GrosorBase"
TERRAZA = f"{MG}.AlturaPlantaBaja + {MG}.AlturaPrimerPIso + <<Madera>>.GrosorBase"

# nombre, pared (Label), punto dentro del hueco, dirección exterior (hacia
# donde abre), suelo (expresión), hojas y, si es de una hoja, lado de la
# bisagra (-1 = lado de menor coordenada horizontal, +1 = mayor).
PUERTAS = [
    ("Principal", "Fachada", (180, 52, 50), (0, -1, 0), PLANTA_BAJA, 2, 0),
    ("Trasera", "ContraFachada", (180, 498, 50), (0, 1, 0), PLANTA_BAJA, 2, 0),
    ("Balcon", "StructWallDerecha", (272, 285, 260), (1, 0, 0), PRIMER_PISO, 2, 0),
    ("TorreDelIzqNave", "StructWallIzquierda", (88, 45, 380), (1, 0, 0), TERRAZA, 1, -1),
    ("TorreDelIzqTerraza", "TorresInterior", (55, 88, 380), (0, 1, 0), TERRAZA, 1, 1),
    ("TorreTrasIzqTerraza", "TorresInteriorAtras", (55, 482, 380), (0, -1, 0), TERRAZA, 1, 1),
    ("TorreDelDerNave", "StructWallDerecha", (272, 45, 380), (-1, 0, 0), TERRAZA, 1, -1),
    ("TorreDelDerBalcon", "TorresInteriorDer", (315, 88, 250), (0, 1, 0), PRIMER_PISO, 1, -1),
    ("TorreTrasDerBalcon", "TorreInteriorDerAtras", (315, 482, 250), (0, -1, 0), PRIMER_PISO, 1, -1),
]

PARAMETROS = {
    "Puertas": {
        "Solape": (6, "Cuánto sobresale la hoja del hueco por los lados y por arriba"),
        "HolguraSuelo": (1, "Separación entre el suelo y la hoja (y los marcos)"),
        "HolguraCentro": (1, "Separación entre las dos hojas de una puerta doble"),
        "HolguraMarco": (0.6, "Juego entre la hoja y el marco"),
        "BandaMarco": (7, "Ancho del marco alrededor de la hoja"),
        "AltoTranca": (8, "Alto de la tranca"),
        "PosteTranca": (2.5, "Ancho del tope lateral del soporte de la tranca"),
        "LabioTranca": (4, "Alto del labio que sujeta la tranca por delante"),
        "MargenBisagra": (3, "Distancia de la bisagra al extremo del canto recto"),
        "HolguraVecinos": (0.5, "Separación mínima a otras piezas (se recortan marcos y hojas)"),
    },
    "ImanPuerta": {
        "Diametro": (4, "Diámetro del imán de disco"),
        "Alto": (3, "Alto del imán (= grosor de la hoja y del contramarco)"),
        "Holgura": (0.1, "Holgura del alojamiento (diámetro)"),
    },
    "Bisagra": {
        "Largo": (12, "Largo de la bisagra abierta (perpendicular al eje)"),
        "Alto": (10, "Alto de la bisagra (a lo largo del eje)"),
        "Grosor": (0.5, "Grosor de las alas"),
        "DiametroNudo": (2, "Diámetro del nudo"),
    },
}


def asegurar_parametros(doc):
    cambios = 0
    for nombre, params in PARAMETROS.items():
        vs = fc_comun.varset(doc, nombre)
        if vs is None:
            vs = doc.addObject("App::VarSet", "VarSet" + nombre)
            vs.Label = nombre
            cambios += 1
        for prop, (valor, ayuda) in params.items():
            if not hasattr(vs, prop):
                vs.addProperty("App::PropertyLength", prop, "Base", ayuda)
                setattr(vs, prop, valor)
                cambios += 1
    return cambios


def leer(doc):
    p = {}
    for nombre, params in PARAMETROS.items():
        vs = fc_comun.varset(doc, nombre)
        p[nombre] = {k: float(getattr(vs, k).Value) for k in params}
    p["G"] = float(fc_comun.varset(doc, "Madera").GrosorNormal.Value)
    return p


class Plano:
    """Coordenadas (h, z) sobre la cara exterior de una pared vertical."""

    def __init__(self, n, d0):
        self.n = n
        self.h = V(1, 0, 0) if abs(n.y) > 0.5 else V(0, 1, 0)
        self.d0 = d0

    def p(self, h, z, capa=0.0):
        return self.h * h + Z * z + self.n * (self.d0 + capa)

    def hc(self, punto):
        return punto.dot(self.h)

    def rect(self, h0, h1, z0, z1, capa=0.0):
        pts = [self.p(h0, z0, capa), self.p(h1, z0, capa), self.p(h1, z1, capa), self.p(h0, z1, capa)]
        return Part.Face(Part.makePolygon(pts + [pts[0]]))

    def circulo(self, h, z, r):
        return Part.Face(Part.Wire(Part.makeCircle(r, self.p(h, z), self.n)))

    def hrango(self, forma):
        b = forma.BoundBox
        return (b.XMin, b.XMax) if self.h.x > 0.5 else (b.YMin, b.YMax)

    def solido(self, cara, capa, grosor):
        c = cara.copy()
        c.translate(self.n * capa)
        return c.extrude(self.n * grosor)


class Recorte:
    """Quita de una cara lo que ocupan otras piezas en la capa donde irá."""

    def __init__(self, pl, obstaculos, holgura, grosor):
        self.pl, self.obs, self.holgura, self.g = pl, obstaculos, holgura, grosor

    def ensanchar(self, f):
        """La huella crecida `holgura`; si OCC no puede, su rectángulo crecido."""
        try:
            return Part.Face(f.OuterWire).makeOffset2D(self.holgura, join=2)
        except (ValueError, Part.OCCError):
            h0, h1 = self.pl.hrango(f)
            b = f.BoundBox
            return self.pl.rect(h0 - self.holgura, h1 + self.holgura,
                                b.ZMin - self.holgura, b.ZMax + self.holgura)

    def __call__(self, cara, capa):
        pl = self.pl
        losa = pl.solido(cara, capa, self.g)
        huellas = []
        for o in self.obs:
            if not o.BoundBox.intersect(losa.BoundBox):
                continue
            for prof in (0.05, self.g / 2, self.g - 0.05):
                b = cara.BoundBox
                corte = o.common(pl.rect(-GRANDE, GRANDE, b.ZMin - 50, b.ZMax + 50, capa + prof))
                for f in corte.Faces:
                    f = f.copy()
                    f.translate(pl.n * -(capa + prof))
                    huellas.append(self.ensanchar(f))
        for h in huellas:
            cara = cara.cut(h)
        return cara


def caras(forma, que, minimo=1.0):
    resultado = [f for f in forma.Faces if f.Area > minimo]
    if not resultado:
        raise RuntimeError(f"{que}: no queda nada tras recortar")
    return resultado


def cara_unica(forma, que):
    caras = [f for f in forma.Faces if f.Area > 1e-3]
    if len(caras) != 1:
        raise RuntimeError(f"{que}: se esperaba una cara y hay {len(caras)}")
    return caras[0]


def hueco(pared, pl, semilla, suelo):
    """Cara del hueco en el plano exterior, desde el suelo hacia arriba."""
    cara = max((f for f in pared.Faces if f.Surface.TypeId == "Part::GeomPlane"
                and f.normalAt(0, 0).dot(pl.n) > 0.99
                and abs(f.CenterOfMass.dot(pl.n) - pl.d0) < 1e-6), key=lambda f: f.Area)
    h0, h1 = pl.hrango(cara)
    b = cara.BoundBox
    resto = pl.rect(h0, h1, b.ZMin, b.ZMax).cut(cara)
    resto = resto.common(pl.rect(-GRANDE, GRANDE, suelo, GRANDE))
    punto = pl.p(pl.hc(semilla), semilla.z)
    for f in resto.Faces:
        if f.isInside(punto, 1e-6, True):
            return f
    raise RuntimeError(f"no encuentro el hueco en {semilla}")


def offset(cara, d):
    return cara.makeOffset2D(d, join=2)


def z_superior(pl, cara, h):
    """Altura del borde superior de `cara` en la vertical h."""
    linea = Part.makeLine(pl.p(h, -GRANDE), pl.p(h, GRANDE))
    zs = [v.Point.z for e in cara.common(linea).Edges for v in e.Vertexes]
    if not zs:
        raise RuntimeError(f"la vertical h={h:.1f} no corta el hueco")
    return max(zs)


def z_jamba(pl, cara, h):
    """Altura hasta la que llega el canto vertical recto del hueco en h."""
    zs = [v.Point.z for e in cara.Edges if e.Curve.TypeId == "Part::GeomLine"
          and abs(e.Vertexes[0].Point.z - e.Vertexes[-1].Point.z) > 1e-6
          and all(abs(pl.hc(v.Point) - h) < 1e-6 for v in e.Vertexes)
          for v in e.Vertexes]
    if not zs:
        raise RuntimeError(f"no hay jamba recta en h={h:.1f}")
    return max(zs)


def dentro(pl, cara, h, z, r, que):
    fuera = pl.circulo(h, z, r).cut(cara)
    if fuera.Area > 1e-4:
        raise RuntimeError(f"{que}: el imán no cabe (sobresalen {fuera.Area:.2f} mm²); "
                           f"aumenta Puertas.Solape o BandaMarco")


def disenar(doc, spec, p, obstaculos, log=print):
    """Formas de una puerta: {parte: [sólidos]}."""
    nombre, label, semilla, ext, suelo_expr, n_hojas, lado = spec
    P, I, B, G = p["Puertas"], p["ImanPuerta"], p["Bisagra"], p["G"]
    pared = doc.getObjectsByLabel(label)[0].Shape
    n = V(*ext)
    pl = Plano(n, max(v.Point.dot(n) for v in pared.Vertexes))
    suelo = float(fc_comun.varset(doc, "Madera").evalExpression(suelo_expr))
    abajo = suelo + P["HolguraSuelo"]
    arriba = pl.rect(-GRANDE, GRANDE, abajo, GRANDE)

    hu = hueco(pared, pl, V(*semilla), suelo)
    hmin, hmax = pl.hrango(hu)
    solape, holgura = P["Solape"], P["HolguraMarco"]
    exterior_marco = offset(hu, solape + holgura + P["BandaMarco"]).common(arriba)
    recortar = Recorte(pl, obstaculos, P["HolguraVecinos"], G)
    marco = recortar(exterior_marco.cut(offset(hu, solape + holgura)), G)
    contramarco = recortar(exterior_marco.cut(hu), 0)
    hoja = recortar(offset(hu, solape).common(arriba), G)

    # Hojas: (cara, h del canto de la bisagra, sentido hacia el marco)
    if n_hojas == 2:
        c = (hmin + hmax) / 2
        media = P["HolguraCentro"] / 2
        hojas = [(hoja.common(pl.rect(-GRANDE, c - media, -GRANDE, GRANDE)), hmin - solape, -1),
                 (hoja.common(pl.rect(c + media, GRANDE, -GRANDE, GRANDE)), hmax + solape, 1)]
    else:
        hojas = [(hoja, hmin - solape if lado < 0 else hmax + solape, lado)]
    hojas = [(cara_unica(f, f"{nombre}: hoja"), hb, s) for f, hb, s in hojas]
    tapado = hu.common(arriba)
    for f, _, _ in hojas:
        tapado = tapado.cut(f)
    rendija = P["HolguraCentro"] * (tapado.BoundBox.ZLength if n_hojas == 2 else 0)
    if tapado.Area > rendija + 1:
        log(f"  AVISO {nombre}: las hojas no tapan {tapado.Area - rendija:.0f} mm² del hueco")

    # Imanes: parejas hoja / contramarco enfrentadas.
    r = I["Diametro"] / 2
    centros = []
    if n_hojas == 2:
        # Sobre la línea media de la banda de solape, junto al centro.
        media_banda = offset(hu, solape / 2)
        for s in (-1, 1):
            h = c + s * (P["HolguraCentro"] / 2 + r + 1.5)
            centros.append((h, z_superior(pl, media_banda, h)))
    else:
        libre = hmax if lado < 0 else hmin
        h = libre - lado * solape / 2
        centros.append((h, (suelo + z_jamba(pl, hu, libre)) / 2))
    alojamiento = r + I["Holgura"] / 2
    caras_hojas = []
    for f, hb, s in hojas:
        for h, z in centros:
            if f.isInside(pl.p(h, z), 1e-6, True):
                dentro(pl, f, h, z, r + 0.8, f"{nombre}: hoja")
                f = f.cut(pl.circulo(h, z, alojamiento))
        caras_hojas.append(f)
    for h, z in centros:
        dentro(pl, contramarco, h, z, r + 0.8, f"{nombre}: contramarco")
        contramarco = contramarco.cut(pl.circulo(h, z, alojamiento))

    formas = {
        "Contramarco": [pl.solido(f, 0, G) for f in caras(contramarco, f"{nombre}: contramarco")],
        "Marco": [pl.solido(f, G, G) for f in caras(marco, f"{nombre}: marco")],
        "Hojas": [pl.solido(f, G, G) for f in caras_hojas],
        "Imanes": [pl.solido(pl.circulo(h, z, r), capa, I["Alto"])
                   for h, z in centros for capa in (0, G)],
    }

    # Bisagras: dos por hoja en el canto recto, con el nudo sobre la rendija.
    bisagras = []
    zj = z_jamba(pl, hu, hmin)
    for f, hb, s in hojas:
        eje = hb + s * holgura / 2
        z1 = abajo + P["MargenBisagra"] + B["Alto"] / 2
        z2 = zj - P["MargenBisagra"] - B["Alto"] / 2
        if z2 - z1 < B["Alto"]:
            raise RuntimeError(f"{nombre}: el canto recto ({zj - abajo:.0f} mm) no admite dos bisagras")
        for zc in (z1, z2):
            ala = pl.solido(pl.rect(eje - B["Largo"] / 2, eje + B["Largo"] / 2,
                                    zc - B["Alto"] / 2, zc + B["Alto"] / 2), 2 * G, B["Grosor"])
            nudo = Part.makeCylinder(B["DiametroNudo"] / 2, B["Alto"],
                                     pl.p(eje, zc - B["Alto"] / 2, 2 * G + B["DiametroNudo"] / 2), Z)
            bisagras.append(ala.fuse(nudo).removeSplitter())
    formas["Bisagras"] = bisagras

    # Tranca de las puertas dobles, a media altura del canto recto.
    if n_hojas == 2:
        banda = solape + holgura + P["BandaMarco"]
        e0, e1 = hmin - banda, hmax + banda
        alto, poste, labio = P["AltoTranca"], P["PosteTranca"], P["LabioTranca"]
        zb = (abajo + zj) / 2 - alto / 2
        if not (z1 + B["Alto"] / 2 < zb - labio and zb + alto < z2 - B["Alto"] / 2):
            raise RuntimeError(f"{nombre}: la tranca choca con las bisagras")
        formas["Tranca"] = [pl.solido(pl.rect(e0 + poste, e1 - poste, zb, zb + alto), 2 * G, G)]
        soportes, topes = [], []
        for borde, s in ((e0, 1), (e1, -1)):
            a, b_ = sorted((borde, borde + s * P["BandaMarco"]))
            pa, pb = sorted((borde, borde + s * poste))
            repisa = pl.rect(a, b_, zb - labio, zb).fuse(pl.rect(pa, pb, zb - labio, zb + alto))
            soportes.append(pl.solido(cara_unica(repisa.removeSplitter(), f"{nombre}: soporte"),
                                      2 * G, G))
            topes.append(pl.solido(pl.rect(a, b_, zb - labio, zb + alto / 2), 3 * G, G))
        formas["SoportesTranca"] = soportes
        formas["TopesTranca"] = topes
    return formas


# Tipo de fabricación y si la pieza se pega, por parte.
PARTES = {
    "Contramarco": ("Laser", False),
    "Marco": ("Laser", False),
    "Hojas": ("Laser", True),
    "Tranca": ("Laser", True),
    "SoportesTranca": ("Laser", False),
    "TopesTranca": ("Laser", False),
    "Imanes": ("Comprado", False),
    "Bisagras": ("Comprado", False),
}
NOTAS = {
    "Contramarco": "Pégalo a la pared centrado en el hueco; los imanes se ponen después.",
    "Marco": "Pégalo sobre el contramarco, enrasado por dentro con él.",
    "Hojas": "No se pega: la sujetan las bisagras. Déjala en el marco con la rendija igual "
             "por todos lados.",
    "Tranca": "Suelta: se apoya en los soportes y se quita levantándola.",
    "Imanes": "Polaridad: junta los dos imanes de cada pareja y, sin separarlos, marca con un "
              "punto las dos caras de fuera. El del contramarco va con el punto hacia la pared; "
              "el de la hoja, con el punto hacia fuera. Pégalos con epoxi, enrasados.",
    "Bisagras": "Un ala sobre la hoja y la otra sobre el marco, con el nudo justo sobre la "
                "rendija. Fíjalas con sus clavitos y una gota de epoxi; comprueba que la hoja "
                "abre sin rozar.",
}


def articulo(parte, p):
    """(tipo, descripción para la lista de materiales) de un elemento comprado."""
    if parte == "Imanes":
        i = p["ImanPuerta"]
        return "Iman", f"Imán de neodimio de disco {i['Diametro']:g} × {i['Alto']:g} mm"
    b = p["Bisagra"]
    return "Bisagra", f"Bisagra de latón en miniatura {b['Largo']:g} × {b['Alto']:g} mm"


def firma(forma):
    """Huella para saber si una forma ha cambiado. Lleva los vértices: un agujero que
    se mueve no cambia ni el volumen ni la caja envolvente."""
    b = forma.BoundBox
    return (len(forma.Solids), round(forma.Volume, 2),
            tuple(round(x, 3) for x in (b.XMin, b.YMin, b.ZMin, b.XMax, b.YMax, b.ZMax)),
            tuple(sorted((round(v.X, 3), round(v.Y, 3), round(v.Z, 3)) for v in forma.Vertexes)))


PROPIEDADES = [
    ("App::PropertyEnumeration", "Fabricacion", "Cómo se fabrica la pieza"),
    ("App::PropertyLength", "Grosor", "Grosor del material (mm)"),
    ("App::PropertyBool", "Grabado", "La cara exterior lleva trama de piedra"),
    ("App::PropertyEnumeration", "Trama", "Trama grabada (si Grabado): Silleria, Puerta, Tablero o Viga"),
    ("App::PropertyBool", "DosCaras", "Se graban las dos caras (segunda pasada del láser)"),
    ("App::PropertyBool", "Desmontable", "La pieza no se pega"),
    ("App::PropertyInteger", "PasoMontaje", "Paso de montaje (0 = sin asignar)"),
    ("App::PropertyString", "NotaMontaje", "Nota para las instrucciones de montaje"),
    ("App::PropertyStringList", "MontarDespues", "Objetos que deben estar montados antes"),
]
# Trama grabada de cada parte: (Trama, DosCaras). Las que no salen no se graban
# (el contramarco queda tapado por el marco y la hoja). El marco va pegado a la
# pared: piedra por fuera, si su banda es lo bastante ancha. Hoja y tranca se
# ven por los dos lados.
TRAMAS = {
    "Marco": ("Silleria", False),
    "Hojas": ("Puerta", True),
    "Tranca": ("Viga", True),
}
# Orden de montaje que el planificador no puede deducir (la hoja cuelga del
# marco por las bisagras; la tranca descansa en sus soportes).
DESPUES = {
    "Marco": ["Contramarco"],
    "Hojas": ["Marco"],
    "SoportesTranca": ["Marco"],
    "TopesTranca": ["SoportesTranca"],
    "Tranca": ["Hojas", "SoportesTranca", "TopesTranca"],
}

PROPIEDADES_COMPRADO = [
    ("App::PropertyString", "Tipo", "Tipo de elemento comprado"),
    ("App::PropertyString", "Articulo", "Descripción para la lista de materiales"),
    ("App::PropertyVector", "Direccion", "Hacia dónde se saca (se coloca en sentido contrario)"),
]


def anadir_propiedades(obj, parte, direccion, p, puerta):
    """Pone las propiedades de fabricación; devuelve True si ha cambiado alguna."""
    fabricacion, desmontable = PARTES[parte]
    valores = {"Fabricacion": fabricacion, "Desmontable": desmontable,
               "NotaMontaje": NOTAS.get(parte, ""),
               "MontarDespues": [f"Puerta{puerta}{d}" for d in DESPUES.get(parte, [])]}
    props = list(PROPIEDADES)
    if fabricacion == "Laser":
        trama, dos = TRAMAS.get(parte, ("Silleria", False))
        valores.update(Grabado=parte in TRAMAS, Trama=trama, DosCaras=dos)
    if parte == "Marco":
        # La cara vista del marco es la de fuera (hacia donde abre la puerta); por detrás va
        # pegado al contramarco. Los rayos de juntas.py no lo distinguen (el marco está
        # rodeado de piezas a ras), así que se dice aquí.
        valores["CarasGrabado"] = [direccion] * len(obj.Shape.Solids)
        props.append(("App::PropertyVectorList", "CarasGrabado",
                      "Normal de la cara que se graba, una por pieza (vacío: la elige juntas.py)"))
    if fabricacion == "Comprado":
        tipo, texto = articulo(parte, p)
        valores.update(Tipo=tipo, Articulo=texto, Direccion=direccion)
        props += PROPIEDADES_COMPRADO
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


def actualizar(doc, log=print):
    """Crea o regenera las puertas. Devuelve el nº de objetos cambiados."""
    cambios = asegurar_parametros(doc)
    doc.recompute()
    p = leer(doc)
    grupo = doc.getObject(GRUPO) or doc.addObject("App::DocumentObjectGroup", GRUPO)
    propios = {o.Name for o in grupo.Group}
    obstaculos = [x["solido"] for x in fc_comun.piezas_fisicas(doc, "Laser")
                  if x["objeto"] not in propios]
    vistos = set()
    for spec in PUERTAS:
        for parte, solidos in disenar(doc, spec, p, obstaculos, log).items():
            nombre = f"Puerta{spec[0]}{parte}"
            vistos.add(nombre)
            forma = Part.makeCompound(solidos) if len(solidos) > 1 else solidos[0]
            obj = doc.getObject(nombre)
            cambio = obj is None
            if obj is None:
                obj = doc.addObject("Part::Feature", nombre)
                obj.Label = nombre
                grupo.addObject(obj)
            if cambio or firma(obj.Shape) != firma(forma):
                obj.Shape = forma
                cambio = True
            cambio |= anadir_propiedades(obj, parte, V(*spec[3]), p, spec[0])
            if cambio:
                cambios += 1
                log(f"  {nombre}: {len(solidos)} {'pieza' if len(solidos) == 1 else 'piezas'}")
    for obj in list(grupo.Group):
        if obj.Name not in vistos:
            log(f"  {obj.Name}: ya no existe esa puerta, se borra")
            doc.removeObject(obj.Name)
            cambios += 1
    doc.recompute()
    return cambios


def main():
    doc = fc_comun.abrir_documento()
    cambios = actualizar(doc)
    if not cambios:
        print("Puertas al día; sin cambios.")
        return
    fc_comun.guardar_conservando_gui(doc, comun.FCSTD)
    print(f"Puertas actualizadas ({cambios} cambios); guardado {comun.FCSTD}.")


if fc_comun.es_script_principal(__file__):
    fc_comun.ejecutar(main)
