#!/usr/bin/env python3
"""Build completo: del modelo de FreeCAD a SVG, PDF y vídeo, con validación.

Pasos (cada uno es un script independiente que se puede lanzar suelto):
  preparar     freecadcmd  etiqueta piezas nuevas y crea el VarSet `Laser`
  juntas       freecadcmd  juntas de peine → out/piezas, out/manifest.json
  svg          freecadcmd  nesting y plot de corte → out/svg/*.svg
  grabado      python3     sillería con las piedras dibujadas → capa de grabado de los SVG
  montaje      freecadcmd  orden de montaje y direcciones de inserción
  pasos        blender     imágenes de los pasos → out/tmp/pasos
  pdf          python3     instrucciones → out/pdf/instrucciones-montaje.pdf
  tutorial     python3     tutorial para rehacer el modelo en FreeCAD → out/pdf/tutorial-freecad.pdf
                           (llama a freecadcmd e imprime con Chromium)
  animacion    blender     vídeo → out/video/castillo.mp4
  web          python3     web estática → out/web (publicar: scripts/publicar_web.py)
  validar      freecadcmd  comprobaciones → out/informe_validacion.json

Uso:
  python3 scripts/build.py                 todo, calidad final
  python3 scripts/build.py --preview       renders rápidos (baja resolución)
  python3 scripts/build.py --sin-video     todo menos renderizar el vídeo
  python3 scripts/build.py --desde svg     continúa desde un paso
  python3 scripts/build.py --solo validar  solo un paso

Cada paso deja su registro en out/logs/<paso>.log. El build se detiene en
el primer paso que falla y termina con código != 0 si la validación
encuentra errores.
"""

import argparse
import os
import re
import shutil
import subprocess
import sys
import time

DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, DIR)
import comun  # noqa: E402

PASOS = ["preparar", "juntas", "svg", "grabado", "montaje", "pasos", "pdf", "tutorial", "animacion", "web", "validar"]
RUIDO = re.compile(r"^\s*$|^(Importing project files|Postprocessing|Recompute|saving)\.*$|"
                   r"^FreeCAD (1|is free)|^\(C\) 20|^Blender |^Read blend|^Fra:|^Saved|"
                   r"^Time:|^Timer |^Blender quit|^\d\d:\d\d\.\d+ ")
# Líneas de detalle que solo se muestran con --verbose (quedan en el registro).
DETALLE = re.compile(r"^paso \d+/\d+$|\s(Laser|Impresion3D|Comprado|Referencia)\s+[\d.]+ mm")


def comando(paso, op):
    fc = ["freecadcmd"]
    bl = ["blender", "-b", "-P"]
    extra_bl = ["--", "--preview"] if op.preview else []
    return {
        "preparar": fc + [os.path.join(DIR, "preparar.py")],
        "juntas": fc + [os.path.join(DIR, "juntas.py")],
        "svg": fc + [os.path.join(DIR, "exportar_svg.py")],
        "grabado": [sys.executable, os.path.join(DIR, "grabado.py")],
        "montaje": fc + [os.path.join(DIR, "secuencia_montaje.py")],
        "pasos": bl + [os.path.join(DIR, "render_pasos.py")] + extra_bl,
        "pdf": [sys.executable, os.path.join(DIR, "instrucciones.py")],
        "tutorial": [sys.executable, os.path.join(DIR, "tutorial.py")],
        "animacion": bl + [os.path.join(DIR, "animacion.py"), "--"]
        + (["--preview"] if op.preview else []) + (["--sin-render"] if op.sin_video else []),
        "web": [sys.executable, os.path.join(DIR, "web.py")],
        "validar": fc + [os.path.join(DIR, "validar.py")]
        + (["--", "--sin-video"] if op.sin_video else []),
    }[paso]


# (programa, módulos de Python que necesita, pasos que lo usan, cómo instalarlo en Arch).
# "a|b" = vale cualquiera de los dos.
DEPENDENCIAS = [
    ("freecadcmd", ["numpy", "matplotlib", "shapely"],
     {"preparar", "juntas", "svg", "montaje", "tutorial", "validar"},
     "sudo pacman -S freecad python-numpy python-matplotlib python-shapely"),
    ("python3", ["PIL"], {"grabado"}, "sudo pacman -S python-pillow"),
    ("blender", [], {"pasos", "animacion"}, "sudo pacman -S blender"),
    ("rsvg-convert", [], {"pdf"}, "sudo pacman -S librsvg"),
    ("pdfunite", [], {"pdf", "tutorial"}, "sudo pacman -S poppler"),
    ("chromium|google-chrome-stable|google-chrome", [], {"tutorial"}, "sudo pacman -S chromium"),
    ("gs", [], {"pdf"}, "sudo pacman -S ghostscript"),
    ("ffmpeg", [], {"pdf", "animacion", "web"}, "sudo pacman -S ffmpeg"),
]


def comprobar_dependencias(pasos):
    """Falla al principio, con el comando de instalación, si falta algo."""
    faltan = []
    for programa, modulos, usan, instalar in DEPENDENCIAS:
        if not usan & set(pasos):
            continue
        encontrado = next((p for p in programa.split("|") if shutil.which(p)), None)
        if encontrado is None:
            faltan.append((programa.split("|")[0], instalar))
            continue
        programa = encontrado
        if modulos:
            # (importlib.util.find_spec cuelga freecadcmd: se prueba con import)
            prueba = "".join(f"try:\n    import {m}\nexcept ImportError:\n    print('FALTA {m}')\n"
                             for m in modulos)
            r = subprocess.run([programa, "-c", prueba], capture_output=True, text=True)
            salida = r.stdout + r.stderr  # freecadcmd escribe por stderr
            for linea in salida.splitlines():
                if linea.startswith("FALTA "):
                    faltan.append((f"módulo Python '{linea.split()[1]}' para {programa}", instalar))
    for que, instalar in faltan:
        print(f"✗ Falta {que}. Instálalo con: {instalar}", flush=True)
    return not faltan


def limpiar(linea):
    linea = re.sub(r"\(\s*\d+ %\)", "", linea.replace("\t", " ")).strip()
    return "" if RUIDO.match(linea) else linea


def ejecutar(paso, op):
    os.makedirs(os.path.join(comun.OUT, "logs"), exist_ok=True)
    log = os.path.join(comun.OUT, "logs", f"{paso}.log")
    inicio = time.time()
    print(f"\n== {paso} ==", flush=True)
    with open(log, "w", encoding="utf-8") as f:
        proc = subprocess.Popen(comando(paso, op), cwd=comun.RAIZ, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True, errors="replace")
        for bruto in proc.stdout:
            f.write(bruto)
            for trozo in bruto.split("\r"):
                linea = limpiar(trozo)
                if linea and (op.verbose or not DETALLE.search(linea)):
                    print("  " + linea, flush=True)
        codigo = proc.wait()
    print(f"   ({time.time() - inicio:.0f} s, registro: {os.path.relpath(log, comun.RAIZ)})", flush=True)
    return codigo


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--preview", action="store_true", help="renders rápidos de baja resolución")
    ap.add_argument("--sin-video", action="store_true", help="no renderiza el vídeo")
    ap.add_argument("--desde", choices=PASOS, help="empieza en este paso")
    ap.add_argument("--solo", choices=PASOS, help="ejecuta solo este paso")
    ap.add_argument("--verbose", action="store_true", help="muestra toda la salida")
    op = ap.parse_args()

    pasos = [op.solo] if op.solo else PASOS[PASOS.index(op.desde):] if op.desde else PASOS
    if not comprobar_dependencias(pasos):
        return 2
    comun.asegurar_dirs()
    inicio = time.time()
    for paso in pasos:
        codigo = ejecutar(paso, op)
        if codigo != 0:
            print(f"\n✗ El paso '{paso}' ha fallado (código {codigo}). "
                  f"Revisa out/logs/{paso}.log", flush=True)
            return codigo
    print(f"\n✓ Build completo en {(time.time() - inicio) / 60:.1f} min", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
