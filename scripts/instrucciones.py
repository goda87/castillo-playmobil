"""Instrucciones de montaje en PDF de un elemento (último paso de su despiece).

Compone páginas A4 en SVG (portada, materiales, consejos y un paso de montaje
por media página; con un manifiesto de corte que tenga `hojas`, también el
mapa de tableros) y las convierte a PDF con
rsvg-convert + pdfunite. Al final Ghostscript recomprime las imágenes en
JPEG (el texto y los dibujos siguen siendo vectoriales): ~3 MB en vez de
~85 MB, para poder subirlo a la web. Las imágenes vienen de render_pasos.py y los
mapas de hojas se dibujan con la geometría de los propios SVG de corte.

No depende del pedido: el mapa de tableros de un corte lo da cortar.py
(SVG con los números y resumen.txt).
Salida: pdf/instrucciones-<elemento>.pdf en la carpeta del elemento.
Uso: CASTILLO_ELEMENTO=silla CASTILLO_OUT=out/elementos/silla python3 scripts/instrucciones.py
"""

import base64
import datetime
import os
import shutil
import subprocess
import sys
from xml.sax.saxutils import escape

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comun  # noqa: E402

ANCHO, ALTO = 210, 297  # A4 en mm
MARGEN = 14
FUENTE = "DejaVu Sans, Noto Sans, sans-serif"
COLOR_TITULO = "#3b2a1c"
COLOR_ACENTO = "#c0561b"
COLOR_TEXTO = "#222222"
COLOR_SUAVE = "#6b6b6b"
CALIDAD_JPEG = 4  # escala de ffmpeg: 2 = máxima … 31 = mínima
# Perfil de Ghostscript: /ebook = imágenes a 150 ppp (sobra para A4);
# /printer = 300 ppp (~9 MB).
PERFIL_GS = "/ebook"

DIRECCION = {  # dirección de salida → desde dónde entra la pieza
    "+z": ("desde arriba", "from above"),
    "+x": ("desde la derecha", "from the right"),
    "-x": ("desde la izquierda", "from the left"),
    "+y": ("desde atrás", "from the back"),
    "-y": ("desde delante", "from the front"),
}
MOVIMIENTO = {  # tramo de salida → movimiento al montar (el contrario)
    "+z": ("hacia abajo", "down"),
    "-z": ("hacia arriba", "up"),
    "+x": ("hacia la izquierda", "to the left"),
    "-x": ("hacia la derecha", "to the right"),
    "+y": ("hacia delante", "forwards"),
    "-y": ("hacia atrás", "backwards"),
}


def descripcion_movimiento(tray):
    """Cómo se monta: acercamiento y después los tramos cortos al revés."""
    es, en = DIRECCION[tray["salida"]]
    es, en = [f"entra {es}"], [f"comes in {en}"]
    for d, largo in reversed(tray["tramos"]):
        m_es, m_en = MOVIMIENTO[d]
        es.append(f"desliza {largo:g} mm {m_es}")
        en.append(f"slide {largo:g} mm {m_en}")
    return ", luego ".join(es), ", then ".join(en)


def textos_paso(paso, por_id):
    """(título, piezas, movimiento ES, movimiento EN, notas) de un paso (PDF y web)."""
    if paso["tipo"] == "comprado":
        es, en = DIRECCION[paso["tray"]["salida"]]
        numeros = sorted({por_id[a]["numero"] for a in paso["anfitriones"]}, key=comun.clave_numero)
        detalle = (f"{len(paso['comprados'])} × {paso['articulo']} · en las piezas nº "
                   + ", ".join(map(str, numeros)))
        return (paso["titulo"], detalle, f"se colocan {es}", f"placed {en}",
                list(paso.get("notas", [])))
    pz = [por_id[pid] for pid in paso["piezas"]]
    if paso["tipo"] == "subconjunto":
        titulo = f"Coloca el subconjunto {paso['subconjunto']}"
        detalle = f"{len(pz)} piezas montadas aparte"
    else:
        titulo = paso["titulo"] + (f" ×{len(pz)}" if len(pz) > 1 else "")
        cuenta = {}
        for p in pz:
            cuenta[p["numero"]] = cuenta.get(p["numero"], 0) + 1
        detalle = "Piezas nº " + ", ".join(f"{n}" + (f" ×{c}" if c > 1 else "")
                                           for n, c in cuenta.items())
    es, en = descripcion_movimiento(paso["tray"])
    notas = list(paso.get("notas", []))
    if paso["tipo"] == "pieza" and not any(p["desmontable"] for p in pz):
        notas.insert(0, "Encola las juntas después de probar el encaje en seco.")
    return titulo, detalle, es, en, notas


def lista_comprados(man):
    """[(artículo, cantidad)] de los elementos comprados, en orden alfabético."""
    cuenta = {}
    for c in man.get("comprados", []):
        cuenta[c["articulo"]] = cuenta.get(c["articulo"], 0) + 1
    return sorted(cuenta.items())


def texto(x, y, contenido, tam=4, peso="normal", color=COLOR_TEXTO, anclaje="start", estilo="normal"):
    return (f'<text x="{x:.2f}" y="{y:.2f}" font-family="{FUENTE}" font-size="{tam}" '
            f'font-weight="{peso}" font-style="{estilo}" fill="{color}" '
            f'text-anchor="{anclaje}">{escape(contenido)}</text>')


def jpeg_ligero(ruta_png):
    """Copia JPEG sobre fondo blanco de un render PNG (con caché en out/tmp).

    Los PNG con transparencia hacen que el PDF pese ~85 MB; en JPEG
    (rsvg-convert lo incrusta tal cual) se queda en unos pocos MB.
    """
    destino = os.path.join(comun.DIR_TMP, "pasos_jpg", os.path.basename(ruta_png)[:-4] + ".jpg")
    if not os.path.exists(destino) or os.path.getmtime(destino) < os.path.getmtime(ruta_png):
        os.makedirs(os.path.dirname(destino), exist_ok=True)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", ruta_png, "-filter_complex",
                        "[0]split[a][b];[a]drawbox=c=white:t=fill[fondo];[fondo][b]overlay",
                        "-frames:v", "1", "-q:v", str(CALIDAD_JPEG), destino], check=True)
    return destino


def imagen(x, y, w, h, ruta):
    with open(jpeg_ligero(ruta), "rb") as f:
        datos = base64.b64encode(f.read()).decode()
    return (f'<image x="{x:.2f}" y="{y:.2f}" width="{w:.2f}" height="{h:.2f}" '
            f'preserveAspectRatio="xMidYMid meet" href="data:image/jpeg;base64,{datos}"/>')


def circulo_numero(x, y, r, n):
    return (f'<circle cx="{x}" cy="{y}" r="{r}" fill="{COLOR_ACENTO}"/>'
            + texto(x, y + r * 0.38, str(n), tam=r * 1.05, peso="bold", color="white", anclaje="middle"))


def envolver(frase, max_car):
    lineas, actual = [], ""
    for palabra in frase.split():
        if len(actual) + len(palabra) + 1 > max_car:
            lineas.append(actual)
            actual = palabra
        else:
            actual = (actual + " " + palabra).strip()
    if actual:
        lineas.append(actual)
    return lineas


class Pagina:
    def __init__(self, numero, titulo_doc):
        self.numero = numero
        self.partes = []
        self.titulo_doc = titulo_doc

    def add(self, s):
        self.partes.append(s)

    def svg(self):
        pie = (f'<line x1="{MARGEN}" y1="{ALTO - 10}" x2="{ANCHO - MARGEN}" y2="{ALTO - 10}" '
               f'stroke="#cccccc" stroke-width="0.2"/>'
               + texto(MARGEN, ALTO - 6, self.titulo_doc, 2.6, color=COLOR_SUAVE)
               + texto(ANCHO - MARGEN, ALTO - 6, str(self.numero), 2.6, color=COLOR_SUAVE, anclaje="end"))
        return ('<?xml version="1.0" encoding="UTF-8"?>\n'
                f'<svg xmlns="http://www.w3.org/2000/svg" width="{ANCHO}mm" height="{ALTO}mm" '
                f'viewBox="0 0 {ANCHO} {ALTO}"><rect width="{ANCHO}" height="{ALTO}" fill="white"/>'
                + "".join(self.partes) + (pie if self.numero > 1 else "") + "</svg>")


def cabecera(pag, es, en):
    pag.add(texto(MARGEN, 22, es, 8, "bold", COLOR_TITULO))
    pag.add(texto(MARGEN, 29, en, 4.5, color=COLOR_SUAVE, estilo="italic"))
    pag.add(f'<rect x="{MARGEN}" y="32" width="30" height="1.2" fill="{COLOR_ACENTO}"/>')


def version_git():
    try:
        return subprocess.run(["git", "describe", "--always", "--dirty"], cwd=comun.RAIZ,
                              capture_output=True, text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "sin git"


def mapa_hoja(x0, y0, ancho_max, alto_max, hoja, piezas_por_id):
    """Dibuja un tablero a escala con los trazos del SVG y números grandes."""
    w_h, h_h, trayectorias = comun.parsear_svg(os.path.join(comun.DIR_SVG, hoja["archivo"]))
    esc = min(ancho_max / w_h, alto_max / h_h)
    partes = [f'<g transform="translate({x0:.2f},{y0:.2f}) scale({esc:.5f})">',
              f'<rect width="{w_h}" height="{h_h}" fill="#f3e7d3" stroke="#8a6d4b" stroke-width="2"/>']
    for t in trayectorias:
        color = comun.COLOR_CORTE if t["capa"] == "corte" else comun.COLOR_MARCADO
        d = "M " + " L ".join(f"{px:.2f},{h_h - py:.2f}" for px, py in t["puntos"])
        if t["cerrada"]:
            d += " Z"
        partes.append(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{0.45 / esc:.2f}"/>')
    for pid in hoja["piezas"]:
        p = piezas_por_id[pid]
        m = p["hoja"]["matriz"]
        bb = p["bbox_local"]
        cx, cy = (bb[0] + bb[3]) / 2, (bb[1] + bb[4]) / 2
        sx = m[0][0] * cx + m[0][1] * cy + m[0][3]
        sy = m[1][0] * cx + m[1][1] * cy + m[1][3]
        # número proporcional a la pieza para que no se solapen los pequeños
        tam = min(3.2 / esc, 0.45 * min(bb[3] - bb[0], bb[4] - bb[1]))
        partes.append(texto(sx, h_h - sy + tam * 0.35, str(p["numero"]), tam, "bold", "#111111", "middle"))
    partes.append("</g>")
    return "".join(partes), h_h * esc


def main():
    man = comun.leer_manifiesto()
    piezas = man["piezas"]
    # en el despiece de un elemento, el número que se ve es la etiqueta (S3…)
    por_id = {p["id"]: dict(p, numero=p.get("etiqueta", p["numero"])) for p in piezas}
    grupos = [dict(g, numero=g.get("etiqueta", g["numero"])) for g in man["grupos"]]
    hojas = man.get("hojas", [])
    elemento = man.get("elemento", "castillo")
    info = comun.ELEMENTOS.get(elemento, {"titulo": elemento.capitalize(), "prefijo": ""})
    titulo = "Castillo gótico" if elemento == "castillo" else info["titulo"]
    dir_pasos = os.path.join(comun.DIR_TMP, "pasos")
    dir_paginas = os.path.join(comun.DIR_TMP, "paginas")
    shutil.rmtree(dir_paginas, ignore_errors=True)
    os.makedirs(dir_paginas)
    titulo_doc = f"{titulo} · Playmobil · Instrucciones de montaje"
    paginas = []

    def nueva():
        p = Pagina(len(paginas) + 1, titulo_doc)
        paginas.append(p)
        return p

    # Portada
    pag = nueva()
    pag.add(f'<rect width="{ANCHO}" height="58" fill="{COLOR_TITULO}"/>')
    pag.add(texto(ANCHO / 2, 25, titulo, 13, "bold", "white", "middle"))
    pag.add(texto(ANCHO / 2, 37, "Escala Playmobil · madera cortada con láser", 5.5, color="#e8d9c4",
                  anclaje="middle"))
    pag.add(texto(ANCHO / 2, 48, "Instrucciones de montaje · Assembly instructions", 4.5,
                  color="#e8d9c4", anclaje="middle", estilo="italic"))
    pag.add(imagen(MARGEN, 66, ANCHO - 2 * MARGEN, 160, os.path.join(dir_pasos, "portada.png")))
    grosores = sorted({p["grosor"] for p in piezas})
    resumen = [
        f"{len(piezas)} piezas de madera ({len(grupos)} distintas)"
        + (f" · {len(hojas)} tableros de {man['parametros']['AnchoHoja']:g} × "
           f"{man['parametros']['AltoHoja']:g} mm" if hojas else ""),
        f"{len(man['montaje']['pasos'])} pasos de montaje · grosores: "
        + ", ".join(f"{g:g} mm" for g in grosores),
    ]
    for i, linea in enumerate(resumen):
        pag.add(texto(ANCHO / 2, 238 + i * 7, linea, 4.2, anclaje="middle"))
    fecha = datetime.date.today().isoformat()
    pag.add(texto(ANCHO / 2, ALTO - 14, f"Generado automáticamente desde {man['fcstd']} · "
                  f"versión {version_git()} · {fecha}", 2.8, color=COLOR_SUAVE, anclaje="middle"))

    # Lista de materiales
    pag = nueva()
    cabecera(pag, "Lista de materiales", "Bill of materials")
    y = 44
    pag.add(texto(MARGEN, y, "Tableros de madera · Wooden boards", 4.6, "bold", COLOR_TITULO))
    y += 7
    for g in grosores:
        n = sum(1 for h in hojas if h["grosor"] == g)
        np_ = sum(1 for p in piezas if p["grosor"] == g)
        if hojas:
            linea = (f"• {n} tablero(s) de {g:g} mm ({man['parametros']['AnchoHoja']:g} × "
                     f"{man['parametros']['AltoHoja']:g} mm) — {np_} piezas")
        else:
            area = sum(p.get("area_perfil", 0) for p in piezas if p["grosor"] == g) / 100   # mm² → cm²
            linea = (f"• Madera de {g:g} mm: {np_} piezas (≈ {area:.0f} cm² de tablero; cuántos "
                     f"tableros, según el corte: ver resumen.txt)")
        pag.add(texto(MARGEN + 4, y, linea, 3.8))
        y += 6
    y += 4
    pag.add(texto(MARGEN, y, "Otros materiales · Other materials", 4.6, "bold", COLOR_TITULO))
    y += 7
    comprados = lista_comprados(man)
    for linea in ([f"• {n} × {articulo}" for articulo, n in comprados]
                  + ["• Cola blanca para madera (no en las piezas desmontables).",
                     "• Epoxi o cianoacrilato para imanes y bisagras." if comprados else "",
                     "• Lija fina (grano 180–240) para repasar cantos.",
                     "• Opcional: mazo de goma para encajar las lengüetas."]):
        if not linea:
            continue
        pag.add(texto(MARGEN + 4, y, linea, 3.8))
        y += 6
    y += 4
    pag.add(texto(MARGEN, y, "Piezas · Parts", 4.6, "bold", COLOR_TITULO))
    y += 3
    # una fila por número de pieza (las piezas iguales comparten número)
    filas = []
    for g in grupos:
        pz = [por_id[i] for i in g["piezas"]]
        hojas_g = sorted({p["hoja"]["indice"] + 1 for p in pz if p.get("hoja")})
        filas.append((g["numero"], g["nombre"], f"×{len(pz)}", f"{g['grosor']:g}",
                      ", ".join(map(str, hojas_g))))
    cols = 2
    ancho_col = (ANCHO - 2 * MARGEN) / cols

    def tabla(pag, filas, y0):
        por_col = int((ALTO - 20 - y0) / 4.1) - 1
        for c in range(cols):
            x = MARGEN + c * ancho_col
            pag.add(texto(x, y0 + 4, "Nº", 3, "bold", COLOR_SUAVE))
            pag.add(texto(x + 9, y0 + 4, "Pieza", 3, "bold", COLOR_SUAVE))
            pag.add(texto(x + 58, y0 + 4, "Cant.", 3, "bold", COLOR_SUAVE))
            pag.add(texto(x + 68, y0 + 4, "mm", 3, "bold", COLOR_SUAVE))
            if hojas:
                pag.add(texto(x + 76, y0 + 4, "Tablero", 3, "bold", COLOR_SUAVE))
            for k, f in enumerate(filas[c * por_col:(c + 1) * por_col]):
                yy = y0 + 8.2 + k * 4.1
                if k % 2 == 0:
                    pag.add(f'<rect x="{x - 1}" y="{yy - 3}" width="{ancho_col - 3}" height="4.1" fill="#f4efe8"/>')
                pag.add(texto(x, yy, str(f[0]), 3, "bold"))
                pag.add(texto(x + 9, yy, f[1][:28], 3))
                pag.add(texto(x + 58, yy, f[2], 3))
                pag.add(texto(x + 68, yy, f[3], 3))
                pag.add(texto(x + 76, yy, f[4][:12], 3))
        return filas[cols * por_col:]

    resto = tabla(pag, filas, y)
    while resto:
        pag = nueva()
        cabecera(pag, "Lista de materiales (cont.)", "Bill of materials (cont.)")
        resto = tabla(pag, resto, 38)

    # Mapa de hojas (solo con un corte): dos por página
    for i in range(0, len(hojas), 2):
        pag = nueva()
        cabecera(pag, "Mapa de tableros", "Board layout — find each part by its number")
        y = 42
        for hoja in hojas[i:i + 2]:
            pag.add(texto(MARGEN, y, f"Tablero {hoja['indice'] + 1} · {hoja['grosor']:g} mm · "
                          f"{hoja['archivo']} · {len(hoja['piezas'])} piezas", 3.8, "bold", COLOR_TITULO))
            dib, alto_dib = mapa_hoja(MARGEN, y + 3, ANCHO - 2 * MARGEN, 108, hoja, por_id)
            pag.add(dib)
            y += alto_dib + 16

    # Consejos y seguridad
    n_tope = len({frozenset((j["A"], j["B"])) for j in man.get("juntas_a_tope", [])})
    pag = nueva()
    cabecera(pag, "Antes de empezar", "Before you start")
    y = 46
    bloques = [
        ("Seguridad · Safety", [
            "El montaje lo hace un adulto. Hay piezas pequeñas: no apto para menores de 3 años.",
        ] + ([
            "Los imanes de neodimio son peligrosos si se tragan: guárdalos lejos de los niños "
            "durante el montaje y comprueba que quedan bien pegados. Los de la pared quedan "
            "tapados por ella.",
        ] if any(c["tipo"] == "Iman" for c in man.get("comprados", [])) else []) + [
            "Lija los cantos quemados por el láser para evitar astillas.",
        ]),
        ("Consejos · Tips", [
            "El número de cada pieza está grabado en el tablero junto a ella, o dentro de un "
            "hueco que se desecha: la pieza queda limpia. Al sacarla, apunta el número a lápiz "
            "en su cara interior si te ayuda. Las piezas iguales comparten número.",
        ] + ([
            f"Los números de {'este' if elemento in ('banco', 'abrevadero', 'parapeto', 'ariete') else 'esta'} "
            f"{titulo.lower()} llevan delante «{info['prefijo']}» ({info['prefijo']}1, {info['prefijo']}2…): "
            "así no se confunden con los de otros juguetes cortados en el mismo tablero.",
        ] if info.get("prefijo") else []) + ([
            "Las piedras de los muros están grabadas en la cara exterior (la que queda hacia "
            "arriba en el tablero): al montar, esa cara mira hacia fuera del castillo. Busca las "
            "piedras sorpresa escondidas en los muros.",
        ] if man.get("grabado", {}).get("piedras") else []) + [
            "Prueba cada encaje en seco antes de encolar. Las lengüetas deben entrar "
            "con una presión suave; si alguna aprieta demasiado, lija un poco.",
        ] + ([
            "Si algunas piezas se cortaron con corte común (encajadas en el tablero, con un solo "
            "borde entre cada dos; lo dice resumen.txt del corte), esas juntas encajan con más "
            "holgura: pon una gota de cola.",
        ] if any(p.get("corte_comun") or (p.get("hoja") or {}).get("corte_comun") for p in piezas) else []) + [
            "Sigue los pasos en orden: cada paso indica desde dónde entra la pieza nueva (en "
            "naranja) y, si hace falta, cuántos milímetros deslizarla después para encajar sus "
            "lengüetas (flechas encadenadas).",
        ] + ([f"{n_tope} uniones van a tope, sin lengüetas, para que todo se pueda montar: "
              "cada paso las indica; encólalas con cuidado."] if n_tope else [])),
    ]
    caras_b = [h for h in hojas if h.get("cara_b")]
    dos_caras = sorted({p["label"] for p in piezas if p.get("grabado_imagen_b")})
    if dos_caras and not hojas:
        bloques.append(("Corte por las dos caras · Two-sided engraving", [
            f"{', '.join(dos_caras)} llevan madera grabada por las dos caras. Los tableros donde vayan "
            "tienen además un fichero *_caraB.svg y se pasan dos veces por el láser:",
            "1.ª pasada: pon el tablero BOCA ABAJO contra la esquina de referencia y lanza su "
            "fichero *_caraB.svg: graba la cara de atrás y corta 3 agujeros pequeños.",
            "2.ª pasada: dale la vuelta de izquierda a derecha, como una página, contra la misma "
            "esquina. Comprueba con el puntero que los agujeros caen en los círculos verdes de la "
            "capa «registro» del SVG normal (esa capa no se corta ni se graba) y lanza el SVG "
            "normal: graba la cara de arriba y corta.",
        ]))
    if caras_b:
        bloques.append(("Corte por las dos caras · Two-sided engraving", [
            "Las puertas, las trancas y el puente llevan madera grabada por las dos caras. Sus "
            f"tableros ({', '.join(h['archivo'] for h in caras_b)}) se pasan dos veces por el láser:",
            "1.ª pasada: pon el tablero BOCA ABAJO contra la esquina de referencia y lanza su "
            "fichero *_caraB.svg: graba la cara de atrás y corta 3 agujeros pequeños.",
            "2.ª pasada: dale la vuelta de izquierda a derecha, como una página, contra la misma "
            "esquina. Comprueba con el puntero que los agujeros caen en los círculos verdes de la "
            "capa «registro» del SVG normal (esa capa no se corta ni se graba) y lanza el SVG "
            "normal: graba la cara de arriba y corta.",
        ]))
    subs = man["montaje"]["subconjuntos"]
    if subs:
        lineas = [f"Algunas partes se montan aparte, sobre la mesa, y después se colocan enteras "
                  f"(en el orden de los pasos):"]
        pasos_por_ctx = {}
        for paso in man["montaje"]["pasos"]:
            pasos_por_ctx.setdefault(paso["contexto"], []).append(paso["numero"])
        for sub in subs:
            nums = pasos_por_ctx.get(sub["id"], [])
            destino = (f"{'el' if elemento in ('castillo', 'banco', 'abrevadero', 'parapeto', 'ariete') else 'la'} "
                       f"{titulo.lower()}" if sub["contexto"] is None else f"el subconjunto {sub['contexto']}")
            lineas.append(f"Subconjunto {sub['id']} ({len(sub['piezas'])} piezas): pasos "
                          f"{min(nums)}–{max(nums)}; se coloca en {destino} en el paso {sub['paso']}.")
        bloques.append(("Plan de montaje · Assembly plan", lineas))
    for titulo, lineas in bloques:
        pag.add(texto(MARGEN, y, titulo, 4.8, "bold", COLOR_TITULO))
        y += 7
        for linea in lineas:
            for k, sub in enumerate(envolver(linea, 92)):
                pag.add(texto(MARGEN + 4, y, ("• " if k == 0 else "  ") + sub, 3.8))
                y += 5.4
            y += 1.5
        y += 5

    # Pasos: dos por página
    pasos = man["montaje"]["pasos"]
    alto_bloque = (ALTO - 36 - 14) / 2
    for i in range(0, len(pasos), 2):
        pag = nueva()
        cabecera(pag, "Montaje", "Assembly")
        for k, paso in enumerate(pasos[i:i + 2]):
            y0 = 38 + k * alto_bloque
            pag.add(circulo_numero(MARGEN + 7, y0 + 7, 6.5, paso["numero"]))
            titulo, detalle, es, en, notas = textos_paso(paso, por_id)
            if paso["contexto"] is not None:
                etiqueta = f"SUBCONJUNTO {paso['contexto']} · se monta aparte"
                pag.add(f'<rect x="{ANCHO - MARGEN - 62}" y="{y0}" width="62" height="6.5" rx="1.5" '
                        f'fill="{COLOR_ACENTO}" fill-opacity="0.15"/>')
                pag.add(texto(ANCHO - MARGEN - 31, y0 + 4.6, etiqueta, 3, "bold", COLOR_ACENTO,
                              "middle"))
            pag.add(texto(MARGEN + 17, y0 + 6, titulo, 5, "bold", COLOR_TITULO))
            pag.add(texto(MARGEN + 17, y0 + 12, f"{detalle} · {es}", 3.5, color=COLOR_TEXTO))
            pag.add(texto(MARGEN + 17, y0 + 16.5, en[0].upper() + en[1:], 3.0, color=COLOR_SUAVE,
                          estilo="italic"))
            ruta = os.path.join(dir_pasos, f"paso_{paso['numero']:03d}.png")
            lineas = [(("› " if n == 0 else "  ") + sub) for nota in notas
                      for n, sub in enumerate(envolver(nota, 110))][:4]
            alto_img = alto_bloque - 24 - 4.2 * len(lineas)
            pag.add(imagen(MARGEN, y0 + 19, ANCHO - 2 * MARGEN, alto_img, ruta))
            yn = y0 + 19 + alto_img + 4
            for linea in lineas:
                pag.add(texto(MARGEN + 2, yn, linea, 3.1, color=COLOR_SUAVE))
                yn += 4.2

    # SVG → PDF
    pdfs = []
    for pag in comun.progreso(paginas, "Páginas a PDF"):
        ruta_svg = os.path.join(dir_paginas, f"pagina_{pag.numero:03d}.svg")
        with open(ruta_svg, "w", encoding="utf-8") as f:
            f.write(pag.svg())
        ruta_pdf = ruta_svg[:-4] + ".pdf"
        subprocess.run(["rsvg-convert", "-f", "pdf", "-o", ruta_pdf, ruta_svg], check=True)
        pdfs.append(ruta_pdf)
    os.makedirs(comun.DIR_PDF, exist_ok=True)
    destino = os.path.join(comun.DIR_PDF, f"instrucciones-{elemento}.pdf")
    unido = os.path.join(dir_paginas, "unido.pdf")
    subprocess.run(["pdfunite", *pdfs, unido], check=True)
    # (rsvg-convert guarda las imágenes sin pérdida aunque sean JPEG)
    print("Recomprimiendo las imágenes con Ghostscript...", flush=True)
    # Por la entrada y la salida estándar: en Ubuntu, el perfil AppArmor de gs no le deja
    # abrir ficheros fuera de las carpetas habituales (p. ej. un disco en /run/media).
    with open(unido, "rb") as entrada, open(destino, "wb") as salida:
        subprocess.run(["gs", "-q", "-sDEVICE=pdfwrite", f"-dPDFSETTINGS={PERFIL_GS}",
                        "-sColorConversionStrategy=RGB", "-dNOPAUSE", "-dBATCH",
                        "-sOutputFile=-", "-"], stdin=entrada, stdout=salida, check=True)
    man.setdefault("salidas", {})["pdf"] = {"archivo": destino, "paginas": len(paginas)}
    comun.escribir_manifiesto(man)
    print(f"{destino}: {len(paginas)} páginas, {os.path.getsize(destino) / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
