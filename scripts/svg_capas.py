"""SVG de corte por capas, para Rhino (svg_capas/).

Los SVG de svg/ y svg_vectorial/ distinguen lo que hace el láser por el color (rojo corta,
azul marca los números, negro graba). En el taller importan los SVG en Rhino y separan cortes
y grabados por capas: esta versión lleva cada cosa en su capa (un grupo `<g>` de primer nivel
con `id` e `inkscape:label`, como las capas de Inkscape) y cada elemento lleva el color de su
capa escrito en él (no lo hereda del grupo: hay programas que no leen el estilo de los grupos):

  area      blanco  el contorno del tablero, de (0, 0) a (ancho, alto): sirve para alinear lo
                    que se corta con el cabezal de la máquina; no se corta ni se graba
  grabado   negro   la trama en vectores (un trazado relleno por pieza, como svg_vectorial) y
                    los números de pieza y rótulos (trazos), que en svg/ van en azul en su
                    capa `marcado`
  registro  verde   las marcas de alineación de la cara B (solo en las hojas que la tienen)
  corte     rojo    los cortes, en el orden de corte (interiores → compartidos → exteriores)

Mismos ficheros que svg/ (también la primera pasada, `_caraB`, que no lleva números) y la
misma geometría: solo cambian las capas y los colores.

Lo llama cortar.py después de grabado.capas_hojas: lee los SVG de svg/ (corte, marcado y
registro) y pone la trama con grabado.capa_svg_vectorial. Va aparte de grabado.py para que
cambiarlo no haga rehacer el grabado (ni los renders ni los vídeos) del despiece de cada
elemento: grabado.py está en su huella (despiece.PASOS).
"""

import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comun  # noqa: E402
import grabado  # noqa: E402

CARPETA = "svg_capas"
# capa → (etiqueta, estilo de sus elementos). La trama y los números van en la misma capa.
CAPAS = {
    "area": ("area (alinear, no cortar)", f'fill="none" stroke="{comun.COLOR_AREA}" stroke-width="0.1"'),
    "grabado": ("grabado", None),
    "registro": ("registro (alinear, no cortar)",
                 f'fill="none" stroke="{grabado.COLOR_REGISTRO}" stroke-width="0.2"'),
    "corte": ("corte", f'fill="none" stroke="{comun.COLOR_CORTE}" stroke-width="0.1"'),
}
ESTILO_TRAMA = f'data-tipo="trama" fill="{comun.COLOR_GRABADO}" stroke="none"'
ESTILO_NUMERO = f'fill="none" stroke="{comun.COLOR_GRABADO}" stroke-width="0.1"'
# capas de svg/ y a qué capa de aquí van
DE_SVG = {"grabado": None, "marcado": "grabado", "registro": "registro", "corte": "corte"}

_RE_CAPA = re.compile(r'<g id="(\w+)"[^>]*>\n(.*?)</g>\n', re.S)
_RE_ELEMENTO = re.compile(r"<(path|circle|line|rect)\b")


def capas_de(svg):
    """{id: contenido} de las capas (grupos de primer nivel) de un SVG de svg/."""
    return {m.group(1): m.group(2) for m in _RE_CAPA.finditer(svg)}


def con_estilo(contenido, estilo):
    """`contenido` (elementos SVG, uno por línea) con `estilo` escrito en cada elemento."""
    return _RE_ELEMENTO.sub(lambda m: f"<{m.group(1)} {estilo}", contenido)


def capa(ident, contenido):
    return (f'<g id="{ident}" inkscape:label="{CAPAS[ident][0]}" inkscape:groupmode="layer">\n'
            f"{contenido}</g>\n")


def svg_hoja(svg, trama, ancho, alto):
    """El SVG por capas de una hoja: `svg` es el de svg/ y `trama`, su capa `grabado` en
    vectores (grabado.capa_svg_vectorial)."""
    capas = capas_de(svg)
    otras = sorted(set(capas) - set(DE_SVG))
    if otras:
        raise SystemExit(f"svg_capas: capas que no sé dónde poner: {', '.join(otras)}")
    cabecera = svg[:svg.index("</title>\n") + len("</title>\n")]
    area = f'<path data-capa="area" d="M 0,0 L {ancho:g},0 L {ancho:g},{alto:g} L 0,{alto:g} Z"/>\n'
    trazados = "".join(linea + "\n" for linea in trama.splitlines() if linea.startswith("<path"))
    numeros = capas.get("marcado", "").replace('data-capa="marcado"', 'data-capa="grabado"')
    partes = [cabecera, capa("area", con_estilo(area, CAPAS["area"][1])),
              capa("grabado", con_estilo(trazados, ESTILO_TRAMA) + con_estilo(numeros, ESTILO_NUMERO))]
    for ident in ("registro", "corte"):
        if ident in capas:
            partes.append(capa(ident, con_estilo(capas[ident], CAPAS[ident][1])))
    return "".join(partes) + "</svg>\n"


def escribir(hojas, piezas, dir_svg, dir_capas, trazos):
    """Escribe en dir_capas la versión por capas de cada SVG de dir_svg (con su grabado ya
    puesto: grabado.capas_hojas). `trazos`: {archivo de imagen: subtrayectorias}, los del
    despiece. Devuelve el resumen."""
    sin_trazo = sorted({gi["archivo"] for pz in piezas for c in ("grabado_imagen", "grabado_imagen_b")
                        for gi in [pz.get(c)] if gi and gi["archivo"] not in trazos})
    if sin_trazo:
        raise SystemExit(f"faltan los trazos vectoriales de {len(sin_trazo)} imágenes de grabado "
                         f"(p. ej. {sin_trazo[0]}): vuelve a hacer el despiece")
    os.makedirs(dir_capas, exist_ok=True)
    archivos = []
    for h in hojas:
        for archivo, clave, espejo in ((h["archivo"], "grabado_imagen", None),
                                       (h.get("cara_b"), "grabado_imagen_b", h["ancho"])):
            if not archivo:
                continue
            with open(os.path.join(dir_svg, archivo), encoding="utf-8") as f:
                svg = f.read()
            trama = grabado.capa_svg_vectorial(h["archivo"], piezas, h["alto"], trazos, clave, espejo)
            with open(os.path.join(dir_capas, archivo), "w", encoding="utf-8") as f:
                f.write(svg_hoja(svg, trama, h["ancho"], h["alto"]))
            archivos.append(archivo)
    mb = sum(os.path.getsize(os.path.join(dir_capas, a)) for a in archivos) / 1e6
    return {"carpeta": os.path.relpath(dir_capas, comun.OUT), "archivos": len(archivos), "mb": round(mb, 1)}
