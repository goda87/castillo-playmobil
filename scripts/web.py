"""Paso 5b: web del proyecto (sitio estático) → out/web/.

Cuatro páginas con enlaces relativos (funciona en cualquier carpeta del
servidor y abriendo index.html en local):

  index.html          vídeo de la animación (de YouTube si hay enlace en
                      web/web.ini; si no, el MP4 del build), descripción
                      (web/inicio.html) y cifras del manifiesto
  instrucciones.html  descargas (PDF, SVG sueltos y en .zip), mapa de
                      tableros, lista de piezas y los pasos de montaje con
                      las mismas imágenes y textos que el PDF
  tutorial.html       tutorial para rehacer el modelo en FreeCAD: descarga
                      del PDF, capítulos con su isométrica y los parámetros
                      (sale del paso `tutorial`)
  galeria.html        fotos y vídeos del montaje real (web/galeria/)

Las imágenes y vídeos se convierten con ffmpeg (WebP / MP4 H.264) y solo se
rehacen si el original es más reciente; los ficheros que ya no se generan
se borran de out/web/.

Lo relativo al PDF va entre <!--pdf--> y <!--/pdf--> para que
publicar_web.py --sin-pdf lo quite al subir.

Salida: out/web/. Uso: python3 scripts/web.py
Ver en local: python3 -m http.server -d out/web
Publicar:     python3 scripts/publicar_web.py
"""

import datetime
import os
import re
import shutil
import subprocess
import sys
import unicodedata
import zipfile
from html import escape

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comun  # noqa: E402
import instrucciones  # noqa: E402

TITULO = "Castillo gótico Playmobil"
IMAGENES = {".jpg", ".jpeg", ".png", ".webp"}
VIDEOS = {".mp4", ".mov", ".m4v", ".webm", ".mkv", ".avi"}
ANCHO_FOTO, ANCHO_MINIATURA, ANCHO_PASO = 1600, 600, 1000
ALTO_VIDEO_MAX = 1080

# Todo lo que se escribe en out/web; al final se borra lo demás.
generados = set()


def ruta_web(rel):
    generados.add(rel)
    destino = os.path.join(comun.DIR_WEB, rel)
    os.makedirs(os.path.dirname(destino), exist_ok=True)
    return destino


def actualizado(origen, destino):
    return os.path.exists(destino) and os.path.getmtime(destino) >= os.path.getmtime(origen)


def ffmpeg(*args):
    subprocess.run(["ffmpeg", "-v", "error", "-y", *args], check=True)


def copiar(origen, rel):
    destino = ruta_web(rel)
    if not actualizado(origen, destino):
        shutil.copy2(origen, destino)
    return rel


def escribir(rel, contenido):
    with open(ruta_web(rel), "w", encoding="utf-8") as f:
        f.write(contenido)


def imagen_webp(origen, rel, ancho, calidad=82):
    destino = ruta_web(rel)
    if not actualizado(origen, destino):
        ffmpeg("-i", origen, "-frames:v", "1", "-vf", f"scale='min({ancho},iw)':-1",
               "-c:v", "libwebp", "-quality", str(calidad), destino)
    return rel


def video_mp4(origen, rel):
    """Vídeo apto para navegadores: H.264 + AAC, ≤ 1080p, con faststart."""
    destino = ruta_web(rel)
    if not actualizado(origen, destino):
        ffmpeg("-i", origen, "-vf", f"scale=-2:'min({ALTO_VIDEO_MAX},ih)'", "-c:v", "libx264",
               "-preset", "slow", "-crf", "24", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k",
               "-movflags", "+faststart", destino)
    return rel


def video_portada(origen, rel):
    """La animación para la portada, con faststart: tal cual si cabe en
    `max_mb` (web/web.ini); si no, recomprimida en dos pasadas a ese tamaño
    (el hosting tiene poco espacio)."""
    destino = ruta_web(rel)
    limite = comun.video_web_max_mb() * 1e6
    if actualizado(origen, destino) and os.path.getsize(destino) <= limite:
        return rel
    if os.path.getsize(origen) <= limite:
        ffmpeg("-i", origen, "-c", "copy", "-movflags", "+faststart", destino)
        return rel
    duracion = float(subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", origen],
        capture_output=True, text=True, check=True).stdout)
    kbps = int(limite * 8 / duracion / 1000 * 0.95)  # 5 % de margen (contenedor y desvío del codificador)
    registro = os.path.join(comun.DIR_TMP, "video_web")
    comunes = ["-i", origen, "-an", "-c:v", "libx264", "-preset", "slow", "-b:v", f"{kbps}k",
               "-pix_fmt", "yuv420p", "-passlogfile", registro]
    ffmpeg(*comunes, "-pass", "1", "-f", "mp4", os.devnull)
    ffmpeg(*comunes, "-pass", "2", "-movflags", "+faststart", destino)
    print(f"Vídeo de la portada recomprimido a {kbps} kb/s: {tam_legible(destino)}")
    return rel


def fotograma(origen, rel, ancho):
    """Miniatura de un vídeo (segundo 1, o el primero si dura menos)."""
    destino = ruta_web(rel)
    if not actualizado(origen, destino):
        for t in ("1", "0"):
            ffmpeg("-ss", t, "-i", origen, "-frames:v", "1", "-vf", f"scale='min({ancho},iw)':-1",
                   "-c:v", "libwebp", "-quality", "80", destino)
            if os.path.exists(destino) and os.path.getsize(destino):
                break
    return rel


def slug(nombre):
    s = unicodedata.normalize("NFKD", nombre).encode("ascii", "ignore").decode()
    return re.sub(r"[^A-Za-z0-9._-]+", "-", s).strip("-").lower() or "fichero"


def tam_legible(ruta):
    n = os.path.getsize(ruta)
    return f"{n / 1e6:.1f} MB" if n >= 1e6 else f"{n / 1e3:.0f} kB"


def pagina(activa, titulo, cuerpo, pie, antes_main=""):
    enlaces = [("index.html", "Inicio"), ("instrucciones.html", "Instrucciones"),
               ("tutorial.html", "Tutorial FreeCAD"), ("galeria.html", "Galería")]
    nav = "".join(f'<a href="{h}"' + (' aria-current="page"' if h == activa else "") + f">{t}</a>"
                  for h, t in enlaces)
    return f"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(titulo)}</title>
<meta name="description" content="Castillo gótico de madera cortada con láser a escala Playmobil: instrucciones de montaje, planos de corte y galería.">
<link rel="stylesheet" href="estilo.css">
</head>
<body>
<header class="cabecera"><div class="dentro">
<a class="marca" href="index.html">Castillo gótico<small>Escala Playmobil · madera cortada con láser</small></a>
<nav>{nav}</nav>
</div></header>
{antes_main}<main class="dentro">
{cuerpo}
</main>
<footer><div class="dentro">{pie}</div></footer>
</body>
</html>
"""


def encabezado(es, en, ancla=""):
    ident = f' id="{ancla}"' if ancla else ""
    return f'<h2{ident}>{escape(es)}</h2><p class="en">{escape(en)}</p><hr class="raya">'


# --- Contenidos --------------------------------------------------------------

def preparar_descargas(man):
    """PDF de instrucciones y del tutorial, SVG de corte y un .zip con todos los SVG."""
    pdf = os.path.join(comun.DIR_PDF, "instrucciones-montaje.pdf")
    if not os.path.exists(pdf):
        raise SystemExit("Falta el PDF de instrucciones: ejecuta antes el paso 'pdf'.")
    copiar(pdf, "descargas/instrucciones-montaje.pdf")
    tutorial = os.path.join(comun.DIR_PDF, "tutorial-freecad.pdf")
    if not os.path.exists(tutorial) or "tutorial" not in man.get("salidas", {}):
        raise SystemExit("Falta el tutorial de FreeCAD: ejecuta antes el paso 'tutorial'.")
    copiar(tutorial, "descargas/tutorial-freecad.pdf")
    svgs = [os.path.join(comun.DIR_SVG, a) for a in comun.archivos_svg(man)]
    for s in svgs:
        copiar(s, f"descargas/svg/{os.path.basename(s)}")
    zip_rel = "descargas/castillo-svg.zip"
    destino = ruta_web(zip_rel)
    if not os.path.exists(destino) or any(not actualizado(s, destino) for s in svgs):
        with zipfile.ZipFile(destino, "w", zipfile.ZIP_DEFLATED) as z:
            for s in svgs:
                z.write(s, os.path.basename(s))
    return pdf, zip_rel


def mapas_tableros(man, por_id):
    """Miniatura de cada tablero con los números de pieza (como en el PDF)."""
    ancho = 180.0
    for hoja in man["hojas"]:
        alto = ancho * man["parametros"]["AltoHoja"] / man["parametros"]["AnchoHoja"]
        dib, alto_dib = instrucciones.mapa_hoja(0, 0, ancho, alto, hoja, por_id)
        escribir(f"media/tableros/{hoja['archivo']}",
                 f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="-1 -1 {ancho + 2:.2f} {alto_dib + 2:.2f}">'
                 f"{dib}</svg>")


def galeria():
    """Convierte las fotos y vídeos de web/galeria/ y devuelve sus elementos."""
    elementos = []
    if not os.path.isdir(comun.DIR_GALERIA):
        return elementos
    usados = set()
    for nombre in comun.progreso(sorted(os.listdir(comun.DIR_GALERIA)), "Galería", detalle=lambda n: n):
        origen = os.path.join(comun.DIR_GALERIA, nombre)
        base, ext = os.path.splitext(nombre)
        ext = ext.lower()
        if not os.path.isfile(origen) or nombre.startswith(".") or ext in {".txt", ".md"}:
            continue
        if ext not in IMAGENES | VIDEOS:
            print(f"AVISO galería: formato no admitido, se ignora {nombre}")
            continue
        s = slug(base)
        while s in usados:
            s += "-1"
        usados.add(s)
        pie = ""
        ruta_pie = os.path.join(comun.DIR_GALERIA, base + ".txt")
        if os.path.exists(ruta_pie):
            with open(ruta_pie, encoding="utf-8") as f:
                pie = f.read().strip()
        try:
            if ext in IMAGENES:
                el = {"tipo": "imagen", "src": imagen_webp(origen, f"galeria/{s}.webp", ANCHO_FOTO)}
                el["mini"] = imagen_webp(origen, f"galeria/miniaturas/{s}.webp", ANCHO_MINIATURA, 75)
            else:
                el = {"tipo": "video", "src": video_mp4(origen, f"galeria/{s}.mp4")}
                el["mini"] = fotograma(origen, f"galeria/miniaturas/{s}.webp", ANCHO_MINIATURA)
        except subprocess.CalledProcessError:
            print(f"AVISO galería: ffmpeg no ha podido convertir {nombre}, se ignora")
            continue
        el["pie"] = pie
        elementos.append(el)
    return elementos


def html_galeria(elementos):
    partes = ['<div class="galeria">']
    for el in elementos:
        pie = escape(el["pie"])
        play = '<span class="play">▶</span>' if el["tipo"] == "video" else ""
        partes.append(
            f'<figure><a href="{el["src"]}" data-tipo="{el["tipo"]}" data-pie="{pie}">'
            f'<img src="{el["mini"]}" alt="{pie or "Montaje del castillo"}" loading="lazy">{play}</a>'
            + (f"<figcaption>{pie}</figcaption>" if pie else "") + "</figure>")
    partes.append("</div>")
    return "".join(partes)


def cuerpo_tutorial(man):
    """Página del tutorial: presentación, descarga, capítulos con su isométrica y parámetros."""
    tut = man["salidas"]["tutorial"]
    dir_tut = os.path.join(comun.DIR_TMP, "tutorial")
    datos = comun.leer_json(os.path.join(dir_tut, "datos.json"))
    objetos = {c["clave"]: c["objetos"] for c in datos["capitulos"]}
    n_diseno = sum(1 for c in datos["capitulos"] if c["clave"] not in ("puertas", "puente", "asedio") for o in c["objetos"]
                   if o["type"] in ("Part::Extrusion", "Part::Mirroring", "Part::FeaturePython"))
    n_sketch = sum(1 for os_ in objetos.values() for o in os_ if "sketch" in o)
    pdf = os.path.join(comun.DIR_PDF, "tutorial-freecad.pdf")

    def pagina_pdf(entrada):
        return (f'<!--pdf--><span class="pag">pág. {entrada["pagina"]}</span><!--/pdf-->'
                if entrada.get("pagina") else "")

    tarjetas, otras = [], []
    for entrada in tut["indice"]:
        clave = entrada["id"]
        iso = os.path.join(dir_tut, "fig", f"iso_{clave}.svg")
        if clave in objetos and os.path.exists(iso):
            img = copiar(iso, f"media/tutorial/{clave}.svg")
            nombres = ", ".join(escape(o["label"]) for o in objetos[clave][:6])
            if len(objetos[clave]) > 6:
                nombres += f" y {len(objetos[clave]) - 6} más"
            tarjetas.append(
                f'<figure class="capitulo"><img src="{img}" alt="{escape(entrada["titulo"])}" loading="lazy">'
                f'<figcaption><b>{escape(entrada["titulo"])}</b>{pagina_pdf(entrada)}'
                f'<span>{nombres}</span></figcaption></figure>')
        else:
            otras.append(f"<li>{escape(entrada['titulo'])}{pagina_pdf(entrada)}</li>")
    final = copiar(os.path.join(dir_tut, "fig", "iso_final_todo.svg"), "media/tutorial/modelo.svg")
    parametros = []
    for vs in datos["varsets"]:
        if not vs["vars"]:
            continue
        filas = "".join(f"<tr><td><code>{escape(v['nombre'])}</code></td><td>{escape(v['valor'])}</td>"
                        f"<td>{escape(v['doc'])}</td></tr>" for v in vs["vars"])
        parametros.append(f"<details><summary><b>{escape(vs['label'])}</b> · {len(vs['vars'])} parámetros"
                          f'</summary><div class="tabla"><table><tr><th>Parámetro</th><th>Valor</th>'
                          f"<th>Descripción</th></tr>{filas}</table></div></details>")
    version = ".".join(datos["version"])
    return (
        encabezado("Tutorial de FreeCAD", "Rebuild the parametric model in FreeCAD, step by step")
        + '<div class="tutorial-intro">'
        f'<img src="{final}" alt="El modelo completo en FreeCAD" loading="lazy"><div>'
        "<p>El castillo está diseñado en <b>FreeCAD</b> como un modelo <b>paramétrico</b>: cada pieza de "
        "madera es un sketch extruido el grosor de la tabla, y todas las medidas salen de unos pocos "
        "parámetros. Si cambias la altura de una planta, todo el castillo se reajusta.</p>"
        f"<p>Este tutorial explica cómo reconstruirlo desde cero, a mano: los {len(datos['varsets'])} "
        f"conjuntos de parámetros, {n_sketch} sketches con cada vértice, cota y expresión, y los "
        f"{n_diseno} objetos de diseño (extrusiones, simetrías y matrices). Se genera automáticamente "
        f"desde el modelo, así que siempre coincide con el diseño actual (FreeCAD {escape(version)}).</p>"
        '<p class="en">A step-by-step guide, generated from the model itself, to rebuild every sketch, '
        "constraint and expression by hand.</p>"
        '<!--pdf--><div class="botones"><a class="boton" href="descargas/tutorial-freecad.pdf" download>'
        f"Tutorial en PDF ({tut['paginas']} págs., {tam_legible(pdf)})</a></div><!--/pdf-->"
        "</div></div>"
        + encabezado("Qué incluye", "Contents")
        + "<ul>" + "".join(otras) + "</ul>"
        + encabezado("Pieza a pieza", "Chapters — new parts in orange")
        + f'<div class="capitulos">{"".join(tarjetas)}</div>'
        + encabezado("Parámetros", "Parameters (VarSets)")
        + "<p>Los valores actuales del diseño. Cambia uno en FreeCAD, recalcula y vuelve a lanzar el "
        "build para obtener los nuevos planos de corte, instrucciones y este tutorial.</p>"
        + f'<div class="parametros">{"".join(parametros)}</div>')


VISOR = """
<dialog class="visor" id="visor"><button aria-label="Cerrar">×</button><div></div><p></p></dialog>
<script>
// Visor sencillo: abre la foto o el vídeo en grande sin salir de la página.
const visor = document.getElementById("visor");
const hueco = visor.querySelector("div"), pie = visor.querySelector("p");
document.querySelectorAll(".galeria a").forEach(a => a.addEventListener("click", e => {
  e.preventDefault();
  hueco.innerHTML = "";
  const el = document.createElement(a.dataset.tipo === "video" ? "video" : "img");
  el.src = a.getAttribute("href");
  if (a.dataset.tipo === "video") { el.controls = true; el.autoplay = true; el.playsInline = true; }
  else el.alt = a.dataset.pie;
  hueco.append(el);
  pie.textContent = a.dataset.pie;
  visor.showModal();
}));
visor.addEventListener("close", () => { hueco.innerHTML = ""; });
visor.addEventListener("click", e => { if (e.target === visor || e.target.tagName === "BUTTON") visor.close(); });
</script>
"""


def main():
    man = comun.leer_manifiesto()
    piezas = man["piezas"]
    por_id = {p["id"]: p for p in piezas}
    pasos = man["montaje"]["pasos"]
    dir_pasos = os.path.join(comun.DIR_TMP, "pasos")
    os.makedirs(comun.DIR_WEB, exist_ok=True)
    fecha = datetime.date.today().isoformat()
    version = instrucciones.version_git()
    pie = (f"{TITULO} · generado automáticamente desde el modelo de FreeCAD · "
           f"versión {escape(version)} · {fecha}")

    copiar(os.path.join(comun.FUENTE_WEB, "estilo.css"), "estilo.css")
    pdf, zip_rel = preparar_descargas(man)
    mapas_tableros(man, por_id)
    portada = imagen_webp(os.path.join(dir_pasos, "portada.png"), "media/portada.webp", 1400)
    fotos = galeria()

    # --- Inicio ---
    video = os.path.join(comun.DIR_VIDEO, "castillo.mp4")
    youtube = comun.youtube_video()
    if youtube:
        # youtube-nocookie: sin cookies de seguimiento hasta que se reproduce
        medio = (f'<iframe class="video" src="https://www.youtube-nocookie.com/embed/{youtube}?rel=0" '
                 f'title="Animación: del diseño al castillo montado" loading="lazy" '
                 f'allow="accelerometer; encrypted-media; gyroscope; picture-in-picture; web-share" '
                 f'referrerpolicy="strict-origin-when-cross-origin" allowfullscreen></iframe>')
        if os.path.exists(video):
            print(f"Vídeo de YouTube {youtube}: si has vuelto a renderizar {video}, "
                  "súbelo a YouTube y cambia el enlace en web/web.ini")
    elif os.path.exists(video):
        medio = (f'<video controls preload="metadata" playsinline poster="{portada}">'
                 f'<source src="{video_portada(video, "media/castillo.mp4")}" type="video/mp4"></video>')
    else:
        print("AVISO: no hay vídeo (out/video/castillo.mp4): la portada muestra la imagen fija")
        medio = f'<img src="{portada}" alt="El castillo montado">'
    with open(os.path.join(comun.FUENTE_WEB, "inicio.html"), encoding="utf-8") as f:
        descripcion = re.sub(r"<!--.*?-->", "", f.read(), flags=re.S).strip()
    grosores = sorted({h["grosor"] for h in man["hojas"]})
    cifras = [
        (len(piezas), "piezas de madera"),
        (len(man["grupos"]), "piezas distintas"),
        (len(man["hojas"]), f"tableros de {man['parametros']['AnchoHoja']:g} × "
                            f"{man['parametros']['AltoHoja']:g} mm"),
        (len(pasos), "pasos de montaje"),
        (" · ".join(f"{g:g}" for g in grosores), "grosores de madera (mm)"),
    ]
    muestra = html_galeria(fotos[-4:]) if fotos else ""
    hero = (f'<section class="hero"><div class="dentro"><h1>{TITULO}</h1>'
            f"<p>Un castillo de madera para jugar con figuras Playmobil · "
            f"<i>a laser-cut wooden castle for Playmobil figures</i></p>{medio}</div></section>\n")
    cuerpo = (
        encabezado("El proyecto", "About the project")
        + f'<div class="descripcion">{descripcion}</div>'
        + '<div class="cifras">' + "".join(f"<div class=\"cifra\"><b>{v}</b><span>{escape(t)}</span></div>"
                                           for v, t in cifras) + "</div>"
        + '<div class="secciones">'
        '<a class="seccion" href="instrucciones.html"><h3>Instrucciones de montaje</h3>'
        "<p>Paso a paso y planos de corte en SVG<!--pdf--> y el PDF para imprimir<!--/pdf-->.</p></a>"
        '<a class="seccion" href="tutorial.html"><h3>Tutorial de FreeCAD</h3>'
        "<p>Cómo rehacer el modelo paramétrico paso a paso, pieza a pieza.</p></a>"
        '<a class="seccion" href="galeria.html"><h3>Galería</h3>'
        f"<p>Fotos y vídeos del castillo real ({len(fotos)}).</p></a></div>"
        + (encabezado("Últimas fotos", "Latest photos") + muestra
           + '<p><a href="galeria.html">Ver toda la galería →</a></p>' + VISOR if fotos else ""))
    escribir("index.html", pagina("index.html", TITULO, cuerpo, pie, hero))

    # --- Instrucciones ---
    total_corte = sum(h["longitud_corte"] for h in man["hojas"]) / 1000
    filas_hojas = "".join(
        f"<tr><td>{h['indice'] + 1}</td><td>{h['grosor']:g} mm</td><td>{len(h['piezas'])}</td>"
        f"<td>{h['longitud_corte'] / 1000:.1f} m</td>"
        f'<td><a href="descargas/svg/{h["archivo"]}" download>{h["archivo"]}</a>'
        + (f'<br><a href="descargas/svg/{h["cara_b"]}" download>{h["cara_b"]}</a> '
           f'<small>(1.ª pasada, boca abajo)</small>' if h.get("cara_b") else "")
        + '</td></tr>'
        for h in man["hojas"])
    mapas = "".join(
        f'<figure><a href="descargas/svg/{h["archivo"]}"><img src="media/tableros/{h["archivo"]}" '
        f'alt="Tablero {h["indice"] + 1}" loading="lazy"></a><figcaption><b>Tablero {h["indice"] + 1}</b> · '
        f"{h['grosor']:g} mm · {len(h['piezas'])} piezas</figcaption></figure>"
        for h in man["hojas"])
    filas_piezas = []
    for g in man["grupos"]:
        hojas_g = sorted({por_id[i]["hoja"]["indice"] + 1 for i in g["piezas"]})
        filas_piezas.append(f"<tr><td class=\"num\">{g['numero']}</td><td>{escape(g['nombre'])}</td>"
                            f"<td>×{len(g['piezas'])}</td><td>{g['grosor']:g} mm</td>"
                            f"<td>{', '.join(map(str, hojas_g))}</td></tr>")
    bloques_pasos = []
    for paso in pasos:
        titulo, detalle, es, en, notas = instrucciones.textos_paso(paso, por_id)
        img = imagen_webp(os.path.join(dir_pasos, f"paso_{paso['numero']:03d}.png"),
                          f"media/pasos/paso_{paso['numero']:03d}.webp", ANCHO_PASO, 78)
        sub = (f'<span class="etiqueta">Subconjunto {escape(str(paso["contexto"]))} · se monta aparte</span>'
               if paso["contexto"] is not None else "")
        bloques_pasos.append(
            f'<article class="paso" id="paso-{paso["numero"]}"><header>'
            f'<span class="circulo">{paso["numero"]}</span><div>{sub}<h3>{escape(titulo)}</h3>'
            f'<p class="detalle">{escape(detalle)} · {escape(es)}</p>'
            f'<p class="en">{escape(en[0].upper() + en[1:])}</p></div></header>'
            f'<img src="{img}" alt="Paso {paso["numero"]}: {escape(titulo)}" loading="lazy">'
            + ("<ul>" + "".join(f"<li>{escape(n)}</li>" for n in notas) + "</ul>" if notas else "")
            + "</article>")
    indice = "".join(f'<a href="#paso-{p["numero"]}">{p["numero"]}</a>' for p in pasos)
    cuerpo = (
        encabezado("Descargas", "Downloads", "descargas")
        + '<div class="botones">'
        f'<!--pdf--><a class="boton" href="descargas/instrucciones-montaje.pdf" download>Instrucciones en PDF '
        f"({man['salidas']['pdf']['paginas']} págs., {tam_legible(pdf)})</a><!--/pdf-->"
        f'<a class="boton secundario" href="{zip_rel}" download>Todos los planos de corte (.zip, '
        f"{tam_legible(os.path.join(comun.DIR_WEB, zip_rel))})</a></div>"
        f"<p>Un SVG por tablero de {man['parametros']['AnchoHoja']:g} × {man['parametros']['AltoHoja']:g} mm "
        f"(unidades en mm). Rojo: corte · azul: marcado (números de pieza). Kerf "
        f"{man['parametros']['Kerf']:g} mm. Longitud total de corte: {total_corte:.0f} m.</p>"
        '<div class="tabla"><table><tr><th>Tablero</th><th>Grosor</th><th>Piezas</th><th>Corte</th>'
        f"<th>Fichero</th></tr>{filas_hojas}</table></div>"
        + encabezado("Mapa de tableros", "Board layout — find each part by its number", "tableros")
        + f'<div class="tableros">{mapas}</div>'
        + "<details><summary>Lista de piezas · Parts list "
        f"({len(man['grupos'])} distintas, {len(piezas)} en total)</summary>"
        '<div class="tabla"><table><tr><th>Nº</th><th>Pieza</th><th>Cant.</th><th>Grosor</th>'
        f"<th>Tablero</th></tr>{''.join(filas_piezas)}</table></div></details>"
        + encabezado("Antes de empezar", "Before you start")
        + "<ul>"
        "<li>El montaje lo hace un adulto. Hay piezas pequeñas: no apto para menores de 3 años.</li>"
        "<li>Lija los cantos quemados por el láser para evitar astillas.</li>"
        "<li>Cada pieza tiene su número grabado junto a ella en el tablero (las piezas iguales "
        "comparten número).</li>"
        "<li>Prueba cada encaje en seco antes de encolar; las piezas nuevas de cada paso salen en "
        "naranja con la dirección en la que entran.</li></ul>"
        + encabezado("Montaje paso a paso", "Step-by-step assembly", "pasos")
        + f'<nav class="indice-pasos" aria-label="Pasos">{indice}</nav>'
        + f'<div class="pasos">{"".join(bloques_pasos)}</div>')
    escribir("instrucciones.html", pagina("instrucciones.html", f"Instrucciones · {TITULO}", cuerpo, pie))

    # --- Tutorial de FreeCAD ---
    escribir("tutorial.html", pagina("tutorial.html", f"Tutorial FreeCAD · {TITULO}",
                                     cuerpo_tutorial(man), pie))

    # --- Galería ---
    if fotos:
        contenido = html_galeria(fotos) + VISOR
    else:
        contenido = ('<p class="vacio">Todavía no hay fotos del montaje real. '
                     "<i>No photos yet — coming soon.</i></p>")
    cuerpo = encabezado("Galería", "Photos and videos of the real build") + contenido
    escribir("galeria.html", pagina("galeria.html", f"Galería · {TITULO}", cuerpo, pie))

    # Limpieza: fuera lo que ya no se genera (fotos borradas, tableros que desaparecen…)
    for raiz, dirs, ficheros in os.walk(comun.DIR_WEB, topdown=False):
        for f in ficheros:
            rel = os.path.relpath(os.path.join(raiz, f), comun.DIR_WEB).replace(os.sep, "/")
            if rel not in generados:
                os.remove(os.path.join(raiz, f))
        if raiz != comun.DIR_WEB and not os.listdir(raiz):
            os.rmdir(raiz)

    total = sum(os.path.getsize(os.path.join(comun.DIR_WEB, r)) for r in generados)
    man.setdefault("salidas", {})["web"] = {
        "directorio": comun.DIR_WEB, "paginas": ["index.html", "instrucciones.html", "tutorial.html", "galeria.html"],
        "archivos": len(generados), "galeria": len(fotos), "video": f"youtube:{youtube}" if youtube else os.path.exists(video),
        "bytes": total}
    comun.escribir_manifiesto(man)
    print(f"{comun.DIR_WEB}: 4 páginas, {len(generados)} ficheros ({total / 1e6:.1f} MB), "
          f"{len(fotos)} elementos en la galería")


if __name__ == "__main__":
    main()
