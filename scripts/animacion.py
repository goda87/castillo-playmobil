"""Paso 5: animación despiece → tableros → corte láser → montaje (Blender).

Guion (AGENTS.md, tarea 10):
  1. castillo completo, cámara girando
  2. despiece: cada pieza sale por su dirección de montaje (orden inverso)
  3. vuelo de cada pieza a su posición exacta en su tablero (nesting real)
  4. las piezas se funden en el dibujo del SVG (geometría leída de out/svg)
  5. corte: un cabezal por tablero recorre las trayectorias en el orden real;
     la duración de cada trayectoria es proporcional a su longitud (mismo
     factor de tiempo para todos los tableros)
  6. extracción de las piezas
  7. montaje en el orden de los pasos: cada pieza sube, pasa por encima del
     castillo, baja por fuera y entra en línea recta por su dirección de
     inserción hasta su `colocacion` exacta
  8. castillo terminado, cámara girando

Precisión: las piezas son las mallas exportadas de FreeCAD (con juntas), se
mueven como sólidos rígidos (posición + cuaternión, interpolación lineal
entre claves) y sus poses clave son las matrices del manifiesto. Al final se
comprueban las poses en los fotogramas clave y se escribe
out/tmp/verificacion_animacion.json (lo revisa validar.py).

Uso:
  blender -b -P scripts/animacion.py -- [--preview] [--sin-render]
                                        [--fotogramas INI:FIN]
"""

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

DURACION = {  # segundos
    "inicio": 4.0, "despiece": 4.0, "vuelo": 5.5, "a2d": 3.0, "corte": 14.0,
    "extraccion": 3.0, "paso_montaje": 0.32, "vuelo_montaje": 2.2, "final": 5.0,
}
SEP_TABLEROS = 120.0
COLUMNAS = 4
ELEVACION_EXTRAE = 60.0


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
    v += [(a, b, c + grosor) for a, b, c in v]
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


def cabezal(raiz, material, z):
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
    luz.energy = 3.0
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
    return grupo, (punto, boquilla, o_luz)


def visibilidad(objs, fotograma, visible):
    for o in objs:
        o.hide_render = not visible
        o.hide_viewport = not visible
        o.keyframe_insert("hide_render", frame=fotograma)
        o.keyframe_insert("hide_viewport", frame=fotograma)


def main():
    op = args()
    fps = 24
    man = comun.leer_manifiesto()
    piezas = man["piezas"]
    por_id = {p["id"]: p for p in piezas}
    bb = man["castillo"]["bbox"]
    z_suelo = bb[2]

    be.limpiar_escena()
    esc = bpy.context.scene
    esc.render.fps = fps
    raiz = be.raiz_mm()
    mat_piezas = be.mat_madera("MaderaPiezas", be.COLOR_MADERA, alfa=True)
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

    # --- Tableros: rejilla delante del castillo -------------------------------
    p = man["parametros"]
    hojas = man["hojas"]
    filas = math.ceil(len(hojas) / COLUMNAS)
    cols = min(COLUMNAS, len(hojas))
    ancho_rej = cols * p["AnchoHoja"] + (cols - 1) * SEP_TABLEROS
    x0 = (bb[0] + bb[3]) / 2 - ancho_rej / 2
    y0 = bb[1] - 450 - filas * p["AltoHoja"] - (filas - 1) * SEP_TABLEROS
    origen_hoja = {}
    for h in hojas:
        c, f = h["indice"] % COLUMNAS, h["indice"] // COLUMNAS
        origen_hoja[h["indice"]] = (x0 + c * (p["AnchoHoja"] + SEP_TABLEROS),
                                    y0 + (filas - 1 - f) * (p["AltoHoja"] + SEP_TABLEROS), z_suelo)
    tableros = [crear_tablero(raiz, *origen_hoja[h["indice"]], p["AnchoHoja"], p["AltoHoja"],
                              h["grosor"], mat_tablero) for h in hojas]

    def pose_hoja(pid):
        ph = por_id[pid]["hoja"]
        return traslacion(origen_hoja[ph["indice"]]) @ be.matriz(ph["matriz"])

    tiempo = Tiempo(fps)
    t_ini = tiempo.fase("inicio", DURACION["inicio"])
    t_desp = tiempo.fase("despiece", DURACION["despiece"])
    t_vuelo = tiempo.fase("vuelo", DURACION["vuelo"])
    t_2d = tiempo.fase("a2d", DURACION["a2d"])
    t_corte = tiempo.fase("corte", DURACION["corte"])
    t_ext = tiempo.fase("extraccion", DURACION["extraccion"])
    pasos = man["montaje"]["pasos"]
    dur_montaje = len(pasos) * DURACION["paso_montaje"] + DURACION["vuelo_montaje"] + 0.8
    t_mont = tiempo.fase("montaje", dur_montaje)
    t_fin = tiempo.fase("final", DURACION["final"])
    f = tiempo.f
    esc.frame_start = 1
    esc.frame_end = int(math.ceil(f(tiempo.t)))

    # --- Piezas ------------------------------------------------------------------
    interpolacion("LINEAR")
    orden_montaje = [pid for paso in pasos for pid in paso["piezas"]]
    n = len(orden_montaje)
    z_alto = bb[5] + 180
    poses_control = {}  # (pid, fotograma) → matriz esperada
    for rango, pid in enumerate(orden_montaje):
        o = objetos[pid]
        pm = por_id[pid]
        final = be.matriz(pm["colocacion"])
        salida = Vector(pm["montaje"]["vector_salida"])
        dist = pm["montaje"]["distancia"]
        hoja = pose_hoja(pid)
        elevada = traslacion((0, 0, ELEVACION_EXTRAE)) @ hoja
        claves = []
        claves.append((f(0), final))
        # 2. despiece (orden inverso de montaje)
        k = (n - 1 - rango) / max(1, n - 1)
        a = t_desp[0] + k * (DURACION["despiece"] - 1.5)
        explotada = traslacion(salida * dist * 0.45) @ final
        claves += [(f(a), final), (f(a + 1.5), explotada)]
        # 3. vuelo al tablero: sube, se coloca plana sobre su sitio y baja
        a = t_vuelo[0] + ((rango * 7919) % n) / n * (DURACION["vuelo"] - 2.6)
        sobre_hoja = traslacion((0, 0, 220)) @ hoja
        claves += [(f(a), explotada), (f(a + 1.9), sobre_hoja), (f(a + 2.6), hoja)]
        claves.append((f(t_ext[0] + 1.0), hoja))
        claves.append((f(t_ext[0] + 2.0), elevada))
        # 7. montaje
        paso_idx = pm["montaje"]["paso"] - 1
        a = t_mont[0] + paso_idx * DURACION["paso_montaje"]
        aproximacion = traslacion(salida * dist) @ final
        loc_aprox = aproximacion.to_translation()
        alto_sobre = Matrix(aproximacion)
        alto_sobre.translation = Vector((loc_aprox.x, loc_aprox.y, max(z_alto, loc_aprox.z)))
        subida = Matrix(elevada)
        subida.translation = Vector((elevada.translation.x, elevada.translation.y, z_alto))
        v = DURACION["vuelo_montaje"]
        claves += [(f(a), elevada), (f(a + 0.25 * v), subida), (f(a + 0.6 * v), alto_sobre),
                   (f(a + 0.8 * v), aproximacion), (f(a + v), final), (f(tiempo.t), final)]
        claves.sort(key=lambda c: c[0])
        rot = None
        for fotograma, m in claves:
            rot = be.clave_pose(o, m, fotograma, rot)
        poses_control[pid] = [(f(0), final), (f(t_2d[0]), hoja), (f(t_corte[1]), hoja),
                              (f(a + 0.8 * v), aproximacion), (f(tiempo.t), final)]

    # fundidos
    interpolacion("LINEAR")
    for m, claves in (
        (mat_piezas, [(f(t_2d[0]) + fps * 1.2, 1), (f(t_2d[1]), 0), (f(t_ext[0]), 0),
                      (f(t_ext[0] + 1.0), 1)]),
        (mat_tablero, [(1, 0), (f(t_vuelo[1] - 1.0), 0), (f(t_vuelo[1] + 0.2), 1),
                       (f(t_ext[0] + 1.6), 1), (f(t_ext[1]), 0)]),
        (mat_corte, [(1, 0), (f(t_2d[0] + 1.2), 0), (f(t_2d[1]), 1), (f(t_ext[0] + 1.6), 1),
                     (f(t_ext[1]), 0)]),
        (mat_marcado, [(1, 0), (f(t_2d[0] + 1.2), 0), (f(t_2d[1]), 1), (f(t_ext[0] + 1.6), 1),
                       (f(t_ext[1]), 0)]),
        (mat_quemado, [(1, 1), (f(t_ext[0] + 1.6), 1), (f(t_ext[1]), 0)]),
    ):
        for fotograma, valor in claves:
            be.animar_alfa(m, fotograma, valor)
    for t in tableros:
        visibilidad([t], 1, False)
        visibilidad([t], int(f(t_vuelo[1] - 1.0)), True)
        visibilidad([t], int(f(t_ext[1])) + 1, False)

    # --- Líneas de los SVG y corte láser -----------------------------------------
    trayectorias_hoja = {}
    total_lineas = 0
    for h in hojas:
        _, _, tr = comun.parsear_svg(os.path.join(comun.DIR_SVG, h["archivo"]))
        trayectorias_hoja[h["indice"]] = tr
        total_lineas += len(tr)
    largo_max = max(sum(comun.longitud(t["puntos"], t["cerrada"]) for t in tr)
                    for tr in trayectorias_hoja.values())
    ritmo = DURACION["corte"] * fps / largo_max  # fotogramas por mm (común)
    objetos_linea = 0
    for h in hojas:
        ox, oy, oz = origen_hoja[h["indice"]]
        z_top = oz + h["grosor"] + 0.05
        cab, partes = cabezal(raiz, mat_laser, z_top)
        visibilidad(partes, 1, False)
        visibilidad(partes, int(f(t_corte[0])), True)
        fot = f(t_corte[0])
        interpolacion("LINEAR")
        for t in trayectorias_hoja[h["indice"]]:
            pts = [(ox + x, oy + y) for x, y in t["puntos"]]
            mat = mat_corte if t["capa"] == "corte" else mat_marcado
            # El grosor de línea es solo visual (a varios metros una línea de
            # 0,1 mm no se ve); la geometría es la del SVG.
            diseno, _ = crear_linea(raiz, "Diseno", pts, t["cerrada"], z_top, 1.4, mat)
            quem, pts_c = crear_linea(raiz, "Quemado", pts, t["cerrada"], z_top + 0.05, 2.0,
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
    cx, cy = (bb[0] + bb[3]) / 2, (bb[1] + bb[4]) / 2
    c_castillo = Vector(man["castillo"]["centro"])
    radio = 0.5 * math.dist(bb[:3], bb[3:])

    def orbita(azimut, elev, dist_factor=3.6, centro=None):
        centro = centro or c_castillo
        az, el = math.radians(azimut), math.radians(elev)
        d = radio * dist_factor
        return (centro + Vector((math.cos(el) * math.cos(az), math.cos(el) * math.sin(az),
                                 math.sin(el))) * d), centro

    fov_h = 2 * math.atan(18 / cam.data.lens)

    def distancia_para(ancho):
        return (ancho / 2) / math.tan(fov_h / 2)

    alto_rej = filas * p["AltoHoja"] + (filas - 1) * SEP_TABLEROS
    c_hojas = Vector((x0 + ancho_rej / 2, y0 + alto_rej / 2, z_suelo))
    d_hojas = distancia_para(max(ancho_rej, alto_rej * 16 / 9) * 1.12)
    inclinacion = math.radians(22)
    vista_hojas = (c_hojas + Vector((0, -math.sin(inclinacion), math.cos(inclinacion))) * d_hojas
                   + Vector((0, alto_rej * 0.08, 0)), c_hojas)
    mixta_c = (c_castillo + c_hojas) / 2
    d_mixta = distancia_para(max(ancho_rej, (bb[4] - y0)) * 1.15)
    vista_mixta = (mixta_c + Vector((0.25, -0.75, 0.62)).normalized() * d_mixta, mixta_c)
    claves_cam = []
    for i in range(9):
        s = t_ini[0] + i / 8 * (t_desp[1] - t_ini[0])
        claves_cam.append((s, *orbita(-115 + 70 * i / 8, 26)))
    claves_cam += [(t_vuelo[0] + 1.0, *vista_mixta), (t_vuelo[1], *vista_hojas),
                   (t_ext[1], *vista_hojas)]
    for i in range(9):
        s = t_mont[0] + 0.6 + i / 8 * (t_fin[1] - t_mont[0] - 0.6)
        claves_cam.append((s, *orbita(-60 - 120 * i / 8, 30 - 6 * math.sin(i / 8 * math.pi), 4.2)))
    for s, pos, obj in claves_cam:
        cam.location = be.mm(pos)
        objetivo.location = be.mm(obj)
        cam.keyframe_insert("location", frame=f(s))
        objetivo.keyframe_insert("location", frame=f(s))

    # --- Verificación de precisión ------------------------------------------------------
    errores = []
    for pid, controles in poses_control.items():
        for fotograma, esperada in controles:
            entero = math.floor(fotograma)
            esc.frame_set(entero, subframe=fotograma - entero)
            real = objetos[pid].matrix_local
            err = max(abs(real[i][j] - esperada[i][j]) for i in range(3) for j in range(4))
            if err > 0.01:
                errores.append({"pieza": pid, "fotograma": fotograma, "error_mm": err})
    verif = {
        "piezas_en_escena": len(objetos), "piezas_manifiesto": len(piezas),
        "lineas_svg": total_lineas, "objetos_linea": objetos_linea // 2,
        "fotogramas": esc.frame_end, "fps": fps, "duracion_s": esc.frame_end / fps,
        "errores_pose": errores, "fases": tiempo.marcas,
        "mm_por_segundo_corte": 1 / ritmo * fps,
    }
    comun.escribir_json(os.path.join(comun.DIR_TMP, "verificacion_animacion.json"), verif)
    print(f"Escena: {len(objetos)} piezas, {total_lineas} trayectorias, {esc.frame_end} fotogramas "
          f"({esc.frame_end / fps:.1f} s), errores de pose: {len(errores)}", flush=True)
    if errores:
        raise SystemExit(1)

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
    bpy.ops.render.render(animation=True)
    if op["fotogramas"] is None:
        destino = os.path.join(comun.DIR_VIDEO, "castillo.mp4")
        os.makedirs(comun.DIR_VIDEO, exist_ok=True)
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(fps),
                        "-i", os.path.join(dir_fot, "f_%04d.png"), "-c:v", "libx264",
                        "-pix_fmt", "yuv420p", "-crf", "20", destino], check=True)
        print(f"Vídeo: {destino}", flush=True)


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
