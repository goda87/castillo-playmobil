"""Render ilustrativo del castillo terminado y decorado (Blender + Cycles).

No es un paso del build: es una imagen «de catálogo» para ver cómo podría
quedar el castillo montado, teñido, con la sillería grabada y decorado con
banderas, antorchas, luz cálida en las ventanas, el puente levadizo y
figuras de estilo Playmobil. La geometría del castillo es la real
(out/piezas + manifiesto); los adornos son orientativos y se colocan a
partir de las medidas del manifiesto.

Uso: blender -b -P scripts/render_decorado.py -- [--preview] [--vista N]
Salida: out/render/castillo_decorado[_N].png
"""

import math
import os
import random
import sys

import bpy
from mathutils import Quaternion, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import blender_escena as be  # noqa: E402
import comun  # noqa: E402

DIR_RENDER = os.path.join(comun.OUT, "render")
ACCESORIOS = ("Banco", "Mesa", "Silla", "Abrevadero")

# vistas: (azimut, elevación, lente, objetivo en mm, distancia en mm)
VISTAS = [
    (-62, 16, 45, (200, 250, 190), 1750),
    (-118, 22, 40, (90, 260, 190), 1900),
]


def args():
    return sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []


# ---------------------------------------------------------------- materiales

def mat_simple(nombre, color, rugosidad=0.5, metal=0.0, emision=None, fuerza=0.0):
    m = bpy.data.materials.new(nombre)
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = color
    b.inputs["Roughness"].default_value = rugosidad
    b.inputs["Metallic"].default_value = metal
    if emision:
        b.inputs["Emission Color"].default_value = emision
        b.inputs["Emission Strength"].default_value = fuerza
    return m


def mat_sillería():
    """Madera teñida oscura con sillería grabada (hiladas con llagas alternas).

    Coordenadas de mundo en mm, proyectadas según la normal: la trama
    queda horizontal en todas las caras verticales, sea cual sea el marco
    local de cada pieza.
    """
    m = bpy.data.materials.new("Silleria")
    nt = m.node_tree
    n, ln = nt.nodes, nt.links
    bsdf = n["Principled BSDF"]
    geo = n.new("ShaderNodeNewGeometry")
    esc = n.new("ShaderNodeVectorMath")
    esc.operation = "SCALE"
    esc.inputs["Scale"].default_value = 1000.0
    ln.new(geo.outputs["Position"], esc.inputs[0])
    pos = n.new("ShaderNodeSeparateXYZ")
    ln.new(esc.outputs[0], pos.inputs[0])
    nor = n.new("ShaderNodeSeparateXYZ")
    ln.new(geo.outputs["Normal"], nor.inputs[0])
    ax, ay = n.new("ShaderNodeMath"), n.new("ShaderNodeMath")
    ax.operation = ay.operation = "ABSOLUTE"
    ln.new(nor.outputs["X"], ax.inputs[0])
    ln.new(nor.outputs["Y"], ay.inputs[0])
    cara_x = n.new("ShaderNodeMath")
    cara_x.operation = "GREATER_THAN"
    ln.new(ax.outputs[0], cara_x.inputs[0])
    ln.new(ay.outputs[0], cara_x.inputs[1])
    u = n.new("ShaderNodeMix")
    u.data_type = "FLOAT"
    ln.new(cara_x.outputs[0], u.inputs["Factor"])
    ln.new(pos.outputs["X"], u.inputs["A"])
    ln.new(pos.outputs["Y"], u.inputs["B"])
    uv = n.new("ShaderNodeCombineXYZ")
    ln.new(u.outputs["Result"], uv.inputs["X"])
    ln.new(pos.outputs["Z"], uv.inputs["Y"])

    ladrillo = n.new("ShaderNodeTexBrick")
    ladrillo.offset = 0.5
    ladrillo.squash = 1.0
    ladrillo.inputs["Scale"].default_value = 1.0
    ladrillo.inputs["Brick Width"].default_value = 21.0
    ladrillo.inputs["Row Height"].default_value = 10.5
    ladrillo.inputs["Mortar Size"].default_value = 0.9
    ladrillo.inputs["Mortar Smooth"].default_value = 0.35
    ladrillo.inputs["Bias"].default_value = 0.0
    ladrillo.inputs["Color1"].default_value = (0.055, 0.038, 0.026, 1)
    ladrillo.inputs["Color2"].default_value = (0.095, 0.072, 0.052, 1)
    ladrillo.inputs["Mortar"].default_value = (0.012, 0.008, 0.006, 1)
    ln.new(uv.outputs[0], ladrillo.inputs["Vector"])

    # veta de la madera sobre cada sillar
    veta = n.new("ShaderNodeTexWave")
    veta.inputs["Scale"].default_value = 0.02
    veta.inputs["Distortion"].default_value = 6.0
    veta.inputs["Detail"].default_value = 4.0
    ln.new(esc.outputs[0], veta.inputs["Vector"])
    oscurece = n.new("ShaderNodeMix")
    oscurece.data_type = "RGBA"
    oscurece.blend_type = "MULTIPLY"
    oscurece.inputs["Factor"].default_value = 0.35
    ln.new(ladrillo.outputs["Color"], oscurece.inputs["A"])
    ln.new(veta.outputs["Color"], oscurece.inputs["B"])
    ln.new(oscurece.outputs["Result"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.72

    # la junta está hundida (grabado): relieve a partir de la máscara
    inv = n.new("ShaderNodeMath")
    inv.operation = "SUBTRACT"
    inv.inputs[0].default_value = 1.0
    ln.new(ladrillo.outputs["Fac"], inv.inputs[1])
    relieve = n.new("ShaderNodeBump")
    relieve.inputs["Strength"].default_value = 0.6
    relieve.inputs["Distance"].default_value = 0.0006
    ln.new(inv.outputs[0], relieve.inputs["Height"])
    ln.new(relieve.outputs["Normal"], bsdf.inputs["Normal"])
    return m


def mat_tablero():
    """Tablero de taller (contrachapado claro con veta)."""
    m = mat_simple("Mesa_taller", (0.62, 0.48, 0.32, 1), 0.85)
    nt = m.node_tree
    veta = nt.nodes.new("ShaderNodeTexWave")
    veta.wave_type = "BANDS"
    veta.inputs["Scale"].default_value = 3.0
    veta.inputs["Distortion"].default_value = 8.0
    veta.inputs["Detail"].default_value = 3.0
    rampa = nt.nodes.new("ShaderNodeValToRGB")
    rampa.color_ramp.elements[0].color = (0.30, 0.22, 0.14, 1)
    rampa.color_ramp.elements[1].color = (0.42, 0.32, 0.21, 1)
    nt.links.new(veta.outputs["Fac"], rampa.inputs["Fac"])
    nt.links.new(rampa.outputs["Color"], nt.nodes["Principled BSDF"].inputs["Base Color"])
    return m


# ------------------------------------------------------------------ utilidad

def enlazar(o, raiz, material=None):
    o.parent = raiz
    if material is not None:
        o.data.materials.clear()
        o.data.materials.append(material)
    return o


def cubo(raiz, centro, tam, material, nombre="Cubo"):
    bpy.ops.mesh.primitive_cube_add(size=1, location=centro)
    o = bpy.context.object
    o.scale = tam
    o.name = nombre
    return enlazar(o, raiz, material)


def cilindro(raiz, a, b, radio, material, vertices=24, nombre="Cilindro"):
    a, b = Vector(a), Vector(b)
    d = b - a
    bpy.ops.mesh.primitive_cylinder_add(radius=radio, depth=d.length, vertices=vertices,
                                        location=(a + b) / 2)
    o = bpy.context.object
    o.rotation_mode = "QUATERNION"
    o.rotation_quaternion = d.normalized().to_track_quat("Z", "Y")
    o.name = nombre
    return enlazar(o, raiz, material)


def esfera(raiz, centro, radio, material, escala=(1, 1, 1), nombre="Esfera"):
    bpy.ops.mesh.primitive_uv_sphere_add(radius=radio, location=centro, segments=32, ring_count=16)
    o = bpy.context.object
    o.scale = escala
    o.name = nombre
    bpy.ops.object.shade_smooth()
    return enlazar(o, raiz, material)


def luz_punto(nombre, pos_mm, potencia, color, radio_mm=5):
    luz = bpy.data.lights.new(nombre, "POINT")
    luz.energy = potencia
    luz.color = color
    luz.shadow_soft_size = radio_mm * 0.001
    o = bpy.data.objects.new(nombre, luz)
    o.location = be.mm(pos_mm)
    bpy.context.scene.collection.objects.link(o)
    return o


def rayo(origen_mm, direccion, excluir=()):
    """Primer impacto (en mm) desde un punto en mm, o None."""
    dg = bpy.context.evaluated_depsgraph_get()
    o = be.mm(origen_mm)
    while True:
        ok, pos, _, _, obj, _ = bpy.context.scene.ray_cast(dg, o, Vector(direccion).normalized())
        if not ok:
            return None
        if obj.name not in excluir:
            return pos * 1000
        o = pos + Vector(direccion).normalized() * 1e-5


def pared_libre(x, y_cara, ancho, alto, z_min, z_max):
    """Z superior más alta de un rectángulo de pared frontal (normal -Y) sin huecos."""
    for z in range(int(z_max), int(z_min), -5):
        if all((h := rayo((x + dx * ancho / 2, y_cara - 40, z - dz * alto), (0, 1, 0)))
               is not None and h.y < y_cara + 6
               for dx in (-1, 0, 1) for dz in (0, 0.5, 1)):
            return z
    return None


# ------------------------------------------------------------------ adornos

def bandera(raiz, base_mm, alto_mastil, color, color2, fase=0.0, lado=1):
    x, y, z = base_mm
    madera = bpy.data.materials.get("Mastil") or mat_simple("Mastil", (0.08, 0.05, 0.03, 1), 0.6)
    cilindro(raiz, (x, y, z), (x, y, z + alto_mastil), 1.6, madera, 16, "Mastil")
    esfera(raiz, (x, y, z + alto_mastil + 2), 3, bpy.data.materials["Dorado"], nombre="Pomo")
    # tela ondulada (dos colores en bandas diagonales)
    ancho, alto, nx, nz = 70.0, 44.0, 28, 12
    verts, caras, mats = [], [], []
    for j in range(nz + 1):
        for i in range(nx + 1):
            u, v = i / nx, j / nz
            ondula = 6 * u * math.sin(u * 7.5 + fase) + 1.5 * math.sin(v * 3 + fase)
            caida = -5 * u * u
            verts.append((x + lado * (1.5 + u * ancho), y + ondula, z + alto_mastil - 4 - alto + v * alto + caida))
    for j in range(nz):
        for i in range(nx):
            k = j * (nx + 1) + i
            caras.append((k, k + 1, k + nx + 2, k + nx + 1))
            mats.append(0 if (j * 2 // nz + (i * 3 // nx)) % 2 == 0 else 1)
    malla = bpy.data.meshes.new("Bandera")
    malla.from_pydata(verts, [], caras)
    for p, mi in zip(malla.polygons, mats):
        p.material_index = mi
        p.use_smooth = True
    malla.materials.append(color)
    malla.materials.append(color2)
    o = bpy.data.objects.new("Bandera", malla)
    bpy.context.scene.collection.objects.link(o)
    o.parent = raiz
    mod = o.modifiers.new("Grosor", "SOLIDIFY")
    mod.thickness = 0.6


def estandarte(raiz, x, y, z, ancho, alto, color, emblema, hacia=-1):
    """Colgadura vertical terminada en pico, sobre una pared de normal ±Y."""
    verts = [(x - ancho / 2, y, z), (x + ancho / 2, y, z),
             (x + ancho / 2, y, z - alto), (x, y, z - alto - ancho * 0.45), (x - ancho / 2, y, z - alto)]
    malla = bpy.data.meshes.new("Estandarte")
    malla.from_pydata(verts, [], [(0, 1, 2, 3, 4)])
    malla.materials.append(color)
    o = bpy.data.objects.new("Estandarte", malla)
    bpy.context.scene.collection.objects.link(o)
    o.parent = raiz
    o.modifiers.new("Grosor", "SOLIDIFY").thickness = 0.8
    cilindro(raiz, (x - ancho / 2 - 3, y + hacia * 1.5, z), (x + ancho / 2 + 3, y + hacia * 1.5, z),
             1.3, bpy.data.materials["Dorado"], 12, "Varilla")
    # emblema: cruz dorada
    cubo(raiz, (x, y + hacia * 0.9, z - alto * 0.45), (ancho * 0.16, 0.6, alto * 0.55), emblema, "Emblema")
    cubo(raiz, (x, y + hacia * 0.9, z - alto * 0.33), (ancho * 0.55, 0.6, ancho * 0.16), emblema, "Emblema")


def antorcha(raiz, x, y, z, hacia=-1):
    hierro = bpy.data.materials["Hierro"]
    cubo(raiz, (x, y + hacia * 3, z), (8, 6, 4), hierro, "Soporte")
    cilindro(raiz, (x, y + hacia * 8, z - 12), (x, y + hacia * 8, z + 10), 2.2,
             bpy.data.materials["Mastil"], 12, "Antorcha")
    esfera(raiz, (x, y + hacia * 8, z + 15), 4.5, bpy.data.materials["Llama"], (1, 1, 1.7), "Llama")
    luz_punto("Luz_antorcha", (x, y + hacia * 14, z + 16), 0.9, (1.0, 0.55, 0.2), 4)


def cadena(raiz, a, b, material, eslabon=6.0):
    a, b = Vector(a), Vector(b)
    d = b - a
    n = max(2, int(d.length / (eslabon * 0.8)))
    rot = d.normalized().to_track_quat("Z", "Y")
    for i in range(n):
        bpy.ops.mesh.primitive_torus_add(major_radius=eslabon / 2, minor_radius=0.7,
                                         major_segments=12, minor_segments=6,
                                         location=a + d * ((i + 0.5) / n))
        o = bpy.context.object
        o.rotation_mode = "QUATERNION"
        # eslabón a lo largo de la cadena, alternando 90° entre eslabones
        o.rotation_quaternion = rot @ Quaternion((0, 0, 1), (i % 2) * math.pi / 2) \
            @ Quaternion((1, 0, 0), math.pi / 2)
        o.scale = (1, 1.6, 1)
        enlazar(o, raiz, material)


def barril(raiz, x, y, z, madera, hierro):
    bpy.ops.mesh.primitive_cylinder_add(radius=11, depth=28, vertices=32, location=(x, y, z + 14))
    bpy.ops.object.shade_smooth()
    enlazar(bpy.context.object, raiz, madera).name = "Barril"
    for dz in (5, 23):
        bpy.ops.mesh.primitive_torus_add(major_radius=11.3, minor_radius=0.8, location=(x, y, z + dz))
        enlazar(bpy.context.object, raiz, hierro)


def paja(raiz, x, y, z, material):
    cubo(raiz, (x, y, z + 9), (34, 20, 18), material, "Paja")


# ------------------------------------------------------------------ figuras

def figura(raiz, pos, giro_grados, torso, piernas, casco=None, pelo=None,
           lanza=False, escudo=None, capa=None, brazo_arriba=False):
    """Figura de estilo Playmobil (≈ 75 mm), pies en `pos`, mirando a -Y girada."""
    piel = bpy.data.materials["Piel"]
    negro = bpy.data.materials["Negro"]
    partes = []
    # piernas y cadera
    for s in (-1, 1):
        partes.append(cubo(raiz, (s * 5.2, 0, 13.5), (9.6, 11, 27), piernas))
        partes.append(cubo(raiz, (s * 5.2, -1.5, 1.8), (9.6, 14, 3.6), negro))
    partes.append(cubo(raiz, (0, 0, 29), (21, 11.5, 5), piernas))
    # torso (trapecio)
    bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, 42))
    t = bpy.context.object
    t.scale = (22, 12, 22)
    bpy.ops.object.transform_apply(scale=True)
    for v in t.data.vertices:
        if v.co.z > 0:
            v.co.x *= 0.82
            v.co.y *= 0.9
    partes.append(enlazar(t, raiz, torso))
    if capa is not None:
        partes.append(cubo(raiz, (0, 7.5, 30), (24, 1.2, 40), capa))
    # brazos y manos
    for s in (-1, 1):
        arriba = brazo_arriba and s == 1
        hombro = Vector((s * 11.5, 0, 50))
        mano = hombro + (Vector((s * 3, -6, 14)) if arriba else Vector((s * 4, -7, -17)))
        partes.append(cilindro(raiz, hombro, mano, 4.2, torso, 16))
        partes.append(esfera(raiz, mano, 3.6, piel))
    # cuello y cabeza
    partes.append(cilindro(raiz, (0, 0, 53), (0, 0, 56), 4, piel, 16))
    partes.append(esfera(raiz, (0, 0, 65), 10, piel, (1, 1, 1.08)))
    for s in (-1, 1):
        partes.append(esfera(raiz, (s * 3.5, -9.3, 66.5), 1.1, negro))
    bpy.ops.mesh.primitive_torus_add(major_radius=3.2, minor_radius=0.5, location=(0, -9.2, 62.5))
    sonrisa = bpy.context.object
    sonrisa.rotation_euler = (math.radians(90), 0, 0)
    sonrisa.scale = (1, 0.6, 1)
    partes.append(enlazar(sonrisa, raiz, negro))
    if pelo is not None:
        partes.append(esfera(raiz, (0, 1.2, 67.5), 10.8, pelo, (1.0, 1.0, 0.95)))
    if casco is not None:
        partes.append(esfera(raiz, (0, 0.5, 68), 11.2, casco, (1, 1, 0.9)))
        partes.append(cubo(raiz, (0, -10.2, 67), (3, 3, 12), casco))
        partes.append(cilindro(raiz, (0, 0, 77), (0, 3, 86), 2.5, bpy.data.materials["Pluma"], 12))
    if lanza:
        partes.append(cilindro(raiz, (13.5, -9, -5 + 2), (13.5, -9, 110), 1.3,
                               bpy.data.materials["Mastil"], 12))
        bpy.ops.mesh.primitive_cone_add(radius1=3.2, depth=11, location=(13.5, -9, 115))
        partes.append(enlazar(bpy.context.object, raiz, bpy.data.materials["Hierro"]))
    if escudo is not None:
        bpy.ops.mesh.primitive_cylinder_add(radius=12, depth=2, vertices=32, location=(-17, -6, 38))
        e = bpy.context.object
        e.rotation_euler = (0, math.radians(90), math.radians(-25))
        e.scale = (1.25, 1, 1)
        partes.append(enlazar(e, raiz, escudo))
    # unir y colocar
    bpy.ops.object.select_all(action="DESELECT")
    for p in partes:
        p.select_set(True)
    bpy.context.view_layer.objects.active = partes[0]
    bpy.ops.object.join()
    f = bpy.context.object
    f.name = "Figura"
    f.rotation_euler = (0, 0, math.radians(giro_grados))
    f.location = pos
    return f


# ------------------------------------------------------------------ escena

def main():
    a = args()
    preview = "--preview" in a
    vista = int(a[a.index("--vista") + 1]) if "--vista" in a else 0
    random.seed(7)

    be.limpiar_escena()
    man = comun.leer_json(comun.MANIFIESTO)
    raiz = be.raiz_mm()

    silleria = mat_sillería()
    madera = be.mat_madera("Madera", be.COLOR_MADERA)
    objs = be.cargar_piezas(man, raiz, silleria)
    for p in man["piezas"]:
        if any(k in p["nombre"] for k in ACCESORIOS):
            objs[p["id"]].data.materials[0] = madera
    for o in objs.values():
        o.data.polygons.foreach_set("use_smooth", [False] * len(o.data.polygons))
    bpy.context.view_layer.update()

    # materiales de adorno
    mat_simple("Dorado", (0.85, 0.62, 0.18, 1), 0.3, 1.0)
    mat_simple("Hierro", (0.22, 0.22, 0.23, 1), 0.45, 1.0)
    mat_simple("Mastil", (0.10, 0.06, 0.035, 1), 0.6)
    mat_simple("Llama", (1, 0.5, 0.1, 1), 0.5, emision=(1.0, 0.45, 0.08, 1), fuerza=5)
    mat_simple("Piel", (0.95, 0.72, 0.52, 1), 0.35)
    mat_simple("Negro", (0.02, 0.02, 0.02, 1), 0.4)
    mat_simple("Pluma", (0.75, 0.05, 0.05, 1), 0.6)
    rojo = mat_simple("Rojo", (0.55, 0.03, 0.03, 1), 0.45)
    azul = mat_simple("Azul", (0.03, 0.10, 0.45, 1), 0.45)
    amarillo = mat_simple("Amarillo", (0.85, 0.62, 0.08, 1), 0.45)
    verde = mat_simple("Verde", (0.05, 0.28, 0.08, 1), 0.5)
    blanco = mat_simple("Blanco", (0.85, 0.85, 0.82, 1), 0.5)
    plata = mat_simple("Plata", (0.75, 0.76, 0.78, 1), 0.25, 1.0)
    gris = mat_simple("Gris_puente", (0.24, 0.25, 0.27, 1), 0.6)   # impresión 3D
    marron = mat_simple("Marron", (0.20, 0.10, 0.04, 1), 0.55)
    pelo_rubio = mat_simple("Rubio", (0.75, 0.52, 0.18, 1), 0.4)
    pelo_negro = mat_simple("PeloNegro", (0.05, 0.03, 0.02, 1), 0.4)
    tela_paja = mat_simple("PajaMat", (0.78, 0.62, 0.25, 1), 0.9)
    madera_barril = mat_simple("Barrica", (0.30, 0.17, 0.08, 1), 0.6)

    # --- puerta principal: busca el hueco en la Fachada a ras de suelo
    xs = [x for x in range(90, 272, 2)
          if (lambda h: h is None or h.y > 60)(rayo((x, 25, 15), (0, 1, 0)))]
    if xs:
        x0, x1 = min(xs) - 1, max(xs) + 1
    else:
        x0, x1 = 160, 200
    xc, ancho = (x0 + x1) / 2, x1 - x0
    largo = 100.0
    # puente levadizo bajado (gris, impresión 3D), con tablas marcadas
    cubo(raiz, (xc, 50 - largo / 2, 2), (ancho + 6, largo, 4), gris, "PuenteLevadizo")
    for k in range(1, 8):
        cubo(raiz, (xc, 50 - largo * k / 8, 4.05), (ancho + 6, 0.8, 0.2),
             bpy.data.materials["Negro"], "Tabla")
    for s in (-1, 1):
        cubo(raiz, (xc + s * (ancho / 2 + 1), 50 - largo / 2, 5), (2.5, largo, 2), bpy.data.materials["Hierro"])
        cadena(raiz, (xc + s * (ancho / 2), 50 - largo + 4, 5), (xc + s * (ancho / 2 + 6), 49, 108),
               bpy.data.materials["Hierro"])

    # --- banderas en las torres altas y estandartes en el frente
    fases = [0.0, 1.3, 2.4, 0.7]
    for i, (x, y, z) in enumerate([(45, 45, 468), (45, 525, 468), (315, 45, 468), (315, 525, 358)]):
        bandera(raiz, (x, y, z), 95 if z > 400 else 80,
                rojo if i % 2 == 0 else azul, amarillo, fases[i], lado=1 if x < 200 else -1)
    for x, color in ((45, rojo), (315, azul)):
        z = pared_libre(x, 0, 34, 70 + 15, 150, 420)
        if z is not None:
            estandarte(raiz, x, -1.2, z, 34, 70, color, amarillo)

    # --- antorchas a los lados del portalón
    for x in (100, 260):
        antorcha(raiz, x, -0.5, 130)

    # --- luz cálida dentro de naves y torres (se ve por las ventanas)
    calida = (1.0, 0.62, 0.3)
    for pos, w in [((180, 275, 90), 6), ((180, 275, 280), 6), ((45, 45, 100), 2.5),
                   ((45, 45, 280), 2.5), ((45, 525, 100), 2.5), ((45, 525, 280), 2.5),
                   ((315, 45, 280), 2.5), ((315, 45, 410), 2.0), ((45, 45, 410), 2.0),
                   ((45, 525, 410), 2.0), ((315, 525, 100), 2.0), ((55, 275, 100), 3),
                   ((55, 275, 280), 3), ((315, 275, 280), 3), ((315, 275, 100), 3)]:
        luz_punto("Interior", pos, w, calida, 15)

    # --- figuras
    caballeros = [
        # pos, giro, torso, piernas, casco, pelo, lanza, escudo, capa, brazo
        ((45, 40, 468), -20, rojo, gris, plata, None, True, None, azul, False),
        ((320, 40, 468), 25, azul, gris, plata, None, False, rojo, None, True),
        ((140, 70, 358), -10, rojo, marron, plata, None, True, None, None, False),
        ((230, 90, 358), 15, verde, marron, None, pelo_rubio, False, None, rojo, True),
        ((393, 70, 208), 20, azul, marron, None, pelo_negro, False, None, None, True),
        ((xc + 36, -50, 0), -25, rojo, gris, plata, None, True, amarillo, None, False),
        ((xc - 60, -120, -8), 30, amarillo, azul, None, pelo_rubio, False, None, None, True),
        ((-120, 110, -8), -60, verde, marron, None, pelo_negro, False, None, None, False),
        ((315, 530, 358), 160, blanco, gris, plata, None, True, None, None, False),
    ]
    for pos, giro, t, p, c, pe, la, es, ca, br in caballeros:
        figura(raiz, pos, giro, t, p, c, pe, la, es, ca, br)

    # --- establo: barriles y paja junto a la valla
    for x, y in ((455, 90), (470, 118), (452, 150)):
        barril(raiz, x, y, -8, madera_barril, bpy.data.materials["Hierro"])
    paja(raiz, 460, 330, -8, tela_paja)
    paja(raiz, 462, 360, -8, tela_paja)

    # --- entorno: mesa de taller y fondo
    bpy.ops.mesh.primitive_plane_add(size=6000, location=(200, 300, -8.2))
    enlazar(bpy.context.object, raiz, mat_tablero())
    esc = bpy.context.scene
    esc.world = bpy.data.worlds.new("Mundo")
    fondo = esc.world.node_tree.nodes["Background"]
    fondo.inputs["Color"].default_value = (0.78, 0.80, 0.84, 1)
    fondo.inputs["Strength"].default_value = 0.25

    def luz_area(nombre, pos_mm, objetivo_mm, potencia, tam_mm, color=(1, 1, 1)):
        luz = bpy.data.lights.new(nombre, "AREA")
        luz.energy = potencia
        luz.size = tam_mm * 0.001
        luz.color = color
        o = bpy.data.objects.new(nombre, luz)
        esc.collection.objects.link(o)
        o.location = be.mm(pos_mm)
        d = be.mm(objetivo_mm) - o.location
        o.rotation_mode = "QUATERNION"
        o.rotation_quaternion = (-d).to_track_quat("Z", "Y")

    luz_area("Clave", (1400, -1400, 1500), (200, 280, 150), 110, 1200, (1.0, 0.95, 0.88))
    luz_area("Relleno", (-1500, -600, 900), (200, 280, 150), 35, 1500, (0.85, 0.9, 1.0))
    luz_area("Contra", (300, 2200, 1400), (200, 280, 300), 60, 900)

    # --- cámara con desenfoque suave, como fotografía de maqueta
    az, el, lente, obj, dist = VISTAS[vista]
    cam, objetivo = be.camara("Camara", lente)
    objetivo.location = be.mm(obj)
    a_, e_ = math.radians(az), math.radians(el)
    cam.location = be.mm(Vector(obj) + dist * Vector((math.cos(e_) * math.cos(a_),
                                                      math.cos(e_) * math.sin(a_), math.sin(e_))))
    cam.data.dof.use_dof = True
    cam.data.dof.focus_object = objetivo
    cam.data.dof.aperture_fstop = 5.6

    # --- Cycles en GPU
    esc.render.engine = "CYCLES"
    try:
        prefs = bpy.context.preferences.addons["cycles"].preferences
        for tipo in ("OPTIX", "CUDA"):
            try:
                prefs.compute_device_type = tipo
                prefs.get_devices()
                if any(d.type == tipo for d in prefs.devices):
                    break
            except TypeError:
                continue
        for d in prefs.devices:
            d.use = d.type != "CPU"
        esc.cycles.device = "GPU"
    except Exception as e:  # noqa: BLE001
        print("Sin GPU, se usa la CPU:", e)
    esc.cycles.samples = 64 if preview else 512
    esc.cycles.use_denoising = True
    esc.render.resolution_x, esc.render.resolution_y = (960, 540) if preview else (2560, 1440)
    esc.render.resolution_percentage = 100
    esc.view_settings.view_transform = "AgX"
    esc.view_settings.look = "AgX - Medium High Contrast"
    esc.render.image_settings.file_format = "PNG"

    os.makedirs(DIR_RENDER, exist_ok=True)
    sufijo = "" if vista == 0 else f"_{vista}"
    esc.render.filepath = os.path.join(DIR_RENDER, f"castillo_decorado{sufijo}.png")
    bpy.ops.render.render(write_still=True)
    print("Render:", esc.render.filepath, "puerta x", round(x0), round(x1))


if __name__ == "__main__":
    main()
