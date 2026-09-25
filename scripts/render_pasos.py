"""Paso 4a: imágenes de las instrucciones de montaje (Blender).

Renderiza en out/tmp/pasos/:
  portada.png       castillo completo
  paso_NNN.png      montaje hasta el paso NNN: piezas ya montadas en madera,
                    las nuevas resaltadas, separadas en su dirección de
                    inserción y con una flecha que indica el movimiento.

Uso: blender -b -P scripts/render_pasos.py [-- --preview]
"""

import math
import os
import sys

import bpy
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import blender_escena as be  # noqa: E402
import comun  # noqa: E402

SEPARACION = 45.0  # mm que se separan las piezas nuevas de su sitio


def args():
    return sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []


def flecha(raiz, origen, direccion, largo, material):
    """Flecha (cilindro + cono) en mm, de `origen` en `direccion`."""
    d = Vector(direccion).normalized()
    rot = d.to_track_quat("Z", "Y")
    grosor = max(1.2, largo * 0.05)
    bpy.ops.mesh.primitive_cylinder_add(radius=grosor, depth=largo * 0.7, vertices=16)
    tallo = bpy.context.object
    tallo.rotation_mode = "QUATERNION"
    tallo.rotation_quaternion = rot
    tallo.location = Vector(origen) + d * (largo * 0.35)
    bpy.ops.mesh.primitive_cone_add(radius1=grosor * 2.6, depth=largo * 0.3, vertices=24)
    punta = bpy.context.object
    punta.rotation_mode = "QUATERNION"
    punta.rotation_quaternion = rot
    punta.location = Vector(origen) + d * (largo * 0.85)
    for o in (tallo, punta):
        o.parent = raiz
        o.data.materials.append(material)
        o.name = "Flecha"
    return [tallo, punta]


def centro_pieza(obj):
    m = obj.matrix_local
    esquinas = [m @ Vector(c) for c in obj.bound_box]
    return sum(esquinas, Vector()) / 8


def caja(objs):
    pts = []
    for o in objs:
        m = o.matrix_local
        pts += [m @ Vector(c) for c in o.bound_box]
    lo = Vector([min(p[i] for p in pts) for i in range(3)])
    hi = Vector([max(p[i] for p in pts) for i in range(3)])
    return lo, hi


def encuadrar(cam, objetivo, lo, hi, azimut, elevacion=32, lente=50):
    c = (lo + hi) / 2
    radio = 0.5 * (hi - lo).length * 1.1
    fov = 2 * math.atan(18 / lente)
    dist = max(radio / math.sin(fov / 2), 250)
    az, el = math.radians(azimut), math.radians(elevacion)
    pos = c + Vector((math.cos(el) * math.cos(az), math.cos(el) * math.sin(az), math.sin(el))) * dist
    cam.location = be.mm(pos)
    objetivo.location = be.mm(c)


def main():
    preview = "--preview" in args()
    man = comun.leer_manifiesto()
    salida = os.path.join(comun.DIR_TMP, "pasos")
    os.makedirs(salida, exist_ok=True)
    for f in os.listdir(salida):
        os.remove(os.path.join(salida, f))

    be.limpiar_escena()
    raiz = be.raiz_mm()
    madera = be.mat_madera("Madera", be.COLOR_MADERA)
    resalte = be.mat_madera("Resalte", be.COLOR_RESALTE, rugosidad=0.5)
    mat_flecha = be.mat_emision("Flecha", (0.9, 0.2, 0.05, 1), fuerza=2.0)
    objetos = be.cargar_piezas(man, raiz, madera)
    be.mundo_y_luces()
    be.suelo(raiz, man["castillo"]["bbox"][2] - 0.01)
    cam, objetivo = be.camara()
    if preview:
        be.configurar_render(640, 480, 8)
    else:
        be.configurar_render(1400, 1050, 32)
    esc = bpy.context.scene
    bpy.context.view_layer.update()

    centro_c = Vector(man["castillo"]["centro"])
    lo, hi = caja(objetos.values())
    encuadrar(cam, objetivo, lo, hi, -62, 26)
    esc.render.filepath = os.path.join(salida, "portada.png")
    bpy.ops.render.render(write_still=True)

    por_id = {p["id"]: p for p in man["piezas"]}
    montadas = []
    for paso in man["montaje"]["pasos"]:
        nuevas = paso["piezas"]
        visibles = set(montadas) | set(nuevas)
        for pid, o in objetos.items():
            o.hide_render = pid not in visibles
            o.data.materials[0] = resalte if pid in nuevas else madera
        flechas = []
        for pid in nuevas:
            o = objetos[pid]
            final = be.matriz(por_id[pid]["colocacion"])
            salida_v = Vector(por_id[pid]["montaje"]["vector_salida"])
            be.pose(o, final)
            o.location = o.location + salida_v * SEPARACION
            bpy.context.view_layer.update()
            flechas += flecha(raiz, centro_pieza(o) + salida_v * 4, -salida_v, SEPARACION * 0.8,
                              mat_flecha)
        bpy.context.view_layer.update()
        # cámara: desde el lado de las piezas nuevas, encuadrando lo visible
        cn = sum((centro_pieza(objetos[i]) for i in nuevas), Vector()) / len(nuevas)
        rel = cn - centro_c
        azimut = math.degrees(math.atan2(rel.y, rel.x)) if rel.xy.length > 30 else -62
        azimut = max(min(azimut, -20), -160) if rel.y < 60 else azimut
        lo, hi = caja([objetos[i] for i in visibles] + flechas)
        encuadrar(cam, objetivo, lo, hi, azimut, 30)
        esc.render.filepath = os.path.join(salida, f"paso_{paso['numero']:03d}.png")
        bpy.ops.render.render(write_still=True)
        for f in flechas:
            bpy.data.objects.remove(f, do_unlink=True)
        for pid in nuevas:
            be.pose(objetos[pid], be.matriz(por_id[pid]["colocacion"]))
        montadas += nuevas
        print(f"paso {paso['numero']}/{len(man['montaje']['pasos'])}", flush=True)


main()
