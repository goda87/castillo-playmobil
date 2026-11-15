#!/usr/bin/env python3
"""Build completo: de los modelos de FreeCAD a SVG, PDF y vídeo, con validación.

Pasos (cada uno es un script independiente que se puede lanzar suelto):
  despiece     despiece.py de cada elemento (modelos/*.FCStd → out/elementos/*): prepara
               el modelo, juntas de peine, perfiles 2D, trama grabada y sus instrucciones
               de montaje (orden, renders y PDF). Con caché: solo rehace los elementos (y
               pasos) cuyo modelo o scripts han cambiado
  corte        python3     cortar.py del pedido completo (pedidos/completo.txt): nesting y
                           SVG → out/svg (grabado en bitmap) y out/svg_vectorial (en
                           vectores); copia las instrucciones de cada elemento a out/pdf;
                           compone out/manifest.json y out/piezas con la escena
                           (castillo y, a su izquierda, los demás elementos)
  montaje      freecadcmd  orden de montaje de la escena (para la animación)
  tutorial     python3     tutorial para rehacer el modelo en FreeCAD → out/pdf/tutorial-freecad.pdf
                           (llama a freecadcmd e imprime con Chromium)
  animacion    blender     vídeo → out/video/castillo.mp4
  web          python3     web estática → out/web (publicar: scripts/publicar_web.py)
  validar      freecadcmd  comprobaciones → out/informe_validacion.json

Uso:
  python3 scripts/build.py                 todo, calidad final
  python3 scripts/build.py --preview       renders rápidos (baja resolución)
  python3 scripts/build.py --sin-video     todo menos renderizar el vídeo
  python3 scripts/build.py --desde corte   continúa desde un paso
  python3 scripts/build.py --solo validar  solo un paso
  python3 scripts/build.py --pedido pedidos/otro.txt   documenta otro pedido

Para cortar solo unos elementos (sin documentación ni validación completa):
  python3 scripts/cortar.py castillo silla=2 ariete=3 --hoja 900x600

Cada paso deja su registro en out/logs/<paso>.log. El build se detiene en
el primer paso que falla y termina con código != 0 si la validación
encuentra errores.

Mientras un paso trabaja, una línea de estado muestra el tiempo del paso, la
barra de la tarea en curso (líneas `[progreso]` de comun.Progreso), la CPU
del proceso y de sus hijos (≈0 % mucho rato = esperando o colgado) y cuánto
hace de la última salida (aviso a partir de `SILENCIO_AVISO` s). Sin
terminal (salida redirigida o en segundo plano) escribe un latido cada
`LATIDO` s en su lugar.
"""

import argparse
import os
import queue
import re
import shutil
import subprocess
import sys
import threading
import time

DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, DIR)
import comun  # noqa: E402

PASOS = ["despiece", "corte", "montaje", "tutorial", "animacion", "web", "validar"]
RUIDO = re.compile(r"^\s*$|^(Importing project files|Postprocessing|Recompute|saving)\.*$|"
                   r"^FreeCAD (1|is free)|^\(C\) 20|^Blender |^Read blend|^Fra:|^Saved|"
                   r"^Time:|^Timer |^Blender quit|^\d\d:\d\d\.\d+ ")
# Líneas de detalle que solo se muestran con --verbose (quedan en el registro).
DETALLE = re.compile(r"^paso \d+/\d+$|\s(Laser|Impresion3D|Comprado|Referencia)\s+[\d.]+ mm")
SILENCIO_AVISO = 120   # s sin ninguna salida: se avisa en la línea de estado
LATIDO = 60            # s entre líneas de estado cuando no hay terminal
ANCHO_BARRA = 24
GIRO = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"


def comando(paso, op):
    fc = ["freecadcmd"]
    bl = ["blender", "-b", "-P"]
    return {
        "despiece": [sys.executable, os.path.join(DIR, "despiece.py")],
        "corte": [sys.executable, os.path.join(DIR, "cortar.py"), "--documentacion", "--sin-actualizar",
                  "--pedido", op.pedido],
        "montaje": fc + [os.path.join(DIR, "secuencia_montaje.py")],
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
     {"despiece", "montaje", "tutorial", "validar"},
     "sudo pacman -S freecad python-numpy python-matplotlib python-shapely"),
    ("python3", ["PIL"], {"despiece", "corte"}, "sudo pacman -S python-pillow"),
    ("potrace", [], {"despiece"}, "sudo pacman -S potrace"),
    ("blender", [], {"despiece", "animacion"}, "sudo pacman -S blender"),
    ("rsvg-convert", [], {"despiece"}, "sudo pacman -S librsvg"),
    ("pdfunite", [], {"despiece", "tutorial"}, "sudo pacman -S poppler"),
    ("chromium|google-chrome-stable|google-chrome", [], {"tutorial"}, "sudo pacman -S chromium"),
    ("gs", [], {"despiece"}, "sudo pacman -S ghostscript"),
    ("ffmpeg", [], {"despiece", "animacion", "web"}, "sudo pacman -S ffmpeg"),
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


def cpu_arbol(pid):
    """Segundos de CPU del proceso `pid` y sus descendientes vivos (Linux, /proc), o None."""
    try:
        hijos, cpu = {}, {}
        tick = os.sysconf("SC_CLK_TCK")
        for d in os.listdir("/proc"):
            if not d.isdigit():
                continue
            try:
                with open(f"/proc/{d}/stat") as f:
                    campos = f.read().rsplit(")", 1)[1].split()
            except OSError:
                continue
            hijos.setdefault(int(campos[1]), []).append(int(d))
            cpu[int(d)] = (int(campos[11]) + int(campos[12])) / tick
        total, pila = 0.0, [pid]
        while pila:
            p = pila.pop()
            total += cpu.get(p, 0.0)
            pila += hijos.get(p, [])
        return total
    except (OSError, ValueError, IndexError):
        return None


class Estado:
    """Línea de estado de un paso en marcha (se redibuja en el terminal)."""

    def __init__(self, paso, pid, terminal):
        self.paso, self.pid, self.terminal = paso, pid, terminal
        self.inicio = self.ultima_salida = self.ultimo_latido = time.time()
        self.tarea = None          # (nombre, hecho, total, resto)
        self.cpu_prev = (time.time(), cpu_arbol(pid))
        self.cpu = None
        self.giro = 0
        self.visible = False
        self.ultimo_dibujo = 0.0

    def medir_cpu(self):
        # Recorrer /proc cuesta: como mucho una vez por segundo. Si el build lee
        # más despacio de lo que escribe el paso, este se bloquea en la tubería.
        ahora = time.time()
        t0, c0 = self.cpu_prev
        if ahora - t0 < 1.0:
            return
        c = cpu_arbol(self.pid)
        if c is not None and c0 is not None:
            self.cpu = max(0.0, 100 * (c - c0) / (ahora - t0))
        self.cpu_prev = (ahora, c)

    def texto(self):
        ahora = time.time()
        partes = [f"{self.paso} {comun._mmss(ahora - self.inicio)}"]
        if self.tarea:
            nombre, hecho, total, resto = self.tarea
            lleno = round(ANCHO_BARRA * hecho / total) if total else 0
            barra = "█" * lleno + "░" * (ANCHO_BARRA - lleno)
            quedan = re.search(r"quedan ~[\d:]+", resto)
            partes.append(f"{nombre} {barra} {hecho}/{total}" + (f" ({quedan.group(0)})" if quedan else ""))
        if self.cpu is not None:
            partes.append(f"CPU {self.cpu:.0f} %")
        silencio = ahora - self.ultima_salida
        if silencio >= SILENCIO_AVISO:
            partes.append(f"⚠ sin salida desde hace {comun._mmss(silencio)}")
        elif silencio >= 10:
            partes.append(f"última salida hace {comun._mmss(silencio)}")
        return " · ".join(partes)

    def borrar(self):
        if self.terminal and self.visible:
            sys.stdout.write("\r\033[K")
            self.visible = False

    def dibujar(self):
        if time.time() - self.ultimo_dibujo < 0.2:
            return
        self.ultimo_dibujo = time.time()
        self.medir_cpu()
        if self.terminal:
            self.giro = (self.giro + 1) % len(GIRO)
            ancho = shutil.get_terminal_size((100, 20)).columns - 1
            sys.stdout.write("\r\033[K  " + (GIRO[self.giro] + " " + self.texto())[:ancho - 2])
            sys.stdout.flush()
            self.visible = True
        elif time.time() - self.ultimo_latido >= LATIDO:
            self.ultimo_latido = time.time()
            print("  … " + self.texto(), flush=True)

    def imprimir(self, linea):
        self.borrar()
        print("  " + linea, flush=True)


def ejecutar(paso, op):
    os.makedirs(os.path.join(comun.OUT, "logs"), exist_ok=True)
    log = os.path.join(comun.OUT, "logs", f"{paso}.log")
    inicio = time.time()
    print(f"\n== {paso} ==", flush=True)
    with open(log, "w", encoding="utf-8") as f:
        proc = subprocess.Popen(comando(paso, op), cwd=comun.RAIZ, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True, errors="replace")
        # El hilo lee la salida; el principal redibuja el estado aunque el paso calle.
        lineas = queue.Queue()

        def leer():
            for bruto in proc.stdout:
                lineas.put(bruto)
            lineas.put(None)
        threading.Thread(target=leer, daemon=True).start()
        estado = Estado(paso, proc.pid, sys.stdout.isatty())
        fin = False
        while not fin:
            try:
                bruto = lineas.get(timeout=0.25)
            except queue.Empty:
                estado.dibujar()
                continue
            if bruto is None:
                fin = True
                continue
            f.write(bruto)
            f.flush()
            estado.ultima_salida = time.time()
            for trozo in bruto.split("\r"):
                linea = limpiar(trozo)
                m = comun.RE_PROGRESO.match(linea)
                if m:
                    estado.tarea = (m["tarea"], int(m["hecho"]), int(m["total"]), m["resto"])
                    if op.verbose:
                        estado.imprimir(linea)
                elif linea and (op.verbose or not DETALLE.search(linea)):
                    estado.imprimir(linea)
            estado.dibujar()
        codigo = proc.wait()
        estado.borrar()
    print(f"   ({time.time() - inicio:.0f} s, registro: {os.path.relpath(log, comun.RAIZ)})", flush=True)
    return codigo


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--preview", action="store_true", help="renders rápidos de baja resolución")
    ap.add_argument("--sin-video", action="store_true", help="no renderiza el vídeo")
    ap.add_argument("--desde", choices=PASOS, help="empieza en este paso")
    ap.add_argument("--solo", choices=PASOS, help="ejecuta solo este paso")
    ap.add_argument("--verbose", action="store_true", help="muestra toda la salida")
    ap.add_argument("--pedido", default=comun.PEDIDO_COMPLETO,
                    help="pedido que se corta y documenta (por defecto pedidos/completo.txt)")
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
