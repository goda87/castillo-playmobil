"""Paso 4a: imágenes de las instrucciones de montaje (Blender).

Renderiza en out/tmp/pasos/:
  portada.png       castillo completo
  paso_NNN.png      el contexto del paso (el castillo, o el subconjunto que
                    se monta aparte) con las piezas ya colocadas en madera y
                    las nuevas resaltadas, separadas a lo largo de su
                    trayectoria de montaje, con flechas: primero el
                    acercamiento y después los recorridos cortos (encajar
                    lengüetas), exagerados para que se vean.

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

SEPARACION = 45.0      # mm mínimos de acercamiento dibujado
TRAMO_VISIBLE = 14.0   # mm mínimos con que se dibuja un recorrido corto


def args():
    return sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []


def flecha(raiz, origen, direccion, largo, material, grosor=None):
    """Flecha (cilindro + cono) en mm, de `origen` en `direccion`."""
    d = Vector(direccion).normalized()
    rot = d.to_track_quat("Z", "Y")
    grosor = grosor or max(1.2, largo * 0.05)
    punta_largo = min(largo * 0.35, grosor * 7)
    bpy.ops.mesh.primitive_cylinder_add(radius=grosor, depth=largo - punta_largo, vertices=16)
    tallo = bpy.context.object
    tallo.rotation_mode = "QUATERNION"
    tallo.rotation_quaternion = rot
    tallo.location = Vector(origen) + d * ((largo - punta_largo) / 2)
    bpy.ops.mesh.primitive_cone_add(radius1=grosor * 2.6, depth=punta_largo, vertices=24)
    punta = bpy.context.object
    punta.rotation_mode = "QUATERNION"
    punta.rotation_quaternion = rot
    punta.location = Vector(origen) + d * (largo - punta_largo / 2)
    for o in (tallo, punta):
        o.parent = raiz
        o.data.materials.append(material)
        o.name = "Flecha"
    return [tallo, punta]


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


def recorrido_dibujado(vectores, tam):
    """Desplazamientos exagerados de cada tramo (el último es el acercamiento)."""
    salida = Vector(vectores[-1]).normalized() * max(SEPARACION, 0.12 * tam)
    cortos = []
    for v in vectores[:-1]:
        v = Vector(v)
        cortos.append(v.normalized() * max(v.length, TRAMO_VISIBLE))
    return cortos, salida


def main():
    preview = "--preview" in args()
    man = comun.leer_manifiesto()
    salida_dir = os.path.join(comun.DIR_TMP, "pasos")
    os.makedirs(salida_dir, exist_ok=True)
    for f in os.listdir(salida_dir):
        os.remove(os.path.join(salida_dir, f))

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

    lo, hi = caja(objetos.values())
    encuadrar(cam, objetivo, lo, hi, -62, 26)
    esc.render.filepath = os.path.join(salida_dir, "portada.png")
    bpy.ops.render.render(write_still=True)

    por_id = {p["id"]: p for p in man["piezas"]}
    mont = man["montaje"]
    movs = mont["movimientos"]
    presentes = {}
    for paso in mont["pasos"]:
        ctx = presentes.setdefault(paso["contexto"], [])
        moviles = [pid for i in paso["movimientos"] for pid in movs[i]["ids"]]
        visibles = set(ctx) | set(moviles)
        for pid, o in objetos.items():
            o.hide_render = pid not in visibles
            o.data.materials[0] = resalte if pid in moviles else madera
            be.pose(o, be.matriz(por_id[pid]["colocacion"]))
        bpy.context.view_layer.update()
        flechas = []
        for i in paso["movimientos"]:
            m = movs[i]
            lo_m, hi_m = caja([objetos[pid] for pid in m["ids"]])
            centro = (lo_m + hi_m) / 2
            cortos, acercamiento = recorrido_dibujado(m["vectores"], (hi_m - lo_m).length)
            desp = sum(cortos, Vector()) + acercamiento
            for pid in m["ids"]:
                objetos[pid].location = objetos[pid].location + desp
            grosor = max(1.2, min(3.5, (hi_m - lo_m).length * 0.006))
            # acercamiento, luego los tramos cortos en orden inverso
            punto = centro + desp
            flechas += flecha(raiz, punto, -acercamiento, acercamiento.length * 0.85, mat_flecha, grosor)
            punto = punto - acercamiento
            for v in reversed(cortos):
                flechas += flecha(raiz, punto, -v, v.length, mat_flecha, grosor)
                punto = punto - v
        bpy.context.view_layer.update()
        nuevas = [objetos[pid] for pid in moviles]
        cn = sum(((lambda b: (b[0] + b[1]) / 2)(caja([o])) for o in nuevas), Vector()) / len(nuevas)
        lo, hi = caja([objetos[pid] for pid in visibles] + flechas)
        rel = cn - (lo + hi) / 2
        azimut = math.degrees(math.atan2(rel.y, rel.x)) if rel.xy.length > 30 else -62
        azimut = max(min(azimut, -20), -160) if rel.y < 60 else azimut
        encuadrar(cam, objetivo, lo, hi, azimut, 30)
        esc.render.filepath = os.path.join(salida_dir, f"paso_{paso['numero']:03d}.png")
        bpy.ops.render.render(write_still=True)
        for f in flechas:
            bpy.data.objects.remove(f, do_unlink=True)
        ctx += moviles
        print(f"paso {paso['numero']}/{len(mont['pasos'])}", flush=True)


main()
