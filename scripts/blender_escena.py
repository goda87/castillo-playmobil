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

COLOR_MADERA = (0.75, 0.52, 0.27, 1)       # madera de pino, clara
COLOR_TABLERO = (0.72, 0.56, 0.38, 1)      # contrachapado sin teñir
COLOR_RESALTE = (0.8, 0.14, 0.02, 1)       # piezas nuevas en cada paso (naranja fuerte: contrasta con el pino)
COLOR_FONDO = (0.93, 0.93, 0.92, 1)
COLOR_METAL = (0.55, 0.55, 0.57, 1)        # imanes, bisagras y otros comprados
OSCURECER_GRABADO = 0.15                   # color de lo grabado (junta y dibujo) / madera: tostado
PROFUNDIDAD_GRABADO = 0.3                  # mm, solo visual (relieve del render)
UV_GRABADO = "Grabado"                     # capa UV de la cara grabada (atlas de grabado.py)
ATRIBUTO_PINTURA = "Pintura"               # color de las caras pintadas de cada malla
ATRIBUTO_PINTADO = "Pintado"               # 1 en las caras pintadas, 0 en las demás


def limpiar_escena():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def raiz_mm():
    raiz = bpy.data.objects.new("Castillo_mm", None)
    raiz.scale = (0.001, 0.001, 0.001)
    bpy.context.scene.collection.objects.link(raiz)
    return raiz


def atlas_grabado(man):
    """Textura con la sillería de todas las piezas (out/grabado/atlas.png), o None."""
    at = man.get("grabado", {}).get("atlas")
    ruta = at and os.path.join(comun.OUT, at["archivo"])
    if not ruta or not os.path.exists(ruta):
        return None
    im = bpy.data.images.load(ruta)
    im.colorspace_settings.name = "Non-Color"
    return im


def mat_madera(nombre, color, rugosidad=0.65, alfa=False, grabado=None, pintura=False):
    """Material con un nodo Value `Alfa` (animable) para fundidos.

    Con `grabado` (atlas_grabado), las caras con capa UV `Grabado` muestran
    la sillería: lo grabado más oscuro y hundido. Las demás caras (sin esa
    capa UV) leen el margen blanco del atlas.

    Con `pintura`, las caras con el atributo `Pintado` a 1 (cargar_piezas) salen
    del color del atributo `Pintura`: el cielo azul del belén. Se mezcla por
    `Pintado` (un float) y no por el alfa del color porque en una malla sin
    el atributo el nodo Attribute da alfa 1 y color negro; el float, 0.
    """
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
    if grabado is not None:
        uv = nt.nodes.new("ShaderNodeUVMap")
        uv.uv_map = UV_GRABADO
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.image = grabado
        tex.extension = "EXTEND"
        tex.interpolation = "Linear"
        nt.links.new(uv.outputs["UV"], tex.inputs["Vector"])
        hundido = nt.nodes.new("ShaderNodeMix")
        hundido.data_type = "RGBA"
        nt.links.new(tex.outputs["Color"], hundido.inputs["Factor"])
        nt.links.new(mezcla.outputs["Result"], hundido.inputs["B"])
        oscuro = nt.nodes.new("ShaderNodeMix")
        oscuro.data_type = "RGBA"
        oscuro.blend_type = "MULTIPLY"
        oscuro.inputs["Factor"].default_value = 1.0
        oscuro.inputs["B"].default_value = (OSCURECER_GRABADO,) * 3 + (1,)
        nt.links.new(mezcla.outputs["Result"], oscuro.inputs["A"])
        nt.links.new(oscuro.outputs["Result"], hundido.inputs["A"])
        nt.links.new(hundido.outputs["Result"], bsdf.inputs["Base Color"])
        relieve = nt.nodes.new("ShaderNodeBump")
        relieve.inputs["Strength"].default_value = 1.0
        relieve.inputs["Distance"].default_value = PROFUNDIDAD_GRABADO * 0.001  # mundo en m
        nt.links.new(tex.outputs["Color"], relieve.inputs["Height"])
        nt.links.new(relieve.outputs["Normal"], bsdf.inputs["Normal"])
    if pintura:
        madera = bsdf.inputs["Base Color"].links[0].from_socket
        attr = nt.nodes.new("ShaderNodeAttribute")
        attr.attribute_name = ATRIBUTO_PINTURA
        pintado = nt.nodes.new("ShaderNodeAttribute")
        pintado.attribute_name = ATRIBUTO_PINTADO
        pinta = nt.nodes.new("ShaderNodeMix")
        pinta.data_type = "RGBA"
        nt.links.new(pintado.outputs["Fac"], pinta.inputs["Factor"])
        nt.links.new(madera, pinta.inputs["A"])
        nt.links.new(attr.outputs["Color"], pinta.inputs["B"])
        nt.links.new(pinta.outputs["Result"], bsdf.inputs["Base Color"])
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
        if p.get("grabado_imagen", {}).get("atlas") and "atlas" in man.get("grabado", {}):
            uv_grabado(o.data, p["grabado_imagen"], man["grabado"]["atlas"], p.get("grabado_imagen_b"))
        if p.get("pintura"):
            pintar(o.data, p["pintura"], matriz(p["colocacion"]))
        pose(o, matriz(p["colocacion"]))
        objetos[p["id"]] = o
    return objetos


def color_lineal(hexa):
    """'#rrggbb' (sRGB) → (r, g, b) lineal, como los colores de los materiales."""
    srgb = [int(hexa.lstrip("#")[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return tuple(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in srgb)


def pintar(malla, pintura, colocacion):
    """Atributos `Pintura` (color) y `Pintado` (1 o 0): el color en la cara de
    fuera que mira hacia `pintura["normal"]` (global) o, si `pintura["entera"]`,
    en toda la pieza (lo lee mat_madera)."""
    entera = pintura.get("entera", False)
    n = colocacion.to_3x3().transposed() @ Vector(pintura["normal"])
    color = color_lineal(pintura["color"]) + (1.0,)
    lejos = max(v.co.dot(n) for v in malla.vertices)
    malla.color_attributes.new(ATRIBUTO_PINTURA, "FLOAT_COLOR", "CORNER")
    malla.attributes.new(ATRIBUTO_PINTADO, "FLOAT", "CORNER")
    # se buscan después de crear los dos: crear uno invalida las referencias a los demás
    attr, marca = malla.attributes[ATRIBUTO_PINTURA], malla.attributes[ATRIBUTO_PINTADO]
    for poly in malla.polygons:
        pintada = entera or (poly.normal.dot(n) > 0.99 and all(malla.vertices[i].co.dot(n) > lejos - 0.01
                                                               for i in poly.vertices))
        for li in poly.loop_indices:
            attr.data[li].color = color if pintada else (0.0, 0.0, 0.0, 1.0)
            marca.data[li].value = 1.0 if pintada else 0.0


def caras_grabadas(malla, abajo=False):
    """Índices de las caras de arriba (z local máxima; la cara grabada) o de abajo (cara B)."""
    if abajo:
        z_min = min(v.co.z for v in malla.vertices)
        return [poly.index for poly in malla.polygons
                if poly.normal.z < -0.99 and all(malla.vertices[i].co.z < z_min + 0.01
                                                 for i in poly.vertices)]
    z_max = max(v.co.z for v in malla.vertices)
    return [poly.index for poly in malla.polygons
            if poly.normal.z > 0.99 and all(malla.vertices[i].co.z > z_max - 0.01
                                            for i in poly.vertices)]


def uv_grabado(malla, gi, at, gi_b=None):
    """Capa UV `Grabado`: la cara grabada (y la de abajo, con `gi_b`) sobre su sitio del atlas.

    La imagen de la pieza va en coordenadas locales: x crece hacia la
    derecha desde origen[0] e y hacia abajo desde origen[1] (también la de
    la cara B, vista desde arriba). El resto de caras apunta al margen
    blanco del atlas.
    """
    ancho, alto = at["ancho"], at["alto"]
    capa = malla.uv_layers.new(name=UV_GRABADO)
    blanco = (1.5 / ancho, 1 - 1.5 / alto)
    for li in range(len(malla.loops)):
        capa.data[li].uv = blanco
    for g, abajo in ((gi, False), (gi_b, True)):
        if not g or not g.get("atlas"):
            continue
        x0, y1 = g["origen"]
        ax, ay, kx, ky = g["atlas"]
        for i in caras_grabadas(malla, abajo):
            for li in malla.polygons[i].loop_indices:
                co = malla.vertices[malla.loops[li].vertex_index].co
                capa.data[li].uv = ((ax + (co.x - x0) * kx) / ancho,
                                    1 - (ay + (y1 - co.y) * ky) / alto)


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
