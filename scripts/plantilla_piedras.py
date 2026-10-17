"""Plantilla imprimible para dibujar a mano las piedras de la sillería (tarea 8).

La trama de piedra no se genera con una textura: la monta el script con
piedras dibujadas a mano. Esta plantilla (A4) tiene casillas donde se dibuja
una piedra en cada una, con rotulador negro:

- hoja `piedras`: sillares normales (casilla de 1 sillar × 1 hilada);
- hoja `sorpresas`: piedras especiales más grandes (1,5 sillares ×
  2 hiladas): un dragón, una cara, un nombre… que se reparten de vez en
  cuando por los muros.

Lo que se dibuja en negro se graba (queda más oscuro y rehundido); el
papel blanco queda como la madera. Las casillas se imprimen en azul claro
para que desaparezcan al escanear. Los cuadrados negros de las esquinas
sirven para enderezar la foto o el escaneo y los cuadraditos de arriba
dicen el tipo de hoja: el lector de escaneos importa `HOJAS` de aquí, así
que la plantilla y el lector nunca se desincronizan.

No es un paso del build. Uso:
    python3 scripts/plantilla_piedras.py [--piedras N] [--sorpresas N]
Salida: out/pdf/plantilla-piedras.pdf
"""

import argparse
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comun  # noqa: E402

ANCHO_A4, ALTO_A4 = 210.0, 297.0
MARGEN = 10.0
LADO_MARCA = 7.0      # cuadrados de registro en las esquinas del área útil
LADO_BIT = 4.0        # cuadraditos que codifican el tipo de hoja
Y_CASILLAS = 48.0     # las casillas empiezan aquí (arriba va la cabecera)
AZUL = "#8ec5ef"      # color que desaparece al pasar el escaneo a blanco y negro

# Maqueta de cada tipo de hoja. `bits`: qué cuadraditos de código van en negro.
# El tamaño de las casillas solo fija la proporción: el script de la trama
# las escala al alto de hilada del modelo.
HOJAS = {
    "piedras": {
        "bits": (1, 0, 0),
        "titulo": "Piedras del castillo",
        "subtitulo": "Castle stones",
        "casilla": (58.0, 29.0),      # 2 : 1  (1 sillar × 1 hilada)
        "columnas": 3,
        "hueco": (8.0, 9.0),
    },
    "sorpresas": {
        "bits": (0, 1, 0),
        "titulo": "Piedras sorpresa",
        "subtitulo": "Surprise stones",
        "casilla": (87.0, 58.0),      # 3 : 2  (1,5 sillares × 2 hiladas)
        "columnas": 2,
        "hueco": (16.0, 10.0),
    },
}


def casillas(tipo):
    """Rectángulos (x, y, ancho, alto) en mm de las casillas de una hoja, por filas."""
    h = HOJAS[tipo]
    w, alto = h["casilla"]
    gx, gy = h["hueco"]
    ancho_util = h["columnas"] * w + (h["columnas"] - 1) * gx
    x0 = (ANCHO_A4 - ancho_util) / 2
    res = []
    y = Y_CASILLAS
    while y + alto <= ALTO_A4 - MARGEN - LADO_MARCA - 2:
        for c in range(h["columnas"]):
            res.append((x0 + c * (w + gx), y, w, alto))
        y += alto + gy
    return res


def marcas():
    """Centros de los 4 cuadrados de registro: sup-izq, sup-der, inf-der, inf-izq."""
    a = MARGEN + LADO_MARCA / 2
    return [(a, a), (ANCHO_A4 - a, a), (ANCHO_A4 - a, ALTO_A4 - a), (a, ALTO_A4 - a)]


def bits(tipo):
    """Rectángulos de los cuadraditos de código (todos; los negros según `bits`)."""
    n = len(HOJAS[tipo]["bits"])
    paso = LADO_BIT * 2
    x0 = ANCHO_A4 / 2 - (n * paso - LADO_BIT) / 2
    return [(x0 + i * paso, MARGEN + (LADO_MARCA - LADO_BIT) / 2, LADO_BIT, LADO_BIT)
            for i in range(n)]


def _texto(x, y, s, tam, color="#000", peso="normal", anchor="start", estilo="normal"):
    s = s.replace("&", "&amp;").replace("<", "&lt;")
    return (f'<text x="{x:.2f}" y="{y:.2f}" font-family="DejaVu Sans, sans-serif" '
            f'font-size="{tam}" fill="{color}" font-weight="{peso}" font-style="{estilo}" '
            f'text-anchor="{anchor}">{s}</text>')


def _ejemplo(x, y, w, h):
    """Piedra de ejemplo: contorno cerrado que llena la casilla y alguna grieta."""
    m = 1.6
    x1, y1, x2, y2 = x + m, y + m, x + w - m, y + h - m
    contorno = (f"M{x1 + 2:.1f},{y1 + 0.6:.1f} L{x2 - 3:.1f},{y1:.1f} "
                f"Q{x2:.1f},{y1 + 0.5:.1f} {x2 - 0.4:.1f},{y1 + 3:.1f} "
                f"L{x2:.1f},{y2 - 2.5:.1f} Q{x2 - 0.3:.1f},{y2:.1f} {x2 - 3:.1f},{y2 - 0.3:.1f} "
                f"L{x1 + 3:.1f},{y2:.1f} Q{x1:.1f},{y2 - 0.4:.1f} {x1 + 0.4:.1f},{y2 - 3:.1f} "
                f"L{x1:.1f},{y1 + 3:.1f} Q{x1 + 0.2:.1f},{y1 + 0.4:.1f} {x1 + 2:.1f},{y1 + 0.6:.1f} Z")
    grieta = (f"M{x + w * 0.62:.1f},{y1:.1f} L{x + w * 0.58:.1f},{y + h * 0.35:.1f} "
              f"L{x + w * 0.66:.1f},{y + h * 0.55:.1f} L{x + w * 0.6:.1f},{y + h * 0.7:.1f}")
    return (f'<path d="{contorno}" fill="none" stroke="#000" stroke-width="0.9" '
            f'stroke-linejoin="round"/>'
            f'<path d="{grieta}" fill="none" stroke="#000" stroke-width="0.7" '
            f'stroke-linecap="round" stroke-linejoin="round"/>')


def pagina(tipo, num, total):
    h = HOJAS[tipo]
    p = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{ANCHO_A4}mm" height="{ALTO_A4}mm" '
         f'viewBox="0 0 {ANCHO_A4} {ALTO_A4}">',
         f'<rect width="{ANCHO_A4}" height="{ALTO_A4}" fill="#fff"/>']
    for cx, cy in marcas():
        p.append(f'<rect x="{cx - LADO_MARCA / 2}" y="{cy - LADO_MARCA / 2}" '
                 f'width="{LADO_MARCA}" height="{LADO_MARCA}" fill="#000"/>')
    for (x, y, w, alto), b in zip(bits(tipo), h["bits"]):
        p.append(f'<rect x="{x}" y="{y}" width="{w}" height="{alto}" '
                 + ('fill="#000"/>' if b else f'fill="none" stroke="{AZUL}" stroke-width="0.3"/>'))

    # cabecera
    xt = MARGEN + LADO_MARCA + 4
    p.append(_texto(xt, 24, h["titulo"], 7, peso="bold"))
    p.append(_texto(xt, 29.5, h["subtitulo"], 4, color="#666", estilo="italic"))
    p.append(_texto(ANCHO_A4 - MARGEN - LADO_MARCA - 4, 15.5, f"{num}/{total}", 3.2,
                    color="#888", anchor="end"))
    if tipo == "piedras":
        lineas = ["Dibuja UNA piedra en cada casilla con rotulador NEGRO.",
                  "Que la piedra llene casi toda la casilla y su borde sea una línea cerrada.",
                  "Dentro puedes hacer grietas, agujeros, musgo… ¡todas distintas!"]
    else:
        lineas = ["Piedras especiales: un dragón, una cara, tu nombre, un escudo…",
                  "Dibújalas con rotulador NEGRO y con un borde cerrado alrededor.",
                  "Saldrán de vez en cuando en los muros del castillo."]
    for i, s in enumerate(lineas):
        p.append(_texto(xt, 35 + i * 3.8, s, 2.9))
    # ejemplo, a la derecha de la cabecera
    ew, eh = (34.0, 17.0) if tipo == "piedras" else (30.0, 20.0)
    ex, ey = ANCHO_A4 - MARGEN - LADO_MARCA - 4 - ew, 22.0
    p.append(f'<rect x="{ex}" y="{ey}" width="{ew}" height="{eh}" fill="none" '
             f'stroke="{AZUL}" stroke-width="0.4"/>')
    p.append(_ejemplo(ex, ey, ew, eh))
    p.append(_texto(ex + ew / 2, ey - 1.5, "ejemplo / example", 2.4, color="#888", anchor="middle"))

    # casillas
    for i, (x, y, w, alto) in enumerate(casillas(tipo), 1):
        p.append(f'<rect x="{x:.2f}" y="{y:.2f}" width="{w}" height="{alto}" rx="1" '
                 f'fill="none" stroke="{AZUL}" stroke-width="0.5"/>')
        p.append(_texto(x + 1.2, y + 3.2, str(i), 2.4, color=AZUL))
    p.append(_texto(ANCHO_A4 / 2, ALTO_A4 - MARGEN - 1, "Imprimir al 100 % (sin ajustar a la página). "
                    "Escanear o fotografiar la hoja entera, con las 4 esquinas negras.",
                    2.4, color="#888", anchor="middle"))
    p.append("</svg>")
    return "\n".join(p)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--piedras", type=int, default=3, help="hojas de piedras normales")
    ap.add_argument("--sorpresas", type=int, default=1, help="hojas de piedras sorpresa")
    a = ap.parse_args()

    tmp = os.path.join(comun.DIR_TMP, "plantilla_piedras")
    os.makedirs(tmp, exist_ok=True)
    os.makedirs(comun.DIR_PDF, exist_ok=True)
    tipos = ["piedras"] * a.piedras + ["sorpresas"] * a.sorpresas
    pdfs = []
    for n, tipo in enumerate(tipos, 1):
        svg = os.path.join(tmp, f"pagina{n:02d}.svg")
        with open(svg, "w", encoding="utf-8") as f:
            f.write(pagina(tipo, n, len(tipos)))
        pdf = svg[:-4] + ".pdf"
        subprocess.run(["rsvg-convert", "-f", "pdf", "-o", pdf, svg], check=True)
        pdfs.append(pdf)
    salida = os.path.join(comun.DIR_PDF, "plantilla-piedras.pdf")
    subprocess.run(["pdfunite", *pdfs, salida], check=True)
    n_p = len(casillas("piedras")) * a.piedras
    n_s = len(casillas("sorpresas")) * a.sorpresas
    print(f"{salida}: {len(tipos)} páginas, {n_p} piedras y {n_s} sorpresas")


if __name__ == "__main__":
    main()
