"""Paso `tutorial` del despiece: PDF para reconstruir a mano en FreeCAD el modelo de un
elemento (el castillo, la silla…).

1. Ejecuta tutorial_datos.py con freecadcmd: datos y figuras del modelo en
   <carpeta del elemento>/tmp/tutorial/ (se puede saltar con --sin-datos si ya están).
2. Maqueta un HTML (portada, técnicas, VarSets y una ficha por objeto de
   diseño: sketch con vértices y cotas, extrusión, simetría o array).
3. Lo imprime a PDF con Chromium/Chrome sin cabeza, dos veces: la primera
   para saber en qué página empieza cada capítulo y ponerla en el índice.

Salida: pdf/tutorial-<elemento>.pdf y `salidas.tutorial` en el manifiesto del elemento
(páginas e índice con la página de cada capítulo, que usa la web).
Uso (lo lanza despiece.py): CASTILLO_ELEMENTO=silla CASTILLO_OUT=out/elementos/silla
python3 scripts/tutorial.py [--sin-datos]
"""
import datetime
import html
import os
import re
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comun  # noqa: E402

DIR = os.path.dirname(os.path.abspath(__file__))
ELEMENTO = comun.ELEMENTO
DIR_TUTORIAL = os.path.join(comun.DIR_TMP, "tutorial")
HTML = os.path.join(DIR_TUTORIAL, "tutorial.html")
PDF = os.path.join(comun.DIR_PDF, f"tutorial-{ELEMENTO}.pdf")
# render de Blender de las instrucciones del elemento (paso `pasos` de su despiece)
PORTADA = os.path.join(comun.DIR_TMP, "pasos", "portada.png")
NAVEGADORES = ["chromium", "google-chrome-stable", "google-chrome", "chrome"]
D = {}  # datos.json (se carga en main)
PAGINAS = {}  # nº de capítulo del índice → página

E = html.escape
# Capítulos generados por script: no se dibujan a mano, se listan en «scripts».
GENERADOS = ("puertas", "puente", "asedio", "belen", "arbol")
# Juguetes sueltos que genera un script: capítulo del grupo → (grupo, script)
GENERADORES = {"asedio": ("Asedio", "crear_asedio.py"), "belen": ("Belen", "crear_belen.py"),
               "arbol": ("Arbol", "crear_arbol.py")}
CASTILLO = ELEMENTO == "castillo"
TITULO = comun.ELEMENTOS[ELEMENTO]["titulo"]
TITULO_EN = comun.ELEMENTOS[ELEMENTO]["titulo_en"]
MODELO = f"modelos/{ELEMENTO}.FCStd"


def version_git():
    try:
        return subprocess.run(["git", "describe", "--always", "--dirty"], cwd=comun.RAIZ,
                              capture_output=True, text=True).stdout.strip() or "sin git"
    except OSError:
        return "sin git"


def param(varset, nombre):
    """Valor numérico de un parámetro de un VarSet (None si no existe)."""
    for vs in D["varsets"]:
        if vs["label"] == varset:
            for v in vs["vars"]:
                if v["nombre"] == nombre:
                    return v["num"]
    return None


def mm(x):
    return "?" if x is None else f"{x:g}".replace(".", ",")


def expr_html(e):
    """Resalta <<VarSet>>.Parametro dentro de una expresión."""
    t = E(e)
    t = re.sub(r"&lt;&lt;([^&]+)&gt;&gt;\.(\w+)", r'<span class="vs">&lt;&lt;\1&gt;&gt;</span>.<b>\2</b>', t)
    return f'<code class="ex">{t}</code>'


def num(v):
    if isinstance(v, str):
        return v.replace(",00 ", " ").replace(",", ",")
    return f"{v:g}".replace(".", ",")


def vec(v):
    return "(" + "; ".join(num(round(x, 3)) for x in v) + ")"


# ---------------------------------------------------------------------------
# Descripción de la colocación de un sketch
PLANOS = {
    ("+X", "+Y", "+Z"): ("XY", "horizontal, visto desde arriba", False),
    ("+X", "+Z", "−Y"): ("XZ", "vertical, visto desde delante", False),
    ("+Y", "+Z", "+X"): ("YZ", "vertical, visto desde la derecha", False),
    ("−Y", "+Z", "−X"): ("YZ", "vertical, visto desde la izquierda", True),
}

TRAD_EXPR_PROP = {
    ".Placement.Base.x": "Placement → Posición → x",
    ".Placement.Base.y": "Placement → Posición → y",
    ".Placement.Base.z": "Placement → Posición → z",
    ".AttachmentOffset.Base.z": "Attachment Offset → Posición → z",
    ".Base.x": "Base → x",
    ".Base.y": "Base → y",
    ".IntervalX.x": "Interval X → x",
    ".IntervalY.y": "Interval Y → y",
    "NumberY": "Number Y",
    "LengthFwd": "Length Fwd (longitud adelante)",
    "LengthRev": "Length Rev (longitud atrás)",
    "Length": "Length", "Width": "Width", "Height": "Height", "Radius": "Radius",
}


def tabla_expr(expr, extra=""):
    if not expr:
        return ""
    filas = "".join(f"<tr><td>{E(TRAD_EXPR_PROP.get(a, a))}</td><td>{expr_html(e)}</td></tr>"
                    for a, e in expr.items())
    return f'<table class="kv"><tr><th>Propiedad {extra}</th><th>Expresión</th></tr>{filas}</table>'


def paso_sketch(sk):
    ejes = tuple(sk["ejes"])
    plano, desc, inv = PLANOS.get(ejes, ("?", "", False))
    p = sk["placement"]
    out = []
    if sk["map"] == "Deactivated":
        out.append(
            f"<li><b>Crea el sketch</b> <i>{E(sk['label'])}</i>: sin nada seleccionado, "
            f"<span class='cmd'>Sketcher → Crear boceto</span> (Sketcher_NewSketch) y elige la orientación "
            f"<b>plano {plano}</b>{' con <b>Dirección inversa</b>' if inv else ''} ({desc}). "
            f"Sal del sketch y renómbralo (<kbd>F2</kbd>).</li>")
        rot = ("sin rotación" if p["angle"] == 0 else
               f"eje ({sk['eje_entero']}), ángulo {num(p['angle'])}°")
        out.append(
            f"<li><b>Colócalo</b> en la vista de propiedades → <i>Placement</i>: posición "
            f"{vec(p['pos'])} mm, rotación {rot}. Así la <i>x</i> del sketch es el eje "
            f"<b>{ejes[0]}</b> global, su <i>y</i> es <b>{ejes[1]}</b> y la normal apunta a "
            f"<b>{ejes[2]}</b>.")
        if sk["otras_expr"]:
            out.append(" Liga la posición a los parámetros con estas expresiones:" + tabla_expr(sk["otras_expr"]))
        out.append("</li>")
    else:
        sop = sk["soporte"][0] if sk["soporte"] else ["?", ["?"]]
        if sop[0] == "Origin":
            out.append(
                f"<li><b>Crea el sketch</b> <i>{E(sk['label'])}</i> sobre el plano "
                f"<b>{E(sop[1][0].replace('_Plane', ''))}</b> del origen (modo de anclaje "
                f"<i>FlatFace</i> / <i>Plano</i>). Es un plano {desc}.")
            off = sk["offset"]
            if any(off["pos"]):
                out.append(f" En <i>Attachment Offset</i> pon la posición {vec(off['pos'])} mm; "
                           "como el plano XZ tiene su normal hacia −Y, un desplazamiento z negativo "
                           "lo lleva hacia +Y (hacia el fondo).")
            if sk["otras_expr"]:
                out.append(tabla_expr(sk["otras_expr"]))
            out.append("</li>")
        else:
            out.append(
                f"<li><b>Crea el sketch</b> <i>{E(sk['label'])}</i>. En el modelo original está "
                f"anclado a la cara <code>{E(sop[1][0])}</code> de <i>{E(sop[0])}</i>. Los nombres de "
                f"cara (FaceN) cambian si se edita la base (<i>problema de nombres topológicos</i>), así "
                f"que es más robusto crearlo <b>sin anclar</b> (orientación plano {plano}"
                f"{' con Dirección inversa' if inv else ''}) y darle esta <i>Placement</i>: posición "
                f"{vec(p['pos'])} mm, rotación "
                f"{'nula' if p['angle'] == 0 else 'eje (' + sk['eje_entero'] + '), ángulo ' + num(p['angle']) + '°'}"
                f". Resultado idéntico: x del sketch = <b>{ejes[0]}</b>, y = <b>{ejes[1]}</b>, "
                f"normal = <b>{ejes[2]}</b>.</li>")
    if sk["ext"]:
        for obj, aristas in sk["ext"]:
            out.append(
                f"<li><b>Geometría externa</b> (<span class='cmd'>Sketcher → Geometría externa</span>, Sketcher_External): "
                f"las aristas {', '.join(E(a) for a in aristas)} de <i>{E(obj)}</i> (dibujadas en "
                f"magenta punteado en la figura). Sirven de referencia para las cotas.</li>")
    return "".join(out)


def figura_sketch(sk):
    asp = sk["figura"]["aspect"]
    alto = min(150, 170 * asp)
    ancho = alto / asp
    return (f'<figure class="sk" style="width:{ancho:.0f}mm">'
            f'<img src="fig/sk_{sk["name"]}.svg" style="width:{ancho:.0f}mm;height:{alto:.0f}mm">'
            f'<figcaption>{E(sk["label"])} · {num(sk["figura"]["w"])} × {num(sk["figura"]["h"])} mm · '
            f'{sk["n_geo"]} elementos, {sk["n_restr"]} restricciones</figcaption></figure>')


def tabla_vertices(sk):
    vs = sk["vertices"]
    if not vs:
        return ""
    filas = []
    for v in vs:
        def celda(c):
            if not c:
                return '<td class="nd">—</td>'
            ex = expr_html(c["expr"]) if c["expr"] else '<span class="lit">número fijo</span>'
            return f'<td><b>{num(c["valor"])}</b> <span class="cn">#{c["n"]}</span><br>{ex}</td>'
        filas.append(f'<tr><td class="vn">{v["n"]}</td>{celda(v["x"])}{celda(v["y"])}</tr>')
    return ('<table class="vert"><thead><tr><th>V</th><th>x del sketch (mm) · Distancia horizontal</th>'
            '<th>y del sketch (mm) · Distancia vertical</th></tr></thead><tbody>'
            + "".join(filas) + "</tbody></table>")


def tabla_cotas(sk):
    cs = sk["cotas"]
    if not cs:
        return ""
    filas = []
    for c in cs:
        ex = expr_html(c["expr"]) if c["expr"] else '<span class="lit">número fijo</span>'
        nombre = f' <span class="cn">«{E(c["nombre"])}»</span>' if c["nombre"] else ""
        filas.append(f'<tr><td class="vn">{c["n"]}</td><td>{E(c["tipo"])}{nombre}<br>'
                     f'<span class="cn">{E(c["elems"])}</span></td><td><b>{E(num(c["valor"]))}</b></td><td>{ex}</td></tr>')
    return ('<table class="cotas"><thead><tr><th>#</th><th>Tipo · elementos</th><th>Valor</th>'
            '<th>Expresión</th></tr></thead><tbody>' + "".join(filas) + "</tbody></table>")


def resumen_geom(sk):
    g = ", ".join(f"{n} {E(k)}" for k, n in sk["tipos_geo"].items())
    r = ", ".join(f"{n} {E(k.lower())}" for k, n in sorted(sk["geom_restr"].items(), key=lambda x: -x[1]))
    return g, r


def seccion_extrusion(o, idx):
    sk = o["sketch"]
    g, r = resumen_geom(sk)
    nv, nc = len(sk["vertices"]), len(sk["cotas"])
    h = [f'<section class="pieza"><h3><span class="idx">{idx}</span>{E(o["label"])}'
         f'<span class="tag">Extrusión · {E(num(o.get("Grosor", "")))}'
         f'{" · desmontable" if o.get("Desmontable") == "True" else ""}'
         f'{" · oculta (base de un array o simetría)" if not o["visible"] else ""}</span></h3>']
    h.append("<ol class='pasos'>")
    h.append(paso_sketch(sk))
    h.append(f"<li><b>Dibuja</b> la geometría de la figura: {g}. Usa la polilínea "
             f"(<kbd>M</kbd> alterna tramo recto / arco) y dibuja en azul punteado lo que sea de "
             f"construcción (<span class='cmd'>Sketcher → Modo construcción</span>, Sketcher_ToggleConstruction).</li>")
    if any(k.startswith("B-splines") for k in sk["tipos_geo"]):
        h.append("<li><b>Curvas B-spline</b>: dibújalas con <span class='cmd'>Sketcher → B-spline por puntos de "
                 "control</span> (Sketcher_CreateBSpline). FreeCAD crea automáticamente un círculo de construcción "
                 "en cada punto de control; sus centros son vértices de la tabla y se fijan igual que los demás. "
                 "Las restricciones de alineación interna y de peso las añade FreeCAD solo.</li>")
    txt = ["<li><b>Restringe</b>. "]
    if r:
        txt.append(f"Geométricas (las más se ponen solas al dibujar): {r}. ")
    if nv:
        txt.append(f"Después fija los <b>{nv} vértices</b> numerados en magenta con su "
                   f"<i>Distancia horizontal</i> y <i>vertical</i> desde el origen (tabla de vértices): "
                   f"lo más rápido es seleccionar el punto y usar <span class='cmd'>Restricción de bloqueo</span> (Sketcher_ConstrainLock) "
                   f"(crea las dos cotas a la vez) y luego escribir la expresión en cada una. ")
    if nc:
        txt.append(f"Añade las <b>{nc} cotas</b> señaladas con círculos (naranja = con expresión, "
                   f"verde = número fijo). ")
    txt.append("El sketch debe quedar <b>totalmente restringido</b> (verde, «0 grados de libertad»).</li>")
    h.append("".join(txt))
    # extrusión
    dirtxt = ("a lo largo de la <b>normal del sketch</b>" if o["DirMode"] == "Normal"
              else f"en dirección <b>personalizada</b> {vec(o['Dir'])}")
    lf, lr = o["LengthFwd"], o["LengthRev"]
    fwd_expr = o["expr"].get("LengthFwd")
    rev_expr = o["expr"].get("LengthRev")
    longs = []
    if not lf.startswith("0,00") or fwd_expr:
        longs.append(f"Longitud <i>adelante</i> = {expr_html(fwd_expr) if fwd_expr else '<b>' + num(lf) + '</b>'}")
    if not lr.startswith("0,00") or rev_expr:
        longs.append(f"Longitud <i>atrás</i> = {expr_html(rev_expr) if rev_expr else '<b>' + num(lr) + '</b>'}")
    h.append(f"<li><b>Extruye</b>: selecciona el sketch → <span class='cmd'>Part → Extruir</span> (Part_Extrude), {dirtxt} "
             f"(el modelo usa {vec(o['Dir'])}); {'; '.join(longs)}; marca <i>Crear sólido</i>. "
             f"Renombra el resultado a <b>{E(o['label'])}</b>.")
    if (not fwd_expr and not lf.startswith("0,00")) or (not rev_expr and not lr.startswith("0,00")):
        h.append(" <span class='nota'>En el fichero original este grosor es un número fijo; mejor usa la "
                 "expresión del VarSet <i>Madera</i> correspondiente para que siga al parámetro.</span>")
    otras = {k: v for k, v in o["expr"].items() if k not in ("LengthFwd", "LengthRev")}
    if otras:
        h.append(" Además, la extrusión (no el sketch) se desplaza con estas expresiones:" + tabla_expr(otras))
    if not o["visible"]:
        h.append(" Ocúltala (<kbd>Espacio</kbd>): solo sirve de base para la simetría o el array siguiente.")
    h.append("</li>")
    bb = o.get("bbox")
    if bb:
        h.append(f"<li><b>Comprueba</b>: caja envolvente X {num(bb[0])} … {num(bb[3])}, "
                 f"Y {num(bb[1])} … {num(bb[4])}, Z {num(bb[2])} … {num(bb[5])} mm.</li>")
    h.append("</ol>")
    h.append(figura_sketch(sk))
    if nv:
        h.append(f"<h4>Vértices de {E(sk['label'])}</h4>")
        h.append(tabla_vertices(sk))
    if nc:
        h.append(f"<h4>Cotas de {E(sk['label'])}</h4>")
        h.append(tabla_cotas(sk))
    h.append("</section>")
    return "".join(h)


def seccion_simetria(o, idx):
    n = o["Normal"]
    plano = {(1, 0, 0): "YZ", (0, 1, 0): "XZ", (0, 0, 1): "XY"}.get(tuple(int(round(x)) for x in n), "?")
    h = [f'<section class="pieza corta"><h3><span class="idx">{idx}</span>{E(o["label"])}'
         f'<span class="tag">Simetría de {E(o["Source"])}</span></h3><ol class="pasos">']
    h.append(f"<li>Selecciona <i>{E(o['Source'])}</i> → <span class='cmd'>Part → Simetría</span> (Part_Mirror). "
             f"Plano de simetría <b>{plano}</b> (normal {vec(n)}), punto base {vec(o['Base'])} mm. "
             f"Renombra a <b>{E(o['label'])}</b>.</li>")
    if o["expr"]:
        h.append("<li>Liga el punto base al diseño en la vista de propiedades:" + tabla_expr(o["expr"]) + "</li>")
    bb = o.get("bbox")
    if bb:
        h.append(f"<li><b>Comprueba</b>: X {num(bb[0])} … {num(bb[3])}, Y {num(bb[1])} … {num(bb[4])}, "
                 f"Z {num(bb[2])} … {num(bb[5])} mm.</li>")
    h.append("</ol></section>")
    return "".join(h)


def seccion_array(o, idx):
    h = [f'<section class="pieza corta"><h3><span class="idx">{idx}</span>{E(o["label"])}'
         f'<span class="tag">Array ortogonal de {E(o["Base"])}</span></h3><ol class="pasos">']
    ns = [o.get("NumberX"), o.get("NumberY"), o.get("NumberZ")]
    h.append(f"<li>Selecciona <i>{E(o['Base'])}</i> → <span class='cmd'>Draft → Herramientas de matriz → "
             f"Matriz</span> (Draft_OrthoArray). Número X/Y/Z = {' / '.join(ns)}; intervalo X {vec(o['IntervalX'])}, "
             f"Y {vec(o['IntervalY'])}. Desmarca <i>Fusionar</i> y <i>Matriz de enlaces</i> "
             f"(el modelo usa una matriz normal, no de enlaces). Renombra a <b>{E(o['label'])}</b>.</li>")
    if o["expr"]:
        h.append("<li>Expresiones en la vista de propiedades:" + tabla_expr(o["expr"]) + "</li>")
    bb = o.get("bbox")
    if bb:
        h.append(f"<li><b>Comprueba</b>: X {num(bb[0])} … {num(bb[3])}, Y {num(bb[1])} … {num(bb[4])}, "
                 f"Z {num(bb[2])} … {num(bb[5])} mm; {o.get('n_solidos', '?')} sólidos.</li>")
    h.append("</ol></section>")
    return "".join(h)


def seccion_primitiva(o, idx):
    tipo = {"Part::Box": "Cubo", "Part::Cylinder": "Cilindro", "Part::Compound": "Compuesto"}[o["type"]]
    cmd = {"Part::Box": "Part → Primitivas → Cubo", "Part::Cylinder": "Part → Primitivas → Cilindro",
           "Part::Compound": "Part → Compuesto → Crear compuesto"}[o["type"]]
    h = [f'<section class="pieza corta"><h3><span class="idx">{idx}</span>{E(o["label"])}'
         f'<span class="tag">{tipo}</span></h3><ol class="pasos">']
    if o["type"] == "Part::Compound":
        h.append(f"<li>Selecciona {', '.join('<i>' + E(x) + '</i>' for x in o['Links'])} → "
                 f"<span class='cmd'>{cmd}</span>. Renombra a <b>{E(o['label'])}</b>.</li>")
    else:
        h.append(f"<li><span class='cmd'>{cmd}</span>, renómbralo a <b>{E(o['label'])}</b> y "
                 f"ocúltalo (solo se ve a través de los compuestos).</li>")
    if o["placement"]["angle"]:
        h.append(f"<li>Rotación del <i>Placement</i>: eje ({o['eje_entero']}), ángulo {num(o['placement']['angle'])}°.</li>")
    if o["expr"]:
        h.append("<li>Expresiones:" + tabla_expr(o["expr"]) + "</li>")
    if o.get("Fabricacion") == "Referencia":
        h.append("<li>Tras etiquetar, su <i>Fabricacion</i> debe ser <b>Referencia</b>: el build lo ignora.</li>")
    h.append("</ol></section>")
    return "".join(h)


# ---------------------------------------------------------------------------
CSS = """
@page { size: A4; margin: 15mm 14mm 16mm 14mm;
  @bottom-center { content: counter(page); font: 8pt 'Fira Sans'; color: #7a6a5c; }
  @bottom-left { content: "PIE_PAGINA"; font: 7.5pt 'Fira Sans'; color: #a89888; }
}
@page portada { margin: 0; @bottom-center { content: none } @bottom-left { content: none } }
:root { --madera: #5a4636; --naranja: #e8710a; --tinta: #231d18; --suave: #f5efe8; --linea: #d9cfc4; }
* { box-sizing: border-box; }
html { font-family: 'Fira Sans', 'DejaVu Sans', sans-serif; font-size: 9.6pt; color: var(--tinta); line-height: 1.42; }
body { margin: 0; }
h1, h2, h3, h4 { color: var(--madera); line-height: 1.2; }
h1 { font-size: 21pt; margin: 0 0 4mm; border-bottom: 2.5px solid var(--naranja); padding-bottom: 2mm; }
h2 { font-size: 14pt; margin: 7mm 0 2.5mm; }
h3 { font-size: 11.5pt; margin: 6mm 0 2mm; display: flex; align-items: baseline; gap: 2.5mm; flex-wrap: wrap; }
h4 { font-size: 9.6pt; margin: 3.5mm 0 1.5mm; }
p { margin: 0 0 2.2mm; }
.capitulo { break-before: page; }
.idx { display: inline-block; background: var(--madera); color: #fff; border-radius: 3px; padding: 0.3mm 1.6mm; font-size: 9pt; }
.tag { font-size: 8pt; color: #8a7462; font-weight: normal; }
code, kbd { font-family: 'DejaVu Sans Mono', monospace; font-size: 0.86em; }
code { background: #f3ede6; padding: 0 0.6mm; border-radius: 2px; }
code.ex { background: none; padding: 0; color: #5b3a1a; word-break: break-word; }
code.ex .vs { color: #9a6a3a; }
kbd { border: 1px solid #bbb; border-bottom-width: 2px; border-radius: 3px; padding: 0 1mm; background: #fff; }
.cmd { font-weight: 600; color: #7a3e00; white-space: nowrap; }
ol.pasos { padding-left: 5.5mm; margin: 1mm 0 3mm; }
ol.pasos > li { margin-bottom: 1.4mm; }
table { border-collapse: collapse; width: 100%; margin: 1.5mm 0 3mm; font-size: 8.3pt; }
th { text-align: left; background: var(--suave); color: var(--madera); font-weight: 600; border-bottom: 1.5px solid var(--linea); padding: 1mm 1.5mm; }
td { border-bottom: 0.6px solid var(--linea); padding: 0.8mm 1.5mm; vertical-align: top; }
tr { break-inside: avoid; }
thead { display: table-header-group; }
table.kv { width: auto; margin: 1mm 0 1mm; font-size: 8pt; }
table.vert td, table.cotas td { font-size: 7.6pt; }
table.vert td.vn, table.cotas td.vn { color: #b0006e; font-weight: 700; width: 7mm; text-align: right; }
table.cotas td.vn { color: var(--naranja); }
table.cotas td:nth-child(2) { width: 34mm; } table.cotas td:nth-child(3) { width: 16mm; white-space: nowrap; }
table.vert td:nth-child(2) { width: 48%; }
td.nd { color: #aaa; }
.cn { color: #9a8a7a; font-size: 0.92em; }
.lit { color: #0a8; font-style: italic; }
figure { margin: 2mm auto 3mm; break-inside: avoid; }
figure img { display: block; border: 0.6px solid var(--linea); border-radius: 2px; }
figcaption { font-size: 7.8pt; color: #7a6a5c; text-align: center; margin-top: 1mm; }
figure.iso { width: 100%; }
figure.iso img { border: none; margin: 0 auto; }
.caja { background: var(--suave); border-left: 3px solid var(--madera); padding: 2.2mm 3mm; margin: 2.5mm 0 3.5mm; break-inside: avoid; }
.caja.aviso { border-left-color: var(--naranja); background: #fff4ea; }
.caja > :last-child { margin-bottom: 0; }
.nota { color: #9a4a00; }
section.pieza { margin-bottom: 3mm; }
section.pieza > h3 { break-after: avoid; }
section.corta { break-inside: avoid; }
.dos { columns: 2; column-gap: 7mm; }
.dos > * { break-inside: avoid; }
.leyenda span { display: inline-block; margin-right: 4mm; }
.sw { display: inline-block; width: 7mm; height: 0; border-top: 2px solid; vertical-align: middle; margin-right: 1mm; }
/* portada */
.portada { page: portada; height: 297mm; position: relative; background: #fbf8f4; overflow: hidden; }
.portada .img { position: absolute; left: 0; right: 0; top: 62mm; bottom: 40mm; background: center/contain no-repeat var(--portada); }
.portada .tit { position: absolute; top: 20mm; left: 18mm; right: 18mm; }
.portada .tit h1 { border: none; font-size: 30pt; margin: 0; color: var(--madera); }
.portada .tit .sub { font-size: 14pt; color: var(--naranja); margin-top: 1.5mm; }
.portada .tit .en { font-size: 10.5pt; color: #8a7462; margin-top: 1mm; }
.portada .pie { position: absolute; bottom: 16mm; left: 18mm; right: 18mm; font-size: 9pt; color: #7a6a5c; border-top: 1.5px solid var(--naranja); padding-top: 3mm; display: flex; justify-content: space-between; }
.indice ol { padding-left: 6mm; }
.indice li { margin-bottom: 1mm; }
.indice a { color: inherit; text-decoration: none; }
.indice .n { color: #8a7462; font-size: 0.9em; }
.indice li { display: flex; gap: 2mm; } .indice .pag { margin-left: auto; font-weight: 600; color: var(--madera); }
.indice ol { font-size: 10.5pt; }
"""


def pagina_indice(caps):
    items = []
    for i, (ident, titulo, n) in enumerate(caps, 1):
        pag = PAGINAS.get(str(i), "")
        items.append(f'<li><a href="#{ident}">{E(titulo)}</a> {f"<span class=n>· {n}</span>" if n else ""}'
                     f'<span class="pag">{pag}</span></li>')
    return f'<section class="capitulo indice"><h1>Contenido</h1><ol>{"".join(items)}</ol></section>'


def maquetar():
    fecha = datetime.date.today().strftime("%d/%m/%Y")
    caps_idx = []
    partes = []

    # portada
    titulo_portada = "Castillo gótico Playmobil" if CASTILLO else f"{E(TITULO)} · Castillo gótico Playmobil"
    partes.append(f"""
<section class="portada">
 <div class="tit"><h1>{titulo_portada}</h1>
 <div class="sub">Tutorial paso a paso para modelarlo en FreeCAD</div>
 <div class="en">{"" if CASTILLO else E(TITULO_EN) + " · "}Step-by-step guide to rebuild the parametric FreeCAD model</div></div>
 <div class="img"></div>
 <div class="pie"><span>Modelo: {MODELO} · FreeCAD {'.'.join(D['version'])}</span>
 <span>{fecha} · commit {E(version_git())}</span></div>
</section>""")

    # --- 1. Introducción
    caps_idx.append(("intro", "Qué vas a construir y cómo está organizado", ""))
    n_piezas = sum(1 for c in D["capitulos"] if c["clave"] not in GENERADOS for o in c["objetos"]
                   if o["type"] in ("Part::Extrusion", "Part::Mirroring", "Part::FeaturePython"))
    if CASTILLO:
        que = ("""<code>castillo.FCStd</code>, un castillo gótico de juguete para figuras Playmobil (≈ 75 mm),
hecho con <b>placas de madera cortadas con láser</b>. Cada juguete suelto (banco, mesa, silla, abrevadero,
parapeto y ariete), el belén para el árbol y el árbol de Navidad tienen su propio fichero y su propio
tutorial.""",
               "El castillo con sus puertas, el puente levadizo y la figura de referencia.",
               "si mañana cambias la altura de una planta, todo el castillo se reajusta solo",
               "las juntas de peine, los ficheros de corte, las puertas practicables, el puente levadizo y las "
               "etiquetas de fabricación")
    elif generado_por_script():
        de_que = {"belen": " en capas, un adorno de Navidad para colgar del árbol",
                  "arbol": " para las figuras del castillo gótico Playmobil, con su peana, bolas, "
                           "estrella y regalos"}.get(ELEMENTO, " de juguete para el castillo gótico Playmobil")
        que = (f"""<code>{ELEMENTO}.FCStd</code>: {E(comun.titulo_en_frase(ELEMENTO))}{de_que},
hecho con <b>placas de madera cortadas con láser</b>. Una sola unidad: cuántas se cortan lo decide el pedido.
Sus piezas las genera <code>scripts/{generador()[1]}</code> a partir de su VarSet: aquí se explica qué
parámetros tiene y cómo generarlo.""",
               f"{TITULO} montado.", "si cambias una medida de su VarSet y lo vuelves a generar, todo se reajusta",
               "sus piezas (las genera un script), las juntas de peine, los ficheros de corte y las etiquetas de "
               "fabricación")
    else:
        que = (f"""<code>{ELEMENTO}.FCStd</code>: {E(comun.titulo_en_frase(ELEMENTO))} de juguete para el castillo gótico Playmobil,
hecho con <b>placas de madera cortadas con láser</b>. Una sola unidad: cuántas se cortan lo decide el pedido
(<code>scripts/cortar.py</code>).""",
               f"{TITULO} montado.", "si cambias una medida de su VarSet, todo se reajusta solo",
               "las juntas de peine, los ficheros de corte y las etiquetas de fabricación")
    partes.append(f"""
<section class="capitulo" id="intro"><h1>1 · Qué vas a construir</h1>
<p>Este cuaderno explica cómo reconstruir desde cero, a mano y en FreeCAD, el modelo {que[0]} Todos los
datos (medidas, cotas, expresiones, posiciones) se han extraído automáticamente del propio fichero, así que el
resultado debe coincidir con el original al 0,01 mm.</p>
<figure class="iso"><img src="fig/iso_final_todo.svg" style="height:{150 if CASTILLO else 110}mm"><figcaption>{que[1]}</figcaption></figure>
<h2>La idea en una frase</h2>
<p><b>Cada pieza de madera es un sketch 2D extruido el grosor de la tabla.</b> No hay operaciones
booleanas ni PartDesign: solo <i>Sketcher</i>, <i>Part → Extruir</i>, <i>Part → Simetría</i> y
<i>Draft → Matriz</i>. Todas las medidas salen de unos pocos parámetros guardados en
<b>VarSets</b> y se escriben como <b>expresiones</b>; {que[2]}.</p>
<div class="caja"><p><b>Qué se hace a mano y qué no.</b> A mano: los VarSets{f", los {n_piezas} objetos de diseño (extrusiones, simetrías y arrays)" if n_piezas else ""} y las
figuras de referencia que haya. <b>No</b> a mano: {que[3]}; los generan los scripts de
<code>scripts/</code> (capítulo final).</p></div>
</section>""")

    if CASTILLO:
        coordenadas = """<p>Unidades en <b>mm</b>. El origen está en la esquina delantera izquierda de la base, a ras de su cara superior:</p>
<table class="kv"><tr><th>Eje</th><th>Sentido</th><th>En el castillo</th></tr>
<tr><td><b>+X</b></td><td>hacia la derecha</td><td>ancho: torre izquierda → nave → torre derecha → balcón/establo</td></tr>
<tr><td><b>+Y</b></td><td>hacia el fondo</td><td>fachada principal (delante, y≈50) → contrafachada (detrás)</td></tr>
<tr><td><b>+Z</b></td><td>hacia arriba</td><td>la base (8 mm) queda por debajo de z = 0; las paredes arrancan en z = 0</td></tr></table>"""
    else:
        coordenadas = f"""<p>Unidades en <b>mm</b>. {E(TITULO)} es una sola unidad en el origen, apoyada en la mesa:
la cara de abajo de sus piezas queda en z = 0.</p>
<table class="kv"><tr><th>Eje</th><th>Sentido</th></tr>
<tr><td><b>+X</b></td><td>hacia la derecha (a lo largo)</td></tr>
<tr><td><b>+Y</b></td><td>hacia el fondo</td></tr>
<tr><td><b>+Z</b></td><td>hacia arriba, desde la mesa</td></tr></table>"""
    partes.append(f"""
<section id="convenciones"><h2>Sistema de coordenadas</h2>
{coordenadas}
<h2>Cómo leer las fichas de pieza</h2>
<p>Cada pieza tiene una ficha con pasos numerados (crear sketch → colocarlo → dibujar → restringir →
extruir → comprobar) y una figura de su sketch en <b>coordenadas del propio sketch</b>:</p>
<div class="leyenda"><span><i class="sw" style="border-color:#222"></i>geometría</span>
<span><i class="sw" style="border-color:#4a7fd6;border-top-style:dashed"></i>construcción</span>
<span><i class="sw" style="border-color:#c0c;border-top-style:dotted"></i>geometría externa</span>
<span><i class="sw" style="border-color:#d33;border-top-style:dashed"></i>eje x del sketch</span>
<span><i class="sw" style="border-color:#3a3;border-top-style:dashed"></i>eje y</span></div>
<ul>
<li><b style="color:#b0006e">Números magenta</b> = vértices fijados por coordenadas. La tabla de vértices da su
<i>x</i> e <i>y</i> en el sketch (la cota es una <i>Distancia horizontal / vertical</i> desde el origen del sketch) y
la <b>expresión</b> que hay que escribir. <span class="cn">#N</span> es el número de la restricción en FreeCAD
(«Constraint N» en la lista de restricciones).</li>
<li><b style="color:#e07000">Círculos naranjas</b> = otras cotas con expresión; <b style="color:#0a8">verdes</b> = cotas
con un número fijo. El número del círculo es también el nº de restricción de FreeCAD.</li>
<li>En las expresiones, <code class="ex"><span class="vs">&lt;&lt;MedidasGlobales&gt;&gt;</span>.<b>TorreAncho</b></code>
significa «parámetro <i>TorreAncho</i> del objeto cuya etiqueta es <i>MedidasGlobales</i>».</li>
<li>Al final de cada ficha, la <b>caja envolvente</b> (en coordenadas globales) sirve para comprobar que la pieza
ha quedado en su sitio: selecciónala y mira sus límites, o compárala con la del original.</li>
</ul>
<div class="caja aviso"><p><b>Nombres.</b> FreeCAD distingue el <i>nombre interno</i> (Name, fijo, p. ej.
<code>Extrude001</code>) de la <i>etiqueta</i> (Label, editable con <kbd>F2</kbd>). Este tutorial usa siempre las
<b>etiquetas</b>; es lo que referencian las expresiones <code>&lt;&lt;…&gt;&gt;</code> y lo que leen los scripts del
build. Respeta las etiquetas exactas (incluidas erratas históricas como <code>GrosorSturctural</code>,
<code>AlturaPrimerPIso</code> o <code>AlturaSegundoPriso</code>): si las «corriges», las expresiones y los
scripts dejarán de encontrarlas.</p></div>
</section>""")

    # --- 2. Preparar FreeCAD y técnicas
    caps_idx.append(("tecnicas", "Preparar FreeCAD y técnicas básicas", ""))
    partes.append(f"""
<section class="capitulo" id="tecnicas"><h1>2 · Preparar FreeCAD y técnicas básicas</h1>
<div class="caja"><p>Los menús se citan en español seguidos del <b>nombre del comando</b> en inglés
(p. ej. <i>Part_Extrude</i>): si tu FreeCAD está en inglés o no encuentras un menú, ese nombre aparece en la
ayuda y en <span class="cmd">Herramientas → Personalizar</span>.</p></div>
<h2>2.1 Preparación</h2>
<ol class="pasos">
<li>Instala <b>FreeCAD 1.1</b> (el modelo se hizo con 1.1.3; los VarSets existen desde la 1.0).</li>
<li><span class="cmd">Editar → Preferencias → General → Unidades</span>: sistema <i>Estándar (mm, kg, s, grados)</i>,
2 decimales.</li>
<li><span class="cmd">Archivo → Nuevo</span> y guarda enseguida como <code>{MODELO}</code>. Cada juguete
suelto va en su propio fichero (<code>modelos/silla.FCStd</code>…), que se empieza igual.</li>
<li>Usarás tres bancos de trabajo: <b>Part</b> (extruir, simetría, primitivas), <b>Sketcher</b> y <b>Draft</b>
(matrices). Activa la vista de propiedades y la vista de combinación (<span class="cmd">Ver → Paneles</span>).</li>
</ol>

<h2>2.2 Crear un VarSet y sus parámetros</h2>
<ol class="pasos">
<li>Comando <span class="cmd">Crear conjunto de variables</span> (Std_VarSet): icono en la barra <i>Estructura</i>,
junto a <i>Crear pieza</i> y <i>Crear grupo</i>. Renómbralo con la etiqueta indicada (p. ej. <b>Madera</b>).</li>
<li>Con el VarSet seleccionado, clic derecho en la vista de propiedades → <span class="cmd">Añadir propiedad</span>.
Grupo: <i>Base</i>; tipo: el de la tabla (<code>App::PropertyLength</code> para longitudes,
<code>App::PropertyDistance</code> si puede ser negativa, <code>App::PropertyInteger</code> para
contadores); nombre y valor exactos; en <i>Documentación</i> puedes pegar la descripción.</li>
<li>Repite para cada parámetro. Los valores se cambian luego directamente en la vista de propiedades.</li>
</ol>

<h2>2.3 Escribir expresiones</h2>
<p>En cualquier campo numérico (propiedad, cota de sketch, tarea de extrusión) teclea <kbd>=</kbd> o pulsa el
icono azul <b>f(x)</b>: se abre el editor de expresiones con autocompletado. Escribe, por ejemplo,
<code class="ex"><span class="vs">&lt;&lt;Madera&gt;&gt;</span>.<b>GrosorSturctural</b></code> y pulsa <kbd>Intro</kbd>.
El campo pasa a mostrar un icono de fórmula y el valor ya no se puede teclear a mano. Para quitar una
expresión, vuelve a abrirla y bórrala.</p>
<p>Para coordenadas negativas los originales usan formas como <code>0 mm - (…)</code> o <code>… * -1</code>;
cópialas tal cual.</p>

<h2>2.4 Sketch sin anclar y su Placement</h2>
<p>Casi todos los sketches de los modelos están <b>sin anclar</b> (modo de anclaje <i>Desactivado</i>) y se colocan
con su <i>Placement</i>. Con <b>nada seleccionado</b> y el banco Part o Sketcher activo, <span class="cmd">Sketcher →
Crear boceto</span> pregunta la orientación:</p>
<table class="kv"><tr><th>Orientación</th><th>x del sketch</th><th>y del sketch</th><th>normal</th><th>Rotación del Placement</th></tr>
<tr><td>Plano XY</td><td>+X</td><td>+Y</td><td>+Z</td><td>ninguna</td></tr>
<tr><td>Plano XZ</td><td>+X</td><td>+Z</td><td>−Y</td><td>eje (1, 0, 0), 90°</td></tr>
<tr><td>Plano YZ</td><td>+Y</td><td>+Z</td><td>+X</td><td>eje (1, 1, 1), 120°</td></tr>
<tr><td>Plano YZ + Dirección inversa</td><td>−Y</td><td>+Z</td><td>−X</td><td>eje (1, −1, −1), 120°</td></tr></table>
<p>Después, en la vista de propiedades despliega <i>Placement → Posición</i> y escribe los valores o
expresiones de cada ficha. Si el diálogo de tu versión da otra rotación, corrígela a mano en
<i>Placement → Ángulo / Eje</i> con los valores de la tabla: lo que importa es a qué ejes globales van la
<i>x</i>, la <i>y</i> y la normal del sketch.</p>

<h2>2.5 Dibujar y restringir</h2>
<ul>
<li>Dibuja cada contorno cerrado con la <b>polilínea</b> (<kbd>M</kbd> cambia entre recta y arco tangente/
perpendicular); los arcos góticos se hacen con <span class="cmd">Arco por centro</span>. No te preocupes por las
medidas al dibujar: acércate a la forma de la figura.</li>
<li>Deja activado el <b>auto-restringir</b>: pondrá coincidencias, horizontales y verticales solo.</li>
<li>Fija cada vértice con <span class="cmd">Restricción de bloqueo</span> (Sketcher_ConstrainLock): crea a la
vez su distancia horizontal y vertical al origen. Luego haz doble clic en cada cota y escribe la expresión
de la tabla (<kbd>=</kbd>).</li>
<li>Las demás cotas: <i>Distancia</i>, <i>Distancia horizontal/vertical</i>, <i>Radio</i>… entre los elementos
indicados en la tabla de cotas.</li>
<li>Los <b>huecos</b> (ventanas, puertas, ranuras) son contornos cerrados dentro del contorno exterior: al extruir
se convierten en agujeros.</li>
<li>Termina cuando el panel diga <b>«Boceto totalmente restringido»</b> y todo se vea verde. Si FreeCAD avisa de
restricciones redundantes o conflictivas, borra la última que añadiste.</li>
</ul>

<h2>2.6 Extruir una placa</h2>
<p>Selecciona el sketch → <span class="cmd">Part → Extruir</span>. <i>Dirección</i>: «A lo largo de la normal del
sketch» (salvo que la ficha diga otra cosa); <i>Longitud</i>: adelante y/o atrás según la ficha, con la expresión
del grosor (<code>&lt;&lt;Madera&gt;&gt;.GrosorBase</code> = {mm(param("Madera", "GrosorBase"))},
<code>GrosorSturctural</code> = {mm(param("Madera", "GrosorSturctural"))},
<code>GrosorNormal</code> = {mm(param("Madera", "GrosorNormal"))}); marca <b>Crear sólido</b>. Una longitud negativa (como en la base) extruye hacia el
lado contrario.</p>

<h2>2.7 Simetrías y matrices</h2>
<ul>
<li><span class="cmd">Part → Simetría</span> (Part_Mirror): crea una copia reflejada respecto a un plano que pasa por
el <i>punto base</i>. Luego se liga la coordenada del punto base a una expresión (normalmente el eje del
modelo). La simetría es una pieza nueva: el original <b>también</b> se fabrica.</li>
<li><span class="cmd">Draft → Matriz</span> (Draft_OrthoArray): copias en rejilla. El objeto base queda oculto y
<b>no</b> se fabrica aparte; solo cuentan las copias de la matriz. Desmarca <i>Matriz de enlaces</i>.</li>
</ul>

<h2>2.8 Organización del árbol</h2>
{ARBOL_CASTILLO if CASTILLO else ARBOL_SUELTO}
</section>""")

    # --- 3. Parámetros
    caps_idx.append(("parametros", "Parámetros (VarSets)", f"{len(D['varsets'])} VarSets"))
    vs_html = []
    for vs in D["varsets"]:
        if not vs["vars"]:
            continue
        filas = "".join(
            f"<tr><td><b>{E(v['nombre'])}</b></td><td>{E(v['tipo'].replace('App::Property', ''))}</td>"
            f"<td>{E(num(v['valor']))}</td><td>{E(v['doc'])}</td></tr>" for v in vs["vars"])
        nota = ""
        if vs.get("compartido"):
            nota = ("<p class='nota'>Compartido: es una copia del de <code>modelos/castillo.FCStd</code>, que pone "
                    "<code>scripts/preparar.py</code>; no hace falta hacerlo a mano y se edita en el castillo.</p>")
        elif vs["label"] == "Laser":
            nota = "<p class='nota'>Este VarSet lo crea automáticamente <code>scripts/preparar.py</code>; no hace falta hacerlo a mano.</p>"
        vs_html.append(f"<div class='vset'><h3><span class='idx'>VarSet</span>{E(vs['label'])}</h3>{nota}"
                       f"<table><thead><tr><th>Parámetro</th><th>Tipo</th><th>Valor</th><th>Descripción</th></tr></thead>"
                       f"<tbody>{filas}</tbody></table></div>")
    partes.append(f"""
<section class="capitulo" id="parametros"><h1>3 · Parámetros (VarSets)</h1>
<p>Crea estos VarSets <b>antes</b> que ninguna pieza (técnica en 2.2). El orden no importa; las etiquetas y
nombres, sí. {PARAMETROS_CASTILLO if CASTILLO else PARAMETROS_SUELTO}</p>
{relaciones_clave()}
{''.join(vs_html)}
</section>""")

    # --- capítulos de piezas
    ncap = 4
    for cap in D["capitulos"]:
        if cap["clave"] in GENERADOS:
            continue
        ident = cap["clave"]
        objs = cap["objetos"]
        n = sum(1 for o in objs if o["type"] != "Part::Box" and o["type"] != "Part::Cylinder")
        caps_idx.append((ident, cap["titulo"], f"{len(objs)} objetos"))
        h = [f'<section class="capitulo" id="{ident}"><h1>{ncap} · {E(cap["titulo"])}</h1>']
        h.append(INTRO.get(ident, ""))
        alto = 118 if CASTILLO and ident != "playmobil" else 90
        h.append(f'<figure class="iso"><img src="fig/iso_{ident}.svg" style="height:{alto}mm">'
                 f'<figcaption>En naranja, lo que se añade en este capítulo.</figcaption></figure>')
        for i, o in enumerate(objs, 1):
            idx = f"{ncap}.{i}"
            if o["type"] == "Part::Extrusion":
                h.append(seccion_extrusion(o, idx))
            elif o["type"] == "Part::Mirroring":
                h.append(seccion_simetria(o, idx))
            elif o["type"] == "Part::FeaturePython":
                h.append(seccion_array(o, idx))
            elif o["type"] in ("Part::Box", "Part::Cylinder", "Part::Compound"):
                h.append(seccion_primitiva(o, idx))
        h.append("</section>")
        partes.append("".join(h))
        ncap += 1

    # --- puertas y scripts
    generados = {c["clave"]: c["objetos"] for c in D["capitulos"] if c["clave"] in GENERADOS}
    puertas, puente = generados.get("puertas", []), generados.get("puente", [])
    asedio = [o for clave in GENERADORES for o in generados.get(clave, [])]
    filas = "".join(f"<tr><td>{E(o['label'])}</td><td>{E(o.get('Fabricacion', ''))}</td>"
                    f"<td>{E(o.get('Articulo', '') or '')}</td></tr>" for o in puertas + puente + asedio)
    if not CASTILLO:
        caps_idx.append(("scripts", "Generar, etiquetar y construir (scripts)", ""))
        partes.append(capitulo_scripts_suelto(ncap, asedio, filas))
        ncap += 1
    else:
        caps_idx.append(("scripts", "Puertas, puente, etiquetas y build (scripts)", ""))
    partes.append("" if not CASTILLO else f"""
<section class="capitulo" id="scripts"><h1>{ncap} · Puertas, puente, etiquetas y build</h1>
<p>Lo que queda no se dibuja a mano: lo generan los scripts del repositorio a partir de lo que ya has
modelado. <b>Cierra el fichero en FreeCAD</b> antes de ejecutarlos (se niegan a escribir un .FCStd abierto).</p>
<h2>{ncap}.1 Preparar los modelos</h2>
<pre><code>freecadcmd scripts/preparar.py                      # el castillo
CASTILLO_ELEMENTO=silla freecadcmd scripts/preparar.py   # un juguete suelto (lo crea si falta)</code></pre>
<p>Lo hace también <code>python3 scripts/despiece.py</code> con todos los modelos, solo con los que han cambiado.</p>
<ol class="pasos">
<li><b>Etiqueta</b> cada extrusión, simetría y array con el grupo de propiedades <i>Fabricacion</i>:
<code>Fabricacion</code> (Laser / Impresion3D / Comprado / Referencia), <code>Grosor</code> (expresión ligada a la
extrusión), <code>Grabado</code>, <code>Desmontable</code> (solo <i>FachadaIzquierda</i>), <code>PasoMontaje</code>,
<code>NotaMontaje</code>. No sobrescribe lo que ya exista. También se puede lanzar desde la GUI:
<span class="cmd">Macro → Macros…</span> → <code>scripts/etiquetar.py</code> (etiqueta el documento activo; guárdalo tú).</li>
<li>Crea el VarSet <b>Laser</b> (ancho de diente, altura de los números…; la holgura queda a 0). El kerf,
el juego de las juntas y el tamaño del tablero no son del diseño: están en <code>laser.ini</code> y los usa el
corte.</li>
<li><b>Genera las puertas practicables</b> a partir de los huecos reales de las paredes (grupo <i>Puertas</i>,
{len(puertas)} objetos). Si cambias un hueco o los VarSets <i>Puertas</i>, <i>ImanPuerta</i> o <i>Bisagra</i>, basta
con volver a ejecutarlo. No edites a mano esos objetos: se sobrescriben.</li>
<li><b>Genera el puente levadizo y su torno</b> (grupo <i>PuenteLevadizo</i>, {len(puente)} objetos) a partir
de la boca del porche, la base, el suelo de la terraza (lo taladra para las cadenas) y las puertas. Sus medidas están en los
VarSets <i>PuenteLevadizo</i> y <i>Torno</i>; tampoco se editan a mano.</li>
</ol>
<div class="caja"><p><b>Figura de referencia.</b> La Playmobil se etiqueta como <i>Referencia</i>. Si prefieres no
dibujarla, <code>preparar.py</code> la crea. Cada juguete suelto tiene su propio modelo y su propio tutorial.</p></div>
<h2>{ncap}.2 Construir los ficheros de fabricación</h2>
<pre><code>python3 scripts/build.py --sin-video</code></pre>
<p>Hace el despiece de cada modelo (juntas de peine, perfiles, trama grabada, instrucciones y este tutorial),
coloca las piezas del pedido completo (<code>pedidos/completo.txt</code>) en los tableros de
<code>laser.ini</code> (los de cada grosor de madera), escribe los SVG de corte y la web, y lo valida todo. Si
el build pasa la validación, tu modelo es coherente. Para cortar solo lo que quieras, en cualquier tablero,
la página <b>Cortar</b> de la web (<code>out/web/cortar.html</code>).</p>
<h2>{ncap}.3 Comprobación final contra el original</h2>
<ul>
<li>Compara las cajas envolventes de cada ficha con las de tu modelo.</li>
<li>Compara <code>out/manifest.json</code> de ambos modelos: mismo número de piezas y mismos grosores.</li>
<li>Cambia un parámetro (p. ej. <code>MedidasGlobales.TorreAncho</code> de 90 a 100), recalcula
(<kbd>Ctrl</kbd>+<kbd>R</kbd>) y comprueba que nada se descoloca; luego deshazlo.</li>
</ul>
<h2>{ncap}.4 Objetos que crean los scripts de puertas y del puente</h2>
<table><thead><tr><th>Objeto</th><th>Fabricación</th><th>Artículo comprado</th></tr></thead><tbody>{filas}</tbody></table>
</section>""")
    if CASTILLO:
        ncap += 1

    # --- apéndice: plantilla de ventana
    v = D["extra"].get("ventana")
    if v:
        caps_idx.append(("apendice", "Apéndice: plantilla de ventana gótica", ""))
        partes.append(f"""
<section class="capitulo" id="apendice"><h1>Apéndice · Plantilla de ventana gótica</h1>
<p>El original conserva un sketch suelto, <i>{E(v['label'])}</i> (en el plano XZ), que ninguna pieza usa: es la
plantilla de la lanceta gótica a partir de la cual se dibujaron las ventanas. Es opcional, pero sirve para
practicar el arco apuntado antes de abordar las fachadas: dos arcos de radio <code>Ventana.RadioArco</code> cuyos
centros están en la línea de arranque, separados del eje de la ventana, y que se cortan en la clave.</p>
{figura_sketch(v)}
{tabla_cotas(v)}
<div class="caja"><p><b>Diferencias con el original que no afectan a la geometría.</b> Algunos sketches del fichero
original están dentro de un <i>Body</i> de PartDesign que no se usa; no hace falta recrearlo. Unos pocos grosores
de extrusión son números fijos en vez de expresiones (se señalan en su ficha).</p></div>
</section>""")

    doc = f"""<!doctype html><html lang="es"><head><meta charset="utf-8">
<title>Tutorial FreeCAD · {E(TITULO)}</title><style>{CSS}</style></head><body>
{partes[0]}
{pagina_indice(caps_idx)}
{''.join(partes[1:])}
</body></html>"""
    with open(HTML, "w", encoding="utf-8") as f:
        f.write(doc)
    return caps_idx


ARBOL_CASTILLO = """<p>Crea los grupos (<span class="cmd">Std_Group</span>) <b>Completado</b> y <b>Referencias</b> y arrastra
a ellos las piezas cuando las termines (el grupo <b>Puertas</b> lo crea el script de puertas). Los grupos solo
ordenan el árbol; lo que leen los scripts son las propiedades de fabricación.</p>"""
ARBOL_SUELTO = """<p>Un juguete suelto tiene pocas piezas: no hacen falta grupos. Si lleva figura de referencia, ponla
en un grupo (<span class="cmd">Std_Group</span>) <b>Referencias</b>; las piezas que genera un script van en el suyo
(<b>Asedio</b>, <b>Belen</b>, <b>Arbol</b>). Los grupos solo ordenan el árbol; lo que leen los scripts son las propiedades de fabricación.</p>"""
PARAMETROS_CASTILLO = """Los de la figura, puertas, imanes y bisagras solo hacen falta cuando llegues a esos
capítulos. Los compartidos (<i>Madera</i>, <i>Laser</i>, <i>Silleria</i>, <i>Tablazon</i>, <i>Suelos</i>,
<i>Hembrilla</i>, <i>Bisagra</i>, <i>Playmobil</i>) se editan solo aquí, en el castillo: <code>scripts/preparar.py</code> los copia a
los modelos de los juguetes sueltos."""
PARAMETROS_SUELTO = """El suyo va primero; los compartidos (al final, con su nota) son copias de los del
castillo que pone <code>scripts/preparar.py</code>: basta con ejecutarlo antes de empezar a dibujar (las
expresiones de las piezas usan, por ejemplo, <code>&lt;&lt;Madera&gt;&gt;.GrosorNormal</code>)."""


def generador():
    """(grupo, script) que genera sus piezas (crear_asedio.py: parapeto, ariete; crear_belen.py:
    belén; crear_arbol.py: árbol de Navidad), o None si se dibuja a mano."""
    return next((GENERADORES[c["clave"]] for c in D["capitulos"] if c["clave"] in GENERADORES), None)


def generado_por_script():
    return generador() is not None


def capitulo_scripts_suelto(ncap, asedio, filas):
    """Último capítulo de un juguete suelto: preparar el modelo (y generarlo, si es de script) y el build."""
    if generado_por_script():
        grupo_, script = generador()
        genera = (f"""<li><b>Genera las piezas</b> (grupo <i>{grupo_}</i>, {len(asedio)} objetos) a partir del VarSet
<i>{E(TITULO)}</i>: <code>scripts/{script}</code>, que lanza <code>preparar.py</code>. Si cambias una medida,
basta con volver a ejecutarlo; no edites a mano esos objetos: se sobrescriben. Falla con un error claro si algo no
cabe o choca.</li>""", f"""<h2>{ncap}.3 Objetos que crea el script</h2>
<table><thead><tr><th>Objeto</th><th>Fabricación</th><th>Artículo comprado</th></tr></thead><tbody>{filas}</tbody></table>""")
    else:
        genera = ("""<li>Si el fichero no existe, lo <b>crea</b> con todas sus piezas
(<code>scripts/crear_accesorios.py</code>) y la figura de referencia que lleve; si existe, añade lo que falte
sin tocar lo que hayas dibujado.</li>""", "")
    return f"""
<section class="capitulo" id="scripts"><h1>{ncap} · Generar, etiquetar y construir</h1>
<p>Lo que queda lo hacen los scripts del repositorio. <b>Cierra el fichero en FreeCAD</b> antes de ejecutarlos
(se niegan a escribir un .FCStd abierto).</p>
<h2>{ncap}.1 Preparar el modelo</h2>
<pre><code>CASTILLO_ELEMENTO={ELEMENTO} freecadcmd scripts/preparar.py</code></pre>
<ol class="pasos">
<li><b>Copia los VarSets compartidos</b> del castillo (<i>Madera</i>, <i>Laser</i>…): añade lo que falte y
sobrescribe los valores, avisando. Lo que cambies en esas copias se pierde en el siguiente build.</li>
{genera[0]}
<li><b>Etiqueta</b> cada extrusión, simetría y array con el grupo de propiedades <i>Fabricacion</i>
(<code>Fabricacion</code>, <code>Grosor</code>, <code>Grabado</code>, <code>PasoMontaje</code>…) sin sobrescribir
lo que ya exista.</li>
</ol>
<h2>{ncap}.2 Construir sus ficheros</h2>
<pre><code>python3 scripts/despiece.py {ELEMENTO}</code></pre>
<p>Hace su despiece (juntas de peine, perfiles, números de pieza y trama grabada), sus instrucciones de montaje, este
tutorial y su vídeo; solo lo que ha cambiado. Para cortarlo, la página <b>Cortar</b> de la web
(<code>out/web/cortar.html</code>): elige cuántos y el tablero, y descarga los SVG.</p>
{genera[1]}
</section>"""


SUELTO = """<p>Juguete suelto en 3 mm con modelo propio, <code>modelos/{nombre}.FCStd</code>: {que}, una sola unidad
en el origen, apoyada en la mesa (z = 0); cuántos se cortan lo dice el pedido. Solo lleva juntas entre sus propias
piezas. Es sketch → extrusión, y simetría para la pata gemela, con las medidas de su VarSet. Atajo:
<code>CASTILLO_ELEMENTO={nombre} freecadcmd scripts/preparar.py</code> crea el fichero si no existe.</p>"""

INTRO = {
    "base": """<p>La base es el tablero de 8 mm sobre el que se apoya todo. Su contorno sigue la planta del castillo:
cuatro torres cuadradas en las esquinas, la nave en medio, el entrante de la fachada principal y el balcón a la
derecha. Su cara superior está en z = 0 (se extruye hacia abajo).</p>""",
    "muros": """<p>Las dos paredes laterales de la nave, de 4 mm, recorren todo el fondo del castillo. Llevan las
almenas del paso de ronda, las puertas de la terraza y los grandes huecos que comunican la nave con las torres.</p>""",
    "fachada": """<p>La fachada principal (con el portalón en arco) y la pared frontal de las torres delanteras, con sus
ventanas geminadas. <i>TorreFachada</i> es una sola placa que abarca las dos torres y la fachada.</p>""",
    "contrafachada": """<p>La pared trasera de la nave y la placa trasera de las torres. Se reutiliza el dibujo de las
delanteras, desplazando la <b>extrusión</b> hacia el fondo con una expresión.</p>""",
    "torres": """<p>Las caras exteriores izquierda y derecha de las torres.</p>""",
    "interiores": """<p>Las paredes interiores de las torres (las que dan a la nave y al balcón). Las traseras se obtienen
por simetría respecto al plano medio del castillo o con su propio sketch.</p>""",
    "izquierda": """<p>La fachada izquierda de la nave se quita para jugar dentro (irá sujeta con imanes). Por eso no
lleva cola ni juntas de peine: en el modelo es <b>Desmontable</b>.</p>""",
    "balcon": """<p>El lateral derecho con el balcón: la fachada del balcón y sus dos pretiles, delantero y trasero
(el trasero es simetría del delantero).</p>""",
    "suelos": """<p>Suelos de 8 mm: planta primera (nave, torre izquierda, balcón), terraza y torres en la segunda, y
el techo de las torres. Todos son sketches en planta (XY) elevados con <i>Placement → z</i>.</p>""",
    "mensulas": """<p>Las ménsulas escalonadas que sostienen los matacanes bajo las almenas de las torres. Se dibuja
una sola ménsula por cara, se repite con una <b>matriz</b> cada <code>(TorreAncho − GrosorSturctural)/4</code> y se
copia al otro lado con una <b>simetría</b>.</p>""",
    "almenas": """<p>Los parapetos almenados de lo alto de las torres, cara por cara. Varios se obtienen por simetría
respecto a los planos medios del castillo.</p>""",
    "establo": """<p>La valla del establo junto al balcón y su puerta, en madera de 3 mm.</p>""",
    "banco": SUELTO.format(que="un banco", nombre="banco"),
    "mesa": SUELTO.format(que="una mesa", nombre="mesa"),
    "silla": SUELTO.format(que="una silla", nombre="silla") + """<p>Lleva una figura Playmobil sentada de
referencia (no se fabrica): las piernas giran 90° en la cadera.</p>""",
    "abrevadero": SUELTO.format(que="un abrevadero", nombre="abrevadero"),
    "playmobil": """<p>Figura de referencia para comprobar la escala (no se fabrica). Son cubos y cilindros con
medidas del VarSet <i>Playmobil</i>, agrupados en compuestos; la figura sentada está en el modelo de la silla.
En los cubos y cilindros solo se muestran las expresiones: la posición de los que no tienen expresión es el
origen. Atajo: <code>freecadcmd scripts/crear_accesorios.py</code> (con <code>CASTILLO_ELEMENTO=silla</code>, la sentada).</p>""",
}

def relaciones_clave():
    alturas = [param("MedidasGlobales", n) for n in ("AlturaPlantaBaja", "AlturaPrimerPIso", "AlturaSegundoPriso")]
    torre, fachada, balcon = (param("MedidasGlobales", n) for n in ("TorreAncho", "FachadaAncho", "AnchoBalcon"))
    fondo = [param("MedidasGlobales", n) for n in ("FondoNave", "FachadaReceso", "FachadaAtrasReceso")]
    if None in alturas + fondo or None in (torre, fachada, balcon):
        return ""
    return (f'<div class="caja"><p><b>Relaciones clave.</b> Alturas de las plantas: '
            f'{" + ".join(mm(a) for a in alturas)} = {mm(sum(alturas))} mm hasta el techo de las torres. '
            f'Ancho: torre {mm(torre)} + fachada {mm(fachada)} + torre {mm(torre)} = {mm(2 * torre + fachada)} mm, '
            f'más el balcón ({mm(balcon)}). Fondo total de las paredes laterales: '
            f'<code>FondoNave + FachadaReceso + FachadaAtrasReceso</code> = {" + ".join(mm(x) for x in fondo)} '
            f'= {mm(sum(fondo))} mm.</p></div>')


def navegador():
    for n in NAVEGADORES:
        if shutil.which(n):
            return shutil.which(n)
    raise SystemExit("Falta Chromium o Chrome para imprimir el PDF: sudo pacman -S chromium")


def imprimir(destino):
    """HTML → PDF con el navegador sin cabeza (perfil temporal: no choca con uno abierto)."""
    with tempfile.TemporaryDirectory(prefix="perfil-", dir=DIR_TUTORIAL) as perfil:
        r = subprocess.run([navegador(), "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
                            "--no-first-run", "--no-default-browser-check", f"--user-data-dir={perfil}",
                            f"--print-to-pdf={destino}", "file://" + HTML],
                           capture_output=True, text=True, timeout=600)
    if r.returncode != 0 or not os.path.exists(destino):
        raise SystemExit(f"El navegador no pudo imprimir el PDF:\n{r.stderr[-2000:]}")


def paginas_pdf(ruta):
    salida = subprocess.run(["pdfinfo", ruta], capture_output=True, text=True).stdout
    return int(re.search(r"^Pages:\s+(\d+)", salida, re.M).group(1))


def inicio_capitulos(ruta, caps_idx):
    """Página en la que empieza cada entrada del índice (busca el título «N · …»)."""
    textos = subprocess.run(["pdftotext", "-layout", ruta, "-"], capture_output=True, text=True).stdout.split("\f")
    res = {}
    for i, (ident, titulo, _) in enumerate(caps_idx, 1):
        patron = re.compile(r"^\s*Apéndice · " if ident == "apendice" else rf"^\s*{i} · ", re.M)
        res[str(i)] = next((p for p, t in enumerate(textos, 1) if patron.search(t)), "")
    return res


def main():
    global D
    if "--sin-datos" not in sys.argv[1:]:
        # línea a línea (no al final): así se ve su progreso mientras trabaja
        r = subprocess.Popen(["freecadcmd", os.path.join(DIR, "tutorial_datos.py")], cwd=comun.RAIZ,
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")
        for bruto in r.stdout:
            for linea in bruto.split("\r"):
                linea = re.sub(r"\(\s*\d+ %\)", "", linea.replace("\t", " ")).strip()
                if linea and not re.match(r"^(Importing project files|Postprocessing|Recompute)\.*$", linea):
                    print(linea, flush=True)
        if r.wait() != 0:
            raise SystemExit(f"tutorial_datos.py ha fallado (código {r.returncode})")
    D = comun.leer_json(os.path.join(DIR_TUTORIAL, "datos.json"))
    portada = "url('portada.png')" if os.path.exists(PORTADA) else "url('fig/iso_final_todo.svg')"
    if os.path.exists(PORTADA):
        shutil.copyfile(PORTADA, os.path.join(DIR_TUTORIAL, "portada.png"))
    global CSS
    CSS = CSS.replace(":root {", f":root {{ --portada: {portada};", 1).replace(
        "PIE_PAGINA", ("Castillo gótico Playmobil" if CASTILLO else f"{TITULO} · Castillo gótico Playmobil")
        + " · Tutorial FreeCAD")

    os.makedirs(comun.DIR_PDF, exist_ok=True)
    borrador = os.path.join(DIR_TUTORIAL, "borrador.pdf")
    PAGINAS.clear()
    pr = comun.Progreso("Maquetar e imprimir el PDF (2 pasadas)", 4)
    caps_idx = maquetar()
    pr(1, "maquetado")
    imprimir(borrador)
    pr(1, "borrador impreso")
    PAGINAS.update(inicio_capitulos(borrador, caps_idx))
    maquetar()
    pr(1, "maquetado con el índice")
    imprimir(PDF)
    pr.fin("PDF impreso")
    os.remove(borrador)
    paginas = paginas_pdf(PDF)
    man = comun.leer_manifiesto() if os.path.exists(comun.MANIFIESTO) else None
    if man is not None:
        man.setdefault("salidas", {})["tutorial"] = {
            "archivo": os.path.relpath(PDF, comun.RAIZ), "paginas": paginas,
            "indice": [{"id": ident, "titulo": titulo, "detalle": detalle, "pagina": PAGINAS.get(str(i)) or None}
                       for i, (ident, titulo, detalle) in enumerate(caps_idx, 1)],
            "sin_capitulo": D.get("sin_capitulo", [])}
        comun.escribir_manifiesto(man)
    print(f"Tutorial: {os.path.relpath(PDF, comun.RAIZ)} ({paginas} páginas, "
          f"{os.path.getsize(PDF) / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
