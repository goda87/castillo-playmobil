"""Plantilla imprimible para dibujar a mano las piedras y la madera (tarea 8).

Las tramas no se generan con una textura: las monta el script con dibujos
hechos a mano. Esta plantilla (A4) tiene casillas donde se dibuja una cosa
en cada una, con rotulador negro:

- hoja `piedras`: sillares normales (casilla de 1 sillar × 1 hilada);
- hoja `sorpresas`: piedras especiales más grandes (1,5 sillares ×
  2 hiladas): un dragón, una cara, un nombre… que se reparten de vez en
  cuando por los muros;
- hoja `tablones`: tablas de madera, de pie (vetas, nudos, grietas), para
  las puertas, el puente levadizo y las trancas;
- hoja `bandas`: bandas de hierro con clavos que cruzan los tablones;
- hoja `adornos`: aldabas, cerraduras, escudos… uno por cara de puerta;
- hoja `losas`: losas del suelo vistas desde arriba (casilla cuadrada),
  para la base, la terraza y los techos de las torres;
- hoja `losas_especiales`: losas grandes (2 × 2 losas): una rosa de los
  vientos, una trampilla, un escudo, una rayuela… que salen de vez en
  cuando en los suelos de losas.

La tarima de los suelos interiores usa los tablones de la plantilla de
madera.

Lo que se dibuja en negro se graba (queda más oscuro y rehundido); el
papel blanco queda como la madera. Las casillas se imprimen en azul claro
para que desaparezcan al escanear. Los cuadrados negros de las esquinas
sirven para enderezar la foto o el escaneo y los cuadraditos de arriba
dicen el tipo de hoja: el lector de escaneos importa `HOJAS` de aquí, así
que la plantilla y el lector nunca se desincronizan.

No es un paso del build. Uso:
    python3 scripts/plantilla_piedras.py [--piedras N] [--sorpresas N]
    python3 scripts/plantilla_piedras.py --madera [--tablones N] [--bandas N] [--adornos N]
    python3 scripts/plantilla_piedras.py --suelos [--losas N] [--especiales N]
Salida: in/plantilla-piedras.pdf (in/plantilla-madera.pdf con --madera,
in/plantilla-suelos.pdf con --suelos); se versionan para poder imprimirlas
sin lanzar nada.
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
    "tablones": {
        "bits": (0, 0, 1),
        "titulo": "Tablones de madera",
        "subtitulo": "Wooden planks",
        "casilla": (18.0, 110.0),     # 1 : 6, de pie (se estira al largo de la pieza)
        "columnas": 8,
        "hueco": (4.0, 8.0),
    },
    "bandas": {
        "bits": (1, 1, 0),
        "titulo": "Bandas de hierro",
        "subtitulo": "Iron straps",
        "casilla": (88.0, 12.0),      # cruzan los tablones de lado a lado
        "columnas": 2,
        "hueco": (8.0, 8.0),
    },
    "adornos": {
        "bits": (1, 0, 1),
        "titulo": "Adornos de las puertas",
        "subtitulo": "Door ornaments",
        "casilla": (40.0, 40.0),
        "columnas": 4,
        "hueco": (6.0, 6.0),
    },
    "losas": {
        "bits": (0, 1, 1),
        "titulo": "Losas del suelo",
        "subtitulo": "Floor flagstones",
        "casilla": (40.0, 40.0),      # 1 : 1 (se estira al largo de cada losa)
        "columnas": 4,
        "hueco": (6.0, 6.0),
    },
    "losas_especiales": {
        "bits": (1, 1, 1),
        "titulo": "Losas especiales",
        "subtitulo": "Special flagstones",
        "casilla": (58.0, 58.0),      # 1 : 1 (2 × 2 losas)
        "columnas": 3,
        "hueco": (8.0, 9.0),
    },
}

TEXTOS = {
    "piedras": ["Dibuja UNA piedra en cada casilla con rotulador NEGRO.",
                "Que la piedra llene casi toda la casilla y su borde sea una línea cerrada.",
                "Dentro puedes hacer grietas, agujeros, musgo… ¡todas distintas!"],
    "sorpresas": ["Piedras especiales: un dragón, una cara, tu nombre, un escudo…",
                  "Dibújalas con rotulador NEGRO y con un borde cerrado alrededor.",
                  "Saldrán de vez en cuando en los muros del castillo."],
    "tablones": ["Dibuja UN tablón de pie en cada casilla con rotulador NEGRO.",
                 "Borde cerrado que llene la casilla; dentro, vetas, nudos y grietas.",
                 "Se usan en las puertas y en el puente levadizo: ¡todos distintos!"],
    "bandas": ["Bandas de hierro que sujetan los tablones, de lado a lado.",
               "Borde cerrado que llene la casilla; dentro, clavos (círculos) o remaches.",
               "Pueden tener los extremos en punta, en flor, en espiral…"],
    "adornos": ["Adornos de las puertas: aldaba, cerradura, escudo, cara de león…",
                "Con rotulador NEGRO y un borde cerrado alrededor.",
                "Irá uno en cada cara de las puertas."],
    "losas": ["Dibuja UNA losa del suelo en cada casilla con rotulador NEGRO.",
              "Que llene casi toda la casilla y su borde sea una línea cerrada.",
              "Dentro, grietas, piedrecitas, hierbas… ¡todas distintas!"],
    "losas_especiales": ["Losas especiales: rosa de los vientos, trampilla, escudo, rayuela…",
                         "Con rotulador NEGRO y un borde cerrado alrededor.",
                         "Saldrán de vez en cuando en los suelos de piedra."],
}

# tamaño del ejemplo de la cabecera (mm)
EJEMPLO = {"piedras": (34.0, 17.0), "sorpresas": (30.0, 20.0), "tablones": (4.5, 27.0),
           "bandas": (40.0, 6.0), "adornos": (20.0, 20.0), "losas": (17.0, 17.0),
           "losas_especiales": (20.0, 20.0)}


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


def _trazo(d, ancho=0.7):
    return (f'<path d="{d}" fill="none" stroke="#000" stroke-width="{ancho}" '
            f'stroke-linecap="round" stroke-linejoin="round"/>')


def _ejemplo(tipo, x, y, w, h):
    """Dibujo de ejemplo del tipo de hoja, con su contorno cerrado."""
    m = 0.8
    if tipo == "tablones":
        x1, y1, x2, y2 = x + m, y + m, x + w - m, y + h - m
        vetas = "".join(_trazo(f"M{x + w * f:.1f},{y1 + 1:.1f} Q{x + w * (f + 0.12):.1f},{y + h * 0.5:.1f} "
                               f"{x + w * f:.1f},{y2 - 1:.1f}", 0.4) for f in (0.33, 0.66))
        return (_trazo(f"M{x1},{y1} L{x2},{y1 + 0.3} L{x2 - 0.2},{y2} L{x1 + 0.1},{y2 - 0.2} Z", 0.8)
                + vetas + f'<ellipse cx="{x + w * 0.5:.1f}" cy="{y + h * 0.3:.1f}" rx="0.8" ry="1.4" '
                f'fill="none" stroke="#000" stroke-width="0.4"/>')
    if tipo == "bandas":
        x1, y1, x2, y2 = x + m, y + m, x + w - m, y + h - m
        clavos = "".join(f'<circle cx="{x + w * f:.1f}" cy="{y + h / 2:.1f}" r="0.9" fill="#000"/>'
                         for f in (0.12, 0.37, 0.63, 0.88))
        return _trazo(f"M{x1 + 2},{y1} L{x2 - 2},{y1} L{x2},{y + h / 2} L{x2 - 2},{y2} "
                      f"L{x1 + 2},{y2} L{x1},{y + h / 2} Z", 0.8) + clavos
    if tipo in ("adornos", "losas_especiales"):
        cx, cy, r = x + w / 2, y + h / 2, min(w, h) / 2 - m
        return (f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r:.1f}" fill="none" stroke="#000" stroke-width="0.8"/>'
                f'<circle cx="{cx:.1f}" cy="{cy - r * 0.45:.1f}" r="{r * 0.18:.1f}" fill="#000"/>'
                f'<circle cx="{cx:.1f}" cy="{cy + r * 0.15:.1f}" r="{r * 0.5:.1f}" fill="none" '
                f'stroke="#000" stroke-width="0.7"/>')
    return _ejemplo_piedra(x, y, w, h)


def _ejemplo_piedra(x, y, w, h):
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
    for i, s in enumerate(TEXTOS[tipo]):
        p.append(_texto(xt, 35 + i * 3.8, s, 2.9))
    # ejemplo, a la derecha de la cabecera
    ew, eh = EJEMPLO[tipo]
    ex, ey = ANCHO_A4 - MARGEN - LADO_MARCA - 4 - ew, 22.0
    if eh > 24:  # ejemplo alto (tablón): más a la izquierda, lejos del nº de página
        ex, ey = ex - 26, 16.0
    p.append(f'<rect x="{ex}" y="{ey}" width="{ew}" height="{eh}" fill="none" '
             f'stroke="{AZUL}" stroke-width="0.4"/>')
    p.append(_ejemplo(tipo, ex, ey, ew, eh))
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
    ap.add_argument("--madera", action="store_true",
                    help="plantilla de la madera (tablones, bandas y adornos) en vez de la de piedras")
    ap.add_argument("--tablones", type=int, default=2, help="hojas de tablones (con --madera)")
    ap.add_argument("--bandas", type=int, default=1, help="hojas de bandas de hierro (con --madera)")
    ap.add_argument("--adornos", type=int, default=1, help="hojas de adornos (con --madera)")
    ap.add_argument("--suelos", action="store_true",
                    help="plantilla de los suelos (losas y losas especiales) en vez de la de piedras")
    ap.add_argument("--losas", type=int, default=2, help="hojas de losas (con --suelos)")
    ap.add_argument("--especiales", type=int, default=1, help="hojas de losas especiales (con --suelos)")
    a = ap.parse_args()
    if a.suelos:
        hojas = {"losas": a.losas, "losas_especiales": a.especiales}
        nombre = "plantilla-suelos"
    elif a.madera:
        hojas = {"tablones": a.tablones, "bandas": a.bandas, "adornos": a.adornos}
        nombre = "plantilla-madera"
    else:
        hojas = {"piedras": a.piedras, "sorpresas": a.sorpresas}
        nombre = "plantilla-piedras"

    tmp = os.path.join(comun.DIR_TMP, nombre.replace("-", "_"))
    os.makedirs(tmp, exist_ok=True)
    os.makedirs(comun.DIR_IN, exist_ok=True)
    tipos = [t for t, n in hojas.items() for _ in range(n)]
    pdfs = []
    for n, tipo in enumerate(tipos, 1):
        svg = os.path.join(tmp, f"pagina{n:02d}.svg")
        with open(svg, "w", encoding="utf-8") as f:
            f.write(pagina(tipo, n, len(tipos)))
        pdf = svg[:-4] + ".pdf"
        subprocess.run(["rsvg-convert", "-f", "pdf", "-o", pdf, svg], check=True)
        pdfs.append(pdf)
    salida = os.path.join(comun.DIR_IN, nombre + ".pdf")
    subprocess.run(["pdfunite", *pdfs, salida], check=True)
    cuenta = ", ".join(f"{len(casillas(t)) * n} {t}" for t, n in hojas.items())
    print(f"{salida}: {len(tipos)} páginas ({cuenta})")


if __name__ == "__main__":
    main()
