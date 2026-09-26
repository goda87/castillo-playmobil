"""Construcción de la escena de Blender a partir de out/manifest.json.

Lo usan render_pasos.py (imágenes del PDF) y animacion.py. Se ejecuta
dentro de Blender (su Python no tiene FreeCAD): solo lee el manifiesto,
las mallas out/piezas/<id>.stl y los SVG.

Unidades: todos los objetos cuelgan de un vacío `Castillo_mm` con escala
0.001, así que sus coordenadas locales están en mm, igual que el modelo.
"""

import math
import os
import sys

import bpy
from mathutils import Matrix, Quaternion, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comun  # noqa: E402

COLOR_MADERA = (0.11, 0.072, 0.045, 1)     # madera teñida oscura (referencias/)
COLOR_TABLERO = (0.72, 0.56, 0.38, 1)      # contrachapado sin teñir
COLOR_RESALTE = (0.85, 0.32, 0.04, 1)      # piezas nuevas en cada paso
COLOR_FONDO = (0.93, 0.93, 0.92, 1)
COLOR_METAL = (0.55, 0.55, 0.57, 1)        # imanes, bisagras y otros comprados


def limpiar_escena():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def raiz_mm():
    raiz = bpy.data.objects.new("Castillo_mm", None)
    raiz.scale = (0.001, 0.001, 0.001)
    bpy.context.scene.collection.objects.link(raiz)
    return raiz


def mat_madera(nombre, color, rugosidad=0.65, alfa=False):
    """Material con un nodo Value `Alfa` (animable) para fundidos."""
    m = bpy.data.materials.new(nombre)
    nt = m.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = color
    bsdf.inputs["Roughness"].default_value = rugosidad
    # variación suave de tono (no es geometría)
    ruido = nt.nodes.new("ShaderNodeTexNoise")
    ruido.inputs["Scale"].default_value = 0.015
    ruido.inputs["Detail"].default_value = 3.0
    coords = nt.nodes.new("ShaderNodeTexCoord")
    nt.links.new(coords.outputs["Object"], ruido.inputs["Vector"])
    atenua = nt.nodes.new("ShaderNodeMath")
    atenua.operation = "MULTIPLY"
    atenua.inputs[1].default_value = 0.35
    nt.links.new(ruido.outputs["Fac"], atenua.inputs[0])
    mezcla = nt.nodes.new("ShaderNodeMix")
    mezcla.data_type = "RGBA"
    mezcla.inputs["A"].default_value = color
    mezcla.inputs["B"].default_value = tuple(c * 0.55 for c in color[:3]) + (1,)
    nt.links.new(atenua.outputs[0], mezcla.inputs["Factor"])
    nt.links.new(mezcla.outputs["Result"], bsdf.inputs["Base Color"])
    if alfa:
        valor = nt.nodes.new("ShaderNodeValue")
        valor.name = valor.label = "Alfa"
        valor.outputs[0].default_value = 1.0
        nt.links.new(valor.outputs[0], bsdf.inputs["Alpha"])
        m.surface_render_method = "DITHERED"
    return m


def mat_metal(nombre, color=COLOR_METAL):
    m = bpy.data.materials.new(nombre)
    bsdf = m.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = color
    bsdf.inputs["Metallic"].default_value = 0.9
    bsdf.inputs["Roughness"].default_value = 0.35
    return m


def mat_emision(nombre, color, fuerza=1.0, alfa=False):
    m = bpy.data.materials.new(nombre)
    nt = m.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    salida = nt.nodes.new("ShaderNodeOutputMaterial")
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = color
    em.inputs["Strength"].default_value = fuerza
    if alfa:
        tr = nt.nodes.new("ShaderNodeBsdfTransparent")
        mix = nt.nodes.new("ShaderNodeMixShader")
        valor = nt.nodes.new("ShaderNodeValue")
        valor.name = valor.label = "Alfa"
        valor.outputs[0].default_value = 1.0
        nt.links.new(valor.outputs[0], mix.inputs["Fac"])
        nt.links.new(tr.outputs[0], mix.inputs[1])
        nt.links.new(em.outputs[0], mix.inputs[2])
        nt.links.new(mix.outputs[0], salida.inputs["Surface"])
        m.surface_render_method = "DITHERED"
    else:
        nt.links.new(em.outputs[0], salida.inputs["Surface"])
    return m


def nodo_alfa(material):
    return material.node_tree.nodes["Alfa"].outputs[0]


def animar_alfa(material, fotograma, valor):
    s = nodo_alfa(material)
    s.default_value = valor
    s.keyframe_insert("default_value", frame=fotograma)


def matriz(lst):
    return Matrix([list(f) for f in lst])


def pose(obj, mat):
    """Coloca un objeto (hijo de la raíz mm) con una matriz rígida 4x4."""
    loc, rot, _ = mat.decompose()
    obj.rotation_mode = "QUATERNION"
    obj.location = loc
    obj.rotation_quaternion = rot


def clave_pose(obj, mat, fotograma, anterior=None):
    loc, rot, _ = mat.decompose()
    if anterior is not None and anterior.dot(rot) < 0:
        rot = Quaternion([-c for c in rot])  # camino corto entre claves
    obj.rotation_mode = "QUATERNION"
    obj.location = loc
    obj.rotation_quaternion = rot
    obj.keyframe_insert("location", frame=fotograma)
    obj.keyframe_insert("rotation_quaternion", frame=fotograma)
    return rot


def cargar_piezas(man, raiz, material, clave="piezas"):
    """Una malla por pieza del manifiesto (o por elemento comprado, clave="comprados")."""
    objetos = {}
    for p in man.get(clave, []):
        bpy.ops.wm.stl_import(filepath=os.path.join(comun.DIR_PIEZAS, p["id"] + ".stl"))
        o = bpy.context.selected_objects[0]
        o.name = p["id"]
        o.parent = raiz
        o.data.materials.clear()
        o.data.materials.append(material)
        for poly in o.data.polygons:
            poly.use_smooth = False
        pose(o, matriz(p["colocacion"]))
        objetos[p["id"]] = o
    return objetos


def mundo_y_luces():
    esc = bpy.context.scene
    if esc.world is None:
        esc.world = bpy.data.worlds.new("Mundo")
    fondo = esc.world.node_tree.nodes.get("Background")
    fondo.inputs["Color"].default_value = COLOR_FONDO
    fondo.inputs["Strength"].default_value = 0.6
    sol = bpy.data.lights.new("Sol", "SUN")
    sol.energy = 2.2
    sol.angle = math.radians(8)
    o = bpy.data.objects.new("Sol", sol)
    o.rotation_euler = (math.radians(50), math.radians(10), math.radians(35))
    esc.collection.objects.link(o)
    relleno = bpy.data.lights.new("Relleno", "SUN")
    relleno.energy = 0.8
    o = bpy.data.objects.new("Relleno", relleno)
    o.rotation_euler = (math.radians(60), 0, math.radians(-140))
    esc.collection.objects.link(o)


def suelo(raiz, z, tam=20000):
    malla = bpy.data.meshes.new("Suelo")
    h = tam / 2
    malla.from_pydata([(-h, -h, z), (h, -h, z), (h, h, z), (-h, h, z)], [], [(0, 1, 2, 3)])
    o = bpy.data.objects.new("Suelo", malla)
    o.parent = raiz
    m = bpy.data.materials.new("Suelo")
    m.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.8, 0.79, 0.77, 1)
    m.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.9
    malla.materials.append(m)
    bpy.context.scene.collection.objects.link(o)
    return o


def camara(nombre="Camara", lente=50):
    cam = bpy.data.cameras.new(nombre)
    cam.lens = lente
    cam.clip_start = 0.1   # m; más pequeño resta precisión al z-buffer
    cam.clip_end = 100
    o = bpy.data.objects.new(nombre, cam)
    bpy.context.scene.collection.objects.link(o)
    bpy.context.scene.camera = o
    objetivo = bpy.data.objects.new(nombre + "_objetivo", None)
    bpy.context.scene.collection.objects.link(objetivo)
    c = o.constraints.new("TRACK_TO")
    c.target = objetivo
    c.track_axis = "TRACK_NEGATIVE_Z"
    c.up_axis = "UP_Y"
    return o, objetivo


def mm(v):
    """Punto en mm (espacio del castillo) → coordenadas del mundo (m)."""
    return Vector(v) * 0.001


def encuadre_castillo(man, azimut_grados, elevacion_grados=28, margen=1.25, lente=50):
    """Posición de cámara que encuadra el castillo desde un azimut dado."""
    bb = man["castillo"]["bbox"]
    c = Vector(man["castillo"]["centro"])
    radio = 0.5 * math.dist(bb[:3], bb[3:]) * margen
    fov = 2 * math.atan(18 / lente)
    dist = radio / math.sin(fov / 2)
    az, el = math.radians(azimut_grados), math.radians(elevacion_grados)
    pos = c + Vector((math.cos(el) * math.cos(az), math.cos(el) * math.sin(az), math.sin(el))) * dist
    return mm(pos), mm(c)


def configurar_render(ancho, alto, muestras=32):
    esc = bpy.context.scene
    esc.render.engine = "BLENDER_EEVEE"
    esc.render.resolution_x = ancho
    esc.render.resolution_y = alto
    esc.render.resolution_percentage = 100
    esc.render.film_transparent = False
    esc.render.image_settings.file_format = "PNG"
    try:
        esc.eevee.taa_render_samples = muestras
    except AttributeError:
        pass
    esc.view_settings.view_transform = "Standard"
