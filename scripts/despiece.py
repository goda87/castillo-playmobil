#!/usr/bin/env python3
"""Despiece de cada elemento: del modelo de FreeCAD a piezas listas para cortar.

Cada elemento (castillo, banco, mesa, silla, abrevadero, parapeto, ariete; ver
comun.ELEMENTOS) tiene su modelo en modelos/<elemento>.FCStd y su despiece en
out/elementos/<elemento>/, que no depende del tablero ni de cuántos se corten:

  preparar   freecadcmd  crea el modelo si falta, copia los VarSets compartidos
                         del castillo, etiqueta y regenera puertas, puente o asedio
  juntas     freecadcmd  juntas de peine → piezas/*.brep|stl, manifest.json
  perfiles   freecadcmd  perfiles 2D a su medida, números de pieza, corte común y zonas
                         de grabado → unidades.json
  grabado    python3     trama grabada de cada pieza → grabado/*.png, trazos.json, atlas.png
  montaje    freecadcmd  orden de montaje y direcciones de inserción (manifest.json)
  pasos      blender     renders de los pasos → tmp/pasos/*.png
  pdf        python3     instrucciones de montaje → pdf/instrucciones-<elemento>.pdf

Con los cuatro primeros cortar.py hace los SVG de cualquier pedido en segundos;
los tres últimos son las instrucciones del elemento, que no dependen del pedido
(cortar.py las copia a la carpeta del corte).

Solo se rehace lo que ha cambiado: cada paso guarda en cache.json una huella de
lo que lee (el modelo, el castillo si el elemento copia sus VarSets, los
scripts del paso y las fotos de las piedras) y se salta si coincide. Los
cambios en comun.py no cuentan: si tocas algo de allí que afecte al despiece,
usa --forzar.

Uso:
  python3 scripts/despiece.py                 todos los elementos
  python3 scripts/despiece.py silla ariete    solo esos
  python3 scripts/despiece.py --forzar silla  rehace la silla aunque esté al día
  python3 scripts/despiece.py --estado        dice qué está al día, sin hacer nada
"""

import argparse
import hashlib
import os
import subprocess
import sys
import time

DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, DIR)
import comun  # noqa: E402

# comun.py no cuenta (rutas, registro de elementos, pedidos…: casi nunca cambia el despiece);
# si cambias en él algo que sí lo cambie (TRAMAS, parámetros por defecto), usa --forzar.
COMUNES = ["fc_comun.py"]
FREECAD, PYTHON, BLENDER = ["freecadcmd"], ["python3"], ["blender", "-b", "-P"]
# (paso, programa, script, scripts de los que depende, salidas que deben existir,
#  pasos cuyo resultado lee). Las salidas con {e} llevan el nombre del elemento.
PASOS = [
    ("preparar", FREECAD, "preparar.py",
     ["etiquetar.py", "crear_accesorios.py", "crear_asedio.py", "crear_playmobil.py",
      "crear_puertas.py", "crear_puente.py"], [], []),
    ("juntas", FREECAD, "juntas.py", ["perfiles.py", "planificador.py"], ["manifest.json"], []),
    ("perfiles", FREECAD, "despiece_2d.py", ["nesting.py"], ["unidades.json"], ["juntas"]),
    ("grabado", PYTHON, "grabado.py", ["leer_piedras.py", "plantilla_piedras.py"],
     [os.path.join("grabado", "trazos.json")], ["perfiles"]),
    ("montaje", FREECAD, "secuencia_montaje.py", ["perfiles.py", "planificador.py"], [], ["juntas"]),
    ("pasos", BLENDER, "render_pasos.py", ["blender_escena.py"],
     [os.path.join("tmp", "pasos", "portada.png")], ["montaje", "grabado"]),
    ("pdf", PYTHON, "instrucciones.py", [], [os.path.join("pdf", "instrucciones-{e}.pdf")],
     ["pasos", "perfiles"]),
]
NOMBRES_PASOS = [p[0] for p in PASOS]
PASOS_CORTE = ["preparar", "juntas", "perfiles", "grabado"]        # lo que necesita cortar.py
PASOS_INSTRUCCIONES = ["montaje", "pasos", "pdf"]


def salidas_paso(elemento, paso):
    d = comun.dir_elemento(elemento)
    return [os.path.join(d, s.format(e=elemento)) for s in next(p[4] for p in PASOS if p[0] == paso)]


def pdf_instrucciones(elemento):
    return salidas_paso(elemento, "pdf")[0]
CACHE = "cache.json"


def huella_fichero(ruta, h):
    h.update(os.path.basename(ruta).encode())
    if os.path.exists(ruta):
        with open(ruta, "rb") as f:
            for bloque in iter(lambda: f.read(1 << 20), b""):
                h.update(bloque)
    else:
        h.update(b"(no existe)")


def huella(*partes, ficheros=()):
    h = hashlib.sha256()
    for p in partes:
        h.update(str(p).encode())
    for f in ficheros:
        huella_fichero(f, h)
    return h.hexdigest()[:20]


_PIEDRAS = None


def huella_piedras():
    """Huella de las piedras dibujadas (out/piedras/indice.json), releyendo las fotos si han cambiado."""
    global _PIEDRAS
    if _PIEDRAS is None:
        import grabado
        grabado.piedras_al_dia()
        _PIEDRAS = huella(ficheros=[os.path.join(comun.OUT_RAIZ, "piedras", "indice.json")])
    return _PIEDRAS


def huellas(elemento):
    """{paso: huella} con el modelo tal como está ahora en disco."""
    modelo = comun.fcstd_elemento(elemento)
    salida = {}
    for paso, _, script, deps, _, previos in PASOS:
        scripts = [os.path.join(DIR, s) for s in [script] + deps + COMUNES]
        anteriores = [salida[q] for q in previos]
        if paso == "preparar":
            fuentes = [modelo] + ([] if elemento == "castillo" else [comun.fcstd_elemento("castillo")])
            k = huella(elemento, ficheros=fuentes + scripts)
        elif paso == "juntas":
            k = huella(elemento, ficheros=[modelo] + scripts)
        elif paso == "grabado":
            k = huella(*anteriores, huella_piedras(), ficheros=scripts)
        else:
            k = huella(*anteriores, ficheros=scripts)
        salida[paso] = k
    return salida


def leer_cache(elemento):
    ruta = os.path.join(comun.dir_elemento(elemento), CACHE)
    return comun.leer_json(ruta) if os.path.exists(ruta) else {}


def al_dia(elemento, paso, cache, actuales):
    return (os.path.exists(comun.fcstd_elemento(elemento)) and cache.get(paso) == actuales[paso]
            and all(os.path.exists(s) for s in salidas_paso(elemento, paso)))


def pendientes(elemento, pasos=NOMBRES_PASOS):
    """Pasos de `pasos` que hay que mirar (el primero que no está al día y los siguientes)."""
    cache, actuales = leer_cache(elemento), huellas(elemento)
    for i, paso in enumerate(pasos):
        if not al_dia(elemento, paso, cache, actuales):
            return list(pasos[i:])
    return []


def desfasados(elemento, pasos=NOMBRES_PASOS):
    """Pasos de `pasos` cuya huella o salidas no están al día (para informar; preparar puede
    arrastrar a los siguientes si cambia el modelo)."""
    cache, actuales = leer_cache(elemento), huellas(elemento)
    return [paso for paso in pasos if not al_dia(elemento, paso, cache, actuales)]


def entorno(elemento):
    env = dict(os.environ)
    env.update(CASTILLO_ELEMENTO=elemento, CASTILLO_FCSTD=comun.fcstd_elemento(elemento),
               CASTILLO_OUT=comun.dir_elemento(elemento), CASTILLO_OUT_RAIZ=comun.OUT_RAIZ)
    return env


def ejecutar_paso(elemento, paso):
    _, programa, script, _, _, _ = next(p for p in PASOS if p[0] == paso)
    cmd = ([sys.executable] if programa == PYTHON else programa) + [os.path.join(DIR, script)]
    d = comun.dir_elemento(elemento)
    os.makedirs(os.path.join(d, "logs"), exist_ok=True)
    log = os.path.join(d, "logs", f"{paso}.log")
    inicio = time.time()
    print(f"-- {elemento}: {paso}", flush=True)
    with open(log, "w", encoding="utf-8") as f:
        proc = subprocess.Popen(cmd, cwd=comun.RAIZ, env=entorno(elemento), stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True, errors="replace")
        for linea in proc.stdout:          # línea a línea, para ver el avance
            f.write(linea)
            f.flush()
            print(linea, end="", flush=True)
        codigo = proc.wait()
    print(f"   ({time.time() - inicio:.0f} s, registro: {os.path.relpath(log, comun.RAIZ)})", flush=True)
    if codigo != 0:
        raise SystemExit(f"✗ {elemento}: el paso «{paso}» ha fallado (código {codigo}). "
                         f"Revisa {os.path.relpath(log, comun.RAIZ)}")


def actualizar(elementos, forzar=False, solo=NOMBRES_PASOS):
    """Rehace lo que haga falta del despiece de `elementos` (el castillo primero: los
    demás copian sus VarSets), solo los pasos de `solo`. Devuelve los elementos rehechos."""
    orden = sorted(dict.fromkeys(elementos), key=lambda e: e != "castillo")
    rehechos = []
    for elemento in orden:
        pasos = list(solo) if forzar else pendientes(elemento, solo)
        if not pasos:
            print(f"{elemento}: despiece al día.", flush=True)
            continue
        print(f"{elemento}: pendiente {', '.join(pasos)}…", flush=True)
        cache = leer_cache(elemento)
        d = comun.dir_elemento(elemento)
        os.makedirs(d, exist_ok=True)
        for paso in pasos:
            # se vuelve a mirar cada paso: si preparar no ha cambiado el modelo, las juntas
            # (y lo que sigue) siguen al día
            if not forzar and paso != pasos[0] and al_dia(elemento, paso, cache, huellas(elemento)):
                print(f"-- {elemento}: {paso} al día", flush=True)
                continue
            ejecutar_paso(elemento, paso)
            # la huella se toma después: preparar puede haber cambiado el modelo
            cache[paso] = huellas(elemento)[paso]
            comun.escribir_json(os.path.join(d, CACHE), cache)
        rehechos.append(elemento)
    return rehechos


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("elementos", nargs="*", help=f"por defecto todos: {', '.join(comun.ELEMENTOS)}")
    ap.add_argument("--forzar", action="store_true", help="rehace todos los pasos aunque estén al día")
    ap.add_argument("--estado", action="store_true", help="solo dice qué está al día")
    ap.add_argument("--sin-instrucciones", action="store_true",
                    help="solo lo que necesita el corte (sin montaje, renders ni PDF)")
    op = ap.parse_args()
    elementos = op.elementos or list(comun.ELEMENTOS)
    malos = [e for e in elementos if e not in comun.ELEMENTOS]
    if malos:
        ap.error(f"elementos desconocidos: {', '.join(malos)} (hay: {', '.join(comun.ELEMENTOS)})")
    if op.estado:
        for e in elementos:
            p = desfasados(e)
            print(f"{e:11} " + ("al día" if not p else "pendiente: " + ", ".join(p)))
        return 0
    inicio = time.time()
    rehechos = actualizar(elementos, op.forzar, PASOS_CORTE if op.sin_instrucciones else NOMBRES_PASOS)
    print(f"✓ Despiece: {len(rehechos)} elementos rehechos de {len(elementos)} "
          f"({(time.time() - inicio) / 60:.1f} min).", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
