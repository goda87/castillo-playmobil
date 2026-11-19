"""Paso 5b: web del proyecto (sitio estático) → out/web/.

Cinco páginas con enlaces relativos (funciona en cualquier carpeta del
servidor y abriendo index.html en local; cortar.html necesita servirse por
http, p. ej. python3 -m http.server -d out/web):

  index.html          imagen fija del castillo montado (el render de la
                      portada de sus instrucciones; el vídeo de la animación
                      no se sube, ocupa demasiado), descripción
                      (web/inicio.html) y cifras del manifiesto
  instrucciones.html  descargas (un PDF de instrucciones por elemento) y los
                      pasos de montaje de cada elemento
                      con las mismas imágenes y textos que su PDF (salen de su
                      despiece, out/elementos/<elemento>/)
  tutorial.html       tutoriales para rehacer los modelos en FreeCAD, uno por
                      elemento: descarga del PDF, capítulos con su isométrica y
                      los parámetros (salen del despiece de cada elemento)
  galeria.html        fotos y vídeos del montaje real (web/galeria/)
  cortar.html         configurar un pedido (elementos, tablero, kerf, juego, corte
                      común), cortarlo y descargar los SVG: todo en el navegador.
                      Ejecuta cortar.py con Pyodide (Python en WebAssembly, desde
                      jsDelivr) en un worker (web/cortar.js: cortar.cortar_texto)
                      sobre el despiece publicado en
                      cortar/: programa.zip (scripts del corte y laser.ini),
                      elementos/<elemento>.zip (manifiesto, unidades e imágenes de
                      grabado) y <elemento>-vectorial.zip (trazos, solo si se pide
                      la versión vectorial), y datos.json (elementos, valores de
                      laser.ini y los pedidos de pedidos/)

Las imágenes y vídeos se convierten con ffmpeg (WebP / MP4 H.264) y solo se
rehacen si el original es más reciente; los ficheros que ya no se generan
se borran de out/web/.

Lo relativo al PDF va entre <!--pdf--> y <!--/pdf--> para que
publicar_web.py --sin-pdf lo quite al subir; lo de los tutoriales en PDF,
entre <!--pdf-tutorial--> y <!--/pdf-tutorial-->, que quita también
--no-tutoriales (no caben en la cuota del hosting).

Salida: out/web/. Uso: python3 scripts/web.py
Ver en local: python3 -m http.server -d out/web
Publicar:     python3 scripts/publicar_web.py
"""

import datetime
import hashlib
import json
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
# Pyodide (Python en WebAssembly) para cortar en el navegador: versión fija, desde jsDelivr
# (empaquetado ocuparía ~15 MB de los 50 del hosting).
PYODIDE = "https://cdn.jsdelivr.net/pyodide/v0.26.4/full/"
# Lo que necesita cortar.py en el navegador (grabado.py importa leer_piedras y plantilla_piedras).
SCRIPTS_CORTE = ["comun.py", "cortar.py", "nesting.py", "grabado.py",
                 "leer_piedras.py", "plantilla_piedras.py"]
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


def con_version(rel, fichero=None):
    """`rel?v=<huella>`: el enlace cambia cuando cambia el fichero (`fichero`, o el de out/web),
    así el navegador no usa uno viejo de su caché (el servidor no dice cuánto guardarlos) y
    cortar.js nunca se encuentra con datos de otra versión."""
    with open(fichero or ruta_web(rel), "rb") as f:
        return f"{rel}?v={hashlib.sha256(f.read()).hexdigest()[:10]}"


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
               ("cortar.html", "Cortar"), ("tutorial.html", "Tutorial FreeCAD"), ("galeria.html", "Galería")]
    nav = "".join(f'<a href="{h}"' + (' aria-current="page"' if h == activa else "") + f">{t}</a>"
                  for h, t in enlaces)
    return f"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(titulo)}</title>
<meta name="description" content="Castillo gótico de madera cortada con láser a escala Playmobil: instrucciones de montaje, planos de corte y galería.">
<link rel="stylesheet" href="{con_version("estilo.css", os.path.join(comun.FUENTE_WEB, "estilo.css"))}">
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
    """PDF de instrucciones y del tutorial de cada elemento. Devuelve las instrucciones:
    [(elemento, ruta del PDF, páginas)]. (Los SVG de corte salen de cortar.html, para
    cualquier pedido.)"""
    pdfs = []
    for i in man.get("instrucciones", []):
        pdf = os.path.join(comun.DIR_PDF, i["archivo"])
        if not os.path.exists(pdf):
            raise SystemExit(f"Falta {pdf}: ejecuta antes los pasos 'despiece' y 'corte'.")
        copiar(pdf, f"descargas/{i['archivo']}")
        pdfs.append((i["elemento"], pdf, i.get("paginas")))
    if not pdfs:
        raise SystemExit("El manifiesto no tiene instrucciones: ejecuta antes el paso 'corte'.")
    for t in man.get("tutoriales", []):
        pdf = os.path.join(comun.DIR_PDF, t["archivo"])
        if not os.path.exists(pdf):
            raise SystemExit(f"Falta {pdf}: ejecuta antes los pasos 'despiece' y 'corte'.")
        copiar(pdf, f"descargas/{t['archivo']}")
    if not man.get("tutoriales"):
        raise SystemExit("El manifiesto no tiene tutoriales: ejecuta antes el paso 'corte'.")
    return pdfs


def zip_fijo(rel, entradas):
    """out/web/<rel>: un .zip con `entradas` [(nombre en el zip, fichero)], con fecha fija: el
    mismo contenido da el mismo .zip y publicar_web.py no lo vuelve a subir. Solo se rehace si
    algún fichero es más reciente."""
    destino = ruta_web(rel)
    if os.path.exists(destino) and all(actualizado(f, destino) for _, f in entradas):
        return rel
    tmp = destino + ".tmp"
    with zipfile.ZipFile(tmp, "w") as z:
        for nombre, fichero in sorted(entradas):
            info = zipfile.ZipInfo(nombre, date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            with open(fichero, "rb") as f:
                z.writestr(info, f.read(), compresslevel=9)
    os.replace(tmp, destino)
    return rel


def preparar_cortador(pdfs):
    """out/web/cortar/: lo que necesita cortar.html para cortar en el navegador (ver el
    principio). Devuelve datos.json como dict."""
    entradas = [(f"scripts/{s}", os.path.join(comun.RAIZ, "scripts", s)) for s in SCRIPTS_CORTE]
    entradas.append(("laser.ini", comun.LASER_INI))
    programa = zip_fijo("cortar/programa.zip", entradas)
    con_pdf = {e: os.path.basename(pdf) for e, pdf, _ in pdfs}
    elementos = []
    for nombre, info in comun.ELEMENTOS.items():
        d = comun.dir_elemento(nombre)
        if not all(os.path.exists(os.path.join(d, f)) for f in ("manifest.json", "unidades.json")):
            print(f"AVISO: {nombre} sin despiece: no sale en cortar.html")
            continue
        man = comun.leer_json(os.path.join(d, "manifest.json"))
        planes = comun.leer_json(os.path.join(d, "unidades.json"))["planes"]
        imagenes = sorted({gi["archivo"] for pz in man["piezas"] for c in ("grabado_imagen", "grabado_imagen_b")
                           for gi in [pz.get(c)] if gi})
        datos_zip = zip_fijo(f"cortar/elementos/{nombre}.zip",
                             [(f, os.path.join(d, f)) for f in ["manifest.json", "unidades.json"] + imagenes])
        trazos = os.path.join(d, "grabado", "trazos.json")
        vectorial = zip_fijo(f"cortar/elementos/{nombre}-vectorial.zip",
                             [("grabado/trazos.json", trazos)]) if imagenes and os.path.exists(trazos) else None
        portada = os.path.join(d, "tmp", "pasos", "portada.png")
        caja = man["castillo"]["bbox"]
        elementos.append({
            "nombre": nombre, "titulo": info["titulo"], "titulo_en": info["titulo_en"],
            "prefijo": info["prefijo"], "piezas": len(man["piezas"]), "distintas": len(man.get("grupos", [])),
            "grosores": sorted({p["grosor"] for p in man["piezas"]}),
            "medidas": [round(caja[i + 3] - caja[i]) for i in range(3)],
            "grabado": bool(imagenes),
            "corte_comun": any(planes[m] != planes["no"] for m in ("parejas", "racimos")),
            "zip": con_version(datos_zip), "bytes": os.path.getsize(os.path.join(comun.DIR_WEB, datos_zip)),
            "vectorial": con_version(vectorial) if vectorial else None,
            "bytes_vectorial": os.path.getsize(os.path.join(comun.DIR_WEB, vectorial)) if vectorial else 0,
            "instrucciones": f"descargas/{con_pdf[nombre]}" if nombre in con_pdf else None,
            "imagen": imagen_webp(portada, f"media/elementos/{nombre}.webp", 480) if os.path.exists(portada) else None,
        })
    pedidos = {}
    for f in sorted(os.listdir(comun.DIR_PEDIDOS)):
        if f.endswith(".txt"):
            with open(os.path.join(comun.DIR_PEDIDOS, f), encoding="utf-8") as fh:
                pedidos[f[:-4]] = fh.read()
    laser = comun.leer_laser()
    datos = {"pyodide": PYODIDE, "programa": con_version(programa),
             # la versión de cortar.js que va con estos datos: si la página trae otra (de la caché
             # del navegador), se vuelve a cargar
             "cortar_js": con_version("cortar.js", os.path.join(comun.FUENTE_WEB, "cortar.js")).split("=")[1],
             "bytes_programa": os.path.getsize(os.path.join(comun.DIR_WEB, programa)),
             "laser": laser, "modos": list(comun.MODOS_CORTE_COMUN),
             # la madera y los tableros de cada grosor según laser.ini: lo que muestra el formulario
             # por defecto
             "maderas": {f"{g:g}": comun.madera_de(laser, g)
                         for g in sorted({g for e in elementos for g in e["grosores"]})},
             "real_max": comun.REAL_MAX, "tablero_min": comun.TABLERO_MIN,
             "minimo_separacion": comun.SEPARACION_MINIMA, "kerf_max": comun.KERF_MAX,
             "juego_max": comun.JUEGO_MAX, "opciones_pedido": list(comun.OPCIONES_PEDIDO),
             "elementos": elementos, "pedidos": pedidos}
    escribir("cortar/datos.json", json.dumps(datos, ensure_ascii=False, indent=1))
    copiar(os.path.join(comun.FUENTE_WEB, "cortar.js"), "cortar.js")
    return datos


def pasos_elemento(elemento):
    """(manifiesto del despiece del elemento, {id: pieza con el número visible}, carpeta de renders)."""
    d = comun.dir_elemento(elemento)
    man = comun.leer_json(os.path.join(d, "manifest.json"))
    por_id = {p["id"]: dict(p, numero=p.get("etiqueta", p["numero"])) for p in man["piezas"]}
    return man, por_id, os.path.join(d, "tmp", "pasos")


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


def seccion_tutorial(elemento, archivo):
    """Tutorial de un elemento: presentación, descarga, capítulos con su isométrica y sus
    parámetros (los VarSets propios; los compartidos salen en el del castillo)."""
    info = comun.ELEMENTOS[elemento]
    d = comun.dir_elemento(elemento)
    tut = comun.leer_json(os.path.join(d, "manifest.json"))["salidas"]["tutorial"]
    dir_tut = os.path.join(d, "tmp", "tutorial")
    datos = comun.leer_json(os.path.join(dir_tut, "datos.json"))
    objetos = {c["clave"]: c["objetos"] for c in datos["capitulos"]}
    n_diseno = sum(1 for c in datos["capitulos"] if c["clave"] not in ("puertas", "puente", "asedio") for o in c["objetos"]
                   if o["type"] in ("Part::Extrusion", "Part::Mirroring", "Part::FeaturePython"))
    n_sketch = sum(1 for os_ in objetos.values() for o in os_ if "sketch" in o)
    pdf = os.path.join(comun.DIR_PDF, archivo)

    def pagina_pdf(entrada):
        return (f'<!--pdf-tutorial--><span class="pag">pág. {entrada["pagina"]}</span><!--/pdf-tutorial-->'
                if entrada.get("pagina") else "")

    tarjetas, otras = [], []
    for entrada in tut["indice"]:
        clave = entrada["id"]
        iso = os.path.join(dir_tut, "fig", f"iso_{clave}.svg")
        if clave in objetos and os.path.exists(iso):
            img = copiar(iso, f"media/tutorial/{elemento}/{clave}.svg")
            nombres = ", ".join(escape(o["label"]) for o in objetos[clave][:6])
            if len(objetos[clave]) > 6:
                nombres += f" y {len(objetos[clave]) - 6} más"
            tarjetas.append(
                f'<figure class="capitulo"><img src="{img}" alt="{escape(entrada["titulo"])}" loading="lazy">'
                f'<figcaption><b>{escape(entrada["titulo"])}</b>{pagina_pdf(entrada)}'
                f'<span>{nombres}</span></figcaption></figure>')
        else:
            otras.append(f"<li>{escape(entrada['titulo'])}{pagina_pdf(entrada)}</li>")
    final = copiar(os.path.join(dir_tut, "fig", "iso_final_todo.svg"), f"media/tutorial/{elemento}/modelo.svg")
    parametros = []
    propios = [vs for vs in datos["varsets"] if vs["vars"] and not vs.get("compartido")]
    for vs in propios:
        filas = "".join(f"<tr><td><code>{escape(v['nombre'])}</code></td><td>{escape(v['valor'])}</td>"
                        f"<td>{escape(v['doc'])}</td></tr>" for v in vs["vars"])
        parametros.append(f"<details><summary><b>{escape(vs['label'])}</b> · {len(vs['vars'])} parámetros"
                          f'</summary><div class="tabla"><table><tr><th>Parámetro</th><th>Valor</th>'
                          f"<th>Descripción</th></tr>{filas}</table></div></details>")
    que = (f"los {len(propios)} conjuntos de parámetros, {n_sketch} sketches con cada vértice, cota y expresión, "
           f"y los {n_diseno} objetos de diseño (extrusiones, simetrías y matrices)" if n_diseno else
           f"sus {len(propios)} conjuntos de parámetros y cómo generar sus piezas con su script")
    return (
        encabezado(info["titulo"], f"{info['titulo_en']} · modelos/{elemento}.FCStd", f"tutorial-{elemento}")
        + '<div class="tutorial-intro">'
        f'<img src="{final}" alt="{escape(info["titulo"])} en FreeCAD" loading="lazy"><div>'
        f"<p>Cómo reconstruir <code>modelos/{elemento}.FCStd</code> desde cero, a mano: {que}.</p>"
        '<!--pdf-tutorial--><div class="botones">'
        f'<a class="boton" href="descargas/{archivo}" download>Tutorial de {escape(comun.titulo_en_frase(elemento))} '
        f"en PDF ({tut['paginas']} págs., {tam_legible(pdf)})</a></div><!--/pdf-tutorial-->"
        + ("<ul>" + "".join(otras) + "</ul>" if otras else "")
        + "</div></div>"
        + (f'<div class="capitulos">{"".join(tarjetas)}</div>' if tarjetas else "")
        + (f'<h3>Parámetros</h3><div class="parametros">{"".join(parametros)}</div>' if parametros else ""))


def cuerpo_tutorial(man):
    """Página de los tutoriales: presentación y una sección por elemento del pedido."""
    tutoriales = [(t["elemento"], t["archivo"]) for t in man["tutoriales"]]
    version = ".".join(comun.leer_json(os.path.join(comun.dir_elemento(tutoriales[0][0]), "tmp", "tutorial",
                                                    "datos.json"))["version"])
    indice = "".join(f'<a href="#tutorial-{e}">{escape(comun.ELEMENTOS[e]["titulo"])}</a>' for e, _ in tutoriales)
    return (
        encabezado("Tutoriales de FreeCAD", "Rebuild each parametric model in FreeCAD, step by step")
        + "<p>Cada juguete está diseñado en <b>FreeCAD</b> como un modelo <b>paramétrico</b>, en su propio "
        "fichero: cada pieza de madera es un sketch extruido el grosor de la tabla, y todas las medidas salen de "
        "unos pocos parámetros. Si cambias la altura de una planta del castillo, todo el castillo se reajusta.</p>"
        "<p>Cada tutorial explica cómo reconstruir un modelo desde cero, a mano. Se generan automáticamente "
        f"desde los modelos, así que siempre coinciden con el diseño actual (FreeCAD {escape(version)}).</p>"
        '<p class="en">Step-by-step guides, generated from the models themselves, to rebuild every sketch, '
        "constraint and expression by hand.</p>"
        + "<p>Con cada uno van sus parámetros (VarSets) con los valores actuales del diseño: cambia uno en "
        "FreeCAD, recalcula y vuelve a lanzar el build para obtener los nuevos planos de corte, instrucciones, "
        "tutoriales y vídeos. Los compartidos (<i>Madera</i>, <i>Laser</i>, <i>Silleria</i>…) salen con el "
        "castillo, que es donde se editan.</p>"
        f'<nav class="indice-pasos" aria-label="Tutoriales">{indice}</nav>'
        + "".join(seccion_tutorial(e, a) for e, a in tutoriales))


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
    # pasos de montaje de todo el pedido: los de cada elemento, por cada copia
    pasos = sum(len(pasos_elemento(p["elemento"])[0]["montaje"]["pasos"]) * p["cantidad"] for p in man["pedido"])
    os.makedirs(comun.DIR_WEB, exist_ok=True)
    fecha = datetime.date.today().isoformat()
    version = instrucciones.version_git()
    pie = (f"{TITULO} · generado automáticamente desde el modelo de FreeCAD · "
           f"versión {escape(version)} · {fecha}")

    copiar(os.path.join(comun.FUENTE_WEB, "estilo.css"), "estilo.css")
    pdfs = preparar_descargas(man)
    cortador = preparar_cortador(pdfs)
    elementos = [e for e, _, _ in pdfs]
    portada_el = "castillo" if "castillo" in elementos else elementos[0]
    portada = imagen_webp(os.path.join(pasos_elemento(portada_el)[2], "portada.png"), "media/portada.webp", 1400)
    fotos = galeria()

    # --- Inicio ---
    # Imagen fija, no el vídeo: el hosting tiene 50 MB y el MP4 pesa decenas.
    medio = f'<img src="{portada}" alt="El castillo montado · the assembled castle">'
    with open(os.path.join(comun.FUENTE_WEB, "inicio.html"), encoding="utf-8") as f:
        descripcion = re.sub(r"<!--.*?-->", "", f.read(), flags=re.S).strip()
    grosores = sorted({h["grosor"] for h in man["hojas"]})
    cifras = [
        (len(piezas), "piezas de madera"),
        (len(man["grupos"]), "piezas distintas"),
        (len(man["hojas"]), "tableros de " + " y ".join(f"{a:g} × {b:g}" for a, b in
                                                         sorted({(h["ancho"], h["alto"]) for h in man["hojas"]}))
         + " mm"),
        (pasos, "pasos de montaje"),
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
        '<a class="seccion" href="cortar.html"><h3>Cortar un pedido</h3>'
        "<p>Elige juguetes, tablero y láser y descarga los SVG para la cortadora.</p></a>"
        '<a class="seccion" href="tutorial.html"><h3>Tutoriales de FreeCAD</h3>'
        "<p>Cómo rehacer cada modelo paramétrico paso a paso, pieza a pieza.</p></a>"
        '<a class="seccion" href="galeria.html"><h3>Galería</h3>'
        f"<p>Fotos y vídeos del castillo real ({len(fotos)}).</p></a></div>"
        + (encabezado("Últimas fotos", "Latest photos") + muestra
           + '<p><a href="galeria.html">Ver toda la galería →</a></p>' + VISOR if fotos else ""))
    escribir("index.html", pagina("index.html", TITULO, cuerpo, pie, hero))

    # --- Instrucciones ---
    # Pasos de montaje de cada elemento, de su despiece (los mismos que su PDF)
    secciones_pasos, indice_elementos = [], []
    for elemento in elementos:
        info = comun.ELEMENTOS[elemento]
        man_e, por_id_e, dir_pasos_e = pasos_elemento(elemento)
        bloques = []
        for paso in man_e["montaje"]["pasos"]:
            titulo, detalle, es, en, notas = instrucciones.textos_paso(paso, por_id_e)
            n = paso["numero"]
            img = imagen_webp(os.path.join(dir_pasos_e, f"paso_{n:03d}.png"),
                              f"media/pasos/{elemento}/paso_{n:03d}.webp", ANCHO_PASO, 78)
            sub = (f'<span class="etiqueta">Subconjunto {escape(str(paso["contexto"]))} · se monta aparte</span>'
                   if paso["contexto"] is not None else "")
            bloques.append(
                f'<article class="paso" id="paso-{elemento}-{n}"><header>'
                f'<span class="circulo">{n}</span><div>{sub}<h3>{escape(titulo)}</h3>'
                f'<p class="detalle">{escape(detalle)} · {escape(es)}</p>'
                f'<p class="en">{escape(en[0].upper() + en[1:])}</p></div></header>'
                f'<img src="{img}" alt="{escape(info["titulo"])}, paso {n}: {escape(titulo)}" loading="lazy">'
                + ("<ul>" + "".join(f"<li>{escape(x)}</li>" for x in notas) + "</ul>" if notas else "")
                + "</article>")
        indice = "".join(f'<a href="#paso-{elemento}-{p["numero"]}">{p["numero"]}</a>'
                         for p in man_e["montaje"]["pasos"])
        indice_elementos.append(f'<a href="#montaje-{elemento}">{escape(info["titulo"])}</a>')
        secciones_pasos.append(
            encabezado(info["titulo"], info["titulo_en"], f"montaje-{elemento}")
            + f'<nav class="indice-pasos" aria-label="Pasos de {escape(info["titulo"])}">{indice}</nav>'
            + f'<div class="pasos">{"".join(bloques)}</div>')
    botones_pdf = "".join(
        f'<a class="boton" href="descargas/{os.path.basename(pdf)}" download>{escape(comun.ELEMENTOS[e]["titulo"])} '
        f"(PDF, {paginas} págs., {tam_legible(pdf)})</a>" for e, pdf, paginas in pdfs)
    cuerpo = (
        encabezado("Descargas", "Downloads", "descargas")
        + '<p>Instrucciones de montaje de cada juguete · <i>Assembly instructions for each toy</i>:</p>'
        + f'<!--pdf--><div class="botones">{botones_pdf}</div><!--/pdf-->'
        + '<p>Los <b>planos de corte</b> (SVG para la cortadora, con los números de pieza y el grabado) '
        'salen de <a href="cortar.html">Cortar</a>: elige los juguetes —o el pedido completo— y el tablero, '
        'y descárgalos. <i>The SVG cutting files come from the Cut page, for any order.</i></p>'
        + encabezado("Antes de empezar", "Before you start")
        + "<ul>"
        "<li>El montaje lo hace un adulto. Hay piezas pequeñas: no apto para menores de 3 años.</li>"
        "<li>Lija los cantos quemados por el láser para evitar astillas.</li>"
        "<li>Cada pieza tiene su número grabado junto a ella en el tablero (las piezas iguales "
        "comparten número). Los de los juguetes sueltos llevan delante una letra (S = silla, "
        "B = banco, M = mesa, AB = abrevadero, P = parapeto, AR = ariete, BE = belén, AN = árbol de Navidad).</li>"
        "<li>Prueba cada encaje en seco antes de encolar; las piezas nuevas de cada paso salen en "
        "naranja con la dirección en la que entran.</li></ul>"
        + encabezado("Montaje paso a paso", "Step-by-step assembly", "pasos")
        + f'<nav class="indice-pasos" aria-label="Elementos">{"".join(indice_elementos)}</nav>'
        + "".join(secciones_pasos))
    escribir("instrucciones.html", pagina("instrucciones.html", f"Instrucciones · {TITULO}", cuerpo, pie))

    # --- Tutorial de FreeCAD ---
    escribir("tutorial.html", pagina("tutorial.html", f"Tutorial FreeCAD · {TITULO}",
                                     cuerpo_tutorial(man), pie))

    # --- Cortar un pedido (en el navegador) ---
    mb_inicio = (cortador["bytes_programa"] + max(e["bytes"] for e in cortador["elementos"])) / 1e6 + 12
    with open(os.path.join(comun.FUENTE_WEB, "cortar.html"), encoding="utf-8") as f:
        formulario = re.sub(r"<!--(?!pdf|/pdf).*?-->", "", f.read(), flags=re.S).strip()
    cuerpo = (encabezado("Cortar un pedido", "Cut your own order")
              + formulario.replace("{mb_inicio}", f"{mb_inicio:.0f}").replace("{sep_min}", f"{comun.SEPARACION_MINIMA:g}"))
    cuerpo = cuerpo.replace('src="cortar.js"', f'src="{con_version("cortar.js")}"')
    escribir("cortar.html", pagina("cortar.html", f"Cortar · {TITULO}", cuerpo, pie))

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
        "directorio": comun.DIR_WEB,
        "paginas": ["index.html", "instrucciones.html", "cortar.html", "tutorial.html", "galeria.html"],
        "archivos": len(generados), "galeria": len(fotos), "bytes": total}
    comun.escribir_manifiesto(man)
    print(f"{comun.DIR_WEB}: 5 páginas, {len(generados)} ficheros ({total / 1e6:.1f} MB), "
          f"{len(fotos)} elementos en la galería")


if __name__ == "__main__":
    main()
