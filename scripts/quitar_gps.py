"""Quita el GPS de las fotos sin tocar nada más (el repositorio es público).

El móvil guarda en el EXIF dónde se hizo la foto. Este script borra la
entrada GPSInfo (0x8825) del IFD0 y pone a cero el IFD del GPS y sus
valores, en su sitio: el fichero mide lo mismo, los demás offsets no se
mueven y la imagen y el resto del EXIF (móvil, fecha, orientación) quedan
byte a byte iguales. Vale para JPEG (también los .heic que por dentro son
JPEG), HEIF, PNG y WebP: busca el bloque TIFF del EXIF por su cabecera.
Las coordenadas en XMP (texto) solo se detectan.

`validar.py` falla si una foto de referencias/ o una imagen de la web lleva
GPS (`tiene_gps`).

Uso:
  python3 scripts/quitar_gps.py referencias/piedras/*.jpg       quita el GPS
  python3 scripts/quitar_gps.py --comprobar referencias/*/*      solo dice cuáles lo llevan
"""

import argparse
import struct
import sys

# bytes de cada tipo de valor TIFF
TAMANOS = {1: 1, 2: 1, 3: 2, 4: 4, 5: 8, 6: 1, 7: 1, 8: 2, 9: 4, 10: 8, 11: 4, 12: 8}
GPS_INFO = 0x8825
EXTENSIONES = (".jpg", ".jpeg", ".heic", ".heif", ".png", ".webp", ".tif", ".tiff")
# delante del TIFF: JPEG y HEIF ("Exif\0\0"), PNG (fragmento eXIf), WebP (fragmento EXIF + tamaño)
_MARCAS = ((b"Exif\x00\x00", 6), (b"eXIf", 4), (b"EXIF", 8))


def _bloques_tiff(datos):
    """Posiciones donde empieza un TIFF de EXIF (cabecera II*\\0 o MM\\0*)."""
    inicios = set()
    for marca, salto in _MARCAS:
        i = datos.find(marca)
        while i >= 0:
            t = i + salto
            if datos[t:t + 4] in (b"II*\x00", b"MM\x00*"):
                inicios.add(t)
            i = datos.find(marca, i + 1)
    if datos[:4] in (b"II*\x00", b"MM\x00*"):     # un .tif
        inicios.add(0)
    return sorted(inicios)


def _gps(datos, t):
    """(orden, ifd0, entradas del IFD0, posición del IFD del GPS) del TIFF en t, o None si no hay GPS."""
    orden = "<" if datos[t:t + 2] == b"II" else ">"
    try:
        ifd0 = t + struct.unpack_from(orden + "I", datos, t + 4)[0]
        n = struct.unpack_from(orden + "H", datos, ifd0)[0]
        entradas = [struct.unpack_from(orden + "HHII", datos, ifd0 + 2 + 12 * k) for k in range(n)]
    except struct.error:
        return None
    for etiqueta, _, _, valor in entradas:
        if etiqueta == GPS_INFO and t + valor + 2 <= len(datos):
            return orden, ifd0, n, t + valor
    return None


def tiene_gps(datos):
    """Si la imagen lleva coordenadas: un IFD de GPS con entradas o GPSLatitude en XMP."""
    for t in _bloques_tiff(datos):
        g = _gps(datos, t)
        if g and struct.unpack_from(g[0] + "H", datos, g[3])[0] > 0:
            return True
    return b"GPSLatitude" in datos


def quitar_gps(datos):
    """Los mismos bytes sin el GPS del EXIF (las coordenadas en XMP no se tocan)."""
    datos = bytearray(datos)
    for t in _bloques_tiff(datos):
        g = _gps(datos, t)
        if not g:
            continue
        orden, ifd0, n, pos = g
        m = struct.unpack_from(orden + "H", datos, pos)[0]
        # ceros en los valores que no caben en su entrada y en el propio IFD del GPS
        for k in range(m):
            _, tipo, cuenta, valor = struct.unpack_from(orden + "HHII", datos, pos + 2 + 12 * k)
            tam = TAMANOS.get(tipo, 1) * cuenta
            if tam > 4 and t + valor + tam <= len(datos):
                datos[t + valor:t + valor + tam] = bytes(tam)
        fin = pos + 2 + 12 * m + 4
        datos[pos:fin] = bytes(fin - pos)
        # el IFD0 sin la entrada GPSInfo: una entrada menos, el resto igual y 12 bytes a cero al final
        crudas = [bytes(datos[ifd0 + 2 + 12 * k:ifd0 + 14 + 12 * k]) for k in range(n)]
        resto = [e for e in crudas if struct.unpack(orden + "H", e[:2])[0] != GPS_INFO]
        siguiente = bytes(datos[ifd0 + 2 + 12 * n:ifd0 + 6 + 12 * n])
        nuevo = struct.pack(orden + "H", len(resto)) + b"".join(resto) + siguiente
        datos[ifd0:ifd0 + 6 + 12 * n] = nuevo + bytes(6 + 12 * n - len(nuevo))
    return bytes(datos)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("fotos", nargs="+")
    ap.add_argument("--comprobar", action="store_true", help="no cambia nada: lista las que llevan GPS")
    op = ap.parse_args()
    con_gps = 0
    for ruta in op.fotos:
        if not ruta.lower().endswith(EXTENSIONES):
            continue
        with open(ruta, "rb") as f:
            datos = f.read()
        if not tiene_gps(datos):
            continue
        con_gps += 1
        if op.comprobar:
            print(f"con GPS: {ruta}")
            continue
        limpio = quitar_gps(datos)
        if tiene_gps(limpio):
            print(f"AVISO {ruta}: lleva las coordenadas en XMP; este script no las quita")
            continue
        with open(ruta, "wb") as f:
            f.write(limpio)
        print(f"sin GPS: {ruta}")
    if op.comprobar:
        print(f"{con_gps} con GPS")
        return 1 if con_gps else 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
