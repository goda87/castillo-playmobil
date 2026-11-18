"""Paso 4a: imágenes de las instrucciones de montaje (Blender).

Renderiza en out/tmp/pasos/:
  portada.png       castillo completo
  paso_NNN.png      el contexto del paso (el castillo, o el subconjunto que
                    se monta aparte) con las piezas ya colocadas en madera y
                    las nuevas resaltadas, separadas a lo largo de su
                    trayectoria de montaje, con flechas: primero el
                    acercamiento y después los recorridos cortos (encajar
                    lengüetas), exagerados para que se vean.
                    Pasos de elementos comprados (imanes, bisagras): zoom a
                    sus piezas anfitrionas y los elementos, en naranja,
                    llegando desde fuera; los ya puestos se ven en metal.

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
SEPARACION_COMPRADO = 18.0  # mm con que se dibuja llegar un imán o una bisagra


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


def posicion_camara(lo, hi, azimut, elevacion=32, lente=50):
    c = (lo + hi) / 2
    radio = 0.5 * (hi - lo).length * 1.1
    fov = 2 * math.atan(18 / lente)
    dist = max(radio / math.sin(fov / 2), 250)
    az, el = math.radians(azimut), math.radians(elevacion)
    return c + Vector((math.cos(el) * math.cos(az), math.cos(el) * math.sin(az), math.sin(el))) * dist


def encuadrar(cam, objetivo, lo, hi, azimut, elevacion=32, lente=50):
    cam.location = be.mm(posicion_camara(lo, hi, azimut, elevacion, lente))
    objetivo.location = be.mm((lo + hi) / 2)


def tapado(desde, hasta, permitidos):
    """True si alguna pieza visible que no está en `permitidos` corta el segmento (mm)."""
    grafo = bpy.context.evaluated_depsgraph_get()
    origen, destino = be.mm(desde), be.mm(hasta)
    while True:
        d = destino - origen
        if d.length < 1e-6:
            return False
        hit, loc, _, _, obj, _ = bpy.context.scene.ray_cast(grafo, origen, d.normalized(), distance=d.length)
        if not hit:
            return False
        if not obj.hide_render and obj.name not in permitidos:
            return True
        origen = loc + d.normalized() * 1e-5


def vista_libre(lo, hi, azimut, centros, permitidos):
    """(azimut, elevación) desde la que se ven los elementos nuevos; la habitual si no hay ninguna."""
    for el in (35, 55, 75):
        for daz in (0, -60, 60, 120, -120, 180):
            pos = posicion_camara(lo, hi, azimut + daz, el)
            if not any(tapado(pos, c, permitidos) for c in centros):
                return azimut + daz, el
    return azimut, 35


def recorrido_dibujado(vectores, tam):
    """Desplazamientos exagerados de cada tramo (el último es el acercamiento)."""
    salida = Vector(vectores[-1]).normalized() * max(SEPARACION, 0.12 * tam)
    cortos = []
    for v in vectores[:-1]:
        v = Vector(v)
        cortos.append(v.normalized() * max(v.length, TRAMO_VISIBLE))
    return cortos, salida


def render_comprado(paso, ctx, objetos, comprados, por_id, por_cid, puestos,
                    madera, resalte, metal, mat_flecha, raiz, cam, objetivo, esc, salida_dir):
    """Paso de imanes o bisagras: zoom a sus piezas y los elementos llegando."""
    visibles = set(ctx)
    for pid, o in objetos.items():
        o.hide_render = pid not in visibles
        o.data.materials[0] = madera
        be.pose(o, be.matriz(por_id[pid]["colocacion"]))
    nuevos = paso["comprados"]
    d = Vector(por_cid[nuevos[0]]["direccion"]).normalized()
    for cid, o in comprados.items():
        be.pose(o, be.matriz(por_cid[cid]["colocacion"]))
        o.hide_render = not (cid in puestos or cid in nuevos)
        o.data.materials[0] = resalte if cid in nuevos else metal
    flechas = []
    for cid in nuevos:
        o = comprados[cid]
        o.location = o.location + d * SEPARACION_COMPRADO
        centro = Vector(por_cid[cid]["centro"]) + d * SEPARACION_COMPRADO
        flechas += flecha(raiz, centro + d * 2, -d, SEPARACION_COMPRADO * 0.8, mat_flecha, 0.5)
    bpy.context.view_layer.update()
    anfitriones = [objetos[a] for a in paso["anfitriones"]]
    lo, hi = caja(anfitriones + [comprados[c] for c in nuevos])
    margen = Vector((12, 12, 12))
    # desde fuera, en diagonal, algo elevada para ver por encima de los muros;
    # si una pared tapa los elementos (p. ej. el torno, dentro de la nave), otra vista
    azimut = math.degrees(math.atan2(d.y, d.x)) + 30
    centros = [Vector(por_cid[c]["centro"]) + d * SEPARACION_COMPRADO for c in nuevos]
    permitidos = {o.name for o in anfitriones} | {comprados[c].name for c in nuevos} | \
        {f.name for f in flechas}
    azimut, elevacion = vista_libre(lo - margen, hi + margen, azimut, centros, permitidos)
    encuadrar(cam, objetivo, lo - margen, hi + margen, azimut, elevacion)
    esc.render.filepath = os.path.join(salida_dir, f"paso_{paso['numero']:03d}.png")
    bpy.ops.render.render(write_still=True)
    for f in flechas:
        bpy.data.objects.remove(f, do_unlink=True)
    for cid in nuevos:
        be.pose(comprados[cid], be.matriz(por_cid[cid]["colocacion"]))


def main():
    preview = "--preview" in args()
    man = comun.leer_manifiesto()
    salida_dir = os.path.join(comun.DIR_TMP, "pasos")
    os.makedirs(salida_dir, exist_ok=True)
    for f in os.listdir(salida_dir):
        os.remove(os.path.join(salida_dir, f))

    be.limpiar_escena()
    raiz = be.raiz_mm()
    grabado = be.atlas_grabado(man)
    madera = be.mat_madera("Madera", be.COLOR_MADERA, grabado=grabado, pintura=True)
    resalte = be.mat_madera("Resalte", be.COLOR_RESALTE, rugosidad=0.5, grabado=grabado)
    mat_flecha = be.mat_emision("Flecha", (0.9, 0.2, 0.05, 1), fuerza=2.0)
    metal = be.mat_metal("Metal")
    objetos = be.cargar_piezas(man, raiz, madera)
    comprados = be.cargar_piezas(man, raiz, metal, "comprados")
    be.mundo_y_luces()
    be.suelo(raiz, man["castillo"]["bbox"][2] - 0.01)
    cam, objetivo = be.camara()
    if preview:
        be.configurar_render(640, 480, 8)
    else:
        be.configurar_render(1400, 1050, 32)
    esc = bpy.context.scene
    bpy.context.view_layer.update()

    lo, hi = caja(list(objetos.values()) + list(comprados.values()))   # el lazo del belén asoma
    encuadrar(cam, objetivo, lo, hi, -62, 26)
    for o in comprados.values():
        o.hide_render = False
    esc.render.filepath = os.path.join(salida_dir, "portada.png")
    bpy.ops.render.render(write_still=True)

    por_id = {p["id"]: p for p in man["piezas"]}
    mont = man["montaje"]
    movs = mont["movimientos"]
    por_cid = {c["id"]: c for c in man.get("comprados", [])}
    presentes = {}
    puestos = set()   # comprados ya colocados
    pr = comun.Progreso("Renders de los pasos", len(mont["pasos"]))
    for paso in mont["pasos"]:
        ctx = presentes.setdefault(paso["contexto"], [])
        if paso["tipo"] == "comprado":
            render_comprado(paso, ctx, objetos, comprados, por_id, por_cid, puestos,
                            madera, resalte, metal, mat_flecha, raiz, cam, objetivo, esc, salida_dir)
            puestos.update(paso["comprados"])
            pr(1, f"paso {paso['numero']}")
            continue
        moviles = [pid for i in paso["movimientos"] for pid in movs[i]["ids"]]
        visibles = set(ctx) | set(moviles)
        for pid, o in objetos.items():
            o.hide_render = pid not in visibles
            o.data.materials[0] = resalte if pid in moviles else madera
            be.pose(o, be.matriz(por_id[pid]["colocacion"]))
        for cid, o in comprados.items():
            o.hide_render = cid not in puestos or not set(por_cid[cid]["anfitriones"]) <= visibles
            o.data.materials[0] = metal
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
        pr(1, f"paso {paso['numero']}")
    pr.fin()


main()
