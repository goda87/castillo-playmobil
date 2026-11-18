"""Paso `video` del despiece: animación de un elemento, despiece → tableros → corte
láser → montaje (Blender).

Un vídeo por elemento (el castillo, la silla…), en su carpeta del despiece
(CASTILLO_OUT, ver despiece.py): lee su manifiesto (piezas, montaje y grabado) y
sus tableros (video/tableros.json y video/svg/, del paso `tableros`: una
unidad cortada sin kerf ni juego, lo de cada hoja junto a su borde de arriba).
Los tableros se ponen delante del juguete con lo cortado a su lado; la cámara,
el cabezal y el grueso de las líneas siguen al tamaño de lo usado de los
tableros, y el corte dura según lo que se corta (el de un juguete pequeño es
corto).

Guion (AGENTS.md, tarea 10):
  1. el elemento montado, cámara girando
  2. despiece: el montaje al revés; cada pieza (o subconjunto) sale por su
     trayectoria real y vuela a su posición exacta en su tablero (los
     subconjuntos, a su zona de montaje aparte, donde se desmontan)
  3. las piezas se funden en el dibujo del SVG (geometría leída de video/svg)
  4. grabado (si lo hay): el cabezal barre en raster la sillería
     (grabado/atlas.png, las mismas tramas que la capa `grabado` de los SVG) y,
     detrás de él, queda grabada; el tiempo es proporcional al alto que barre
  5. corte: un cabezal por tablero recorre las trayectorias en el orden real;
     la duración de cada trayectoria es proporcional a su longitud (mismo
     factor de tiempo para todos los tableros)
  6. extracción de las piezas
  7. montaje en el orden de manifest.json → montaje.movimientos
  8. el elemento terminado, cámara girando

Cada movimiento de montaje tiene cuatro fases: subida vertical desde el
tablero (o desde la zona de montaje aparte), vuelo por encima de todo a la
altura segura (`zona.z_seguro` + radio de la pieza, así puede girar sin
tocar nada), bajada vertical hasta el final de su trayectoria y el
recorrido exacto de la trayectoria (`vectores`, al revés) hasta su sitio.
Las trayectorias se han comprobado con la geometría exacta en
secuencia_montaje.py. Los vuelos se programan para que ninguna caja
envolvente de una pieza en movimiento toque la de otra pieza (quieta o
moviéndose a la vez); si no, el movimiento siguiente espera.

Precisión: las piezas son las mallas exportadas de FreeCAD (con juntas), se
mueven como sólidos rígidos (posición + cuaternión, interpolación lineal
entre claves) y sus poses clave son las matrices del manifiesto. Al final se
comprueban las poses en los fotogramas clave y los vuelos, y se escribe
video/verificacion.json (lo revisa validar.py). Salida: video/<elemento>.mp4.

Uso (lo lanza despiece.py):
  CASTILLO_ELEMENTO=silla CASTILLO_OUT=out/elementos/silla \
    blender -b -P scripts/animacion.py -- [--preview] [--sin-render] [--fotogramas INI:FIN]
"""

import itertools
import math
import os
import shutil
import subprocess
import sys

import bpy
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import blender_escena as be  # noqa: E402
import comun  # noqa: E402

DURACION = {"inicio": 4.0, "a2d": 3.0, "grabado": 5.0, "corte": 14.0, "extraccion": 3.0, "final": 5.0}
CORTE_MIN = 4.0                            # s: el corte dura lo del tablero más largo a VEL_CORTE,
VEL_CORTE = 300.0                          # mm/s, entre CORTE_MIN y DURACION["corte"]
# fases de cada movimiento de montaje (s); el despiece va más deprisa
T_SUBIDA, T_VUELO, T_BAJADA = 0.22, 0.38, 0.22
T_TRAMO_MIN, VEL_TRAMO = 0.14, 1400.0     # s, mm/s
FACTOR_DESPIECE = 0.4
MUESTRAS_VUELO = 8                         # claves del vuelo (el giro sigue una recta)
PASO_ESPERA = 0.04                         # s que se retrasa un movimiento si chocaría
SEP_TABLEROS = 120.0
COLUMNAS = 4
ELEVACION_EXTRAE = 60.0
HUECO_TABLEROS = 250.0                     # mm entre el juguete y los tableros (como mucho)
HUECO_MIN = 40.0
ANCHO_REFERENCIA = 900.0                   # mm de tablero usado con los que el cabezal y las
ESCALA_MIN = 0.12                          # líneas tienen su tamaño (escala 1)
USADO_MIN = 60.0                           # mm: lo mínimo que encuadra la cámara en los tableros
ENCUADRE_MONTAJE = 0.85                    # parte del campo de visión que ocupa lo que se monta
# El tablero se dibuja un poco más fino que la madera: las piezas tumbadas en
# él ocupan su mismo volumen y, con las caras superiores coplanarias, el
# z-buffer las haría parpadear (z-fighting). Solo visual: las piezas siguen
# en su posición exacta del nesting.
REBAJE_TABLERO = 0.5
PASADAS_POR_S = 6.0                        # vaivenes del cabezal en el barrido raster
ALFA_DISENO_GRABADO = 0.3                  # la sillería antes de grabarla (dibujo del SVG)


def args():
    a = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    opciones = {"preview": "--preview" in a, "sin_render": "--sin-render" in a, "fotogramas": None}
    if "--fotogramas" in a:
        ini, fin = a[a.index("--fotogramas") + 1].split(":")
        opciones["fotogramas"] = (int(ini), int(fin))
    return opciones


def interpolacion(tipo):
    bpy.context.preferences.edit.keyframe_new_interpolation_type = tipo


def traslacion(v):
    return Matrix.Translation(Vector(v))


class Tiempo:
    def __init__(self, fps):
        self.fps = fps
        self.t = 0.0
        self.marcas = {}

    def fase(self, nombre, duracion):
        self.marcas[nombre] = (self.t, self.t + duracion)
        self.t += duracion
        return self.marcas[nombre]

    def f(self, segundos):
        return 1 + segundos * self.fps


def crear_tablero(raiz, x, y, z, ancho, alto, grosor, material):
    malla = bpy.data.meshes.new("Tablero")
    v = [(x, y, z), (x + ancho, y, z), (x + ancho, y + alto, z), (x, y + alto, z)]
    v += [(a, b, c + grosor - REBAJE_TABLERO) for a, b, c in v]
    caras = [(0, 1, 2, 3), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
    malla.from_pydata(v, [], caras)
    malla.materials.append(material)
    o = bpy.data.objects.new("Tablero", malla)
    o.parent = raiz
    bpy.context.scene.collection.objects.link(o)
    return o


def crear_linea(raiz, nombre, puntos, cerrada, z, grosor, material):
    cu = bpy.data.curves.new(nombre, "CURVE")
    cu.dimensions = "3D"
    cu.bevel_depth = grosor
    cu.bevel_resolution = 0
    cu.bevel_factor_mapping_end = "SPLINE"
    sp = cu.splines.new("POLY")
    pts = list(puntos) + ([puntos[0]] if cerrada else [])
    sp.points.add(len(pts) - 1)
    for i, (x, y) in enumerate(pts):
        sp.points[i].co = (x, y, z, 1)
    cu.materials.append(material)
    o = bpy.data.objects.new(nombre, cu)
    o.parent = raiz
    bpy.context.scene.collection.objects.link(o)
    return o, pts


def cabezal(raiz, material, z, escala=1.0):
    bpy.ops.mesh.primitive_uv_sphere_add(radius=7, segments=16, ring_count=8)
    punto = bpy.context.object
    punto.data.materials.append(material)
    bpy.ops.mesh.primitive_cone_add(radius1=8, radius2=22, depth=55, vertices=24)
    boquilla = bpy.context.object
    boquilla.location = (0, 0, 36)
    m = bpy.data.materials.new("Boquilla")
    m.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.15, 0.15, 0.17, 1)
    m.node_tree.nodes["Principled BSDF"].inputs["Metallic"].default_value = 0.8
    boquilla.data.materials.append(m)
    luz = bpy.data.lights.new("LuzLaser", "POINT")
    luz.color = (1.0, 0.35, 0.1)
    luz.energy = 3.0 * escala ** 2         # más cerca de la madera: más débil
    luz.shadow_soft_size = 0.002
    o_luz = bpy.data.objects.new("LuzLaser", luz)
    bpy.context.scene.collection.objects.link(o_luz)
    grupo = bpy.data.objects.new("Cabezal", None)
    bpy.context.scene.collection.objects.link(grupo)
    grupo.parent = raiz
    for o in (punto, boquilla, o_luz):
        o.parent = grupo
    o_luz.location = (0, 0, 12)
    grupo.location = (0, 0, z)
    grupo.scale = (escala, escala, escala)
    return grupo, (punto, boquilla, o_luz)


def mat_grabado_tablero(nombre, atlas):
    """Sillería sobre un tablero: tenue antes de grabarla (`Alfa`, el dibujo
    del SVG) y negra donde ya ha pasado el cabezal (y local por encima del
    valor `Barrido`, que baja durante el grabado)."""
    m = bpy.data.materials.new(nombre)
    nt = m.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)

    def mate(op, a, b):
        n = nt.nodes.new("ShaderNodeMath")
        n.operation = op
        for i, v in enumerate((a, b)):
            if isinstance(v, (int, float)):
                n.inputs[i].default_value = v
            else:
                nt.links.new(v, n.inputs[i])
        return n.outputs[0]

    def valor(nombre_v, v):
        n = nt.nodes.new("ShaderNodeValue")
        n.name = n.label = nombre_v
        n.outputs[0].default_value = v
        return n.outputs[0]

    uv = nt.nodes.new("ShaderNodeUVMap")
    uv.uv_map = be.UV_GRABADO
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = atlas
    tex.extension = "EXTEND"
    nt.links.new(uv.outputs["UV"], tex.inputs["Vector"])
    coords = nt.nodes.new("ShaderNodeTexCoord")
    xyz = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(coords.outputs["Object"], xyz.inputs[0])
    grabado = mate("GREATER_THAN", xyz.outputs["Y"], valor("Barrido", 1e6))
    diseno = mate("MULTIPLY", valor("Alfa", 1.0), ALFA_DISENO_GRABADO)
    alfa = mate("MULTIPLY", mate("MAXIMUM", diseno, grabado), mate("SUBTRACT", 1.0, tex.outputs["Color"]))
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (0.02, 0.012, 0.008, 1)
    tr = nt.nodes.new("ShaderNodeBsdfTransparent")
    mix = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(alfa, mix.inputs["Fac"])
    nt.links.new(tr.outputs[0], mix.inputs[1])
    nt.links.new(em.outputs[0], mix.inputs[2])
    salida = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(mix.outputs[0], salida.inputs["Surface"])
    m.surface_render_method = "DITHERED"
    return m


def capa_grabado_tablero(raiz, origen, piezas, objetos, z, material):
    """Una malla con la cara grabada de cada pieza del tablero (coordenadas
    del tablero, con las UV del atlas). Devuelve (objeto, caja xy) o None."""
    verts, caras, uvs = [], [], []
    for pz in piezas:
        malla = objetos[pz["id"]].data
        m = be.matriz(pz["hoja"]["matriz"])
        capa = malla.uv_layers[be.UV_GRABADO].data
        for i in be.caras_grabadas(malla):
            poly = malla.polygons[i]
            cara = []
            for li in poly.loop_indices:
                p = m @ malla.vertices[malla.loops[li].vertex_index].co
                cara.append(len(verts))
                verts.append((p.x, p.y, z))
                uvs.append(tuple(capa[li].uv))
            caras.append(cara)
    if not caras:
        return None
    me = bpy.data.meshes.new("GrabadoTablero")
    me.from_pydata(verts, [], caras)
    capa = me.uv_layers.new(name=be.UV_GRABADO)
    for poly in me.polygons:
        for li in poly.loop_indices:
            capa.data[li].uv = uvs[me.loops[li].vertex_index]
    me.materials.append(material)
    o = bpy.data.objects.new("GrabadoTablero", me)
    o.parent = raiz
    o.location = origen
    bpy.context.scene.collection.objects.link(o)
    xs, ys = [v[0] for v in verts], [v[1] for v in verts]
    return o, (min(xs), min(ys), max(xs), max(ys))


def visibilidad(objs, fotograma, visible):
    for o in objs:
        o.hide_render = not visible
        o.hide_viewport = not visible
        o.keyframe_insert("hide_render", frame=fotograma)
        o.keyframe_insert("hide_viewport", frame=fotograma)


# --- Cajas envolventes (mm) --------------------------------------------------------

def caja_pose(esquinas, m):
    pts = [m @ c for c in esquinas]
    return [min(p[i] for p in pts) for i in range(3)] + [max(p[i] for p in pts) for i in range(3)]


def unir(*cajas):
    return [min(c[i] for c in cajas) for i in range(3)] + [max(c[i] for c in cajas) for i in range(3, 6)]


def se_tocan(a, b, margen=1.0):
    return all(a[i] < b[i + 3] + margen and b[i] < a[i + 3] + margen for i in range(3))


# --- Movimientos -------------------------------------------------------------------

class Movimiento:
    """Poses clave (relativas al inicio) de un movimiento de montaje.

    `fases`: lista de (nombre, duración, {pid: matriz final de la fase}),
    empezando en las poses `inicio`. Las cajas de cada fase sirven para
    programar sin choques.
    """

    def __init__(self, ids, inicio, fases, esquinas, cercanas):
        self.ids = ids
        self.inicio = inicio
        self.fases = fases
        self.esquinas = esquinas
        self.cercanas = cercanas   # fases junto al castillo/subconjunto (comprobadas en FreeCAD)
        self.duracion = sum(d for _, d, _ in fases)

    def cajas(self):
        """[(t0, t1, caja, nombre)] relativas al inicio del movimiento."""
        salida, t = [], 0.0
        prev = self.inicio
        for nombre, dur, poses in self.fases:
            cs = [caja_pose(self.esquinas[pid], prev[pid]) for pid in self.ids]
            cs += [caja_pose(self.esquinas[pid], poses[pid]) for pid in self.ids]
            if nombre == "vuelo":
                cs += [self.caja_vuelo]
            salida.append((t, t + dur, unir(*cs), nombre))
            t += dur
            prev = poses
        return salida

    def invertir(self, factor):
        """El mismo movimiento hacia atrás (despiece), más rápido."""
        poses = [self.inicio] + [p for _, _, p in self.fases]
        nombres = [n for n, _, _ in self.fases]
        durs = [d for _, d, _ in self.fases]
        fases = []
        for i in range(len(self.fases) - 1, -1, -1):
            fases.append((nombres[i], durs[i] * factor, poses[i]))
        inv = Movimiento(self.ids, poses[-1], fases, self.esquinas, self.cercanas)
        inv.caja_vuelo = self.caja_vuelo
        inv.muestras = [(1 - s, m) for s, m in reversed(getattr(self, "muestras", []))]
        return inv


def duracion_tramo(largo):
    return max(T_TRAMO_MIN, largo / VEL_TRAMO)


def construir_movimiento(ids, inicio, destino, vectores, esquinas, centros, z_seguro):
    """Montaje de `ids` desde `inicio` (pid → matriz) hasta `destino` recorriendo
    `vectores` al revés (salida de la trayectoria → posición montada)."""
    acum = [Vector()]
    for v in vectores:
        acum.append(acum[-1] + Vector(v))
    # poses a lo largo de la trayectoria: W[k] = destino + suma de los k primeros tramos
    W = [{pid: traslacion(a) @ destino[pid] for pid in ids} for a in acum]
    extremo = W[-1]

    def centro(poses):
        cs = [poses[pid] @ centros[pid] for pid in ids]
        return sum(cs, Vector()) / len(cs)

    radio = max((poses_pid @ c - centro(extremo)).length
                for pid in ids for poses_pid in [extremo[pid]] for c in esquinas[pid])
    h = z_seguro + radio + 5.0
    c_ini, c_fin = centro(inicio), centro(extremo)
    subida = {pid: traslacion((0, 0, h - c_ini.z)) @ inicio[pid] for pid in ids}
    arriba = {pid: traslacion((0, 0, h - c_fin.z)) @ extremo[pid] for pid in ids}
    fases = [("subida", T_SUBIDA, subida), ("vuelo", T_VUELO, arriba),
             ("bajada", T_BAJADA, extremo)]
    for k in range(len(vectores), 0, -1):
        fases.append(("tramo", duracion_tramo(Vector(vectores[k - 1]).length), W[k - 1]))
    mov = Movimiento(ids, inicio, fases, esquinas, None)
    # el vuelo gira: la caja es la esfera de radio `radio` a lo largo de la recta de centros
    a, b = Vector((c_ini.x, c_ini.y, h)), Vector((c_fin.x, c_fin.y, h))
    mov.caja_vuelo = [min(a.x, b.x) - radio, min(a.y, b.y) - radio, h - radio,
                      max(a.x, b.x) + radio, max(a.y, b.y) + radio, h + radio]
    # claves intermedias del vuelo: el centro sigue la recta mientras gira
    muestras = []
    for i in range(1, MUESTRAS_VUELO):
        s = i / MUESTRAS_VUELO
        m = {}
        for pid in ids:
            q0 = subida[pid].to_quaternion()
            q1 = arriba[pid].to_quaternion()
            q = q0.slerp(q1, s)
            c = (subida[pid] @ centros[pid]).lerp(arriba[pid] @ centros[pid], s)
            r = q.to_matrix().to_4x4()
            m[pid] = traslacion(c - (r @ centros[pid])) @ r
        muestras.append((s, m))
    mov.muestras = muestras
    mov.W = W
    return mov


class Programa:
    """Coloca movimientos en el tiempo sin que se toquen sus cajas."""

    def __init__(self):
        self.ocupado = []      # (t0, t1, caja, ids)
        self.claves = {}       # pid → [(t, matriz)]
        self.intervalos = []   # (t0, t1, ids) de cada movimiento
        self.esperas = 0

    def libre(self, mov, t0, estaticas):
        for a, b, caja, nombre in mov.cajas():
            for c0, c1, otra, ids in self.ocupado:
                if a + t0 < c1 and c0 < b + t0 and not (set(ids) & set(mov.ids)) \
                        and se_tocan(caja, otra):
                    return False
            if nombre != "tramo":
                for pid, c in estaticas.items():
                    if pid not in mov.ids and se_tocan(caja, c):
                        return None
        return True

    def colocar(self, mov, t_min, estaticas):
        # Un movimiento no empieza hasta que acaban los anteriores que mueven
        # alguna de sus piezas (p. ej. una pieza que entra en un subconjunto y
        # luego el subconjunto entero): si no, sus claves se entrelazarían.
        t = max([t_min] + [b for _, b, ids in self.intervalos if set(ids) & set(mov.ids)])
        while True:
            r = self.libre(mov, t, estaticas)
            if r is None:
                raise RuntimeError(f"el vuelo de {mov.ids} atraviesa piezas quietas")
            if r:
                break
            t += PASO_ESPERA
            self.esperas += 1
        for a, b, caja, _ in mov.cajas():
            self.ocupado.append((a + t, b + t, caja, mov.ids))
        for pid in mov.ids:
            ks = self.claves.setdefault(pid, [])
            ks.append((t, mov.inicio[pid]))
        tt = t
        for nombre, dur, poses in mov.fases:
            if nombre == "vuelo":
                for s, m in mov.muestras:
                    for pid in mov.ids:
                        self.claves[pid].append((tt + s * dur, m[pid]))
            tt += dur
            for pid in mov.ids:
                self.claves[pid].append((tt, poses[pid]))
        self.intervalos.append((t, tt, mov.ids))
        return t, tt


def main():
    op = args()
    fps = 24
    elemento = comun.ELEMENTO
    dir_video = os.path.join(comun.OUT, "video")
    man = comun.leer_manifiesto()            # el despiece del elemento
    tab = comun.leer_json(os.path.join(dir_video, "tableros.json"))
    piezas = man["piezas"]
    for pz in piezas:
        pz["hoja"] = tab["piezas"][pz["id"]]
    hojas = tab["hojas"]
    por_id = {p["id"]: p for p in piezas}
    mont = man["montaje"]
    zona = mont["zona"]
    movs = mont["movimientos"]
    subs = {s["id"]: s for s in mont["subconjuntos"]}
    bb = man["castillo"]["bbox"]
    z_suelo = bb[2]

    be.limpiar_escena()
    esc = bpy.context.scene
    esc.render.fps = fps
    raiz = be.raiz_mm()
    atlas = be.atlas_grabado(man)
    mat_piezas = be.mat_madera("MaderaPiezas", be.COLOR_MADERA, alfa=True, grabado=atlas, pintura=True)
    mat_tablero = be.mat_madera("Tablero", be.COLOR_TABLERO, rugosidad=0.8, alfa=True)
    mat_corte = be.mat_emision("LineaCorte", (1, 0, 0, 1), 1.5, alfa=True)
    mat_marcado = be.mat_emision("LineaMarcado", (0, 0.1, 1, 1), 1.5, alfa=True)
    mat_quemado = be.mat_emision("Quemado", (0.02, 0.012, 0.008, 1), 1.0, alfa=True)
    mat_laser = be.mat_emision("Laser", (1, 0.45, 0.2, 1), 40.0)
    objetos = be.cargar_piezas(man, raiz, mat_piezas)
    be.mundo_y_luces()
    be.suelo(raiz, z_suelo - 0.05)
    cam, objetivo = be.camara(lente=40)
    if op["preview"]:
        be.configurar_render(960, 540, 8)
    else:
        # con más muestras EEVEE apenas mejora y el render tarda el triple
        be.configurar_render(1920, 1080, 10)

    # --- Tableros: rejilla delante del elemento y de las zonas de montaje ------------
    # Lo cortado está junto al borde de arriba de cada hoja (cortar.tableros_video): la rejilla
    # se coloca con lo usado centrado delante del elemento, a `hueco` de sus zonas de montaje.
    trayectorias_hoja = {}
    total_lineas = 0
    for h in hojas:
        _, _, tr = comun.parsear_svg(os.path.join(dir_video, "svg", h["archivo"]))
        trayectorias_hoja[h["indice"]] = tr
        total_lineas += len(tr)
    regiones = list(zona["regiones"].values())
    filas = math.ceil(len(hojas) / COLUMNAS)
    # cada grosor puede tener su tablero: la rejilla tiene la celda del más grande
    celda_w, celda_h = max(h["ancho"] for h in hojas), max(h["alto"] for h in hojas)
    rel = {}
    for h in hojas:
        c, fl = h["indice"] % COLUMNAS, h["indice"] // COLUMNAS
        rel[h["indice"]] = (c * (celda_w + SEP_TABLEROS), (filas - 1 - fl) * (celda_h + SEP_TABLEROS))
    pts = [(rel[i][0] + x, rel[i][1] + y) for i, tr in trayectorias_hoja.items() for t in tr for x, y in t["puntos"]]
    usado = [min(q[0] for q in pts), min(q[1] for q in pts), max(q[0] for q in pts), max(q[1] for q in pts)]
    tam_elemento = max(bb[3] - bb[0], bb[4] - bb[1], bb[5] - bb[2])
    hueco = min(HUECO_TABLEROS, max(HUECO_MIN, 0.6 * tam_elemento))
    dx = (bb[0] + bb[3]) / 2 - (usado[0] + usado[2]) / 2
    dy = min(r[1] for r in regiones) - hueco - usado[3]
    origen_hoja = {i: (x + dx, y + dy, z_suelo) for i, (x, y) in rel.items()}
    usado = [usado[0] + dx, usado[1] + dy, usado[2] + dx, usado[3] + dy]
    escala = min(1.0, max(ESCALA_MIN, max(usado[2] - usado[0], usado[3] - usado[1]) / ANCHO_REFERENCIA))
    elevacion_extrae = max(15.0, ELEVACION_EXTRAE * escala)
    tableros = [crear_tablero(raiz, *origen_hoja[h["indice"]], h["ancho"], h["alto"],
                              h["grosor"], mat_tablero) for h in hojas]

    def pose_hoja(pid):
        ph = por_id[pid]["hoja"]
        return traslacion(origen_hoja[ph["indice"]]) @ be.matriz(ph["matriz"])

    # --- Poses de referencia -----------------------------------------------------------
    final = {pid: be.matriz(por_id[pid]["colocacion"]) for pid in por_id}
    hoja = {pid: pose_hoja(pid) for pid in por_id}
    elevada = {pid: traslacion((0, 0, elevacion_extrae)) @ hoja[pid] for pid in por_id}
    esquinas = {pid: [Vector(c) for c in objetos[pid].bound_box] for pid in por_id}
    centros = {pid: sum(esquinas[pid], Vector()) / 8 for pid in por_id}

    def desplazamiento(ctx):
        return Vector(subs[ctx]["desplazamiento"]) if ctx else Vector()

    def en_contexto(ids, ctx):
        return {pid: traslacion(desplazamiento(ctx)) @ final[pid] for pid in ids}

    montaje = []
    for m in movs:
        ids = m["ids"]
        inicio = ({pid: elevada[pid] for pid in ids} if m["tipo"] == "pieza"
                  else en_contexto(ids, m["subconjunto"]))
        montaje.append(construir_movimiento(ids, inicio, en_contexto(ids, m["contexto"]),
                                            m["vectores"], esquinas, centros, zona["z_seguro"]))
    despiece = []
    for m, mov in zip(reversed(movs), reversed(montaje)):
        inv = mov.invertir(FACTOR_DESPIECE)
        if m["tipo"] == "pieza":
            # al desmontar, cada pieza acaba tumbada sobre su tablero (no elevada)
            ult = inv.fases[-1]
            inv.fases[-1] = (ult[0], ult[1], {pid: hoja[pid] for pid in m["ids"]})
        despiece.append(inv)

    # --- Programación en el tiempo --------------------------------------------------
    tiempo = Tiempo(fps)
    t_ini = tiempo.fase("inicio", DURACION["inicio"])

    def cajas_quietas(poses):
        return {pid: caja_pose(esquinas[pid], m) for pid, m in poses.items()}

    # Obstáculos quietos: las piezas montadas (en el castillo o en una zona de
    # montaje aparte). Las que están en los tableros no cuentan: allí cada
    # pieza sube o baja en vertical sobre su propio hueco del nesting.
    prog_d = Programa()
    montadas = {pid: final[pid] for pid in por_id}        # elemento montado
    t = t_ini[1]
    for m, mov in zip(reversed(movs), despiece):
        quietas = cajas_quietas({k: v for k, v in montadas.items() if k not in mov.ids})
        _, fin_mov = prog_d.colocar(mov, t, quietas)
        # el siguiente puede empezar en cuanto este sale del entorno del castillo
        t = fin_mov - mov.fases[-1][1] - mov.fases[-2][1]
        for pid in mov.ids:
            if m["tipo"] == "pieza":
                montadas.pop(pid)
            else:
                montadas[pid] = mov.fases[-1][2][pid]
    fin_despiece = max(b for _, b, _ in prog_d.intervalos)
    t_desp = tiempo.fase("despiece", fin_despiece - t_ini[1] + 0.3)
    t_2d = tiempo.fase("a2d", DURACION["a2d"])
    hay_grabado = atlas is not None and any(pz.get("grabado_imagen", {}).get("atlas") for pz in piezas)
    t_grab = tiempo.fase("grabado", DURACION["grabado"] if hay_grabado else 0.0)
    largo_max = max(sum(comun.longitud(t["puntos"], t["cerrada"]) for t in tr)
                    for tr in trayectorias_hoja.values())
    dur_corte = min(DURACION["corte"], max(CORTE_MIN, largo_max / VEL_CORTE))
    t_corte = tiempo.fase("corte", dur_corte)
    t_ext = tiempo.fase("extraccion", DURACION["extraccion"])

    prog_m = Programa()
    montadas = {}                                         # todo empieza en los tableros
    t = t_ext[1] + 0.3
    fin_subconjuntos = None                               # cuando llega el último a su sitio
    for m, mov in zip(movs, montaje):
        quietas = cajas_quietas({k: v for k, v in montadas.items() if k not in mov.ids})
        ini_mov, fin_mov = prog_m.colocar(mov, t, quietas)
        if m["tipo"] == "subconjunto":
            fin_subconjuntos = max(fin_subconjuntos or fin_mov, fin_mov)
        # el siguiente puede ir subiendo y volando mientras este baja y encaja
        t = ini_mov + mov.fases[0][1] + mov.fases[1][1]
        for pid in mov.ids:
            montadas[pid] = mov.fases[-1][2][pid]
    fin_montaje = max(b for _, b, _ in prog_m.intervalos)
    t_mont = tiempo.fase("montaje", fin_montaje - t_ext[1] + 0.5)
    t_fin = tiempo.fase("final", DURACION["final"])
    f = tiempo.f
    esc.frame_start = 1
    esc.frame_end = int(math.ceil(f(tiempo.t)))

    # --- Claves de las piezas -----------------------------------------------------------
    interpolacion("LINEAR")
    poses_control = {}
    for pid, o in objetos.items():
        claves = [(0.0, final[pid])]
        claves += prog_d.claves.get(pid, [])
        claves += [(t_ext[0] + 1.0, hoja[pid]), (t_ext[0] + 2.0, elevada[pid])]
        claves += prog_m.claves.get(pid, [])
        claves.append((tiempo.t, final[pid]))
        claves.sort(key=lambda c: c[0])
        rot = None
        for s, m in claves:
            rot = be.clave_pose(o, m, f(s), rot)
        poses_control[pid] = [(f(0), final[pid]), (f(t_2d[0]), hoja[pid]),
                              (f(t_corte[1]), hoja[pid]), (f(tiempo.t), final[pid])]
    # control de cada punto de las trayectorias de montaje (dentro de su contexto)
    for mov in montaje:
        t0 = next(a for a, b, ids in prog_m.intervalos if ids is mov.ids)
        tt = t0
        for nombre, dur, poses in mov.fases:
            tt += dur
            if nombre in ("bajada", "tramo"):
                for pid in mov.ids:
                    poses_control[pid].append((f(tt), poses[pid]))

    # fundidos
    interpolacion("LINEAR")
    for m, claves in (
        (mat_piezas, [(f(t_2d[0]) + fps * 1.2, 1), (f(t_2d[1]), 0), (f(t_ext[0]), 0),
                      (f(t_ext[0] + 1.0), 1)]),
        (mat_tablero, [(1, 0), (f(t_desp[0] + 0.5), 0), (f(t_desp[0] + 1.5), 1),
                       (f(t_ext[0] + 1.6), 1), (f(t_mont[1] - 2.0), 1), (f(t_mont[1]), 0)]),
        (mat_corte, [(1, 0), (f(t_2d[0] + 1.2), 0), (f(t_2d[1]), 1), (f(t_ext[0] + 1.6), 1),
                     (f(t_ext[1]), 0)]),
        (mat_marcado, [(1, 0), (f(t_2d[0] + 1.2), 0), (f(t_2d[1]), 1), (f(t_ext[0] + 1.6), 1),
                       (f(t_ext[1]), 0)]),
        (mat_quemado, [(1, 1), (f(t_ext[0] + 1.6), 1), (f(t_ext[1]), 0)]),
    ):
        for fotograma, valor in claves:
            be.animar_alfa(m, fotograma, valor)
    for tab in tableros:
        visibilidad([tab], 1, False)
        visibilidad([tab], int(f(t_desp[0] + 0.5)), True)
        visibilidad([tab], int(f(t_mont[1])) + 1, False)

    # --- Sillería sobre los tableros (barrido raster) -----------------------------
    capas_grabado = {}
    if atlas is not None:
        for h in hojas:
            suyas = [pz for pz in piezas if pz["hoja"]["indice"] == h["indice"]
                     and pz.get("grabado_imagen", {}).get("atlas")]
            if not suyas:
                continue
            mat = mat_grabado_tablero(f"GrabadoTablero{h['indice']}", atlas)
            # sobre la cara de arriba de las piezas, por debajo de las líneas del SVG
            r = capa_grabado_tablero(raiz, origen_hoja[h["indice"]], suyas, objetos,
                                     h["grosor"] + 0.03, mat)
            if r:
                capas_grabado[h["indice"]] = (r[0], r[1], mat, len(suyas))
    alto_max = max((c[1][3] - c[1][1] for c in capas_grabado.values()), default=1.0)
    for o, _, mat, _ in capas_grabado.values():
        visibilidad([o], 1, False)
        visibilidad([o], int(f(t_2d[0])), True)
        # las piezas ya han vuelto (con su sillería) y empiezan a subir
        visibilidad([o], int(f(t_ext[0] + 1.0)) + 1, False)
        for fotograma, v in ((1, 0), (f(t_2d[0] + 1.2), 0), (f(t_2d[1]), 1)):
            be.animar_alfa(mat, fotograma, v)

    # --- Líneas de los SVG y corte láser -----------------------------------------
    ritmo = dur_corte * fps / largo_max  # fotogramas por mm (común)
    objetos_linea = 0
    for h in comun.progreso(hojas, "Líneas de corte en los tableros", detalle=lambda h: h["archivo"]):
        ox, oy, oz = origen_hoja[h["indice"]]
        z_top = oz + h["grosor"] + 0.05
        cab, partes = cabezal(raiz, mat_laser, z_top, escala)
        visibilidad(partes, 1, False)
        interpolacion("LINEAR")
        if h["indice"] in capas_grabado:
            # barrido raster de arriba abajo; el grabado queda detrás del cabezal
            _, (gx0, gy0, gx1, gy1), mat, _ = capas_grabado[h["indice"]]
            dur = DURACION["grabado"] * (gy1 - gy0) / alto_max
            ini, fin = f(t_grab[0]), f(t_grab[0] + dur)
            barrido = mat.node_tree.nodes["Barrido"].outputs[0]
            for fotograma, v in ((1, gy1 + 1), (ini, gy1), (fin, gy0 - 1)):
                barrido.default_value = v
                barrido.keyframe_insert("default_value", frame=fotograma)
            pasadas = max(2, round(PASADAS_POR_S * dur))
            for i in range(pasadas + 1):
                s = i / pasadas
                cab.location = (ox + (gx1 if i % 2 else gx0), oy + gy1 - s * (gy1 - gy0), z_top)
                cab.keyframe_insert("location", frame=ini + s * (fin - ini))
            visibilidad(partes, int(ini), True)
        else:
            visibilidad(partes, int(f(t_corte[0])), True)
        fot = f(t_corte[0])
        for t in trayectorias_hoja[h["indice"]]:
            pts = [(ox + x, oy + y) for x, y in t["puntos"]]
            mat = mat_corte if t["capa"] == "corte" else mat_marcado
            # El grosor de línea es solo visual (a varios metros una línea de
            # 0,1 mm no se ve); la geometría es la del SVG.
            diseno, _ = crear_linea(raiz, "Diseno", pts, t["cerrada"], z_top, 1.4 * escala, mat)
            quem, pts_c = crear_linea(raiz, "Quemado", pts, t["cerrada"], z_top + 0.05, 2.0 * escala,
                                      mat_quemado)
            # fuera de las fases de tablero no se evalúan ni se renderizan
            visibilidad([diseno, quem], 1, False)
            visibilidad([diseno, quem], int(f(t_2d[0])), True)
            visibilidad([diseno, quem], int(f(t_ext[1])) + 1, False)
            objetos_linea += 2
            largo = comun.longitud(pts_c)
            ini, fin = fot, fot + largo * ritmo
            quem.data.bevel_factor_end = 0
            quem.data.keyframe_insert("bevel_factor_end", frame=ini)
            quem.data.bevel_factor_end = 1
            quem.data.keyframe_insert("bevel_factor_end", frame=fin)
            # cabezal: un clave por vértice, tiempo proporcional a la longitud
            acum = 0.0
            cab.location = (pts_c[0][0], pts_c[0][1], z_top)
            cab.keyframe_insert("location", frame=ini)
            for (xa, ya), (xb, yb) in zip(pts_c, pts_c[1:]):
                acum += math.hypot(xb - xa, yb - ya)
                cab.location = (xb, yb, z_top)
                cab.keyframe_insert("location", frame=ini + acum * ritmo)
            fot = fin + 0.01
        visibilidad(partes, int(fot) + 1, False)

    # --- Cámara --------------------------------------------------------------------
    interpolacion("BEZIER")
    c_elemento = Vector(man["castillo"]["centro"])     # (el elemento: el nombre es histórico)
    radio = 0.5 * math.dist(bb[:3], bb[3:])
    fov_h = 2 * math.atan(18 / cam.data.lens)
    fov_v = 2 * math.atan(18 * 9 / 16 / cam.data.lens)

    def distancia_para(ancho):
        return (ancho / 2) / math.tan(fov_h / 2)

    def orbita(azimut, elev, dist, centro):
        az, el = math.radians(azimut), math.radians(elev)
        return (centro + Vector((math.cos(el) * math.cos(az), math.cos(el) * math.sin(az),
                                 math.sin(el))) * dist), centro

    def distancia_caja(caja, centro, azimuts, elev, encuadre=ENCUADRE_MONTAJE):
        """Distancia a `centro` desde la que se ve entera la caja mirando con esos azimuts y
        esa elevación, ocupando como mucho `encuadre` del campo de visión."""
        th, tv = math.tan(fov_h / 2) * encuadre, math.tan(fov_v / 2) * encuadre
        d = 0.0
        for azimut in azimuts:
            u = orbita(azimut, elev, 1.0, Vector())[0]           # de la caja a la cámara
            der = Vector((-u.y, u.x, 0)).normalized()
            arr = der.cross(u)
            for esq in itertools.product(*zip(caja[:3], caja[3:])):
                p = Vector(esq) - centro
                # a la profundidad d − p·u, lo que se aparta del eje debe caber en el campo
                d = max(d, p.dot(u) + abs(p.dot(der)) / th, p.dot(u) + abs(p.dot(arr)) / tv)
        return d

    def centro_caja(caja):
        return Vector([(caja[i] + caja[i + 3]) / 2 for i in range(3)])

    def distancia_region(r):
        """Lo bastante lejos de una zona de montaje para que las piezas que bajan a ella no
        pasen rozando la cámara."""
        return max(distancia_para(max(r[3] - r[0], r[4] - r[1]) * 1.35),
                   0.65 * (r[5] - r[2]) / math.tan(fov_v / 2))

    zonas = unir(*regiones)
    # Montaje: mientras se montan los subconjuntos aparte, el elemento y sus zonas (con el alto
    # del elemento: lo de más arriba es por donde bajan las piezas); después, solo el elemento.
    aparte = [r for k, r in zona["regiones"].items() if k != "castillo"]
    caja_zonas = unir(bb, *[r[:5] + [min(r[5], bb[5])] for r in aparte])
    # lo usado de los tableros (con un mínimo, para que un juguete pequeño no quede enorme)
    ancho_us = max(usado[2] - usado[0], USADO_MIN)
    alto_us = max(usado[3] - usado[1], USADO_MIN)
    c_hojas = Vector(((usado[0] + usado[2]) / 2, (usado[1] + usado[3]) / 2, z_suelo))
    d_hojas = distancia_para(max(ancho_us, alto_us * 16 / 9) * 1.2)
    inclinacion = math.radians(22)
    vista_hojas = (c_hojas + Vector((0, -math.sin(inclinacion), math.cos(inclinacion))) * d_hojas
                   + Vector((0, alto_us * 0.08, 0)), c_hojas)
    todo = unir(zonas, [c_hojas.x - ancho_us / 2, c_hojas.y - alto_us / 2, z_suelo,
                        c_hojas.x + ancho_us / 2, c_hojas.y + alto_us / 2, z_suelo])
    c_todo = Vector(((todo[0] + todo[3]) / 2, (todo[1] + todo[4]) / 2, z_suelo))
    d_todo = distancia_para(max(todo[3] - todo[0], (todo[4] - todo[1]) * 16 / 9) * 1.1)
    vista_todo = (c_todo + Vector((0.2, -0.7, 0.68)).normalized() * d_todo, c_todo)
    # distancia de las vueltas alrededor del elemento: que quepa también a lo alto (una silla)
    d_vuelta = max(radio * 3.6, 0.65 * (bb[5] - bb[2]) / math.tan(fov_v / 2) + radio)
    # Claves en orden aunque las fases sean cortas (un juguete con pocas piezas): vuelta al
    # elemento, vista de conjunto mientras las piezas vuelan a los tableros, los tableros, otra
    # vez el conjunto mientras vuelven y vuelta a las zonas de montaje.
    dur_d = t_desp[1] - t_desp[0]
    fin_vuelta = t_ini[1] + min(1.0, 0.25 * dur_d)
    claves_cam = []
    for i in range(9):
        s = t_ini[0] + i / 8 * (fin_vuelta - t_ini[0])
        claves_cam.append((s, *orbita(-115 + 50 * i / 8, 26, d_vuelta, c_elemento)))
    a = max(fin_vuelta + 0.3, t_desp[0] + min(2.0, 0.45 * dur_d))
    b = max(a, t_desp[1] - min(1.0, 0.25 * dur_d))
    claves_cam += [(a, *vista_todo), (b, *vista_todo),
                   (max(b, t_desp[1]) + 0.8, *vista_hojas), (t_ext[1], *vista_hojas)]
    dur_m = t_mont[1] - t_mont[0]
    ini_orb = t_mont[0] + min(2.0, 0.4 * dur_m)
    claves_cam.append((t_mont[0] + min(0.8, 0.2 * dur_m), *vista_todo))

    def azimut_montaje(s):
        return -70 - 40 * math.sin((s - ini_orb) / (t_mont[1] - ini_orb) * math.pi)

    n_orb = 12
    tiempos = [ini_orb + i / n_orb * (t_mont[1] - ini_orb) for i in range(n_orb + 1)]
    if fin_subconjuntos is not None and ini_orb < fin_subconjuntos < t_mont[1]:
        tiempos = sorted(tiempos + [fin_subconjuntos])
    azimuts = [azimut_montaje(s) for s in tiempos]
    vistas = {}
    for nombre, caja, region in (("zonas", caja_zonas, zonas),
                                 ("elemento", bb, zona["regiones"]["castillo"])):
        c = centro_caja(caja)
        vistas[nombre] = (max(distancia_caja(caja, c, azimuts, 32), distancia_region(region)), c)
    for s in tiempos:
        d, c = vistas["zonas" if fin_subconjuntos is not None and s <= fin_subconjuntos else "elemento"]
        claves_cam.append((s, *orbita(azimut_montaje(s), 32, d, c)))
    for i in range(1, 7):
        s = t_fin[0] + i / 6 * (t_fin[1] - t_fin[0])
        claves_cam.append((s, *orbita(-70 - 70 * i / 6, 28, d_vuelta * 3.8 / 3.6, c_elemento)))
    claves_cam.sort(key=lambda c: c[0])
    # plano de recorte cercano según lo cerca que llega la cámara (un juguete pequeño se ve de cerca)
    d_min = min((pos - obj).length for _, pos, obj in claves_cam)
    cam.data.clip_start = min(0.1, max(0.001, 0.0002 * d_min))
    for s, pos, obj in claves_cam:
        cam.location = be.mm(pos)
        objetivo.location = be.mm(obj)
        cam.keyframe_insert("location", frame=f(s))
        objetivo.keyframe_insert("location", frame=f(s))

    # --- Verificación de precisión ------------------------------------------------------
    errores = []
    for pid, controles in comun.progreso(list(poses_control.items()), "Verificando poses"):
        for fotograma, esperada in controles:
            entero = math.floor(fotograma)
            esc.frame_set(entero, subframe=fotograma - entero)
            real = objetos[pid].matrix_local
            err = max(abs(real[i][j] - esperada[i][j]) for i in range(3) for j in range(4))
            if err > 0.01:
                errores.append({"pieza": pid, "fotograma": fotograma, "error_mm": err})
    solapes = []
    for prog, nombre in ((prog_d, "despiece"), (prog_m, "montaje")):
        ocup = sorted(prog.ocupado, key=lambda o: o[0])
        for i, (a0, a1, ca, ia) in enumerate(ocup):
            for b0, b1, cb, ib in ocup[i + 1:]:
                if b0 >= a1:
                    break
                if not (set(ia) & set(ib)) and se_tocan(ca, cb):
                    solapes.append(f"{nombre}: {ia} y {ib} a la vez en t={b0:.2f}")
    verif = {
        "elemento": elemento, "piezas_en_escena": len(objetos), "piezas_manifiesto": len(piezas),
        "lineas_svg": total_lineas, "objetos_linea": objetos_linea // 2,
        "fotogramas": esc.frame_end, "fps": fps, "duracion_s": esc.frame_end / fps,
        "errores_pose": errores, "fases": tiempo.marcas,
        "movimientos_montaje": len(montaje), "puntos_trayectoria_comprobados":
            sum(len(c) for c in poses_control.values()),
        "choques_en_vuelo": solapes, "esperas": prog_d.esperas + prog_m.esperas,
        "mm_por_segundo_corte": 1 / ritmo * fps,
        "piezas_grabadas": sum(c[3] for c in capas_grabado.values()),
        "preview": op["preview"], "escala": escala,
    }
    comun.escribir_json(os.path.join(dir_video, "verificacion.json"), verif)
    print(f"Escena de {elemento}: {len(objetos)} piezas, {len(montaje)} movimientos de montaje, "
          f"{total_lineas} trayectorias, {esc.frame_end} fotogramas ({esc.frame_end / fps:.1f} s), "
          f"errores de pose: {len(errores)}, choques en vuelo: {len(solapes)}", flush=True)
    if errores or solapes:
        raise SystemExit(1)

    os.makedirs(comun.DIR_TMP, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(comun.DIR_TMP, "animacion.blend"))
    if op["sin_render"]:
        return

    # --- Render -------------------------------------------------------------------------
    dir_fot = os.path.join(comun.DIR_TMP, "fotogramas")
    if op["fotogramas"] is None:
        shutil.rmtree(dir_fot, ignore_errors=True)
    os.makedirs(dir_fot, exist_ok=True)
    if op["fotogramas"]:
        esc.frame_start, esc.frame_end = op["fotogramas"]
    esc.render.filepath = os.path.join(dir_fot, "f_")
    esc.render.use_overwrite = True
    pr = comun.Progreso("Fotogramas", esc.frame_end - esc.frame_start + 1, cada=10.0)
    bpy.app.handlers.render_post.append(lambda escena, *_: pr(1, f"fotograma {escena.frame_current}"))
    bpy.ops.render.render(animation=True)
    pr.fin()
    if op["fotogramas"] is None:
        destino = os.path.join(dir_video, f"{elemento}.mp4")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(fps),
                        "-i", os.path.join(dir_fot, "f_%04d.png"), "-c:v", "libx264",
                        "-pix_fmt", "yuv420p", "-crf", "20", destino], check=True)
        shutil.rmtree(dir_fot, ignore_errors=True)     # ocupan mucho; el vídeo ya los tiene
        print(f"Vídeo: {os.path.relpath(destino, comun.RAIZ)} ({esc.frame_end / fps:.0f} s)", flush=True)


try:
    main()
except SystemExit as e:
    sys.stdout.flush()
    os._exit(e.code if isinstance(e.code, int) else 1)
except Exception:
    import traceback
    traceback.print_exc()
    sys.stdout.flush()
    os._exit(1)
else:
    sys.stdout.flush()
    os._exit(0)
