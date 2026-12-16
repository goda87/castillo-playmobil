"""Paso 6: validación de todas las salidas del build.

Comprueba (errores → el build falla; avisos → se informan):
  Piezas     cada pieza es un sólido válido y un prisma (placa cortable);
             no hay interferencias entre piezas montadas.
  Juntas     todas las juntas tienen lengüetas.
  SVG        cada pieza está en una sola hoja y tiene su número, que no
             queda grabado sobre ninguna pieza; todo dentro del área útil
             (margen); sin trayectorias de corte duplicadas o casi
             duplicadas; orden de corte marcado → huecos → compartido →
             exterior; el contorno del SVG coincide con la pieza colocada
             según el manifiesto (área y centro).
  Grabado    cada pieza con `Grabado` tiene su imagen de sillería en la capa
             `grabado` de su hoja, dentro del área útil, y nada grabado fuera
             de la pieza ni a menos de `MargenBorde` de sus cortes; salen
             todas las piedras sorpresa.
  Vectorial  cada SVG tiene su versión en out/svg_vectorial, idéntica salvo la
             capa `grabado`: sin imágenes, un trazado por imagen de trama,
             dentro del rectángulo de la imagen y del área útil, y con la
             misma área grabada que el bitmap (± `TOLERANCIA_AREA_VECTOR`).
  Capas      cada SVG tiene su versión en out/svg_capas (svg_capas.py) con las capas
             area, grabado, registro (si la hay) y corte y nada fuera de ellas; cada
             elemento con el color de su capa; el contorno del tablero en `area`; y la
             misma geometría: cortes y registro de out/svg, en `grabado` sus números y
             la trama de out/svg_vectorial.
  Montaje    (de cada elemento del pedido, en su despiece) todas las piezas tienen
             paso y dirección, cada pieza y cada comprado se colocan una vez y
             los comprados después de sus piezas; las forzadas se listan como aviso.
  PDF        las instrucciones de cada elemento del pedido están en out/pdf, son
             las de su despiece (al día) y tienen sus páginas.
  Tutorial   el de cada elemento del pedido está en out/pdf, es el de su despiece
             (al día con su modelo), tiene las páginas de su manifiesto y nombra
             cada objeto de diseño.
  Vídeo      el de cada elemento: al día con su despiece, mismas piezas que su
             manifiesto y trayectorias que los SVG de sus tableros, la sillería
             de cada pieza con grabado, poses clave exactas (≤ 0,01 mm), la
             duración prevista y su copia en out/video. Con --sin-video lo que
             falte o esté viejo es un aviso.
  Web        están las cuatro páginas, todos sus enlaces locales existen,
             las descargas (PDF de instrucciones) son idénticas a las del
             build, la portada lleva la imagen fija, no se sube ningún vídeo
             de la animación (solo hay MP4 en la galería) y cabe en los 50 MB
             del hosting.
  Privacidad (el repositorio es público) ninguna foto de referencias/ ni imagen
             de la web lleva GPS (quitar_gps.py) y la web no lleva rutas
             locales (las de la carpeta del proyecto o la de casa), tampoco
             dentro de sus .zip.

Valida el pedido que documenta el build (out/manifest.json, ver cortar.py
--documentacion), que por defecto tiene todos los elementos.
Escribe out/informe_validacion.json.
Uso: freecadcmd scripts/validar.py [-- --sin-video] [--preview]
"""

import filecmp
import itertools
import math
import os
import re
import shutil
import subprocess
import sys
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import comun  # noqa: E402
import cortar  # noqa: E402
import despiece_2d  # noqa: E402
import nesting  # noqa: E402
import fc_comun  # noqa: E402
import quitar_gps  # noqa: E402

RANGO_TIPO = {"rotulo": 0, "numero": 0, "hueco": 1, "compartido": 2, "exterior": 3}


class Informe:
    def __init__(self):
        self.errores, self.avisos, self.ok = [], [], []

    def check(self, cond, mensaje_ok, mensaje_error):
        (self.ok.append(mensaje_ok) if cond else self.errores.append(mensaje_error))
        return cond


def area_poligono(pts):
    return 0.5 * sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(pts, pts[1:] + pts[:1]))


def centroide_poligono(pts):
    a = area_poligono(pts)
    cx = sum((x0 + x1) * (x0 * y1 - x1 * y0) for (x0, y0), (x1, y1) in zip(pts, pts[1:] + pts[:1]))
    cy = sum((y0 + y1) * (x0 * y1 - x1 * y0) for (x0, y0), (x1, y1) in zip(pts, pts[1:] + pts[:1]))
    return cx / (6 * a), cy / (6 * a), a


def casi_duplicados(trayectorias, dist_max=0.3):
    segs = []
    for t in trayectorias:
        if t["capa"] != "corte":
            continue
        pts = t["puntos"] + ([t["puntos"][0]] if t["cerrada"] else [])
        segs += [(t["pieza"], a, b) for a, b in zip(pts, pts[1:])]
    n = 0
    for i, (k1, a1, b1) in enumerate(segs):
        l1 = math.dist(a1, b1)
        if l1 < 0.5:
            continue
        u = ((b1[0] - a1[0]) / l1, (b1[1] - a1[1]) / l1)
        xs = sorted((a1[0], b1[0]))
        ys = sorted((a1[1], b1[1]))
        for k2, a2, b2 in segs[i + 1:]:
            if k1 == k2:
                continue
            if (max(a2[0], b2[0]) < xs[0] - dist_max or min(a2[0], b2[0]) > xs[1] + dist_max or
                    max(a2[1], b2[1]) < ys[0] - dist_max or min(a2[1], b2[1]) > ys[1] + dist_max):
                continue
            l2 = math.dist(a2, b2)
            if l2 < 0.5 or abs(u[0] * (b2[1] - a2[1]) - u[1] * (b2[0] - a2[0])) / l2 > 1e-3:
                continue
            nrm = (-u[1], u[0])
            if abs((a2[0] - a1[0]) * nrm[0] + (a2[1] - a1[1]) * nrm[1]) > dist_max:
                continue
            s = [(p[0] - a1[0]) * u[0] + (p[1] - a1[1]) * u[1] for p in (a2, b2)]
            if min(l1, max(s)) - max(0, min(s)) > 0.2:
                n += 1
    return n


def validar_piezas(inf, man, formas):
    piezas = man["piezas"]
    inf.check(not man.get("errores"), "juntas.py sin errores", f"errores de juntas.py: {man.get('errores')}")
    malos = [p["nombre"] for p in piezas
             if len(formas[p["id"]].Solids) != 1 or not formas[p["id"]].isValid()]
    inf.check(not malos, f"{len(piezas)} piezas son sólidos válidos", f"piezas no válidas: {malos}")
    no_prisma = []
    for p in piezas:
        cara = despiece_2d.cara_perfil(formas[p["id"]], p["grosor"])
        if abs(cara.Area * p["grosor"] - formas[p["id"]].Volume) > 0.5:
            no_prisma.append(p["nombre"])
    inf.check(not no_prisma, "todas las piezas son placas prismáticas (cortables)",
              f"piezas que no son prismas: {no_prisma}")
    globales = {p["id"]: fc_comun.a_global(formas[p["id"]], fc_comun.placement_de_lista(p["colocacion"]))
                for p in piezas}
    nombres = {p["id"]: p["nombre"] for p in piezas}
    choques = []
    n = len(globales)
    for a, b in comun.progreso(itertools.combinations(globales, 2), "Interferencias entre piezas",
                               total=n * (n - 1) // 2):
        if globales[a].BoundBox.intersect(globales[b].BoundBox):
            v = globales[a].common(globales[b]).Volume
            if v > 1e-3:
                choques.append(f"{nombres[a]}/{nombres[b]} ({v:.2f} mm³)")
    inf.check(not choques, "sin interferencias entre piezas montadas", f"interferencias: {choques}")
    sin = [j for j in man["juntas"] if j["lenguetas"] == 0]
    inf.check(not sin, f"{len(man['juntas'])} juntas, todas con lengüetas "
              f"({sum(j['lenguetas'] for j in man['juntas'])} en total)",
              f"{len(sin)} juntas sin lengüetas")
    for a in man.get("avisos", []):
        inf.avisos.append("juntas: " + a)


def validar_svg(inf, man, formas):
    p = man["parametros"]
    reales = {g: m["real"] for g, m in p["Maderas"].items()}
    # cada hoja, de un tablero de su madera, y de cada tablero no más de los que hay
    usados = {}
    for h in man["hojas"]:
        tableros = p["Maderas"][f"{h['grosor']:g}"]["tableros"]
        t = tableros[h["tablero"]] if 0 <= h.get("tablero", -1) < len(tableros) else None
        if t is None or abs(t["ancho"] - h["ancho"]) > 1e-6 or abs(t["alto"] - h["alto"]) > 1e-6:
            inf.errores.append(f"{h['archivo']}: {h['ancho']:g} × {h['alto']:g} mm no es un tablero de su madera")
        usados[(h["grosor"], h.get("tablero"))] = usados.get((h["grosor"], h.get("tablero")), 0) + 1
    de_mas = [f"{n} tableros de {g:g} mm nº {i + 1} (hay {p['Maderas'][f'{g:g}']['tableros'][i]['cantidad']})"
              for (g, i), n in usados.items() if i is not None and i < len(p["Maderas"][f"{g:g}"]["tableros"])
              and (p["Maderas"][f"{g:g}"]["tableros"][i]["cantidad"] or n) < n]
    inf.check(not de_mas, f"tableros: {len(man['hojas'])} hojas, cada una de un tablero de su madera y sin "
              f"pasar de los que hay", f"tableros: más de los que hay: {de_mas}")
    por_id = {x["id"]: x for x in man["piezas"]}
    vistos = {}
    total = comparados = 0
    for h in man["hojas"]:
        ruta = os.path.join(comun.DIR_SVG, h["archivo"])
        if not inf.check(os.path.exists(ruta), f"{h['archivo']} existe", f"falta {h['archivo']}"):
            continue
        ancho, alto, tr = comun.parsear_svg(ruta)
        total += len(tr)
        inf.check(abs(ancho - h["ancho"]) < 1e-6 and abs(alto - h["alto"]) < 1e-6,
                  f"{h['archivo']}: tamaño {ancho:g}×{alto:g} mm",
                  f"{h['archivo']}: tamaño {ancho}×{alto} distinto de su tablero ({h['ancho']:g}×{h['alto']:g})")
        fuera = [(x, y) for t in tr for x, y in t["puntos"]
                 if not (p["MargenHoja"] - 1e-6 <= x <= ancho - p["MargenHoja"] + 1e-6 and
                         p["MargenHoja"] - 1e-6 <= y <= alto - p["MargenHoja"] + 1e-6)]
        inf.check(not fuera, f"{h['archivo']}: todo dentro del margen de {p['MargenHoja']:g} mm",
                  f"{h['archivo']}: {len(fuera)} puntos fuera del área útil")
        rangos = [RANGO_TIPO[t["tipo"]] for t in tr]
        inf.check(rangos == sorted(rangos), f"{h['archivo']}: orden de corte correcto",
                  f"{h['archivo']}: orden de corte incorrecto")
        dup = casi_duplicados(tr)
        inf.check(dup == 0, f"{h['archivo']}: sin cortes duplicados",
                  f"{h['archivo']}: {dup} segmentos de corte duplicados o casi duplicados")
        # separación mínima entre piezas que no comparten línea de corte
        sep = max(p["SeparacionPiezas"], comun.SEPARACION_MINIMA)
        d_min, par_min = separacion_minima(tr, man)
        inf.check(d_min >= sep - 1e-3,
                  f"{h['archivo']}: separación mínima entre piezas {d_min:.2f} mm (≥ {sep:g})",
                  f"{h['archivo']}: {par_min} a {d_min:.2f} mm (mínimo {sep:g} mm)")
        # números: uno por pieza y nunca sobre el material de una pieza
        colocadas = {}
        for pid in h["piezas"]:
            pz = por_id[pid]
            m = pz["hoja"]["matriz"]
            t2 = despiece_2d.T2(((m[0][0], m[0][1]), (m[1][0], m[1][1])), (m[0][3], m[1][3]))
            colocadas[pid] = despiece_2d.transformar_cara(
                despiece_2d.cara_perfil(formas[pid], pz["grosor"]), t2)
        con_numero = {}
        sobre_pieza = []
        for t in tr:
            if t["tipo"] != "numero":
                continue
            con_numero[t["pieza"]] = con_numero.get(t["pieza"], 0) + 1
            pts = t["puntos"]
            muestras = pts + [((a[0] + b[0]) / 2, (a[1] + b[1]) / 2) for a, b in zip(pts, pts[1:])]
            for x, y in muestras:
                v = fc_comun.V(x, y, 0)
                for pid, cara in colocadas.items():
                    bbc = cara.BoundBox
                    if bbc.XMin <= x <= bbc.XMax and bbc.YMin <= y <= bbc.YMax and \
                            cara.isInside(v, 1e-6, True):
                        sobre_pieza.append(por_id[pid]["nombre"])
        sin_numero = [por_id[i]["nombre"] for i in h["piezas"] if i not in con_numero]
        inf.check(not sin_numero, f"{h['archivo']}: todas las piezas tienen número",
                  f"{h['archivo']}: piezas sin número: {sin_numero}")
        inf.check(not sobre_pieza, f"{h['archivo']}: ningún número queda grabado sobre una pieza",
                  f"{h['archivo']}: números grabados sobre piezas: {sorted(set(sobre_pieza))}")
        for t in tr:
            if t["tipo"] in ("exterior", "compartido"):
                for pid in t["pieza"].split("+"):
                    vistos.setdefault(pid, set()).add(h["archivo"])
        # contorno SVG == pieza colocada (piezas sin corte común)
        for t in tr:
            if t["tipo"] != "exterior" or not t["cerrada"] or "+" in t["pieza"]:
                continue
            pz = por_id[t["pieza"]]
            if pz["hoja"]["corte_comun"]:
                continue
            # el perfil de la pieza 3D, ajustado al grosor real de la madera, desplazado como en
            # el corte y llevado a su sitio en el tablero
            exterior = despiece_2d.poligonos(despiece_2d.cara_perfil(formas[pz["id"]], pz["grosor"]))[0]
            reglas = cortar.reglas_grosor(pz.get("ajustes_grosor", []), reales)
            if reglas:
                exterior = [tuple(cortar.mover_grosor(q, reglas)) for q in exterior]
            desp = comun.desplazamiento(pz["kerf"], pz["juego"])
            exterior = (nesting.desplazar(exterior, desp) or [exterior])[0]
            m = pz["hoja"]["matriz"]
            t2 = despiece_2d.T2(((m[0][0], m[0][1]), (m[1][0], m[1][1])), (m[0][3], m[1][3]))
            cx, cy, a = centroide_poligono(t["puntos"])
            ex, ey, ea = centroide_poligono([t2(q) for q in exterior])
            err_c = math.hypot(cx - ex, cy - ey)
            comparados += 1
            if abs(abs(a) - abs(ea)) > max(0.5, 0.002 * abs(ea)) or err_c > 0.05:
                inf.errores.append(f"{pz['nombre']}: el contorno del SVG no coincide con la pieza "
                                   f"(área {abs(a):.2f} vs {abs(ea):.2f}, centro a {err_c:.3f} mm)")
    faltan = [por_id[i]["nombre"] for i in por_id if i not in vistos]
    repetidas = [por_id[i]["nombre"] for i, hs in vistos.items() if len(hs) > 1]
    inf.check(not faltan and not repetidas, f"las {len(por_id)} piezas están en exactamente una hoja",
              f"piezas sin hoja: {faltan}; en varias hojas: {repetidas}")
    inf.ok.append(f"contorno SVG = pieza colocada (área y centro) en {comparados} piezas sin corte común")
    inf.ok.append(f"{len(man['hojas'])} hojas, {total} trayectorias, "
                  f"{len(man.get('corte_comun', []))} grupos con corte común (parejas y racimos)")
    for a in man.get("avisos_svg", []):
        inf.avisos.append("svg: " + a)
    return total


def validar_grabado(inf, man, formas):
    from PIL import Image, ImageChops, ImageDraw
    from shapely.geometry import Polygon

    p, sil, gr = man["parametros"], man.get("silleria", {}), man.get("grabado", {})
    grabadas = [x for x in man["piezas"] if x["grabado"]]
    if not grabadas:
        return
    con_imagen = [x for x in grabadas if x.get("grabado_imagen")]
    if not con_imagen:
        inf.avisos.append(f"grabado: {len(grabadas)} piezas con Grabado pero sin trama "
                          f"(no hay dibujos en out/piedras)")
        return
    # sin dibujos de un tipo, sus piezas salen lisas (aviso); con dibujos, es un error
    dibujos = gr.get("dibujos", {})
    # sin cara libre (ya avisado en el paso svg) no hay nada que grabar
    sin = [x for x in grabadas if not x.get("grabado_imagen") and x.get("zona_grabado")]
    sin_dibujos = [x for x in sin if not dibujos.get(comun.DIBUJOS_TRAMA[x.get("trama") or "Silleria"])]
    if sin_dibujos:
        inf.avisos.append(f"grabado: {len(sin_dibujos)} piezas sin trama porque faltan sus dibujos")
    sin = [x["nombre"] for x in sin if x not in sin_dibujos]
    inf.check(not sin, f"grabado: trama en las {len(grabadas) - len(sin_dibujos)} piezas con Grabado",
              f"grabado: piezas con Grabado sin trama: {sin}")
    sin_b = [x["nombre"] for x in con_imagen if x.get("dos_caras") and x.get("zona_grabado_b")
             and not x.get("grabado_imagen_b")]
    inf.check(not sin_b, "grabado: cara B en todas las piezas con DosCaras",
              f"grabado: piezas con DosCaras sin cara B: {sin_b}")
    svgs = {}
    for h in man["hojas"]:
        for archivo in (h["archivo"], h.get("cara_b")):
            if archivo and os.path.exists(os.path.join(comun.DIR_SVG, archivo)):
                with open(os.path.join(comun.DIR_SVG, archivo), encoding="utf-8") as f:
                    svgs[archivo] = f.read()
    por_hoja = {h["archivo"]: h for h in man["hojas"]}
    fuera_hoja, fuera_pieza, mal_svg = [], [], []
    for x in con_imagen:
        for clave in ("grabado_imagen", "grabado_imagen_b"):
            gi = x.get(clave)
            if not gi:
                continue
            nombre = x["nombre"] + (" (cara B)" if clave.endswith("_b") else "")
            archivo = x["hoja"]["archivo"] if clave == "grabado_imagen" else por_hoja[x["hoja"]["archivo"]].get("cara_b")
            capa = re.search(r'<g id="grabado".*?</g>', svgs.get(archivo, ""), re.S)
            if not capa or capa.group(0).count(f'data-pieza="{x["id"]}"') != 1:
                mal_svg.append(nombre)
            # esquinas de la imagen en la hoja (la cara B va en espejo: x → ancho − x,
            # que deja dentro del área útil lo que ya lo estaba)
            m = x["hoja"]["matriz"]
            x0, y1 = gi["origen"]
            hoja = por_hoja[x["hoja"]["archivo"]]
            for u, v in ((0, 0), (gi["ancho_mm"], 0), (0, gi["alto_mm"]), (gi["ancho_mm"], gi["alto_mm"])):
                lx, ly = x0 + u, y1 - v
                hx = m[0][0] * lx + m[0][1] * ly + m[0][3]
                hy = m[1][0] * lx + m[1][1] * ly + m[1][3]
                if not (p["MargenHoja"] - 1e-6 <= hx <= hoja["ancho"] - p["MargenHoja"] + 1e-6 and
                        p["MargenHoja"] - 1e-6 <= hy <= hoja["alto"] - p["MargenHoja"] + 1e-6):
                    fuera_hoja.append(nombre)
                    break
            # píxeles grabados fuera de la pieza (con su margen, menos 2 px de tolerancia)
            im = Image.open(os.path.join(comun.OUT, gi["archivo"])).convert("L")
            res = gi["px_mm"]
            ext, huecos = despiece_2d.poligonos(despiece_2d.cara_perfil(formas[x["id"]], x["grosor"]))
            zona = Polygon(ext, huecos).buffer(0).buffer(-(sil.get("MargenBorde", 0) - 2 / res))
            permitido = Image.new("L", im.size, 0)
            d = ImageDraw.Draw(permitido)
            partes = [zona] if zona.geom_type == "Polygon" else list(getattr(zona, "geoms", []))
            for z in partes:
                d.polygon([((a - x0) * res, (y1 - b) * res) for a, b in z.exterior.coords], fill=255)
                for h in z.interiors:
                    d.polygon([((a - x0) * res, (y1 - b) * res) for a, b in h.coords], fill=0)
            grabado = Image.eval(im, lambda v: 255 if v < 128 else 0)
            malos = ImageChops.subtract(grabado, permitido).histogram()[255]
            if malos:
                fuera_pieza.append(f"{nombre} ({malos} px)")
    inf.check(not mal_svg, "grabado: cada imagen de trama está una vez en la capa de su hoja",
              f"grabado: imagen ausente o repetida en la hoja: {mal_svg}")
    inf.check(not fuera_hoja, f"grabado: todo dentro del margen de {p['MargenHoja']:g} mm",
              f"grabado: imágenes fuera del área útil: {fuera_hoja}")
    inf.check(not fuera_pieza, "grabado: nada grabado fuera de las piezas ni junto a sus cortes",
              f"grabado: píxeles grabados fuera de la pieza o en su margen: {fuera_pieza}")
    validar_cara_b(inf, man, svgs)
    vistas = {s["dibujo"] for s in gr.get("sorpresas", [])}
    n_sorpresas = dibujos.get("sorpresas", 0)
    if len(vistas) < n_sorpresas:
        inf.avisos.append(f"grabado: solo salen {len(vistas)} de las {n_sorpresas} piedras sorpresa")
    texto = (f"grabado: {gr.get('piedras', 0)} piedras y {len(gr.get('sorpresas', []))} "
             f"sorpresas en {gr.get('piezas', 0)} piezas")
    if gr.get("madera"):
        texto += (f"; madera en {gr['madera']['piezas']} piezas "
                  f"({gr['madera']['dos_caras']} por las dos caras)")
    for trama, su in gr.get("suelos", {}).items():
        texto += f"; {trama} en {su['piezas']} suelos"
        if trama == "losas":
            texto += f" ({len(su['especiales'])} especiales)"
    inf.ok.append(texto)
    for a in gr.get("avisos", []):
        inf.avisos.append("grabado: " + a)


TOLERANCIA_AREA_VECTOR = 0.05   # área del trazado frente a la del bitmap
_RE_CAPA_GRABADO = re.compile(r'<g id="grabado".*?</g>\n', re.S)
# ∫(x·y' − y·x') dt de una Bézier cúbica = Σ x_i·y_j·M_ij / 20 (Green: área = ½ ∮)
_M_BEZIER = ((0, 12, 6, 2), (-12, 0, 6, 6), (-6, -6, 0, 12), (-2, -6, -12, 0))


def _extremos_bezier(p0, p1, p2, p3):
    """Mínimo y máximo de una coordenada de una Bézier cúbica (no de sus puntos
    de control, que pueden quedar fuera de la curva)."""
    a, b, c = -p0 + 3 * p1 - 3 * p2 + p3, 2 * (p0 - 2 * p1 + p2), p1 - p0   # B'(t) / 3
    ts = []
    if abs(a) > 1e-12:
        disc = b * b - 4 * a * c
        if disc >= 0:
            ts = [(-b + s * disc ** 0.5) / (2 * a) for s in (1, -1)]
    elif abs(b) > 1e-12:
        ts = [-c / b]
    vals = [p0, p3] + [(1 - t) ** 3 * p0 + 3 * (1 - t) ** 2 * t * p1 + 3 * (1 - t) * t * t * p2 + t ** 3 * p3
                       for t in ts if 0 < t < 1]
    return min(vals), max(vals)


def area_trazado(d):
    """(área rellena, [xmin, ymin, xmax, ymax] de la curva) de un trazado
    absoluto M/L/C/Z de contornos que no se cruzan, con los agujeros al revés
    que su contorno (como los de potrace)."""
    toks = re.findall(r"[MLCZ]|-?\d+(?:\.\d+)?", d)
    doble, i, cmd = 0.0, 0, "M"
    actual = inicio = (0.0, 0.0)
    xs, ys = [], []
    while i < len(toks):
        if toks[i] in "MLCZ":
            cmd = toks[i]
            i += 1
            if cmd == "Z":
                (x0, y0), (x1, y1) = actual, inicio
                doble += x0 * y1 - x1 * y0
                actual = inicio
            continue
        n = 6 if cmd == "C" else 2
        v = [float(t) for t in toks[i:i + n]]
        i += n
        if cmd == "C":
            xs += _extremos_bezier(actual[0], v[0], v[2], v[4])
            ys += _extremos_bezier(actual[1], v[1], v[3], v[5])
        else:
            xs.append(v[0])
            ys.append(v[1])
        if cmd == "M":
            actual = inicio = (v[0], v[1])
            continue
        if cmd == "L":
            (x0, y0), (x1, y1) = actual, (v[0], v[1])
            doble += x0 * y1 - x1 * y0
        else:
            px = (actual[0], v[0], v[2], v[4])
            py = (actual[1], v[1], v[3], v[5])
            doble += sum(px[a] * py[b] * _M_BEZIER[a][b] for a in range(4) for b in range(4) if a != b) / 20
        actual = (v[-2], v[-1])
    caja = [min(xs), min(ys), max(xs), max(ys)] if xs else None
    return abs(doble) / 2, caja


def validar_svg_vectorial(inf, man):
    """out/svg_vectorial: los mismos SVG con la capa `grabado` trazada en vectores."""
    from PIL import Image

    p = man["parametros"]
    archivos = comun.archivos_svg(man)
    por_hoja = {h["archivo"]: h for h in man["hojas"]}
    capas, faltan, distintos, con_imagen = {}, [], [], []
    for archivo in archivos:
        ruta = os.path.join(comun.DIR_SVG_VECTORIAL, archivo)
        if not os.path.exists(ruta):
            faltan.append(archivo)
            continue
        with open(ruta, encoding="utf-8") as f:
            vectorial = f.read()
        with open(os.path.join(comun.DIR_SVG, archivo), encoding="utf-8") as f:
            bitmap = f.read()
        if _RE_CAPA_GRABADO.sub("", vectorial, 1) != _RE_CAPA_GRABADO.sub("", bitmap, 1):
            distintos.append(archivo)
        if "<image" in vectorial:
            con_imagen.append(archivo)
        capa = _RE_CAPA_GRABADO.search(vectorial)
        trazos = {}
        for attrs in re.findall(r"<path\b([^>]*)/>", capa.group(0) if capa else ""):
            a = dict(re.findall(r'([\w:-]+)="([^"]*)"', attrs))
            trazos.setdefault(a.get("data-pieza"), []).append(a.get("d", ""))
        capas[archivo] = trazos
    inf.check(not faltan, f"vectorial: los {len(archivos)} SVG tienen su versión en out/svg_vectorial",
              f"vectorial: faltan en out/svg_vectorial: {faltan}")
    inf.check(not distintos, "vectorial: cortes, marcado y registro idénticos a los SVG con bitmap",
              f"vectorial: distintos de out/svg fuera de la capa de grabado: {distintos}")
    inf.check(not con_imagen, "vectorial: sin imágenes", f"vectorial: llevan imágenes: {con_imagen}")
    mal_svg, fuera, areas_mal, contornos = [], [], [], 0
    for x in man["piezas"]:
        for clave in ("grabado_imagen", "grabado_imagen_b"):
            gi = x.get(clave)
            if not gi:
                continue
            b = clave.endswith("_b")
            nombre = x["nombre"] + (" (cara B)" if b else "")
            archivo = por_hoja[x["hoja"]["archivo"]].get("cara_b") if b else x["hoja"]["archivo"]
            if archivo not in capas:
                continue
            hist = Image.open(os.path.join(comun.OUT, gi["archivo"])).convert("L").histogram()
            area_bitmap = sum(hist[:128]) / gi["px_mm"] ** 2
            ds = capas[archivo].get(x["id"], [])
            if len(ds) != (1 if area_bitmap else 0):
                mal_svg.append(f"{nombre}: {len(ds)} trazados")
                continue
            if not ds:
                continue
            contornos += ds[0].count("M")
            area, caja = area_trazado(ds[0])
            tol = 1 / gi["px_mm"]   # el suavizado de potrace saca la curva hasta medio píxel
            # rectángulo de la imagen en la hoja (coordenadas SVG: y hacia abajo)
            m = x["hoja"]["matriz"]
            x0, y1 = gi["origen"]
            hoja = por_hoja[x["hoja"]["archivo"]]
            hx, hy = [], []
            for u, v in ((0, 0), (gi["ancho_mm"], 0), (0, gi["alto_mm"]), (gi["ancho_mm"], gi["alto_mm"])):
                lx, ly = x0 + u, y1 - v
                sx = m[0][0] * lx + m[0][1] * ly + m[0][3]
                hx.append(hoja["ancho"] - sx if b else sx)
                hy.append(hoja["alto"] - (m[1][0] * lx + m[1][1] * ly + m[1][3]))
            util = (p["MargenHoja"], p["MargenHoja"], hoja["ancho"] - p["MargenHoja"], hoja["alto"] - p["MargenHoja"])
            limite = (max(min(hx), util[0]), max(min(hy), util[1]), min(max(hx), util[2]), min(max(hy), util[3]))
            if caja is None or caja[0] < limite[0] - tol or caja[1] < limite[1] - tol \
                    or caja[2] > limite[2] + tol or caja[3] > limite[3] + tol:
                fuera.append(nombre)
            if abs(area - area_bitmap) > TOLERANCIA_AREA_VECTOR * area_bitmap:
                areas_mal.append(f"{nombre}: {area:.0f} mm² frente a {area_bitmap:.0f} mm² del bitmap")
    inf.check(not mal_svg, "vectorial: un trazado por imagen de trama, en la capa de su hoja",
              f"vectorial: trazados ausentes o repetidos: {mal_svg}")
    inf.check(not fuera, "vectorial: el grabado no sale de su imagen ni del área útil",
              f"vectorial: grabado fuera de su imagen o del área útil: {fuera}")
    inf.check(not areas_mal, f"vectorial: área grabada igual a la del bitmap "
              f"(± {TOLERANCIA_AREA_VECTOR:.0%}, {contornos} contornos)",
              f"vectorial: área distinta de la del bitmap: {areas_mal}")


_RE_ELEMENTO_SVG = re.compile(r"<(path|circle|line|rect)\b([^>]*)/>")
ESTILO_SVG = ("fill", "stroke", "stroke-width", "data-capa")


def elementos_capa(contenido, sin=ESTILO_SVG):
    """[(etiqueta, {atributo: valor})] de los elementos de una capa; sin los atributos `sin`."""
    return [(m.group(1), {k: v for k, v in re.findall(r'([\w:-]+)="([^"]*)"', m.group(2)) if k not in sin})
            for m in _RE_ELEMENTO_SVG.finditer(contenido)]


def validar_svg_capas(inf, man):
    """out/svg_capas: los mismos SVG con cada cosa en su capa y el color de su capa (Rhino)."""
    import grabado
    import svg_capas

    colores = {"area": [("none", comun.COLOR_AREA)], "registro": [("none", grabado.COLOR_REGISTRO)],
               "corte": [("none", comun.COLOR_CORTE)],
               "grabado": [(comun.COLOR_GRABADO, "none"), ("none", comun.COLOR_GRABADO)]}
    por_hoja = {a: h for h in man["hojas"] for a in (h["archivo"], h.get("cara_b")) if a}
    archivos = comun.archivos_svg(man)
    faltan, estructura, color_mal, area_mal, distintos = [], [], [], [], []
    for archivo in archivos:
        ruta = os.path.join(comun.DIR_SVG_CAPAS, archivo)
        if not os.path.exists(ruta):
            faltan.append(archivo)
            continue
        with open(ruta, encoding="utf-8") as f:
            texto = f.read()
        with open(os.path.join(comun.DIR_SVG, archivo), encoding="utf-8") as f:
            normal = svg_capas.capas_de(f.read())
        ruta_vec = os.path.join(comun.DIR_SVG_VECTORIAL, archivo)
        vectorial = None
        if os.path.exists(ruta_vec):
            with open(ruta_vec, encoding="utf-8") as f:
                vectorial = svg_capas.capas_de(f.read())
        cuerpo = texto[texto.find("</title>\n") + len("</title>\n"):]
        capas = [(m.group(1), m.group(2)) for m in svg_capas._RE_CAPA.finditer(cuerpo)]
        nombres = [c for c, _ in capas]
        esperadas = ["area", "grabado"] + (["registro"] if "registro" in normal else []) + ["corte"]
        if (nombres != esperadas or svg_capas._RE_CAPA.sub("", cuerpo) != "</svg>\n" or "<image" in texto
                or comun.COLOR_MARCADO.lower() in texto.lower()):
            estructura.append(f"{archivo}: {', '.join(nombres)}")
            continue
        capas = dict(capas)
        for nombre, contenido in capas.items():
            for etiqueta, attrs in elementos_capa(contenido, sin=()):
                if (attrs.get("fill"), attrs.get("stroke")) not in colores[nombre]:
                    color_mal.append(f"{archivo}: {etiqueta} en {nombre} con fill={attrs.get('fill')} "
                                     f"stroke={attrs.get('stroke')}")
                    break
        h = por_hoja[archivo]
        rect = f"M 0,0 L {h['ancho']:g},0 L {h['ancho']:g},{h['alto']:g} L 0,{h['alto']:g} Z"
        area = elementos_capa(capas["area"])
        if len(area) != 1 or area[0][1].get("d") != rect:
            area_mal.append(archivo)
        en_grabado = elementos_capa(capas["grabado"], sin=ESTILO_SVG + ("fill-rule",))
        tramas = [(e, {k: v for k, v in a.items() if k != "data-tipo"}) for e, a in en_grabado
                  if a.get("data-tipo") == "trama"]
        numeros = [(e, a) for e, a in en_grabado if a.get("data-tipo") != "trama"]
        iguales = (all(elementos_capa(capas.get(c, "")) == elementos_capa(normal.get(c, ""))
                       for c in ("corte", "registro"))
                   and numeros == elementos_capa(normal.get("marcado", ""))
                   and (vectorial is None
                        or tramas == elementos_capa(vectorial.get("grabado", ""), sin=ESTILO_SVG + ("fill-rule",))))
        if not iguales:
            distintos.append(archivo)
    inf.check(not faltan, f"capas: los {len(archivos)} SVG tienen su versión en out/svg_capas",
              f"capas: faltan en out/svg_capas: {faltan}")
    inf.check(not estructura, "capas: area, grabado, registro (si la hay) y corte, nada fuera de ellas, "
              "sin imágenes ni azul", f"capas: capas que no son las esperadas: {estructura}")
    inf.check(not color_mal, "capas: cada elemento con el color de su capa",
              f"capas: elementos con un color que no es el de su capa: {color_mal}")
    inf.check(not area_mal, "capas: el contorno del tablero en la capa area",
              f"capas: sin el contorno del tablero en la capa area: {area_mal}")
    inf.check(not distintos, "capas: cortes y registro de out/svg; números de out/svg y trama de "
              "out/svg_vectorial en la capa grabado",
              f"capas: geometría distinta de out/svg o de out/svg_vectorial: {distintos}")


def validar_cara_b(inf, man, svgs):
    """Primera pasada (cara B): su SVG con los agujeros de registro, y las marcas
    de alineación en el SVG normal justo donde quedan al voltear el tablero; sin
    registro (`registro no`), ni agujeros ni marcas."""
    p = man["parametros"]
    registro = p.get("Registro", True)
    hojas = [h for h in man["hojas"]
             if any(x.get("grabado_imagen_b") and x["hoja"]["archivo"] == h["archivo"] for x in man["piezas"])]
    if not hojas:
        return
    sep = max(p["SeparacionPiezas"], comun.SEPARACION_MINIMA)
    malos = []
    for h in hojas:
        if not h.get("cara_b") or h["cara_b"] not in svgs:
            malos.append(f"{h['archivo']}: falta el SVG de la cara B")
            continue
        circulos = lambda texto, capa: [(float(a), float(b)) for a, b in re.findall(  # noqa: E731
            rf'<circle data-capa="{capa}"[^>]*cx="([\d.]+)" cy="([\d.]+)"', texto)]
        agujeros = circulos(svgs[h["cara_b"]], "corte")
        marcas = circulos(svgs[h["archivo"]], "registro")
        if not registro:
            if agujeros or marcas or h.get("registro"):
                malos.append(f"{h['archivo']}: {len(agujeros)} agujeros de registro y {len(marcas)} marcas, "
                             "y el corte es sin registro")
            continue
        if len(agujeros) < 3 or len(marcas) != len(agujeros):
            malos.append(f"{h['archivo']}: {len(agujeros)} agujeros de registro y {len(marcas)} marcas")
            continue
        # al voltear el tablero (x → ancho − x) cada agujero cae en su marca
        volteados = sorted((round(h["ancho"] - a, 2), round(b, 2)) for a, b in agujeros)
        if volteados != sorted((round(a, 2), round(b, 2)) for a, b in marcas):
            malos.append(f"{h['archivo']}: los agujeros de la cara B no caen en las marcas al voltear")
        _, alto, trs = comun.parsear_svg(os.path.join(comun.DIR_SVG, h["archivo"]))
        for a, b in marcas:
            pt = (a, alto - b)
            dmin = min(_dist_polilinea(pt, t["puntos"], t["cerrada"]) for t in trs)
            if dmin < sep:
                malos.append(f"{h['archivo']}: marca de registro a {dmin:.1f} mm de un corte")
            if not (p["MargenHoja"] <= a <= h["ancho"] - p["MargenHoja"]
                    and p["MargenHoja"] <= b <= h["alto"] - p["MargenHoja"]):
                malos.append(f"{h['archivo']}: marca de registro fuera del área útil")
    inf.check(not malos, f"cara B: {len(hojas)} tableros con primera pasada y "
              + ("registro correcto" if registro else "sin registro (desactivado)"),
              f"cara B: {'; '.join(malos)}")


def _dist_polilinea(pt, puntos, cerrada):
    pts = list(puntos) + ([puntos[0]] if cerrada else [])
    mejor = float("inf")
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        dx, dy = x1 - x0, y1 - y0
        t = 0.0 if dx == dy == 0 else max(0.0, min(1.0, ((pt[0] - x0) * dx + (pt[1] - y0) * dy) / (dx * dx + dy * dy)))
        mejor = min(mejor, math.hypot(pt[0] - x0 - t * dx, pt[1] - y0 - t * dy))
    return mejor


def separacion_minima(trayectorias, man):
    """Menor distancia entre líneas de corte de piezas que no las comparten.

    Las piezas de un grupo de corte común (pareja o racimo) cuentan como una unidad.
    """
    import Part
    unidad = {}
    for grupo in man.get("corte_comun", []):
        for q in grupo:
            unidad[q] = "+".join(grupo)
    lineas = {}
    for t in trayectorias:
        if t["capa"] != "corte":
            continue
        primera = t["pieza"].split("+")[0]
        clave = unidad.get(primera, t["pieza"])
        pts = [fc_comun.V(x, y, 0) for x, y in t["puntos"]]
        if t["cerrada"]:
            pts.append(pts[0])
        lineas.setdefault(clave, []).append(Part.makePolygon(pts))
    formas = {k: Part.makeCompound(v) for k, v in lineas.items()}
    d_min, par = float("inf"), None
    claves = sorted(formas)
    for i, a in enumerate(claves):
        ba = formas[a].BoundBox
        for b in claves[i + 1:]:
            bb = formas[b].BoundBox
            hueco = max(bb.XMin - ba.XMax, ba.XMin - bb.XMax, bb.YMin - ba.YMax, ba.YMin - bb.YMax)
            if hueco >= d_min or hueco > 20:
                continue
            d = formas[a].distToShape(formas[b])[0]
            if d < d_min:
                d_min, par = d, f"{a} / {b}"
    return d_min, par


def validar_grupos(inf, man):
    """Piezas con el mismo número: mismo grosor y misma área."""
    por_num = {}
    for p in man["piezas"]:
        por_num.setdefault(p["numero"], []).append(p)
    malos = [n for n, ps in por_num.items()
             if len({x["grosor"] for x in ps}) > 1 or
             max(x["volumen"] for x in ps) - min(x["volumen"] for x in ps) > 0.5]
    inf.check(not malos, f"{len(por_num)} números de pieza; las piezas con el mismo número son iguales",
              f"números compartidos por piezas distintas: {malos}")


def manifiesto_elemento(e):
    return comun.leer_json(os.path.join(comun.dir_elemento(e), "manifest.json"))


def programa(nombre, *args):
    """[nombre, *args] para subprocess. validar.py va en freecadcmd: si es el flatpak de FreeCAD,
    los programas del sistema que no trae (pdfinfo, pdftotext) se lanzan fuera, con flatpak-spawn."""
    if shutil.which(nombre) is None and os.path.exists("/.flatpak-info") and shutil.which("flatpak-spawn"):
        return ["flatpak-spawn", "--host", nombre, *args]
    return [nombre, *args]


def paginas_pdf(ruta):
    salida = subprocess.run(programa("pdfinfo", ruta), capture_output=True, text=True).stdout
    return int(next(l.split()[-1] for l in salida.splitlines() if l.startswith("Pages:")))


def validar_montaje(inf, man):
    """Montaje de cada elemento del pedido (el de su despiece, el de sus instrucciones y su vídeo)."""
    for pedido in man.get("pedido", []):
        e = pedido["elemento"]
        man_e = manifiesto_elemento(e)
        piezas = man_e["piezas"]
        pasos = man_e.get("montaje", {}).get("pasos", [])
        sin = [p["nombre"] for p in piezas if "montaje" not in p]
        inf.check(not sin, f"{e}: {len(pasos)} pasos de montaje para {len(piezas)} piezas",
                  f"{e}: piezas sin paso de montaje: {sin}")
        # Cada pieza se coloca una sola vez; los pasos de tipo «subconjunto»
        # vuelven a mover piezas ya montadas en él y no cuentan.
        en_pasos = [i for paso in pasos if paso.get("tipo", "pieza") == "pieza" for i in paso["piezas"]]
        inf.check(sorted(en_pasos) == sorted(p["id"] for p in piezas),
                  f"{e}: cada pieza se coloca en un único paso", f"{e}: piezas repetidas o ausentes en los pasos")
        comprados = man_e.get("comprados", [])
        if comprados:
            en_pasos_c = [c for paso in pasos for c in paso.get("comprados", [])]
            inf.check(sorted(en_pasos_c) == sorted(c["id"] for c in comprados),
                      f"{e}: {len(comprados)} elementos comprados, cada uno en un único paso",
                      f"{e}: elementos comprados repetidos o sin paso de montaje")
            ids_pieza = {p["id"] for p in piezas}
            paso_pieza = {i: paso["numero"] for paso in pasos
                          if paso.get("tipo", "pieza") == "pieza" for i in paso["piezas"]}
            tarde = [c["nombre"] for c in comprados
                     if not set(c["anfitriones"]) <= ids_pieza
                     or c.get("paso", 0) <= max(paso_pieza.get(a, 10 ** 9) for a in c["anfitriones"])]
            inf.check(not tarde, f"{e}: cada elemento comprado va después de colocar sus piezas",
                      f"{e}: elementos comprados antes que sus piezas: {tarde}")
        forzadas = [p["nombre"] for p in piezas if p.get("montaje", {}).get("forzada")]
        if forzadas:
            inf.avisos.append(f"montaje de {e}: {len(forzadas)} piezas no tienen trayectoria recta libre "
                              f"(se montan inclinándolas): {', '.join(forzadas)}")


def validar_pdf(inf, man):
    """Instrucciones de cada elemento del pedido: están en out/pdf, son las de su despiece, al
    día y con todas sus páginas."""
    import despiece
    instrucciones = {i["elemento"]: i for i in man.get("instrucciones", [])}
    for pedido in man.get("pedido", []):
        e = pedido["elemento"]
        i = instrucciones.get(e)
        ruta = os.path.join(comun.DIR_PDF, i["archivo"]) if i else None
        if not inf.check(ruta and os.path.exists(ruta), f"{e}: PDF de instrucciones en out/pdf",
                         f"{e}: falta el PDF de instrucciones (pasos despiece y corte)"):
            continue
        original = despiece.pdf_instrucciones(e)
        inf.check(os.path.exists(original) and filecmp.cmp(ruta, original, shallow=False),
                  f"{e}: PDF igual al de su despiece", f"{e}: el PDF de out/pdf no es el de su despiece")
        viejos = despiece.desfasados(e, despiece.PASOS_SIN_VIDEO)
        inf.check(not viejos, f"{e}: despiece, instrucciones y tutorial al día",
                  f"{e}: despiece desactualizado ({', '.join(viejos)}): python3 scripts/despiece.py {e}")
        man_e = manifiesto_elemento(e)
        pasos = man_e.get("montaje", {}).get("pasos", [])
        paginas = paginas_pdf(ruta)
        minimo = 1 + math.ceil(len(pasos) / 2)
        inf.check(paginas == man_e.get("salidas", {}).get("pdf", {}).get("paginas") and paginas >= minimo,
                  f"{e}: PDF con {paginas} páginas ({len(pasos)} pasos)",
                  f"{e}: PDF con {paginas} páginas (se esperaban ≥ {minimo})")


def validar_tutorial(inf, man):
    """Tutorial de FreeCAD de cada elemento del pedido: en out/pdf, igual al de su despiece, con
    las páginas de su manifiesto y todos sus objetos de diseño nombrados."""
    import despiece
    tutoriales = {t["elemento"]: t for t in man.get("tutoriales", [])}
    for pedido in man.get("pedido", []):
        e = pedido["elemento"]
        t = tutoriales.get(e)
        ruta = os.path.join(comun.DIR_PDF, t["archivo"]) if t else None
        datos = os.path.join(comun.dir_elemento(e), "tmp", "tutorial", "datos.json")
        if not inf.check(ruta and os.path.exists(ruta) and os.path.exists(datos),
                         f"{e}: tutorial de FreeCAD en out/pdf", f"{e}: falta el tutorial de FreeCAD (despiece)"):
            continue
        original = despiece.pdf_tutorial(e)
        inf.check(os.path.exists(original) and filecmp.cmp(ruta, original, shallow=False),
                  f"{e}: tutorial igual al de su despiece", f"{e}: el tutorial de out/pdf no es el de su despiece")
        man_e = manifiesto_elemento(e)
        tut = man_e.get("salidas", {}).get("tutorial", {})
        paginas = paginas_pdf(ruta)
        inf.check(paginas == tut.get("paginas"), f"{e}: tutorial con {paginas} páginas",
                  f"{e}: tutorial con {paginas} páginas ≠ manifiesto ({tut.get('paginas')})")
        texto = subprocess.run(programa("pdftotext", ruta, "-"), capture_output=True, text=True).stdout
        objetos = [o["label"] for c in comun.leer_json(datos)["capitulos"] for o in c["objetos"]]
        faltan = [o for o in objetos if o not in texto]
        inf.check(not faltan, f"{e}: tutorial con sus {len(objetos)} objetos de diseño",
                  f"{e}: al tutorial le faltan {len(faltan)} objetos: {', '.join(faltan[:5])}")
        sin_cap = tut.get("sin_capitulo", [])
        if sin_cap:
            inf.avisos.append(f"tutorial de {e}: {len(sin_cap)} objetos sin capítulo propio (salen en «Otras "
                              f"piezas»; añádelos a CAPITULOS en tutorial_datos.py): {', '.join(sin_cap[:8])}")


def validar_videos(inf, man, exigir_video):
    """Vídeo de cada elemento del pedido: al día, escena fiel (piezas, trayectorias de sus SVG,
    sillería, poses) y duración prevista; copia en out/video. Sin `exigir_video` (build
    --sin-video) lo que falte o esté viejo es un aviso."""
    import despiece
    falta = inf.errores.append if exigir_video else inf.avisos.append
    videos = {v["elemento"]: v for v in man.get("videos", [])}
    for pedido in man.get("pedido", []):
        e = pedido["elemento"]
        mp4 = despiece.video(e)
        dir_video = os.path.dirname(mp4)
        ruta = os.path.join(dir_video, "verificacion.json")
        if not os.path.exists(mp4) or not os.path.exists(ruta):
            falta(f"{e}: vídeo no renderizado (python3 scripts/despiece.py {e})")
            continue
        viejos = despiece.desfasados(e, despiece.PASOS_VIDEO)
        if viejos:
            falta(f"{e}: vídeo desactualizado ({', '.join(viejos)}): python3 scripts/despiece.py {e}"
                  + (" --preview" if despiece.PREVIEW else ""))
            continue
        v = comun.leer_json(ruta)
        man_e = manifiesto_elemento(e)
        n_svg = 0
        for h in comun.leer_json(os.path.join(dir_video, "tableros.json"))["hojas"]:
            n_svg += len(comun.parsear_svg(os.path.join(dir_video, "svg", h["archivo"]))[2])
        inf.check(v["piezas_en_escena"] == len(man_e["piezas"]),
                  f"{e}: vídeo con sus {v['piezas_en_escena']} piezas",
                  f"{e}: vídeo con {v['piezas_en_escena']} piezas ≠ {len(man_e['piezas'])}")
        inf.check(v["lineas_svg"] == n_svg == v["objetos_linea"],
                  f"{e}: vídeo con las {n_svg} trayectorias de sus tableros",
                  f"{e}: trayectorias del vídeo {v['lineas_svg']}/{v['objetos_linea']} ≠ SVG {n_svg}")
        grabadas = sum(1 for pz in man_e["piezas"] if pz.get("grabado_imagen", {}).get("atlas"))
        inf.check(v.get("piezas_grabadas", 0) == grabadas,
                  f"{e}: grabado de {grabadas} piezas en los tableros del vídeo",
                  f"{e}: grabado de {v.get('piezas_grabadas', 0)} piezas en los tableros del vídeo ≠ {grabadas}")
        inf.check(not v["errores_pose"] and not v["choques_en_vuelo"],
                  f"{e}: vídeo con poses clave exactas (≤ 0,01 mm) y sin choques",
                  f"{e}: vídeo con {len(v['errores_pose'])} poses fuera de tolerancia y "
                  f"{len(v['choques_en_vuelo'])} choques")
        salida = subprocess.run(programa("ffprobe", "-v", "error", "-show_entries", "format=duration",
                                         "-of", "default=nw=1:nk=1", mp4), capture_output=True, text=True).stdout
        dur = float(salida.strip() or 0)
        inf.check(abs(dur - v["duracion_s"]) < 0.6, f"{e}: vídeo de {dur:.1f} s",
                  f"{e}: vídeo de {dur:.1f} s (se esperaban {v['duracion_s']:.1f} s)")
        copia = os.path.join(comun.DIR_VIDEO, videos[e]["archivo"]) if e in videos else None
        inf.check(copia and os.path.exists(copia) and filecmp.cmp(copia, mp4, shallow=False),
                  f"{e}: vídeo copiado a out/video", f"{e}: el vídeo de out/video no es el de su despiece")


CUOTA_WEB = 50e6   # bytes que admite el hosting (publicar_web.py)


def validar_web(inf, man):
    web = comun.DIR_WEB
    paginas = ["index.html", "instrucciones.html", "cortar.html", "galeria.html"]
    faltan = [p for p in paginas if not os.path.exists(os.path.join(web, p))]
    if not inf.check(not faltan, f"web: {len(paginas)} páginas generadas", f"web: faltan {', '.join(faltan)}"):
        return
    rotos = set()
    for p in paginas:
        with open(os.path.join(web, p), encoding="utf-8") as f:
            html = f.read()
        for enlace in re.findall(r'(?:href|src|poster)="([^"#]+)"', html):
            enlace = enlace.split("?", 1)[0]       # estilo.css?v=… (contra la caché)
            if "://" not in enlace and not enlace.startswith("mailto:") \
                    and not os.path.exists(os.path.join(web, enlace)):
                rotos.add(f"{p} → {enlace}")
    inf.check(not rotos, "web: todos los enlaces locales existen",
              f"web: {len(rotos)} enlaces rotos: {', '.join(sorted(rotos)[:5])}")
    copias = [(os.path.join(comun.DIR_PDF, i["archivo"]), os.path.join(web, "descargas", i["archivo"]))
              for i in man.get("instrucciones", [])]
    distintas = [os.path.basename(a) for a, b in copias
                 if not os.path.exists(b) or not filecmp.cmp(a, b, shallow=False)]
    inf.check(not distintas, f"web: descargas al día ({len(copias)} ficheros)",
              f"web: descargas desactualizadas: {', '.join(distintas)}")
    with open(os.path.join(web, "index.html"), encoding="utf-8") as f:
        inf.check('src="media/portada.webp?v=' in f.read(), "web: portada con la imagen fija",
                  "web: falta la imagen fija en la portada")
    # El hosting admite 50 MB: el vídeo de la animación no se sube (sí los de la galería)
    videos = sorted(os.path.relpath(os.path.join(raiz, f), web)
                    for raiz, _, ficheros in os.walk(web) for f in ficheros
                    if f.lower().endswith(".mp4") and not os.path.relpath(raiz, web).startswith("galeria"))
    inf.check(not videos, "web: sin vídeo de la animación",
              f"web: no se debe subir el vídeo: {', '.join(videos)}")
    # Los tutoriales de FreeCAD no se publican: sin sus PDF no tienen sentido, y con ellos la
    # web no cabe en el hosting.
    total = sum(os.path.getsize(os.path.join(raiz, f)) for raiz, _, ficheros in os.walk(web) for f in ficheros)
    inf.check(total <= CUOTA_WEB, f"web: {total / 1e6:.1f} MB, cabe en el hosting ({CUOTA_WEB / 1e6:.0f} MB)",
              f"web: {total / 1e6:.1f} MB, no cabe en el hosting ({CUOTA_WEB / 1e6:.0f} MB)")


def validar_privacidad(inf):
    """El repositorio y la web son públicos: sin GPS en las fotos ni rutas locales en la web."""
    def ficheros(raiz):
        for d, _, nombres in os.walk(raiz):
            for n in sorted(nombres):
                yield os.path.join(d, n)

    def con_gps(raiz):
        malas = []
        for ruta in ficheros(raiz):
            if ruta.lower().endswith(quitar_gps.EXTENSIONES):
                with open(ruta, "rb") as f:
                    if quitar_gps.tiene_gps(f.read()):
                        malas.append(os.path.relpath(ruta, comun.RAIZ))
        return malas

    fotos = con_gps(os.path.join(comun.RAIZ, "referencias"))
    inf.check(not fotos, "privacidad: ninguna foto de referencias/ lleva GPS",
              f"privacidad: fotos con GPS (python3 scripts/quitar_gps.py <foto>): {', '.join(fotos)}")
    web = con_gps(comun.DIR_WEB)
    inf.check(not web, "privacidad: ninguna imagen de la web lleva GPS",
              f"privacidad: imágenes de la web con GPS: {', '.join(web)}")
    locales = [r.encode() for r in {comun.RAIZ, os.path.expanduser("~")} if len(r) > 1]
    con_rutas = []
    for ruta in ficheros(comun.DIR_WEB):
        rel = os.path.relpath(ruta, comun.DIR_WEB)
        if ruta.endswith(".zip"):
            with zipfile.ZipFile(ruta) as z:
                con_rutas += [f"{rel}:{n}" for n in z.namelist() if any(x in z.read(n) for x in locales)]
        elif ruta.endswith((".html", ".js", ".json", ".css", ".txt", ".svg")):
            with open(ruta, "rb") as f:
                if any(x in f.read() for x in locales):
                    con_rutas.append(rel)
    inf.check(not con_rutas, "privacidad: la web no lleva rutas locales",
              f"privacidad: rutas locales en la web: {', '.join(con_rutas[:10])}")


def main():
    import despiece
    args = fc_comun.args_script()
    exigir_video = "--sin-video" not in args
    despiece.PREVIEW = despiece.PREVIEW or "--preview" in args   # (o CASTILLO_PREVIEW=1)
    man = comun.leer_manifiesto()
    formas = fc_comun.cargar_piezas_locales(man)
    inf = Informe()
    pr = comun.Progreso("Validación", 9)
    validar_piezas(inf, man, formas)
    pr(1, "piezas")
    validar_svg(inf, man, formas)
    pr(1, "SVG")
    validar_grabado(inf, man, formas)
    validar_svg_vectorial(inf, man)
    validar_svg_capas(inf, man)
    pr(1, "grabado")
    validar_grupos(inf, man)
    validar_montaje(inf, man)
    pr(2, "montaje")
    validar_pdf(inf, man)
    validar_tutorial(inf, man)
    pr(2, "PDF")
    validar_videos(inf, man, exigir_video)
    pr(1, "vídeos")
    validar_web(inf, man)
    validar_privacidad(inf)
    pr.fin("web")
    comun.escribir_json(os.path.join(comun.OUT, "informe_validacion.json"),
                        {"errores": inf.errores, "avisos": inf.avisos, "correcto": inf.ok})
    for m in inf.ok:
        print("  OK   ", m)
    for m in inf.avisos:
        print("  AVISO", m)
    for m in inf.errores:
        print("  ERROR", m)
    print(f"Validación: {len(inf.errores)} errores, {len(inf.avisos)} avisos, {len(inf.ok)} comprobaciones OK")
    return 1 if inf.errores else 0


if fc_comun.es_script_principal(__file__):
    fc_comun.ejecutar(main)
