"""Sube out/web/ al servidor FTP (no forma parte del build: se lanza a mano).

Solo sube los ficheros nuevos o cambiados (sha256) respecto a la última
publicación en ese servidor/carpeta, y borra del servidor los que subió
antes y ya no existen. Nunca toca ficheros del servidor que no subió él.
El estado se guarda en out/tmp/web_publicado.json; con --todo se ignora y
se sube todo otra vez (p. ej. si alguien ha cambiado el servidor a mano).

Configuración (de más a menos prioridad): argumentos, variables de entorno
CASTILLO_FTP_HOST / _USUARIO / _DIR / _TLS, y el fichero local
web/publicar.ini (no se versiona):

  [ftp]
  host = ftp.ejemplo.com
  usuario = castillo
  directorio = /public_html/castillo
  tls = si
  pdf = no          (opcional: no subir los PDF, que pesan mucho)
  tutoriales = no   (opcional: no subir los tutoriales en PDF; el del castillo pesa ~10 MB)

Usuario y contraseña nunca van en el repositorio: se leen de
secrets/ftp.ini (carpeta ignorada por git; claves `usuario` y `clave` en
la sección [ftp]), de CASTILLO_FTP_USUARIO / CASTILLO_FTP_CLAVE, de
~/.netrc o se piden por teclado.

Uso:
  python3 scripts/publicar_web.py             sube los cambios
  python3 scripts/publicar_web.py --simular   muestra qué haría, sin conectar
  python3 scripts/publicar_web.py --sin-pdf   sin los PDF (instrucciones y tutorial):
                                              no se suben (se borran si se subieron
                                              antes) y se quitan sus enlaces
  python3 scripts/publicar_web.py --no-tutoriales
                                              igual, pero solo los tutoriales en PDF: con
                                              ellos la web no cabe en los 50 MB del hosting
"""

import argparse
import configparser
import ftplib
import getpass
import hashlib
import io
import netrc
import os
import posixpath
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comun  # noqa: E402

ESTADO = os.path.join(comun.DIR_TMP, "web_publicado.json")
# PDF que no se suben con --sin-pdf: instrucciones y tutorial de cada elemento; con
# --no-tutoriales, solo los tutoriales. Lo que los enlaza va marcado en las páginas (web.py).
RE_PDFS = re.compile(r"^descargas/(instrucciones|tutorial)-[\w-]+\.pdf$")
RE_TUTORIALES = re.compile(r"^descargas/tutorial-[\w-]+\.pdf$")
MARCAS_PDF = re.compile(rb"<!--pdf-->.*?<!--/pdf-->", re.S)
MARCAS_TUTORIAL = re.compile(rb"<!--pdf-tutorial-->.*?<!--/pdf-tutorial-->", re.S)
SECRETOS = os.path.join(comun.RAIZ, "secrets", "ftp.ini")


def leer_ini(ruta):
    ini = configparser.ConfigParser()
    ini.read(ruta, encoding="utf-8")
    return ini["ftp"] if ini.has_section("ftp") else {}


def configuracion():
    fichero = leer_ini(os.path.join(comun.FUENTE_WEB, "publicar.ini"))
    secretos = leer_ini(SECRETOS)

    def valor(clave, env):
        return os.environ.get(env) or fichero.get(clave)

    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--host", default=valor("host", "CASTILLO_FTP_HOST"))
    ap.add_argument("--usuario", default=valor("usuario", "CASTILLO_FTP_USUARIO") or secretos.get("usuario"))
    ap.add_argument("--dir", default=valor("directorio", "CASTILLO_FTP_DIR") or "/",
                    help="carpeta remota donde va la web")
    tls = (valor("tls", "CASTILLO_FTP_TLS") or "").lower() in {"1", "si", "sí", "true", "yes"}
    ap.add_argument("--tls", action=argparse.BooleanOptionalAction, default=tls,
                    help="FTP sobre TLS explícito (FTPS)")
    pdf = (valor("pdf", "CASTILLO_FTP_PDF") or "si").lower() not in {"0", "no", "false"}
    ap.add_argument("--pdf", action=argparse.BooleanOptionalAction, default=pdf,
                    help="sube los PDF de instrucciones y tutorial (--sin-pdf / --no-pdf para no subirlos)")
    ap.add_argument("--sin-pdf", dest="pdf", action="store_false", help=argparse.SUPPRESS)
    tutoriales = (valor("tutoriales", "CASTILLO_FTP_TUTORIALES") or "si").lower() not in {"0", "no", "false"}
    ap.add_argument("--tutoriales", action=argparse.BooleanOptionalAction, default=tutoriales,
                    help="sube los tutoriales en PDF (--no-tutoriales para no subirlos: la web no cabe "
                         "en la cuota del hosting)")
    ap.add_argument("--simular", action="store_true", help="no conecta; lista lo que subiría")
    ap.add_argument("--todo", action="store_true", help="sube todo aunque no haya cambiado")
    op = ap.parse_args()
    op.clave = os.environ.get("CASTILLO_FTP_CLAVE") or secretos.get("clave")
    if not op.host:
        ap.error("falta el servidor: --host, CASTILLO_FTP_HOST o web/publicar.ini")
    op.tutoriales = op.tutoriales and op.pdf
    return op


def credenciales(op):
    usuario, clave = op.usuario, op.clave
    try:
        auth = netrc.netrc().authenticators(op.host)
    except (FileNotFoundError, netrc.NetrcParseError):
        auth = None
    if auth:
        usuario = usuario or auth[0]
        clave = clave or auth[2]
    usuario = usuario or input(f"Usuario FTP de {op.host}: ")
    clave = clave or getpass.getpass(f"Contraseña de {usuario}@{op.host}: ")
    return usuario, clave


def contenido(rel, op):
    """Bytes que se suben: sin PDF (o sin tutoriales en PDF), las páginas pierden lo marcado."""
    with open(os.path.join(comun.DIR_WEB, rel), "rb") as f:
        datos = f.read()
    if rel.endswith(".html"):
        datos = datos if op.pdf else MARCAS_PDF.sub(b"", datos)
        datos = datos if op.tutoriales else MARCAS_TUTORIAL.sub(b"", datos)
        for marca in (b"<!--pdf-->", b"<!--/pdf-->", b"<!--pdf-tutorial-->", b"<!--/pdf-tutorial-->"):
            datos = datos.replace(marca, b"")
    return datos


def ficheros_locales(op):
    locales = {}
    for raiz, _, nombres in os.walk(comun.DIR_WEB):
        for n in nombres:
            rel = os.path.relpath(os.path.join(raiz, n), comun.DIR_WEB).replace(os.sep, "/")
            if (RE_PDFS.match(rel) and not op.pdf) or (RE_TUTORIALES.match(rel) and not op.tutoriales):
                continue
            locales[rel] = hashlib.sha256(contenido(rel, op)).hexdigest()
    return locales


def crear_dirs(ftp, base, rel, hechos):
    partes = posixpath.dirname(rel).split("/") if "/" in rel else []
    actual = base
    for p in partes:
        actual = posixpath.join(actual, p)
        if actual in hechos:
            continue
        try:
            ftp.mkd(actual)
        except ftplib.error_perm:
            pass  # ya existe
        hechos.add(actual)


def main():
    op = configuracion()
    if not os.path.exists(os.path.join(comun.DIR_WEB, "index.html")):
        raise SystemExit("No hay web generada: python3 scripts/build.py --solo web")
    clave_estado = f"{op.host}:{op.dir}"
    estado = comun.leer_json(ESTADO) if os.path.exists(ESTADO) else {}
    anterior = {} if op.todo else estado.get(clave_estado, {})
    locales = ficheros_locales(op)
    # index.html al final: la página nueva no aparece hasta que están sus recursos
    subir = sorted((r for r, h in locales.items() if anterior.get(r) != h),
                   key=lambda r: (r.endswith(".html"), r == "index.html", r))
    borrar = sorted(r for r in estado.get(clave_estado, {}) if r not in locales)
    megas = sum(os.path.getsize(os.path.join(comun.DIR_WEB, r)) for r in subir) / 1e6
    sin = " (sin PDF)" if not op.pdf else " (sin tutoriales en PDF)" if not op.tutoriales else ""
    print(f"{op.host}{op.dir}{sin}: {len(subir)} ficheros para subir ({megas:.1f} MB), "
          f"{len(borrar)} para borrar, {len(locales) - len(subir)} sin cambios")
    if op.simular:
        for r in subir:
            print("  subir ", r)
        for r in borrar:
            print("  borrar", r)
        return 0
    if not subir and not borrar:
        return 0

    usuario, clave = credenciales(op)
    ftp = ftplib.FTP_TLS(op.host, timeout=60) if op.tls else ftplib.FTP(op.host, timeout=60)
    ftp.login(usuario, clave)
    if op.tls:
        ftp.prot_p()
    publicado = dict(estado.get(clave_estado, {}))
    hechos = set()
    try:
        # primero se borra lo que ya no existe: el hosting tiene poca cuota y, si la web cambia
        # mucho, la vieja y la nueva no caben a la vez
        for r in borrar:
            try:
                ftp.delete(posixpath.join(op.dir, r))
            except ftplib.error_perm as e:
                print(f"  AVISO no se ha podido borrar {r}: {e}")
            publicado.pop(r, None)
        for i, r in enumerate(subir, 1):
            crear_dirs(ftp, op.dir, r, hechos)
            ftp.storbinary(f"STOR {posixpath.join(op.dir, r)}", io.BytesIO(contenido(r, op)))
            publicado[r] = locales[r]
            print(f"  [{i}/{len(subir)}] {r}", flush=True)
    finally:
        # se guarda lo subido aunque falle a mitad: la próxima vez continúa
        estado[clave_estado] = publicado
        comun.escribir_json(ESTADO, estado)
        try:
            ftp.quit()
        except (ftplib.Error, OSError):
            ftp.close()
    print(f"✓ Web publicada en {op.host}{op.dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
