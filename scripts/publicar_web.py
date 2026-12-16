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

Usuario y contraseña nunca van en el repositorio: se leen de
secrets/ftp.ini (carpeta ignorada por git; claves `usuario` y `clave` en
la sección [ftp]), de CASTILLO_FTP_USUARIO / CASTILLO_FTP_CLAVE, de
~/.netrc o se piden por teclado.

GitHub Pages (--pages, o `pages = si` en web/publicar.ini): además, la
rama gh-pages del remoto origin pasa a ser un solo commit, sin historia,
con out/web y un .nojekyll; se sube con push --force-with-lease (si otro la
ha cambiado desde que se leyó, falla en vez de pisarla). Sin historia, el
repositorio no crece con cada publicación. Pages lleva siempre los PDF: no
tiene la cuota del hosting. --solo-pages no toca el FTP (no hace falta su
configuración).

Uso:
  python3 scripts/publicar_web.py             sube los cambios
  python3 scripts/publicar_web.py --simular   muestra qué haría, sin conectar
  python3 scripts/publicar_web.py --sin-pdf   sin los PDF de instrucciones:
                                              no se suben (se borran si se subieron
                                              antes) y se quitan sus enlaces
  python3 scripts/publicar_web.py --pages     FTP y GitHub Pages
  python3 scripts/publicar_web.py --solo-pages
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
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comun  # noqa: E402

ESTADO = os.path.join(comun.DIR_TMP, "web_publicado.json")
# PDF que no se suben con --sin-pdf: las instrucciones de cada elemento
RE_PDFS = re.compile(r"^descargas/instrucciones-[\w-]+\.pdf$")
MARCAS_PDF = re.compile(rb"<!--pdf-->.*?<!--/pdf-->", re.S)
SECRETOS = os.path.join(comun.RAIZ, "secrets", "ftp.ini")
PAGES_REMOTO = "origin"
PAGES_RAMA = "gh-pages"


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
                    help="sube los PDF de instrucciones (--sin-pdf / --no-pdf para no subirlos)")
    ap.add_argument("--sin-pdf", dest="pdf", action="store_false", help=argparse.SUPPRESS)
    ap.add_argument("--simular", action="store_true", help="no conecta; lista lo que subiría")
    ap.add_argument("--todo", action="store_true", help="sube todo aunque no haya cambiado")
    pages = (valor("pages", "CASTILLO_PAGES") or "no").lower() in {"1", "si", "sí", "true", "yes"}
    ap.add_argument("--pages", action=argparse.BooleanOptionalAction, default=pages,
                    help=f"publica también en GitHub Pages (rama {PAGES_RAMA} de {PAGES_REMOTO})")
    ap.add_argument("--solo-pages", action="store_true", help="solo GitHub Pages, sin FTP")
    op = ap.parse_args()
    op.pages = op.pages or op.solo_pages
    op.clave = os.environ.get("CASTILLO_FTP_CLAVE") or secretos.get("clave")
    if not op.host and not op.solo_pages:
        ap.error("falta el servidor: --host, CASTILLO_FTP_HOST o web/publicar.ini (o --solo-pages)")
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


def contenido(rel, con_pdf):
    """Bytes que se suben: sin PDF, las páginas pierden lo marcado como PDF."""
    with open(os.path.join(comun.DIR_WEB, rel), "rb") as f:
        datos = f.read()
    if rel.endswith(".html"):
        datos = datos if con_pdf else MARCAS_PDF.sub(b"", datos)
        datos = datos.replace(b"<!--pdf-->", b"").replace(b"<!--/pdf-->", b"")
    return datos


def ficheros_locales(con_pdf):
    locales = {}
    for raiz, _, nombres in os.walk(comun.DIR_WEB):
        for n in nombres:
            rel = os.path.relpath(os.path.join(raiz, n), comun.DIR_WEB).replace(os.sep, "/")
            if RE_PDFS.match(rel) and not con_pdf:
                continue
            locales[rel] = hashlib.sha256(contenido(rel, con_pdf)).hexdigest()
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


def git(*args, entrada=None, env=None):
    r = subprocess.run(["git", "-C", comun.RAIZ, *args], input=entrada, env=env,
                       capture_output=True, check=False, text=isinstance(entrada, str) or entrada is None)
    salida, error = (x if isinstance(x, str) else x.decode(errors="replace") for x in (r.stdout, r.stderr))
    if r.returncode:
        raise SystemExit(f"git {' '.join(args)} falló: {error.strip() or r.returncode}")
    return salida.strip()


def arbol_pages():
    """Árbol de git con out/web (las páginas con los PDF) y un .nojekyll."""
    locales = sorted(ficheros_locales(True))
    crudos = [r for r in locales if not r.endswith(".html")]
    shas = dict(zip(crudos, git("hash-object", "-w", "--stdin-paths",
                                entrada="\n".join(os.path.join(comun.DIR_WEB, r) for r in crudos)).split()))
    for r in locales:
        if r.endswith(".html"):
            shas[r] = git("hash-object", "-w", "--stdin", entrada=contenido(r, True))
    shas[".nojekyll"] = git("hash-object", "-w", "--stdin", entrada=b"")
    with tempfile.TemporaryDirectory() as tmp:
        env = {**os.environ, "GIT_INDEX_FILE": os.path.join(tmp, "index")}
        git("update-index", "--add", "--index-info", env=env,
            entrada="".join(f"100644 {s}\t{r}\n" for r, s in sorted(shas.items())))
        return git("write-tree", env=env), len(shas)


def url_pages():
    m = re.search(r"github\.com[:/]([^/]+)/(.+?)(?:\.git)?/?$", git("remote", "get-url", PAGES_REMOTO))
    if not m:
        return None
    usuario, repo = m.groups()
    return f"https://{usuario.lower()}.github.io/" + ("" if repo.lower() == f"{usuario.lower()}.github.io" else f"{repo}/")


def publicar_pages(op):
    remoto = git("ls-remote", "--heads", PAGES_REMOTO, PAGES_RAMA).split("\t")[0]
    anterior = None
    if remoto:
        git("fetch", "-q", PAGES_REMOTO, f"+refs/heads/{PAGES_RAMA}:refs/remotes/{PAGES_REMOTO}/{PAGES_RAMA}")
        anterior = git("rev-parse", f"{remoto}^{{tree}}")
    arbol, n = arbol_pages()
    destino = f"GitHub Pages ({PAGES_REMOTO}/{PAGES_RAMA})"
    if arbol == anterior:
        print(f"{destino}: sin cambios ({n} ficheros)")
        return
    if anterior:
        cambios = git("diff-tree", "-r", "--name-status", anterior, arbol).splitlines()
        cuenta = {k: sum(1 for c in cambios if c.startswith(k)) for k in "AMD"}
        print(f"{destino}: {cuenta['A']} ficheros nuevos, {cuenta['M']} cambiados, {cuenta['D']} borrados")
        if op.simular:
            for c in cambios:
                print("  ", c.replace("\t", " "))
    else:
        print(f"{destino}: la rama no existe, se crea con {n} ficheros")
    if op.simular:
        return
    version = git("describe", "--always", "--dirty")
    commit = git("commit-tree", arbol, "-m", f"Web generada ({version})")
    git("update-ref", f"refs/heads/{PAGES_RAMA}", commit)
    git("push", "-q", f"--force-with-lease={PAGES_RAMA}:{remoto}", PAGES_REMOTO,
        f"{commit}:refs/heads/{PAGES_RAMA}")
    print(f"✓ Web publicada en {destino}: {url_pages() or ''} (GitHub tarda un minuto en servirla)")


def main():
    op = configuracion()
    if not os.path.exists(os.path.join(comun.DIR_WEB, "index.html")):
        raise SystemExit("No hay web generada: python3 scripts/build.py --solo web")
    if not op.solo_pages:
        publicar_ftp(op)
    if op.pages:
        publicar_pages(op)
    return 0


def publicar_ftp(op):
    clave_estado = f"{op.host}:{op.dir}"
    estado = comun.leer_json(ESTADO) if os.path.exists(ESTADO) else {}
    anterior = {} if op.todo else estado.get(clave_estado, {})
    locales = ficheros_locales(op.pdf)
    # index.html al final: la página nueva no aparece hasta que están sus recursos
    subir = sorted((r for r, h in locales.items() if anterior.get(r) != h),
                   key=lambda r: (r.endswith(".html"), r == "index.html", r))
    borrar = sorted(r for r in estado.get(clave_estado, {}) if r not in locales)
    megas = sum(os.path.getsize(os.path.join(comun.DIR_WEB, r)) for r in subir) / 1e6
    print(f"{op.host}{op.dir}{'' if op.pdf else ' (sin PDF)'}: {len(subir)} ficheros para subir ({megas:.1f} MB), "
          f"{len(borrar)} para borrar, {len(locales) - len(subir)} sin cambios")
    if op.simular:
        for r in subir:
            print("  subir ", r)
        for r in borrar:
            print("  borrar", r)
        return
    if not subir and not borrar:
        return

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
            ftp.storbinary(f"STOR {posixpath.join(op.dir, r)}", io.BytesIO(contenido(r, op.pdf)))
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


if __name__ == "__main__":
    sys.exit(main())
