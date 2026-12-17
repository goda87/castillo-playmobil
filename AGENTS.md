# AGENTS.md — Castillo gótico Playmobil

Guía para agentes (y personas) que trabajen en este repositorio.

## Objetivo del proyecto

Castillo gótico de juguete para que niños jueguen con figuras **Playmobil**
(figura ≈ 75 mm de alto). Se fabrica principalmente en **madera cortada con
láser**, con algunas piezas en **impresión 3D** y elementos comprados
(imanes, LEDs, bisagras, etc.).

El diseño vive en FreeCAD y debe ser **paramétrico**: se modifica el modelo,
se vuelve a ejecutar el script automático y se obtienen de nuevo las juntas y
los ficheros de corte correctos, sin trabajo manual.

Cada juguete es un **elemento** con su propio modelo (`modelos/<elemento>.FCStd`):
el castillo (con sus puertas, puente levadizo y torno), los juguetes sueltos
banco, mesa, silla, abrevadero, parapeto y ariete, el belén (un adorno de
Navidad en capas para colgar del árbol) y el árbol de Navidad (con su peana,
bolas, estrella y regalos), **una unidad por fichero**.
Cada elemento tiene su **despiece** precalculado (`scripts/despiece.py`: juntas,
perfiles 2D, números de pieza y trama grabada) y su **documentación**
(instrucciones de montaje, tutorial de FreeCAD y vídeo), que no dependen del
tablero ni del pedido y solo se rehacen si cambia su modelo; con el despiece
se corta en la página **`cortar.html`** de la web: se elige el pedido
(`castillo 1`, `silla 2`, `ariete 3`) y el tablero en un formulario, se corta
en el navegador en segundos (`scripts/cortar.py`, con Pyodide) y se descargan
los SVG, sin instalar nada (tarea 11).

## Referencias de estilo (`referencias/`)

Imágenes conceptuales (no son planos: no sacar medidas de ellas).

- `ConceptoCastillo.jpeg` — aspecto del castillo terminado:
  - Madera **teñida oscura** (marrón grisáceo envejecido), no madera natural.
  - **Sillería grabada** en todas las caras exteriores: hiladas regulares
    de sillares rectangulares, llagas alternas, junta bien marcada.
  - **Ventanas góticas** de arco apuntado (lancetas), a menudo geminadas,
    con **tracería calada** (tréboles, rosetón) en los ventanales grandes
    de la nave/fachada central.
  - Torres con **almenas** y **matacanes sobre ménsulas** escalonadas.
  - Puerta principal en arco apuntado con **puente levadizo** gris
    (candidato a impresión 3D) colgado de cadenas/varillas.
  - Figuras Playmobil en almenas y balcones: los pasos de ronda deben
    admitir figuras de pie.
- `conceptoPlanos.jpeg` — estilo de la documentación y de la hoja de
  despiece:
  - Plano en fondo blanco con título ("Cortar con láser – Castillo gótico
    grande – Escala Playmobil"), vistas de piezas planas y **vista
    isométrica / explosionada** del conjunto.
  - Rótulos **bilingües ES/EN** y pasos numerados con número en círculo
    (① Puente levadizo, ② Torre principal…).
  - Figura Playmobil dibujada como referencia de escala.
  - Guía de ensamblaje tipo cuadernillo con isométricas en el color de la
    madera. Tomarlo como referencia para el PDF de la tarea 9.

## Contenido del repositorio

| Fichero | Descripción |
|---|---|
| `modelos/` | Modelos de FreeCAD (1.1.x), uno por elemento: `castillo.FCStd` (el principal) y `banco`, `mesa`, `silla`, `abrevadero`, `parapeto`, `ariete`, `belen`, `arbol`. Binarios (zip); los cambios se versionan con commits pequeños y descriptivos. |
| `pedidos/` | Pedidos de corte (`elemento cantidad` por línea, y opciones del corte si hacen falta: `madera 3: real 3.2, kerf 0.15, juego 0.1`, `tablero 3: 600x600, cantidad 2`, `juego 0, 0.05`, `margen`, `separacion`, `corte_comun abrevadero=parejas`, `vectorial no`, `capas no`, `nombre`). `completo.txt` es el que corta y documenta el build; `prueba-juego-silla.txt`, la prueba de encaje. |
| `laser.ini` | Cortadora y tableros: kerf y juego de las juntas, corte común de cada elemento (racimos, parejas o no), tamaño del tablero, margen y separación, y si la cara B lleva registro (`registro`, no: nuestra cortadora no tiene cámara ni puntero); si hace falta, la madera de cada grosor (`[madera 3]`: grosor real, kerf y juego) y sus tableros (`[tablero 3 …]`: medidas y cantidad). Solo los usa el corte (`cortar.py`): cambiarlos no rehace ningún despiece. |
| `*.FCBak` | Copias de seguridad automáticas de FreeCAD. **No** se versionan. |
| `referencias/` | Imágenes de estilo (ver arriba) y fotos de las plantillas dibujadas a mano (`piedras*/`, `madera*/`, `suelos*/`, tarea 8), **sin GPS**: el repositorio es público (`quitar_gps.py`; `validar.py` lo comprueba). |
| `scripts/` | Build automático (ver «Build»). |
| `web/` | Fuentes de la web que no genera el build: `inicio.html` (descripción del proyecto), `estilo.css`, `cortar.html` y `cortar.js` (la página para cortar en el navegador) y `galeria/` (fotos y vídeos del montaje real; solo se versiona su `LEEME.md`). Ver tarea 11. |
| `in/` | Generados a mano que sí se versionan: las plantillas para dibujar piedras, madera y suelos (`plantilla_piedras.py`). |
| `out/` | Todo lo generado por el build. **No** se versiona (`.gitignore`); se regenera. |
| `.github/workflows/` | Integración continua (GitHub Actions): validación obligatoria de cada PR y publicación de la web en GitHub Pages en cada push a `main` (ver «Integración continua»). |

```
scripts/
  build.py              script global: ejecuta todos los pasos y valida
  comun.py              rutas, elementos (ELEMENTOS), pedidos, parámetros por defecto, JSON, SVG (sin FreeCAD)
  fc_comun.py           utilidades FreeCAD: piezas físicas, marcos locales, guardado
  despiece.py           despiece y documentación de cada elemento, con caché (lanza los pasos siguientes)
    preparar.py           1. crea el modelo si falta, copia los VarSets compartidos, etiqueta y regenera
    juntas.py             2. juntas de peine
    despiece_2d.py        3. perfiles 2D a su medida, números de pieza, corte común, zonas de grabado
    grabado.py            4. trama grabada con los dibujos hechos a mano (python3 + PIL + potrace)
    secuencia_montaje.py  5. orden de montaje y direcciones de inserción
    render_pasos.py       6. imágenes de los pasos (Blender)
    instrucciones.py      7. PDF de instrucciones del elemento
    tutorial.py           8. PDF del tutorial para rehacer su modelo a mano (con tutorial_datos.py)
    cortar.py --video     9. una unidad en los tableros, para el vídeo
    animacion.py         10. vídeo del elemento (Blender + ffmpeg)
  cortar.py             el corte de un pedido (sin FreeCAD): kerf y juego, nesting, SVG, resumen; lo
                        ejecutan cortar.html en el navegador y el paso corte del build
  nesting.py            geometría 2D del corte: kerf y juego, MaxRects, texto de trazo y SVG (sin FreeCAD)
  svg_capas.py          versión por capas de los SVG del corte, para Rhino (la llama cortar.py)
  crear_accesorios.py   banco, abrevadero, mesa y silla (una unidad por modelo) y figuras Playmobil
                        de referencia (no se fabrican); idempotente
  crear_puertas.py      puertas practicables generadas desde los huecos (tarea 6)
  crear_puente.py       puente levadizo y su torno (tarea 5)
  crear_asedio.py       máquinas de asedio sueltas: parapeto y ariete (tarea 13)
  crear_belen.py        belén: adorno de Navidad en capas (tarea 15)
  belen_escena.py       siluetas de las capas del belén (shapely, sin FreeCAD) y su vista previa
  crear_arbol.py        árbol de Navidad con peana, bolas, estrella y regalos (tarea 16)
  etiquetar.py          tarea 1 (también se puede lanzar desde la GUI como macro)
  blender_escena.py     escena común de Blender (materiales, piezas, cámara)
  tutorial_datos.py     (freecadcmd, lo lanza tutorial.py) datos y figuras del tutorial de un modelo
  web.py                paso web: web estática del proyecto (python3 + ffmpeg), con cortar.html
  publicar_web.py       sube out/web al servidor FTP y, con --pages, a GitHub Pages (no es un paso del
                        build: el FTP, a mano; Pages, también pages.yml en cada push a main)
  quitar_gps.py         quita el GPS del EXIF de las fotos sin tocar nada más (a mano; validar lo comprueba)
  plantilla_piedras.py  plantillas A4 para dibujar a mano piedras, madera y suelos → in/ (tarea 8, a mano)
  leer_piedras.py       lee las fotos de la plantilla → out/piedras/ (tarea 8, a mano)
  validar.py            paso validar: validación de todas las salidas
out/
  elementos/<elemento>/ despiece de un elemento (no depende del tablero ni del pedido):
    manifest.json         piezas (con número y etiqueta: S3…), comprados, juntas, zonas de grabado
    unidades.json         unidades de nesting (pieza suelta, pareja o racimo de corte común) con sus
                          trayectorias, y los planes no / parejas / racimos
    piezas/<id>.brep|stl  cada pieza con juntas, en coordenadas locales (tumbada); C<nnn>.stl los comprados
    grabado/<id>.png      trama de cada pieza con Grabado (1 bit, negro = grabar); trazos.json en
                          vectores; atlas.png para los renders
    pdf/instrucciones-<elemento>.pdf  instrucciones de montaje del elemento
    pdf/tutorial-<elemento>.pdf       tutorial para reconstruir su modelo en FreeCAD
    video/<elemento>.mp4  su vídeo (despiece → corte → montaje); tableros.json y svg/: la unidad
                          cortada que enseña; verificacion.json: lo que ha comprobado la animación
    tmp/pasos/            renders de sus pasos (portada.png, paso_NNN.png)
    tmp/tutorial/         datos.json y figuras del tutorial
    cache.json, logs/     huellas de la caché y salida de cada paso
  manifest.json         el pedido del build en una escena: piezas (ids P001… de todo el pedido),
                        comprados, juntas, hojas, instrucciones, tutoriales y vídeos (lo leen web y validar)
  piezas/<id>.brep|stl  las del despiece de cada elemento, con el id del pedido
  piezas/C<nnn>.stl     cada elemento comprado (imán, bisagra…), en coordenadas de su elemento
  svg/<grosor>mm_hoja<N>.svg
  svg/<grosor>mm_hoja<N>_caraB.svg  primera pasada (tablero boca abajo) si alguna pieza va grabada por las dos caras
  svg_vectorial/        los mismos SVG con el grabado trazado en vectores
  svg_capas/            los mismos SVG por capas, para Rhino (svg_capas.py): area, grabado, registro, corte
  grabado/atlas.png     todas las tramas del pedido juntas, a 4 px/mm, para los renders de Blender
  pdf/instrucciones-<elemento>.pdf  copia de las de cada elemento del pedido (para la web)
  pdf/tutorial-<elemento>.pdf       copia del tutorial de cada elemento del pedido (no se publica)
  video/<elemento>.mp4  copia del vídeo de cada elemento del pedido (no se publica)
  web/                  la web lista para subir (index, instrucciones, cortar, galería);
                        cortar/ con el despiece de cada elemento para cortar en el navegador
  piedras/              piedras leídas de las fotos (PNG RGBA, indice.json, control/)
  informe_validacion.json
  logs/<paso>.log       salida completa de cada paso
  tmp/                  intermedios
```

## Build

**Cortar un pedido**: la página `cortar.html` de la web (tarea 11): se elige
el pedido en un formulario, se corta en el navegador y se descargan los SVG.
En local: `python3 -m http.server -d out/web` y abrir
`http://localhost:8000/cortar.html` (no vale abrirla como fichero).

Un **pedido** (el formulario de `cortar.html` o un fichero de `pedidos/`,
que la página carga y guarda) lleva elementos (`castillo 1`, `silla 2`) y, si
hace falta, opciones del corte, una por línea (`madera`, `tablero`,
`margen`, `separacion`, `juego`, `corte_comun`, `registro`, `vectorial`, `capas`,
`nombre`; por defecto, las de `laser.ini`). Lo lee `comun.leer_pedido`.

**Madera y tableros**: cada grosor de madera del modelo tiene su madera
(`madera 3: real 3.2, kerf 0.15, juego 0.1`: lo que mide de verdad, el
kerf del láser en ella y el juego de las juntas) y su lista de tableros
(`tablero 3: 300x400, cantidad 2`, uno por línea: medidas y cuántos hay;
sin cantidad, los que hagan falta). Sin grosor delante (`madera kerf 0.15`,
`tablero 300x200`) valen para todos. Grosor real, kerf y juego son de la
madera, no de cada tablero: si dos tableros del mismo grosor pudieran
medir distinto, el ancho de una mortaja dependería de en qué tablero cae la
pieza que entra en ella, y eso se sabe después del nesting. Lo que no se
diga sale de `laser.ini`: `[madera 3]` y `[tablero 3 …]` (uno por sección,
cualquier nombre detrás del grosor) y, si no, `[corte]` y `[tablero]`
(`comun.madera_de`). Margen y separación son comunes. El juego de un
elemento (`juego silla=0.05`) manda sobre el de su madera; `juego 0.1`,
para todas (`cortar.leer_material`). Un `tablero` con real, kerf o juego
(el formato de antes: `tablero 3: 600x600, real 3.2, kerf 0.15, juego
0.1`) los pone en su madera; dos valores distintos para la misma madera son
un error.

Nesting con varios tableros (`cortar.anidar_tableros`): cada unidad va a
la hoja ya empezada donde mejor encaja (MaxRects) y, si no cabe en
ninguna, a una nueva del primer tablero de la lista que quede y donde
quepa: se empiezan en el orden de la lista (los retales primero, para
aprovecharlos). De los órdenes de colocación que prueba se queda con el que
gasta menos tablero (área), luego menos hojas. Si no hay tableros
bastantes, falla diciendo cuáles hay. Cada hoja guarda su tamaño y su
tablero (`ancho`, `alto`, `tablero` = índice en la lista de su madera, en
`hojas` del manifiesto y de `corte.json`): el SVG, la cara B, la
validación (que también mira que no se usen más de los que hay) y la
animación lo leen de ahí. `resumen.txt` dice cuántos se usan de cada uno.

En `cortar.html`, cada madera con su lista de tableros (añadir, quitar,
cantidad vacía = sin límite; las que no usa el pedido salen apagadas) y un
juego en la tarjeta de cada elemento; el pedido que escribe lleva enteras
la madera y los tableros de cada grosor que usa, así no depende de
`laser.ini`. Las opciones viejas `hoja`, `kerf` y `grosor` dan un error
que dice cómo escribirlas ahora.

**Grosor real**: si una madera no mide lo del modelo, `cortar.py`
(`ajustar_grosor`, antes del kerf y el juego) ensancha o estrecha los huecos
por los que entra esa madera (el fondo de las muescas de esquina y los dos
lados de las mortajas en T, medio cada uno) y alarga o acorta las lengüetas
que la atraviesan, para que encaje igual. Las líneas que se mueven las
calcula el despiece desde las juntas (`despiece_2d.ajustes_grosor`,
`ajustes_grosor` de cada pieza en su manifiesto). El tamaño del juguete
montado cambia lo que cambie la madera; los tableros siguen agrupados por
el grosor del modelo.

`cortar.py` es el módulo del corte, el mismo en el navegador y en el build:
usa el despiece de cada elemento (el build lo pone al día antes) y lo demás
(kerf y juego, nesting, SVG con grabado, cara B, versiones vectorial y por capas,
comprobación de que cada pieza está una vez y dentro del área útil,
`resumen.txt` con tableros, piezas y comprados) es Python puro y tarda
segundos. Kerf, juego y tablero salen de `laser.ini` (no del modelo: son de
la máquina y del encaje, no del diseño). En la línea de órdenes solo queda
el despiece:

```
python3 scripts/despiece.py --estado                         # qué despieces están al día
python3 scripts/despiece.py silla                            # rehacer el despiece de un elemento
```

**Corte común por elemento**: `[corte_comun]` de `laser.ini` dice, elemento
por elemento, cómo se aprovechan los bordes compartidos (ver tarea 3):
`racimos` (grupos de piezas desplegados como el desarrollo de una caja: el
abrevadero entero), `parejas` (de dos en dos) o `no` (todas sueltas);
la opción `corte_comun` del pedido lo cambia para un corte (`corte_comun
parejas` para todos, o `corte_comun abrevadero=no, ariete=racimos`). El despiece tiene siempre los tres planes, así que no
se rehace nada. Un racimo que no cabe en el tablero se parte en sus parejas
y una pareja, en sus piezas (con aviso). `resumen.txt` y `corte.json`
(`corte_comun`) dicen qué piezas van juntas: esas juntas hay que encolarlas.

**Kerf y juego**: el modelo no lleva holgura (`Laser.Holgura` = 0: cada
mortaja mide lo mismo que su lengüeta) y el despiece guarda las piezas a su
medida. `cortar.py` desplaza cada contorno `kerf/2 − juego/4` hacia fuera de
la pieza (`comun.desplazamiento`, `nesting.desplazar`): `kerf` es lo que quema la
máquina (medido) y `juego`, cuánto más ancha que su lengüeta sale cada
mortaja o muesca. Todas las piezas salen `juego/4` más pequeñas por lado y
sus huecos `juego/4` más grandes; a lo ancho de la lengüeta (que también se
corta) el juego es `juego`; en el grosor de la madera (que no se corta),
`juego/2` (medir los tableros: si no miden lo del modelo, poner su grosor
real en su madera, `madera 3: real 3.2`; ver «Grosor real»). Un error en el kerf cuenta
doble: juego real = `juego` + 2 × (kerf real − `kerf`). Las parejas de
corte común no se desplazan: su juego es 2 × kerf real, sea cual sea `juego`.
Los alojamientos de comprados y las rendijas de puertas y puente llevan sus
propias holguras en el diseño, y además crecen `juego/2`.

**Pruebas de encaje**: probar otro kerf o juego no rehace nada (menos de
1 s). Con varios juegos (`juego 0, 0.05, 0.1, 0.15`) el pedido se repite con
cada uno; cada copia va junta en el tablero (un bloque por copia y grosor,
lo más cuadrado posible y separado de los demás) con su juego grabado
debajo (`J0.05`), y `resumen.txt` lista las piezas con su juego (una
prueba no lleva juegos por elemento). El kerf no se prueba: se mide (uno
por grosor de madera si hace falta). La silla es buena probeta para 3 mm: 4 piezas pequeñas
y 5 juntas, todas desplazadas (sin corte común). Primero el kerf: en
`cortar.html`, kerf 0 y juego 0, cortar y medir una cota exterior con el
calibre (kerf = medida del modelo − medida real) y ponerlo en `laser.ini`;
después el encaje, con una prueba de juego (`pedidos/prueba-juego-silla.txt`,
en «Pedidos del proyecto» de la página).

Build completo (despiece y documentación de todo, corte del pedido completo y web):

```
python3 scripts/build.py                 # todo, calidad final (~1 h desde cero)
python3 scripts/build.py --preview       # vídeos rápidos de baja resolución
python3 scripts/build.py --sin-video     # todo menos los vídeos (~20 min desde cero)
python3 scripts/build.py --desde corte   # continuar desde un paso
python3 scripts/build.py --solo validar  # un único paso
python3 scripts/build.py --pedido pedidos/otro.txt   # documentar otro pedido
```

Pasos: `despiece` → `corte` → `web` → `validar`. Cada paso es un script
independiente (python3 o freecadcmd). `despiece` (despiece.py) deja el de
cada elemento en `out/elementos/<elemento>/`, con su documentación:
instrucciones y tutorial en PDF y su vídeo (`--sin-video` y `--preview` pasan
al despiece); `corte` (`cortar.py <pedido>`) coloca el pedido en los tableros
(`out/svg`), copia las instrucciones y los tutoriales de sus elementos a
`out/pdf/` y sus vídeos a `out/video/`, y compone `out/manifest.json` con
todas sus piezas en una escena: el castillo en su sitio y, a su izquierda,
los demás elementos en columnas sobre la misma mesa (solo traslaciones; ids
`P001…` de todo el pedido, nombres con `#copia` si hay varias), que leen la
web y la validación. El build se para en el primer paso que falla; la validación falla si hay
errores (los avisos solo se informan). `preparar.py` es el único que
escribe en los `.FCStd` (solo si falta algo) y se niega si el fichero está
abierto en FreeCAD.

**Caché del despiece**: cada paso guarda en `cache.json` una huella de lo
que lee (el modelo; el castillo, si el elemento copia sus VarSets; los
scripts del paso y `fc_comun.py`; las fotos de las piedras) y se salta si
coincide; cada paso se vuelve a mirar después del anterior, así que si
`preparar` se repite pero no cambia el modelo, las juntas no se rehacen.
Así, cambiar la silla solo rehace la documentación de la silla: su PDF, su
tutorial y su vídeo, no los del castillo.
Los cambios en `comun.py` no cuentan: si se toca allí algo que
cambie el despiece (TRAMAS, parámetros por defecto), `despiece.py --forzar`.
`laser.ini` tampoco: el despiece no depende del láser ni del tablero. Solo
el corte del vídeo (paso `tableros`) usa sus tableros, margen, separación y
corte común (con kerf y juego 0); la huella del vídeo es la de lo que
enseña (montaje, grabado, el contenido de esos tableros y si es
`--preview`), así que ajustar el kerf o el juego no lo vuelve a renderizar.
El despiece del castillo tarda ~15 min (8 las juntas, 2 el montaje, 2 el
PDF), más su tutorial (~1 min) y su vídeo (~20 min); el de los demás,
segundos más 2–5 min de vídeo. `despiece.py --sin-instrucciones` hace solo lo que
necesita el corte; `--sin-video`, todo menos los vídeos.

Mientras un paso trabaja, el build muestra una línea de estado: tiempo
del paso, barra de la tarea en curso con lo que queda, CPU del proceso y
sus hijos y cuánto hace de la última salida (⚠ si pasan 2 min sin
salida). Una CPU cerca de 0 % durante mucho rato indica que está esperando
o colgado; una barra que no avanza con la CPU al 100 %, un bucle. Sin
terminal (en segundo plano o con la salida redirigida) escribe un latido
`… paso 5:00 · tarea ███░░ 45/273 · CPU 100 %` cada minuto. Las líneas
`[progreso]` quedan en `out/logs/<paso>.log` (`tail -f` para seguirlo).

Notas técnicas:

- `freecadcmd` devuelve 0 aunque el script lance una excepción:
  `fc_comun.ejecutar(main)` fuerza el código de salida. `__name__` no es
  `"__main__"` en freecadcmd: usar `fc_comun.es_script_principal(__file__)`.
- Argumentos: `freecadcmd script.py -- args` / `blender -b -P script.py -- args`.
- `freecadcmd` es un AppImage: si no puede montarlo con FUSE (p. ej. en un
  sandbox), lanzar con `APPIMAGE_EXTRACT_AND_RUN=1`. Si es el flatpak, los
  programas del sistema que no trae (`pdfinfo`, `pdftotext`) se lanzan
  fuera con `flatpak-spawn --host` (`validar.programa`).
- Blender usa su propio Python (3.14) sin FreeCAD: los scripts de Blender
  solo leen el manifiesto, los STL y los SVG.
- PDF sin dependencias de Python: páginas SVG → `rsvg-convert` →
  `pdfunite` → Ghostscript (`gs`, perfil `/ebook`) para recomprimir las
  imágenes en JPEG: ~3 MB en vez de ~85 MB, cabe en el hosting (50 MB).
  Los renders se pasan antes a JPEG sobre fondo blanco con ffmpeg
  (caché en `out/tmp/pasos_jpg`). `rsvg-convert` guarda las imágenes sin
  pérdida aunque sean JPEG: sin `gs` el PDF vuelve a pesar decenas de MB.
- El tutorial de FreeCAD se maqueta en HTML y se imprime con Chromium (o
  Chrome) sin cabeza y con un perfil temporal, así que no choca con un
  navegador abierto. Son dos pasadas: la primera sirve para poner en el
  índice la página de cada capítulo.

**Integración continua** (GitHub Actions, `.github/workflows/`):

- `validacion.yml`: en cada PR, la build completa sin vídeo
  (`build.py --sin-video`: despiece, corte, web y validar) de `build.yml`.
  Es **obligatoria** para fusionar en `main` (regla «main» del repositorio:
  PR y el check `validar / Build sin vídeo y validación`).
- `pages.yml`: en cada push a `main`, la misma build y, si valida,
  `publicar_web.py --solo-pages` (rama `gh-pages`, ver tarea 11). Lanzado a
  mano desde otra rama construye pero no publica. goda87.com (FTP) se sigue
  publicando a mano.
- Entorno: `ubuntu-24.04`, FreeCAD en AppImage (extraído: sin FUSE; trae
  numpy, matplotlib y shapely) y Blender LTS (tarball oficial), con versión
  y sha256 fijos en el `env` de `build.yml`: para cambiar de versión, las
  dos cosas. Python y Pillow de PyPI (los de local: 3.14 y 12.1.1): el
  Pillow de Ubuntu 24.04 (10.2) no tiene `ImageMath.lambda_eval` (10.3+).
  Sin GPU, EEVEE renderiza en software (Mesa llvmpipe por EGL, sin
  pantalla: `LIBGL_ALWAYS_SOFTWARE`); es lo lento: ~36 s cada paso del
  castillo, ~1 h 40 min sus renders. Desde cero, el build tarda ~3 h 10 min
  (el límite del trabajo es de 5 h).
- Caché del despiece: `out/elementos` (sin `tmp/paginas`) pasa de una
  ejecución a la siguiente y `despiece.py` rehace solo lo que dicen sus
  huellas, como en local: un PR que toca la silla rehace la silla. Un PR usa
  la suya o la de `main`; se guarda solo si el despiece ha cambiado, también
  si el build falla (lo rehecho no se repite). Como en local, los cambios en
  `comun.py` no cuentan: si cambian el despiece, lanzar el flujo a mano con
  «desde cero» (Actions → *Validación de PR* → *Run workflow*). `out/piedras`
  va en otra caché, por el contenido de las fotos: el grabado relee las fotos
  si son más nuevas que el índice, y el checkout las pone todas a ahora.
- Cada ejecución deja un resumen de la validación (errores y avisos) en su
  página y los artefactos `registros` (logs e informe, también si falla) y
  `resultado` (`out/web`, `out/svg`, `out/svg_capas` y `out/pdf`).

## Estructura del modelo FreeCAD

- Unidades: **mm**.
- Un modelo por elemento en `modelos/` (ver comun.ELEMENTOS, con el
  `prefijo` de sus números de pieza: S = silla, B = banco, M = mesa, AB =
  abrevadero, P = parapeto, AR = ariete, BE = belén, AN = árbol de Navidad; el castillo no lleva). Los juguetes
  sueltos tienen una sola unidad en el origen, apoyada en la mesa (z = 0);
  en el castillo la mesa es la cara de abajo de la base (z = −`GrosorBase`).
- Las piezas son casi todas `Part::Extrusion` de un `Sketch` (una placa de
  madera = un sketch extruido el grosor de la madera), más `Part::Mirroring`
  y arrays (`Part::FeaturePython`) para piezas repetidas.
- **VarSets compartidos** (`comun.COMPARTIDOS`: `Madera`, `Laser`,
  `Silleria`, `Tablazon`, `Suelos`, `Hembrilla`, `Bisagra`, `Playmobil`): se editan en
  `castillo.FCStd`; `preparar.py` los copia a los demás modelos (añade lo que
  falte y sobrescribe los valores, avisando). Lo que se cambie en la copia de
  otro modelo se pierde en el siguiente build.
- El grupo `Completado` contiene las piezas consideradas terminadas.
- Los parámetros se centralizan en `App::VarSet` (referenciarlos siempre por
  expresión, nunca con números sueltos):

| VarSet (Label) | Parámetros principales |
|---|---|
| `Madera` | `GrosorBase` (8), `GrosorSturctural` (4), `GrosorNormal` (3) |
| `MedidasGlobales` | alturas de plantas, `FachadaAncho/Alto`, `TorreAncho`, `FondoNave`, recesos de fachadas, balcón… |
| `Almena` | `Altura`, `Ancho`, `Base`, `Spacio` |
| `Ventana` | `Alto`, `Ancho`, `AlturaBase`, `RadioArco` |
| `Puerta` | `Alto` (100), `Ancho` (40) |
| `Matacan` | `AltoMensula`, `BaseMensula`, `Vuelo` |
| `Establo` | arco, valla, postes, puerta del establo |
| `Banco`, `Mesa` (en su modelo) | `Largo`, `Fondo`, `Alto`, patas (`RecesoPata`, `AnchoPie`, `AltoHueco`), travesaño entre las patas (`AlturaTravesano`, `AltoTravesano`) |
| `Silla` (en su modelo) | como `Banco` (sin travesaño) + `AltoRespaldo` |
| `Abrevadero` (en su modelo) | `Largo`, `Ancho`, `Alto` (exteriores) |
| `Puertas` | `Solape`, holguras (`HolguraSuelo`, `HolguraCentro`, `HolguraMarco`, `HolguraVecinos`), `BandaMarco`, tranca (`AltoTranca`, `PosteTranca`, `LabioTranca`), `MargenBisagra` |
| `ImanPuerta` | imán de disco de las puertas: `Diametro` 4, `Alto` 3, `Holgura` |
| `Bisagra` | bisagra comprada: `Largo` 12, `Alto` 10, `Grosor`, `DiametroNudo` |
| `PuenteLevadizo` | `Largo` (160), `Solape`, `Holgura` (rendija con la base), `HolguraLateral` (a las paredes), `NumVigas`, `RecesoViga`, `MargenBisagra`, `SeparacionPared`, `SeparacionFrente` (posición de las cadenas), `AnclajeCadena`, `GrosorCadena`, `HolguraAnclaje`, `HolguraAgujeroSuelo` |
| `Hembrilla` | hembrilla cerrada comprada que guía la cadena: `DiametroInterior` 5, `GrosorAlambre`, `LargoRosca` 6, `DiametroRosca`, `DiametroTaladro` (agujero guía en la pared) |
| `Torno` | `DiametroEje` (5), `HolguraEje`, `SeparacionSoportes`, `RadioNucleo`, `RadioPestana`, `NucleosPorCarrete`, `RadioVolante`, agujeros del volante, trinquete (`Dientes`, `RadioTrinquete`, `AltoDiente`, `DiametroPasador`, `RadioArandela`), `Juego`, `Margen`, `HolguraTecho` |
| `Silleria` | trama de piedra grabada: `AltoHilada` (10,5), `LargoSillar` (21), `VariacionLargo`, `Junta` (0 = los contornos dibujados hacen de junta), `MargenBorde`, `MargenContacto`, `SorpresasPorM2`, `Semilla`, `Resolucion` (px/mm) |
| `Tablazon` | trama de madera de puertas, puente y trancas: `AnchoTablon` (8), `VariacionAncho`, `AltoBanda` (6), `PosicionBandas` (0,2 del largo desde cada extremo), `LadoAdorno` (16), `AlturaAdorno`, `Semilla` |
| `Suelos` | losas y tarima de los suelos: `LadoLosa` (21), `VariacionLosa`, `EspecialesPorM2`, `AnchoTabla` (8), `LargoTabla` (64), `VariacionTabla`, `Semilla` |
| `Parapeto` (en su modelo) | parapeto de asedio: `Tablones` (10, de `Tablazon.AnchoTablon`), `Inclinacion` (12°, hacia atrás), `Alto` (92, a lo largo del panel), `VariacionAlto`, `Semilla` (silueta), tronera (`VentanaTablones`, `AlturaVentana`, `AltoVentana`), jabalcones de los extremos (`FondoJabalcon`, `AltoJabalcon`, `AnchoJabalcon`) |
| `Ariete` (en su modelo) | `Largo` (200), `Ancho` (140), `Alto` (180, pórticos sobre el suelo), `AnchoBarra`, `RecesoPortico`, `AltoCumbrera`, correas (`AltoCorrea`, `AlturaCorrea` 115), tejado (`AlturaAlero` 15, `VueloTejado`, `BisagrasTejado` 2, `MargenBisagraTejado`), `HolguraCabeza` (5, de las cadenas, correas y tejado a la cabeza de una figura), ruedas (`RadioRueda`, `RuedasPorLado`, `DiscosPorRueda`, `DiametroAgujeroRueda`, `MargenRueda`), ejes (`DiametroEje` 5, `HolguraEje`, `MargenEje`, `Juego`), tronco (`DiametroTronco` 20, `LargoTronco` 240, `VueloTronco`, `AlturaTronco`, `SeparacionCadenas`), `GrosorCadena` |
| `Belen` (en su modelo) | `Diametro` (120: la escena se escala con él), `AnchoMarco` (6), `AnchoMinimo` (2: lo más fino que puede quedar una silueta), colgador (`DiametroAgujero` 4, `MaderaAgujero`), cordel (`GrosorCordel`, `AltoLazo`) |
| `Arbol` (en su modelo) | `Alto` (110, de la peana a la punta), `Ancho` (84, el piso de abajo), `Pisos` (4), tronco (`AltoTronco`, `AnchoTronco` 14), peana (`LadoPeana` 46, `AltoPeana` 22), `RadioEstrella` (12), `DiametroBola` (9), `LadoRegalo` (24, el mediano; el grande y el pequeño salen de él), `HolguraTapa` (0,3), `AnchoMinimo` (2) |
| `Playmobil` | medidas aproximadas de la figura (`AltoTotal` 75, `AltoCadera`, piernas, torso, brazos, cabeza) |

Piezas principales: `Base`, `StructWallDerecha/Izquierda`, `Fachada`,
`TorreFachada`, `ContraFachada`, `TorresContrafachada`, `TorreDerecha`,
`TorreIzquierda`, `TorresInterior(Atras)`, `FachadaIzquierda`,
`FachadaBalcon`, `FrenteBalcon`/`FondoBalcon`, suelos (`Suelo*`),
`TechoTorres`, ménsulas/matacanes (`Mensula*`), almenas (`Almenas*`),
soportes (`Soportes*`), establo (`VallaEstablo`, `PuertaEstablo`).

Accesorios sueltos (madera de 3 mm, creados por `scripts/crear_accesorios.py`
desde `preparar.py`, que crea el fichero si no existe): `banco.FCStd`
(`AsientoBanco`, `PataBanco`, `PataBancoDer`, `TravesanoBanco`), `abrevadero.FCStd`
(`FondoAbrevadero`, `LateralAbrevadero`, `LateralAbrevaderoDetras`,
`ExtremoAbrevadero`, `ExtremoAbrevaderoDer`), `mesa.FCStd` (`TableroMesa`,
`PataMesa`, `PataMesaDer`, `TravesanoMesa`) y `silla.FCStd` (`AsientoSilla`, `PataSilla`,
`PataSillaDer`, `RespaldoSilla`). Solo llevan juntas entre sus propias piezas.
Banco y mesa llevan un **travesaño** entre las patas para que no se doblen a
lo largo: placa vertical centrada en el ancho de las patas, entre el hueco de
los pies y el tablero, con lengüetas pasantes en las patas (juntas en T). Si
ya existe el modelo, `crear_accesorios.py` añade el travesaño que falte; falla
con un error claro si no deja un grosor de madera por encima del hueco y por
debajo del tablero. En la mesa (12 mm de alto) la lengüeta lleva hombros; en
el banco (6 mm, menos de 3 × `DienteMin`) es una sola lengüeta del alto
entero: el travesaño se pasa por las mortajas con las patas ya puestas.
Cuántos se cortan lo dice el pedido (`pedidos/completo.txt` para el build:
6 bancos, 4 abrevaderos, 2 mesas, 8 sillas, 4 parapetos, 1 ariete, 1 belén y
1 árbol de Navidad).

Máquinas de asedio sueltas (grupo `Asedio`, madera de 3 mm, generadas por
`scripts/crear_asedio.py`, ver tarea 13): `parapeto.FCStd` (`ParapetoPanel`,
`ParapetoJabalcones`) y `ariete.FCStd` (`ArieteSuelo`, `ArieteLargueros`,
`ArietePorticos`, `ArieteCumbrera`, `ArieteCorreas`, `ArieteRuedas`,
`ArieteRuedasInteriores`, `ArieteTejadoIzquierdo`, `ArieteTejadoDerecho`, los
comprados `ArieteEjes`, `ArieteTronco`, `ArieteTroncoAnillas`,
`ArieteTroncoCadenas`, `ArieteTejadoBisagras` y dos figuras de referencia,
`ArieteFiguras`).

Belén (grupo `Belen`, madera de 3 mm, generado por `scripts/crear_belen.py`,
ver tarea 15): `belen.FCStd` (las capas `BelenFondo`, `BelenLejos`,
`BelenEstablo`, `BelenReyes` y `BelenFrente`, la estrella `BelenEstrella` y
el comprado `BelenCordel`).

Árbol de Navidad (grupo `Arbol`, madera de 3 mm, generado por
`scripts/crear_arbol.py`, ver tarea 16): `arbol.FCStd` (la peana
`ArbolPeanaFondo`, `ArbolPeanaFrentes`, `ArbolPeanaCostados` y
`ArbolPeanaTapa`; las mitades del árbol `ArbolRanuraArriba` y
`ArbolRanuraAbajo`; las bolas `ArbolBolasDelante`, `ArbolBolasDetras`,
`ArbolBolasIzquierda` y `ArbolBolasDerecha`; `ArbolEstrella`; las cajas
`ArbolRegaloGrande`, `ArbolRegaloMediano` y `ArbolRegaloPequeno`, y
`ArbolRegalosTapones`, `ArbolRegalosTapas` y `ArbolRegalosLazos`).

Figuras de referencia (grupo `Referencias`, `Fabricacion = Referencia`, el
build las ignora): `PlaymobilDePie` en el castillo y `PlaymobilSentado` en la
silla (al sentarse las piernas giran 90° en la cadera, no doblan la
rodilla); en el ariete, `ArieteFiguras` (las genera `crear_asedio.py`, en el
grupo `Asedio`). Medidas aproximadas: comprobarlas con una figura real.

Para inspeccionar un modelo sin abrir la GUI:
`unzip -p modelos/castillo.FCStd Document.xml` o un script con
`freecadcmd` (`CASTILLO_ELEMENTO=silla` para que los scripts trabajen con
otro modelo).

## Tareas

### 1. Etiquetado del tipo de fabricación de cada objeto

Cada objeto con forma debe declarar cómo se fabrica. Propuesta:

- Propiedad personalizada en cada objeto, grupo `Fabricacion`:
  - `Fabricacion` (`App::PropertyEnumeration`): `Laser`, `Impresion3D`,
    `Comprado`, `Referencia` (geometría auxiliar que no se fabrica).
  - `Material` / `Grosor`: para piezas láser, expresión ligada a `Madera.*`.
  - `Grabado` (bool): si la cara exterior lleva trama de piedra.
  - `Desmontable` (bool): la pieza no se pega (p. ej. fachada izquierda).
- Opcionalmente, grupos (`DocumentObjectGroup`) `Laser`, `Impresion3D`,
  `Otros` para organizar el árbol, pero **la propiedad es la fuente de
  verdad** que leen los scripts.
- Un script (`scripts/etiquetar.py`) debe añadir las propiedades que falten
  sin sobrescribir las existentes, y listar objetos sin etiquetar.
- Objetos derivados (`Mirroring`, arrays) generan varias piezas físicas: el
  script de exportación debe expandirlos.

Estado: **implementado** en `scripts/etiquetar.py` (idempotente; con
`freecadcmd` guarda el fichero, desde la GUI etiqueta el documento activo
sin guardar). Detalles:

- Se etiquetan `Part::Extrusion`, `Part::Mirroring` y arrays de Draft.
  Propiedades: `Fabricacion`, `Grosor`, `Grabado`, `Trama` (`Silleria`,
  `Puerta`, `Tablero`, `Viga`, `Losas`, `Tarima`, `Tablones`; ver tarea 8; a una
  `Trama` ya creada le añade las opciones nuevas), `DosCaras`, `Desmontable`,
  `PasoMontaje` (0 = sin asignar), `NotaMontaje`.
- `Grosor` es una expresión: `abs(LengthFwd) + abs(LengthRev)` en
  extrusiones; en simetrías y arrays copia el `Grosor` de su origen.
- **Recuento de piezas físicas**: un `Part::Mirroring` es una pieza nueva
  y su `Source` sigue siendo pieza; en cambio, la extrusión `Base` de un
  array (oculta) ya está incluida en el array y **no** debe exportarse
  aparte.
- Al guardar sin GUI, FreeCAD omite `GuiDocument.xml` (colores,
  visibilidad, cámara); el script lo reinserta desde el fichero original.
  Cualquier script que guarde el `.FCStd` con `freecadcmd` debe hacer lo
  mismo.
- No modificar el `.FCStd` en disco mientras esté abierto en la GUI.

### 2. Juntas de peine (finger joints) automáticas

Estado: **implementado** en `scripts/juntas.py`. Cómo funciona:

- Las placas del modelo **no se solapan**, se tocan canto contra cara. Para
  cada contacto (cara de A coplanaria y opuesta a un canto de B) se divide
  la zona de contacto en un nº impar de segmentos de ~`AnchoDiente`; los
  impares son lengüetas de B que atraviesan A (mortaja pasante en A con
  `Holgura`, que es 0: el juego lo pone el corte, ver «Kerf y juego»). En el borde de A salen muescas (peine de esquina); en medio,
  ranuras (tab-and-slot).
- Solo se usan los tramos donde el contacto cubre todo el grosor de B, para
  que la lengüeta sea un prisma cortable.
- Si dos lengüetas entran en A por caras opuestas en el mismo sitio, cada
  una ocupa medio grosor de A.
- Se descarta la mortaja (y su lengüeta) si partiría la pieza A en dos.
- Las piezas `Desmontable` no llevan juntas; los contactos entre placas
  paralelas se listan como «se pegan».
- Resultado en `out/piezas/` (no se crean objetos `_Corte` en el `.FCStd`).
- Comprobado: sin interferencias entre piezas montadas y todas las piezas
  siguen siendo prismas.

Script `scripts/juntas.py` ejecutable con `freecadcmd`:

- Detectar qué placas `Laser` se tocan (caras coplanares en contacto /
  intersección de sólidos) y generar dientes y ranuras alternados a lo largo
  de la arista común.
- Parámetros en un nuevo VarSet `Laser`: `AnchoDiente`, `DienteMin`,
  `Holgura` (0), `AlturaTexto`. Los del corte (kerf, juego, corte común de
  cada elemento y tablero: 900 × 600, margen 5, separación 5) están en
  `laser.ini`, no en el modelo; `preparar.py` quita del VarSet los antiguos
  `Kerf`, `AnchoHoja`, `AltoHoja`, `MargenHoja`, `SeparacionPiezas` y
  `CorteComun`.
- Compensación de kerf y holgura para encaje a presión sin romper la madera.
- Las placas originales **no se modifican**: se generan objetos derivados
  (p. ej. `<Pieza>_Corte`) para que el diseño siga siendo editable.
- Cuando dos placas se cruzan en T (una placa que atraviesa otra) usar
  ranura pasante + lengüetas (tab-and-slot) en vez de peine de esquina.
- Las piezas `Desmontable` no llevan juntas pegadas (ver fachada izquierda).

### 3. Exportación del plot de corte a SVG

Estado: **implementado** en dos partes: lo que no depende del tablero va en
el despiece de cada elemento (`scripts/despiece_2d.py`: perfiles a su
medida, números, corte común, zonas de grabado → `unidades.json`) y el kerf,
el nesting y los SVG en `scripts/cortar.py` (Python puro, por pedido):

- Perfil = corte de la pieza por su plano medio; arcos discretizados con
  error ≤ 0,01 mm.
- Kerf y juego (los del tablero de cada grosor, de `laser.ini` o del pedido):
  `cortar.py` desplaza cada contorno con `nesting.desplazar` (Python puro)
  `kerf/2 − juego/4` hacia fuera de la pieza (el exterior crece y los
  huecos encogen; ver «Kerf y juego» en Build), con esquinas vivas (achaflanadas si el
  inglete pasa de 10 veces el desplazamiento) y quitando las aristas que
  desaparecen. Si al crecer se cierra un paso más estrecho que el kerf (en
  la `Base` hay mortajas que tocan por una esquina, 0,1 × 0,1 mm, una muesca
  del borde: son parte del contorno exterior), el contorno desplazado se
  cruza consigo mismo: se parte en lazos por los cruces y lo que queda
  encerrado se corta como hueco; un hueco con un cuello más estrecho que el
  kerf queda en dos. Si aun así no sale (un hueco más estrecho que el kerf),
  ese contorno se corta sin compensar, con aviso. `validar.py`
  compara cada contorno del SVG con el perfil de la pieza 3D desplazado
  igual y colocado con su matriz de la hoja. El kerf y el juego de cada pieza van en el
  manifiesto y en `corte.json` (`kerf`, `juego`).
- **Corte común**: en peines de esquina entre piezas del mismo grosor, sin
  necesidad de voltear ninguna pieza (las dos con la misma cara arriba), sin
  que se pisen al desplegarlas y si el conjunto no desperdicia mucho tablero
  (caja ≤ 1,3 veces la suma de las de sus piezas, `RATIO_CAJA`). No vale en
  las juntas en T (la lengüeta entra en una mortaja en medio de la otra
  pieza: no hay borde que compartir). El borde compartido es exactamente el
  contorno de las lengüetas de B (A recupera la franja y la holgura).
  `despiece_2d.py` prepara tres planes (`planes` en `unidades.json`): `no`
  (todas sueltas), `parejas` (la junta más larga primero, cada pieza en una
  pareja como mucho) y `racimos` (árboles de juntas: se añaden de la más
  larga a la más corta uniendo piezas y racimos mientras cumplan lo de antes;
  sin ciclos, porque un desarrollo plano es un árbol, aunque dos piezas de un
  racimo que caigan juntas también comparten su borde). Cada racimo tiene de
  `reserva` sus parejas y piezas sueltas, y cada pareja sus dos piezas. Esas dos piezas **no llevan compensación de kerf ni juego**
  (las unidades de pareja no se desplazan): la junta queda floja en 2 ×
  kerf real en total (el láser se come medio kerf de cada lado del borde
  compartido) → se encola (lo indica el PDF). `cortar.py` usa el plan de
  cada elemento (`[corte_comun]` de `laser.ini` u opción `corte_comun`) y parte lo
  que no cabe en el tablero pedido (con aviso).
- **Unidad de nesting** = pieza suelta, pareja o racimo, con sus trayectorias en orden
  de corte y los números ya colocados, en coordenadas de la unidad; el corte
  solo le aplica la transformación del nesting (`nesting.transformacion_unidad`).
- Nesting MaxRects con giros de 90°; se prueban 5 órdenes y se elige el de
  menos tableros. Las copias de un elemento se colocan como unidades
  independientes; elementos distintos del mismo grosor comparten tableros.
- **Número de pieza** (fuente de trazo propia, capa azul) grabado **fuera
  del material de la pieza**, para que no se vea en el castillo: primero
  dentro de un hueco de la propia pieza (ventana, ranura… que se desecha);
  si no cabe, junto a la pieza en un hueco libre de su rectángulo; si
  tampoco, en una franja de ~7 mm reservada debajo de ella (tan ancha como
  el número si la pieza es más estrecha, y con más filas si en una unidad
  pequeña no caben los de todas sus piezas: las cajas de los regalos del
  árbol). Siempre a
  ≥ 1 mm del corte: el despiece lo coloca a ≥ 1 mm + `comun.KERF_MAX`/2
  (0,25 mm) de la pieza a su medida, y el kerf no puede pasar de
  `KERF_MAX` (0,5 mm). `validar.py` comprueba que ningún trazo cae sobre una
  pieza y que cada pieza tiene su número.
- **Piezas iguales comparten número**: mismo grosor y mismo perfil 2D (ya
  con juntas), comparando girado y volteado (diferencia de área
  < 0,05 mm²), dentro de cada elemento. El grabado lleva delante el prefijo
  del elemento (`S3` = pieza 3 de la silla; el castillo, sin prefijo;
  fuente de trazo con cifras y letras A–Z, las que se parecen a una cifra
  con esquinas achaflanadas), así que los números son los mismos en
  cualquier pedido y en las instrucciones. En el despiece, `numero` (entero)
  y `etiqueta` (texto); en el manifiesto del pedido, `numero` es la etiqueta
  (ordenar con `comun.clave_numero`). `id` (`P001`…) es único por pieza
  física del pedido. Hay que numerar tras las juntas: piezas iguales en el
  diseño con juntas distintas llevan números distintos.
- Capa `grabado` (sillería raster, tarea 8): la añade `cortar.py`
  (`grabado.capas_hojas`) debajo de las demás capas, una imagen por pieza
  (las copias de una pieza comparten imagen).
- **Tres versiones** de cada SVG (también las de la cara B), con los mismos
  nombres: `out/svg/` con el grabado como imagen (lo leen el PDF, la
  animación y la web), `out/svg_vectorial/` con el grabado trazado en
  vectores, para programas que no importan imágenes, y `out/svg_capas/`,
  la de vectores **por capas para Rhino** (las opciones `vectorial` y
  `capas` del pedido, `sí` por defecto; no se publican en la web). Ver
  tarea 8.
- **Versión por capas** (`scripts/svg_capas.py`, la llama `cortar.py`
  después del grabado): en el Ateneu importan los SVG en Rhino y separan
  cortes y grabados por capas, no por colores. Cada cosa va en su capa (un
  `<g>` de primer nivel con `id` e `inkscape:label`, como las capas de
  Inkscape) y cada elemento lleva escrito el color de su capa (no lo hereda
  del grupo): `area` (blanco `#FFFFFF`: el contorno del tablero, de (0, 0) a
  (ancho, alto), para alinear lo que se corta con el cabezal; no se corta),
  `grabado` (negro: la trama en vectores, como `svg_vectorial`, y también
  los números de pieza y rótulos, que en las otras versiones van en azul en
  `marcado`), `registro` (verde, si la hoja tiene cara B) y `corte` (rojo,
  en el orden de corte). La geometría es la misma que en las otras dos.
  Va aparte de `grabado.py` para que cambiarla no rehaga el grabado del
  despiece (ni sus renders ni sus vídeos). `validar.py` comprueba las capas
  (y que no hay nada fuera de ellas, ni imágenes, ni azul), el color de cada
  elemento, el contorno del tablero y que la geometría es la de `out/svg`
  (cortes, registro y números) y `out/svg_vectorial` (trama). Pendiente:
  comprobar en el Rhino del Ateneu que al importar el SVG cada grupo sale
  en su capa (la ayuda de Rhino 8 solo dice que «Retain grouping» importa
  los grupos como grupos).

Requisitos originales (exportación a SVG):

- Para cada pieza `Laser` (ya con juntas), proyectarla sobre su plano,
  obtener el contorno 2D y agrupar por material/grosor.
- **Tablero**: hojas de madera de **900 × 600 mm** (tamaño máximo de la
  cortadora). Dejar un **margen mínimo de 5 mm** en todo el perímetro →
  área útil 890 × 590 mm. Ninguna geometría (corte, marcado ni grabado)
  puede salir de esa área; el script debe fallar con un error claro si una
  pieza no cabe. (Hecho: es el tablero por defecto; cada grosor de madera
  puede tener los suyos, ver «Madera y tableros» en Build.)
- Distribuir las piezas en hojas (nesting; empezar con rectángulos
  envolventes, permitir giros de 90°); una hoja = un SVG en
  `out/svg/<grosor>mm_hoja<N>.svg`. Entre piezas que no comparten línea
  de corte, **al menos 5 mm** (`separacion` de `laser.ini`; si allí o en la
  opción `separacion` del pedido hay un valor menor, se usa
  `comun.SEPARACION_MINIMA` = 5 mm con aviso).
  `validar.py` mide la distancia real entre líneas de corte.
- **Corte común (common-line cutting)**: las piezas unidas por junta de
  peine tienen perfiles complementarios (los dientes de una son las ranuras
  de la otra). Colocarlas adyacentes en la hoja encajando ese borde y
  emitir **una sola trayectoria de corte** para ambas (eliminar la línea
  duplicada). Ahorra madera y tiempo de corte.
  - Solo entre piezas del mismo grosor y con la cara de grabado orientada
    igual.
  - Tratar el borde compartido como una arista única en el grafo de
    trayectorias; las demás aristas se cortan normalmente. Se pueden
    encadenar varias piezas (A–B–C) si la geometría lo permite.
  - **Kerf**: con una sola línea no se puede compensar el kerf hacia ambos
    lados; el diente queda `Kerf` más estrecho y la ranura `Kerf` más ancha
    (junta más floja). Opciones: aceptarlo con cola, compensarlo en el
    diseño del peine (dientes más anchos cuando se usa corte común) o
    desactivarlo (`[corte_comun]` de `laser.ini`, por elemento). Documentar
    la elección y probar con una pieza de test.
  - Evitar que el corte común deje piezas pequeñas sueltas antes de
    terminar (orden de corte: interiores → bordes compartidos → contorno
    exterior).
- Convención de capas/colores (confirmar con el software del láser):
  - Rojo `#FF0000`, trazo fino: **corte**.
  - Azul `#0000FF`: **marcado vectorial** (líneas de ayuda, numeración).
  - Negro relleno: **grabado raster** (trama de piedra).
  - En `out/svg_capas/` (Rhino) manda la capa: los números van en la capa
    `grabado`, en negro, y hay una capa `area` blanca con el contorno del
    tablero (ver «Versión por capas» arriba).
- Identificar cada pieza con un número grabado que no quede visible en la
  pieza terminada (ver «Estado»).
- Salida en mm reales (`width="…mm"`, `viewBox` en mm).
- Generar también un resumen (lista de piezas, cantidades, hojas).
- El proceso completo es reproducible con `python3 scripts/build.py`
  (ver «Build»).

### 4. Fachada izquierda extraíble con imanes

- `FachadaIzquierda` debe poder retirarse fácilmente para que los niños
  metan la mano en las naves.
- Sin cola ni juntas de peine fijas: lengüetas de posicionamiento que
  apoyen en la base/estructura + **imanes de neodimio** en alojamientos.
  Pareja de imán en la estructura (o chapa/tornillo de acero).
- **Imanes disponibles: rectangulares 19 × 9 × 1,5 mm** (usar estos).
  Definir sus medidas en un VarSet `Iman` (`Largo`, `Ancho`, `Grosor`,
  `Holgura`) para que los alojamientos sean paramétricos.
- Alojamientos (el imán de 1,5 mm cabe en el grosor de la madera):
  - Cajeado grabado por láser de 1,5 mm de profundidad en la placa de 4 mm
    (capa de grabado aparte en el SVG), imán pegado con cianoacrilato/epoxi; o
  - hueco pasante de 19 × 9 mm (+ holgura) en una placa de 3 mm pegada
    detrás, cerrado con otra capa; o
  - soporte impreso en 3D con el hueco del imán.
- Colocar el imán enrasado o ligeramente hundido (≤0,5 mm) para que las
  caras se toquen; cuidar la **polaridad** de cada pareja (marcarla en el
  plano de montaje).
- **Seguridad infantil**: los imanes de neodimio son peligrosos si se
  tragan; deben quedar bien pegados y, si es posible, tapados por una capa
  fina de madera (la atracción a través de ~1 mm sigue siendo suficiente).
- Mínimo 2 parejas por lado (p. ej. 4 en total) repartidas en los soportes
  `SoportesFachadaIzquierda`/`SoportesMuroIzquierdaExt`; ajustar según
  sujeción real.
- Añadir un asidero o hueco para los dedos. Robusto para niños.

### 5. Puente levadizo en la puerta delantera

Estado: **implementado** en `scripts/crear_puente.py` (lo ejecuta
`preparar.py` en cada build). Se genera desde el diseño (boca del porche
= ancho de `Fachada`, `TorreFachada`, `Base`, `SueloTerraza`, ménsulas y
puertas); los objetos del grupo `PuenteLevadizo` no se editan a mano (se
sobrescriben). Decisiones:

- **Eje en el borde delantero de la base**, en la boca del porche: así no
  choca con las hojas de la puerta principal, que abren hacia fuera por
  encima del puente bajado. Subido, cierra el porche apoyado en las caras
  de las torres (`Solape` por cada lado).
- **Láser**: tablero de 3 mm + `NumVigas` vigas de 3 mm por debajo hasta
  `GrosorBase`. Bajado apoya en la mesa (ese es el tope horizontal) y queda
  enrasado con la base. Si `GrosorBase` − grosor del tablero es menor que
  el grosor de la madera (p. ej. base de 4 mm), o `NumVigas = 0`, no lleva
  vigas: el tablero queda enrasado con la base, colgado de las bisagras.
- La **base llega entera** hasta la boca del porche (sin muesca entre las
  torres): ahí apoyan las bisagras. Si el sketch de `Base` vuelve a tener
  muesca, el script falla con un error claro.
- Eje: 2 **bisagras compradas** (VarSet `Bisagra`) sobre la rendija
  `Holgura` entre la base y el tablero, con el nudo encima.
- 2 **cadenas compradas** ancladas cerca de los laterales del tablero, a
  `SeparacionPared` de las paredes del porche (fuera del barrido de las
  hojas de la puerta principal y entre las ménsulas del matacán). Suben
  hasta una **hembrilla cerrada comprada** (VarSet `Hembrilla`, objetos
  `PuenteHembrillaIzq/Der`) enroscada en la pared del porche a la altura
  del puente subido, con la anilla horizontal, y de ahí en vertical, por
  **dos agujeros del suelo de la terraza**, hasta el torno. El láser corta
  en la pared el agujero guía de la rosca (pasante); si la rosca es más
  larga que la pared, la nota de montaje dice cuánto asoma por dentro.
- Los agujeros son los objetos `PuenteAgujerosSuelo` y `PuenteAgujerosPared`
  (`Referencia`, propiedad `Taladra` = piezas a taladrar):
  `fc_comun.piezas_fisicas` los resta de esas piezas, así que los sketches
  de `SueloTerraza` y de las paredes no se tocan.
- **Torno en la terraza**, sobre el porche, del ancho del puente: un
  carrete (pestaña + `NucleosPorCarrete` núcleos + pestaña) en cada extremo
  del eje, encima de su cadena; 2 soportes en el centro (fuera del barrido
  de las puertas de las torres), volante central y **trinquete** por
  gravedad sobre una rueda dentada (deja subir el puente y frena la bajada;
  comprobado girando las piezas: subir pasa con el trinquete levantándose
  ≤ 8°, bajar se bloquea en 1°). Pasador de palillo + arandela.
- Dónde cabe el torno: las puertas de la terraza a las torres delanteras
  barren las esquinas del porche hasta Z 435 y por encima están las
  ménsulas de las torres (Z 446): no cabe un carrete. Por eso el eje queda
  sobre el parapeto delantero (los carretes, delante del barrido de esas
  puertas), tan alto como dejan las ménsulas (`HolguraTecho`), y la cadena
  sale del carrete por detrás. No se puede hacer del ancho de la puerta
  principal (120 mm): las cadenas bajarían por donde barren sus hojas.
- El script falla con un error claro si algo choca con el castillo, bajado
  o al subir (30°, 60°, 90°), si alguna **hoja de puerta** choca al abrirse
  (±30°, 60°, 90° en el nudo de sus bisagras) o si el torno no cabe;
  informa del largo de cadena, de lo que se enrolla y de la altura del eje.
- Orden de montaje (`MontarDespues`): soportes → núcleos → pestañas →
  volante y rueda (→ eje) → trinquete → arandela (→ pasador) → vigas y
  tablero del puente (→ bisagras y cadenas). Las hembrillas van justo
  después de su pared.
- Los comprados con `AnfitrionesPorContacto = True` (cadenas, varillas,
  bisagras y hembrillas del puente: su centro queda en el aire) tienen como anfitrionas
  todas las piezas que tocan (`juntas.py`). Los que no tocan nada (el
  tronco colgado del ariete) las nombran en `Anfitriones` (objetos).
- Pendiente: la animación no mueve el puente (ni muestra los comprados).

### 6. Puertas practicables

Estado: **implementado** en `scripts/crear_puertas.py` (lo ejecuta
`preparar.py` en cada build; también se puede lanzar solo). Las puertas se
generan a partir del **hueco real** de cada pared, así que siguen al diseño;
los objetos del grupo `Puertas` no se editan a mano (se sobrescriben).

- 9 puertas en 3 mm: principal y trasera de la planta baja y la del balcón
  (nave ↔ balcón) con **2 hojas**; 6 de torre con **1 hoja** (4 en la
  terraza, 2 del balcón a las torres derechas). La lista está en `PUERTAS`.
- **Abren hacia fuera** (decisión de juego). Por fuera de la pared:
  contramarco (3 mm, pegado, hace de tope) → hoja + marco enrasados (3 mm)
  → bisagras / tranca. La hoja es `Solape` mayor que el hueco por los lados
  y por arriba: desde fuera no se ve rendija.
- Marcos y hojas se **recortan** contra las piezas vecinas (ménsulas,
  `FachadaIzquierda`…) con `HolguraVecinos`; un marco puede quedar en
  varios trozos. Si una hoja deja de tapar el hueco, el script avisa.
- **Bisagras compradas** (2 por hoja, 24 en total): alas sobre la hoja y el
  marco, nudo sobre la rendija; la hoja abre hasta 180° (en la práctica las
  paredes vecinas la paran a 110–135°).
- **Imanes** de disco 4 × 3 mm (24): en la hoja (se ve como un clavo) y en
  el contramarco, tapado por la pared. Dobles: junto al centro, arriba;
  sencillas: a media altura del lado libre.
- **Tranca** exterior en las puertas dobles: descansa en dos soportes en U
  (soporte + tope) pegados al marco; se quita levantándola.
- Orden de montaje por puerta (`MontarDespues`): contramarco → imanes del
  contramarco → marco → hojas → bisagras e imanes de la hoja; soportes →
  topes → tranca.
- Hojas y tranca son `Desmontable` (sin juntas); marcos y soportes se pegan
  cara con cara; imanes y bisagras son `Comprado`, con las propiedades
  `Tipo`, `Articulo` (texto de la lista de materiales), `Direccion` (por
  dónde se colocan) y `NotaMontaje` (polaridad de los imanes, cómo fijar
  las bisagras).

### 7. Iluminación LED

- Baja tensión y segura para niños: 5 V (USB o portapilas con tapa
  atornillada), interruptor accesible.
- LEDs blanco cálido (opcional efecto antorcha parpadeante) en naves,
  torres y ventanas.
- Prever en el diseño: canales o taladros para cableado, soportes para
  LEDs/tiras, hueco para portapilas/electrónica (probablemente en la base de
  8 mm o en un falso suelo).
- Etiquetar estos elementos como `Comprado` / `Impresion3D` según proceda.

### 8. Trama de piedra grabada

- Grabado láser de sillería en las **caras exteriores** de muros y torres
  (`Grabado = True`).
- Generada por script, paramétrica (alto de hilada, largo de sillar,
  aleatoriedad controlada por semilla para que sea reproducible).
- Recortada al contorno de la pieza, excluyendo ventanas, puertas, zonas de
  juntas y un margen en los bordes.
- Tener en cuenta la cara: si la pieza se corta con la cara exterior hacia
  arriba o hay que espejar el grabado.

Decisiones (en curso):

- **Piedras dibujadas a mano** por un niño, para que el castillo sea
  personal: no se usa una textura generada. Se imprime
  `in/plantilla-piedras.pdf` (`scripts/plantilla_piedras.py`), con una
  piedra por casilla: hojas `piedras` (1 sillar × 1 hilada, proporción
  2:1) y `sorpresas` (1,5 sillares × 2 hiladas: dragones, caras,
  nombres…), dibujadas con rotulador negro. Las casillas salen en azul
  claro (desaparecen al pasar a blanco y negro); las 4 marcas negras de las
  esquinas enderezan el escaneo y los cuadraditos de arriba dicen el tipo
  de hoja. El lector importa `HOJAS`/`casillas()` de la plantilla.
- El script de la trama monta hiladas con llagas alternas eligiendo
  piedras al azar (con semilla) y, de vez en cuando, una sorpresa. Cada
  piedra se ajusta a su hueco (alto de hilada del VarSet, largo variable).
- **Grabado raster**: lo negro del dibujo (contorno, grietas) y la junta
  entre piedras se graban; el resto queda como la madera.
- **Lector** (`scripts/leer_piedras.py`, solo PIL): lee las fotos de
  `referencias/piedras*/`, `madera*/` y `suelos*/` (**se versionan**:
  son las de verdad, dibujadas por el niño, **sin el GPS** que pone el
  móvil: el repositorio es público; `python3 scripts/quitar_gps.py <fotos>`
  antes del commit, y `validar.py` falla si alguna lo lleva; las carpetas `*Fake` son
  dibujos de prueba y el lector también las usa; los `.heic` del móvil
  valen si por dentro son JPEG, si no hace falta `pillow_heif`). Funciona con
  rotulador y con **lápiz**, y con fotos hechas de lado, con la hoja
  abombada o cortada por el borde:
  - Marcas: de las manchas oscuras, el grupo de 4 que forma el rectángulo
    de la plantilla (proporción y tamaño según la perspectiva) y que,
    enderezado, tiene las marcas sobre papel y un código claro; así no
    confunden pegatinas ni objetos oscuros alrededor de la hoja. Con 7
    tipos de hoja casi todo código de 3 cuadraditos es válido: se elige el
    giro con más contraste, nunca el primero que encaja. Se prueban los
    `GRUPOS_MAX` grupos que mejor encajan y, solo si ninguno vale, los
    `GRUPOS_GRANDES` de más área: los clavos rellenos de una hoja de bandas
    forman cientos de cuadriláteros pequeños que encajan mejor que las
    marcas de verdad.
  - Divide por el fondo del papel y pone blanco lo que en la foto no es
    papel (la mesa). Cada lado de cada casilla se alinea con su línea
    impresa (por lo oscuro y lo azul; la pareja de lados opuestos a la
    vez, para no confundirla con un dibujo ni con la casilla de al lado,
    y un ajuste suave de toda la hoja corrige los que fallan) y la línea
    se borra dividiendo por su perfil: el lápiz que pasa por encima queda.
    El número de la casilla se ignora (es azul) salvo lo oscuro y gris.
  - Umbral propio de cada casilla, entre el papel y su trazo más oscuro
    (como mucho `UMBRAL_MAX` = 0,84 del papel: lo que transparenta de la
    otra cara o de la hoja de debajo, ~0,9, queda fuera), con histéresis
    (lo más flojo cuenta si está unido al trazo). Vacía si no hay tinta
    lejos de la línea impresa.
  - El contorno es el trazo con mayor caja; si no cierra, se cierra solo
    (cierre morfológico hasta `HUECO_MAX` y, si no basta, el tramo que
    falta de la envolvente convexa). Si cierra pero deja tinta fuera
    dentro de su envolvente (un borde muy flojo y una veta que lo cruza),
    se prueba a cerrar huecos pequeños y con un umbral más claro: lo que
    no encierra la piedra se grabaría negro. La tinta fuera del contorno
    se descarta.
  Salida en `out/piedras/`: un PNG RGBA por
  piedra (transparente fuera, negro lo que se graba), `indice.json` (con
  las fotos leídas y el grosor medio del trazo) y `control/<foto>.jpg`
  para revisar (rojo = cierre añadido, gris = descartado). **Revisar las
  hojas de control** cada vez que se añaden fotos. El paso `grabado` lo
  relanza solo si cambia la lista de fotos o alguna foto o el script es
  más nuevo que el índice. Las fotos del móvil (~120 ppp) bastan; mejor
  con la hoja plana, entera y sin sombras; para detalles finos, escáner a
  300 ppp.

Estado: **implementado** el grabado en los SVG (`scripts/grabado.py`, paso
`grabado`, parámetros en el VarSet `Silleria`):

- Llevan sillería las piezas con `Grabado = True`: todas las placas
  verticales de 4 mm salvo las ménsulas (muros, fachadas, torres, almenas
  y balcón). Se marca a mano en el modelo.
- **Cara grabada**: `juntas.py` lanza rayos desde las dos caras de cada
  pieza contra el castillo y graba la que tiene más espacio libre delante
  (la que se ve). El láser solo graba por arriba, así que esas piezas
  tienen el marco local al revés que las demás: z local = normal de la
  cara grabada (`normal_grabado` en el manifiesto; si el objeto tiene la
  propiedad `CarasGrabado`, una normal por pieza, manda ella: la usan las
  piezas del ariete, cuya cara vista es la de fuera del ariete, no la del
  castillo, y los marcos de las puertas, que `crear_puertas.py` orienta
  hacia donde abre la puerta: los rayos no los distinguen porque están
  rodeados de piezas a ras) y van en el tablero con
  el perfil volteado. Las demás siguen con la cara interior arriba (o la
  pintada, si tienen `Pintura`: las capas del belén, sin espejar; las que
  se pintan enteras, `PinturaEntera`, con la interior; o la que diga la
  propiedad `CarasArriba`, una normal por pieza: los jabalcones del
  parapeto, ver tarea 13).
- **Zona**: `despiece_2d.py` guarda en `zona_grabado` el perfil menos la
  huella de las piezas que tocan la cara grabada (ménsulas, contramarcos,
  suelos…; con `MargenContacto`), encogido `MargenBorde` desde los cortes.
  Las piezas `Desmontable` (trancas, hojas, fachada izquierda) no tapan:
  se quitan o se abren y lo de detrás se ve.
  Las ventanas, puertas y mortajas ya son huecos del perfil.
- **Trama**: hiladas de `AltoHilada` alineadas con la Z del castillo
  (siguen de una pieza a otra) y llagas alternas con variación
  `VariacionLargo`; las piezas coplanarias comparten trama. Cada hueco
  lleva una piedra al azar (distinta de su vecina, a veces volteada en
  horizontal) estirada a su tamaño. Las piedras crecen medio trazo por
  cada lado: los contornos de piedras vecinas se solapan y forman una sola
  línea (~20 % de la cara queda grabada). Las sorpresas (1,5 × 2 hiladas)
  van donde caben enteras, separadas, `SorpresasPorM2` y al menos una de
  cada dibujo; su lista está en `grabado.sorpresas` del manifiesto.
  Determinista con `Semilla`.
- **Salida**: `out/grabado/<id>.png` (1 bit, 10 px/mm, coordenadas locales)
  incrustado en la capa `grabado` de cada SVG (`<image>` con su
  transformación de la hoja). Negro = grabar. Además `out/grabado/atlas.png`
  (todas juntas en gris a `ATLAS_PX_MM` = 4 px/mm; su sitio en
  `grabado_imagen.atlas`) para Blender.
- **Versión vectorial** (`out/svg_vectorial/`, para Rhino): cada imagen se
  traza con `potrace` (curvas Bézier; quita motas de ≤ 2 px) y va como un
  `<path>` relleno de negro por pieza (`fill-rule="evenodd"`, contornos
  cerrados que no se cruzan) en coordenadas absolutas de la hoja (mm, 2
  decimales, sin `transform`), en lugar del `<image>`; el resto del SVG es
  idéntico. Resumen en `grabado.vectorial` del manifiesto. `validar.py`
  comprueba que no lleva imágenes, que fuera de la capa `grabado` es igual
  al de `out/svg`, que cada trazado (la curva, no sus puntos de control)
  queda dentro del rectángulo de su imagen ± 1 px y del área útil, y que
  su área es la de lo negro del bitmap (± 5 %; el trazado suaviza la
  escalera de píxeles: en la práctica −2 % a +1 %).
- **Renders y animación**: `blender_escena.py` da a la cara de arriba
  (z local máxima) de cada pieza grabada una capa UV `Grabado` sobre el
  atlas, y la madera muestra lo grabado más oscuro y hundido (relieve solo
  visual). En la animación hay una fase de grabado antes del corte: la
  sillería sale tenue en el paso a 2D y el cabezal la barre en raster, de
  arriba abajo, dejándola negra detrás (tiempo proporcional al alto
  barrido; los vaivenes del cabezal son ilustrativos).
- `validar.py` comprueba que cada pieza con `Grabado` tiene su imagen una
  vez en su hoja, dentro del área útil y sin nada grabado fuera de la
  pieza ni en su margen. Sin fotos de piedras el build sigue, sin
  sillería, con un aviso.
**Madera** (puertas, puente levadizo y trancas), también dibujada a mano:

- Plantilla `in/plantilla-madera.pdf` (`plantilla_piedras.py --madera`):
  hojas `tablones` (de pie, 1:6), `bandas` (bandas de hierro con clavos)
  y `adornos` (aldabas, cerraduras, escudos…). Fotos en
  `referencias/madera*/` (o junto a las piedras: el tipo lo dicen los
  cuadraditos); el mismo lector las deja en `out/piedras/`.
- Qué lleva cada pieza lo dice su propiedad `Trama` (con `Grabado`):
  `Puerta` = tablones de pie de `AnchoTablon` (con variación), dos bandas
  a `PosicionBandas` de cada extremo y un adorno; `Tablero` = tablones
  atravesados (perpendiculares al lado largo) y dos bandas; `Viga` = un
  solo tablón a lo largo; `Tablones` (parapetos) = como `Puerta` pero con
  todos los tablones del mismo ancho y sin adorno, para que los escalones
  de la silueta caigan en las juntas (también el tejado del ariete: en una pieza
  inclinada, `Puerta` y `Tablones` bajan por la pendiente). Los tablones son los mismos en las dos caras
  (atraviesan la madera); los dibujos se eligen aparte en cada cara.
  `crear_puertas.py` marca hojas (`Puerta`), trancas (`Viga`) y marcos con `Silleria`
  (van pegados a la pared: solo por fuera y solo si su banda deja sitio;
  si no, aviso). Los contramarcos no se graban (los tapan marco y hoja).
  `crear_puente.py` marca el tablero (`Tablero`: los tablones van
  perpendiculares a la dirección de paso, del centro del castillo a la
  pieza). `PuertaEstablo` no lleva trama: es una cancela de barrotes y los
  tablones quedarían en trozos.
- **Dos caras** (`DosCaras`): la cara B (la de abajo en el tablero) tiene
  su zona (`zona_grabado_b`, sin las vigas, bisagras…) e imagen
  (`out/grabado/<id>_b.png`, sus dibujos en espejo para que se lean desde
  ese lado). Va en `out/svg/<hoja>_caraB.svg`, la **primera pasada**: el
  tablero boca abajo y todo en espejo (x → `AnchoHoja` − x). En la
  segunda pasada (el SVG normal) el tablero se voltea de izquierda a
  derecha contra la misma esquina (tiene que medir lo que dice el SVG: si
  no, la cara B queda corrida la diferencia). **Registro** (opcional,
  `registro` en `[corte]` de `laser.ini` o en el pedido; casilla en
  `cortar.html`), para cortadoras con cámara o puntero: la primera pasada
  corta además 3 agujeros de registro en sitios libres y la capa
  `registro` del SVG normal (verde, no se corta ni se graba) marca dónde
  deben caer. Los pone `grabado.capas_hojas` y, sin registro, los quita
  `cortar.quitar_registro` (no `grabado.py`: está en la huella del
  despiece; la cara B se queda con su capa de corte vacía). El PDF lo
  explica en «Antes de empezar»; `validar.py` comprueba que al voltear
  los agujeros caen en las marcas, lejos de los cortes y dentro del área
  útil (sin registro, que no hay ni agujeros ni marcas).
- Blender: la cara de abajo de esas piezas lleva su imagen B del atlas.

**Suelos**, también dibujados a mano, siempre por la cara de arriba (la
que pisan las figuras; `juntas.py` no lanza rayos: por abajo la base da a
la mesa y parecería la cara libre):

- `Trama = Losas` en la base, la terraza (`SueloTerraza`) y los techos de
  las torres (`TechoTorres`); `Trama = Tarima` en los suelos interiores
  (`SueloNave`, `SueloIzquierda`, `SueloBalcon`, `SueloTorres2`). Se marca
  a mano en el modelo.
- Plantilla `in/plantilla-suelos.pdf` (`plantilla_piedras.py --suelos`):
  hojas `losas` (casilla cuadrada) y `losas_especiales` (2 × 2 losas:
  rosa de los vientos, trampilla, rayuela, escudo…). Fotos en
  `referencias/suelos*/`. La tarima usa los `tablones` de la madera.
- Se montan como la sillería, en hiladas sobre el plano del suelo (con
  `LadoLosa` de alto y largo, o `AnchoTabla` × `LargoTabla`, a matajunta y
  con variación de largo); las losas especiales son las sorpresas del
  suelo (`EspecialesPorM2`, al menos una de cada dibujo). Las losas van
  siempre en X/Y del castillo, así siguen de un suelo a otro a la misma
  altura; la tarima, a lo largo del lado largo de cada suelo. La zona
  quita la huella de los muros que se apoyan en el suelo.
- Resumen en `grabado.suelos` del manifiesto (`losas`, `tarima`).
- Pendiente: la animación no muestra la primera pasada (cara B).

- Pendiente: probar en la máquina los ajustes del láser para el raster y
  el registro de la cara B.

### 9. Instrucciones de montaje en PDF

Estado: **implementado**, **un PDF por elemento** (tres pasos de su
despiece: `secuencia_montaje.py`, `render_pasos.py` e `instrucciones.py`,
con caché: solo se rehacen si cambia el modelo o sus scripts, nunca al
cortar). Portada, lista de materiales (piezas con su
número y su prefijo, superficie de madera por grosor y comprados),
consejos y un paso por media página con render de Blender (piezas nuevas
en naranja, separadas en su dirección de inserción y con flecha). El mapa
de tableros depende del pedido: no va en el PDF del elemento (lo da el
corte: los SVG con los números y `resumen.txt`). El `.zip` de
`cortar.html` lleva los PDF de los elementos del pedido en `instrucciones/`. Pendiente cuando existan en el diseño: LEDs.

**Elementos comprados** (imanes, bisagras…): `juntas.py` los exporta al
manifiesto (`comprados`: malla, artículo, dirección y piezas anfitrionas,
las que los alojan o sobre las que apoyan). `secuencia_montaje.py` añade un
paso de tipo `comprado` justo después del paso que coloca la última de sus
piezas anfitrionas (los del mismo objeto que caen en el mismo sitio van
juntos). El render hace zoom a esas piezas y los muestra en naranja
llegando desde fuera; después se ven en metal. La lista de materiales los
cuenta por artículo y la validación comprueba que cada uno tiene su paso,
después de sus piezas. La animación todavía no los muestra.

**Orden de montaje** (`secuencia_montaje.py`): si todas las piezas tienen
`PasoMontaje > 0` se respeta; si no, se calcula de abajo arriba
«desmontando» el castillo y eligiendo en cada nivel piezas con una salida
recta libre (±X/±Y/±Z). Las colisiones se evalúan muestreando cada pieza
en una rejilla de 0,5 mm. Las piezas sin movimiento recto posible (peines
en dos direcciones a la vez, p. ej. un suelo entre dos paredes) se marcan
como **forzadas** (⚠ en el PDF, aviso en la validación): en la realidad se
montan inclinándolas o abriendo un poco las piezas vecinas.
**Precedencias**: la propiedad opcional `MontarDespues` (lista de nombres
de objeto, grupo `Fabricacion`) obliga a montar una pieza después de esas;
sirve cuando la dependencia no se deduce de la geometría (p. ej. la hoja de
una puerta cuelga del marco por unas bisagras que el planificador no ve).
Llega al manifiesto como `despues_de` y la respetan juntas.py y
secuencia_montaje.py.

Las instrucciones de cada elemento están en
`out/elementos/<elemento>/pdf/instrucciones-<elemento>.pdf` (y el build las
copia a `out/pdf/` para la web), **siempre coherentes con el modelo**
(nunca se editan a mano).

Contenido:

- **Portada** con vista general del castillo montado, fecha y commit
  (`git describe`) con el que se generó.
- **Lista de materiales**: tableros por grosor y nº de hojas; piezas láser
  (ID, nombre, grosor, hoja SVG donde está); piezas impresas en 3D (fichero
  STL, cantidad); elementos comprados (imanes 19×9×1,5 mm, LEDs, cables,
  portapilas, interruptor, varillas/ejes de bisagras, cola…).
- **Mapa de hojas**: miniatura de cada SVG con los IDs de pieza, para
  localizarlas tras el corte.
- **Pasos de montaje** ordenados, uno por página o media página:
  - vista isométrica del conjunto hasta ese paso, con las piezas **nuevas
    resaltadas** (color) y las ya montadas en gris;
  - números de las piezas que intervienen (los mismos que van grabados en
    el tablero; las piezas iguales comparten número);
  - notas: encolar o no, orientación de la cara grabada, lado interior.
- **Pasos específicos**: colocación de imanes y **polaridad** de cada
  pareja (fachada izquierda), montaje del puente levadizo y su cadena/torno,
  bisagras de las puertas, cableado LED y electrónica.
- **Avisos de seguridad** (imanes, piezas pequeñas, pilas) y consejos
  (lijar cantos, probar encaje en seco antes de encolar).

Implementación:

- Orden de montaje definido en el modelo: propiedad `PasoMontaje` (entero)
  y opcional `NotaMontaje` (texto) en el grupo `Fabricacion` de cada objeto.
  El script avisa de piezas sin paso asignado.
- Vistas generadas sin GUI desde `freecadcmd` (p. ej. proyección
  isométrica con `TechDraw.projectEx` / `Part` → SVG), luego maquetadas en
  PDF (p. ej. `reportlab`, o HTML + `weasyprint`). Evitar dependencias que
  requieran la interfaz gráfica para que el build sea automático.
- Textos en español.

### 10. Animación del proceso (despiece → corte → montaje)

Estado: **implementado**, **un vídeo por elemento**: el paso `video` de
su despiece (`scripts/animacion.py`, 1080p/24 fps; el del castillo, ~20 min
de render; el de un juguete suelto, 2–5 min; con `--preview`
960×540). Con caché, como las instrucciones: solo se vuelve a renderizar
si cambia lo que enseña (su montaje, su grabado o sus tableros, ver
«Caché del despiece»), nunca por cambiar otro elemento. Queda en
`out/elementos/<elemento>/video/<elemento>.mp4` y el build lo copia a
`out/video/` (no se publica en la web: no cabe en el hosting).

Los tableros del vídeo son los del paso `tableros` del despiece
(`cortar.py --video`, `cortar.tableros_video`): una unidad del elemento en
los tableros de `laser.ini` (margen, separación y corte común también de
allí), sin kerf ni juego (el diseño), con lo de cada hoja junto a su borde
de arriba. La animación pone los tableros delante del juguete con lo
cortado a su lado; la cámara encuadra lo usado de los tableros, el cabezal
y el grueso de las líneas siguen a su tamaño y el corte dura lo del
tablero más largo a 300 mm/s (entre 4 y 14 s): el vídeo de una silla es
corto y de cerca. Sin grabado no hay fase de grabado.

Cumple los requisitos de precisión de abajo, con estas salvedades:
- Pendiente hasta que existan en el diseño: imanes, puertas y puente
  levadizo moviéndose, LEDs y figura Playmobil.
- El grosor de las líneas en los tableros es solo visual (hasta 1,4–2 mm
  para que se vean de lejos); su geometría es la del SVG.
- Las piezas forzadas (ver tarea 9) entran en línea recta aunque en la
  realidad haya que inclinarlas.
- La animación verifica las poses clave y escribe
  `video/verificacion.json` en la carpeta del elemento.

Guion (de cada elemento):

1. **El elemento completo** en 3D, cámara girando lentamente alrededor.
2. **Despiece**: el elemento se separa en sus piezas (vista explosionada,
   en orden inverso a `PasoMontaje`).
3. **Viaje a los tableros**: cada pieza vuela y gira hasta quedar tumbada
   en su posición del nesting sobre tableros de 900 × 600 mm (mostrar el
   margen de 5 mm), agrupados por grosor.
4. **Paso a 2D**: las piezas se aplanan y se funden con el dibujo del SVG
   correspondiente (líneas rojas de corte, azules de marcado, trama de
   grabado). Debe coincidir exactamente con los SVG de sus tableros (`video/svg/`).
5. **Corte láser**: un cabezal con punto luminoso recorre las
   trayectorias en el **orden real de corte** (interiores → bordes
   compartidos/corte común → contorno), dejando la línea quemada; el
   grabado de piedra se muestra como barrido raster. Acelerar el tiempo
   (no tiene que ser tiempo real).
6. **Extracción**: las piezas se separan del tablero.
7. **Montaje**: las piezas vuelven a su sitio siguiendo `PasoMontaje`
   (mismo orden que el PDF), incluyendo imanes, bisagras y puente
   levadizo. Final: elemento montado, puertas y puente levadizo
   moviéndose, LEDs encendidos y alguna figura Playmobil para dar escala.

Implementación:

- **Fuente única de datos**: el despiece del elemento
  (`out/elementos/<elemento>/manifest.json`: por cada pieza física ID,
  tipo de fabricación, grosor, malla exportada, colocación en el montaje
  y su paso) y sus tableros (`video/tableros.json`: hoja y matriz de cada
  pieza; `video/svg/`: trayectorias de corte en orden). Instrucciones y
  vídeo leen el mismo manifiesto, así nunca se desincronizan.
- Motor: **Blender en modo headless**
  (`blender -b -P scripts/animacion.py`) con keyframes generados por
  script y render EEVEE (`BLENDER_EEVEE`, probado en headless); montaje
  final con `ffmpeg`. Blender usa su propio Python (3.14): el script de
  animación **no importa FreeCAD**, solo lee el manifiesto, los tableros
  y las mallas exportadas del elemento.
- Estilo: madera clara de pino (`blender_escena.COLOR_MADERA`; antes era
  teñida oscura, como en `referencias/`, pero en los renders casi no se
  distinguía nada) con lo grabado tostado oscuro, fondo claro y limpio; en
  los pasos, las piezas nuevas en naranja fuerte. Rótulos de fase opcionales
  (ES/EN).
- Parámetros: resolución (1080p por defecto), fps, duración de cada fase y
  un modo `--preview` de baja calidad para iterar rápido.
- Determinista: mismas entradas → mismo vídeo (sin aleatoriedad sin
  semilla).

**Precisión (requisito obligatorio)** — la animación es una
representación fiel del proceso real, no una ilustración aproximada:

- **Geometría exacta**: mallas exportadas de las formas reales de FreeCAD
  (con juntas de peine, ranuras, huecos de imanes, tracerías), con
  teselado fino. Nada de piezas simplificadas, inventadas o que falten:
  el nº de piezas en pantalla = nº de piezas del manifiesto.
- **Escala real en mm** en toda la escena (tableros 900 × 600, margen
  5 mm, grosores reales). Unidades de Blender = mm (o factor fijo
  documentado).
- **Posiciones exactas**: el castillo inicial y el final usan los
  `Placement` reales; las piezas en los tableros usan exactamente la
  posición/giro/volteo del nesting. Las transiciones interpolan solo
  posición y rotación (sólido rígido): la pieza **no se deforma** durante
  el vuelo.
- **2D = SVG**: el dibujo que aparece sobre cada tablero se genera a
  partir de los propios SVG de sus tableros (misma geometría, mismos
  colores de capa), no redibujado aparte.
- **Corte fiel**: el cabezal sigue la geometría real de cada trayectoria
  en el orden real de corte, incluidas las líneas de corte común (se
  cortan una sola vez). El tiempo se escala con un factor uniforme, de
  modo que la duración de cada trayectoria es proporcional a su longitud
  real.
- **Montaje fiel**: orden = `PasoMontaje`; cada pieza entra en su sitio
  con un movimiento físicamente posible (dirección de inserción de la
  junta, sin atravesar piezas ya montadas). Imanes con su polaridad y
  posición reales.
- **Verificación automática** en el script: comprobar el nº de piezas,
  que la transformación final de cada pieza coincide con su `Placement`
  (tolerancia ≤ 0,01 mm), que los contornos en tablero coinciden con los
  SVG, y detectar colisiones en las trayectorias de montaje. Si algo
  falla, el build falla con un error claro en lugar de generar un vídeo
  incorrecto.

### 11. Web del proyecto

Estado: **implementado** en `scripts/web.py` (paso `web` del build) y
`scripts/publicar_web.py` (subida por FTP, se lanza a mano). Web estática,
sin dependencias ni CDN, con enlaces relativos: funciona en cualquier
carpeta del servidor y abriendo `out/web/index.html` en local
(`python3 -m http.server -d out/web` para probarla).

Secciones (cabecera común con navegación; textos en español con
subtítulos en inglés, como el PDF):

- **Inicio** (`index.html`): **imagen fija** del castillo montado (el
  render de la portada de las instrucciones del castillo, `media/portada.webp`). El vídeo de la
  animación **no se sube**: el hosting admite 50 MB en total y el MP4
  ocupa demasiado; `validar.py` falla si hay un `.mp4` en `out/web` fuera
  de la galería. Después, la descripción de
  `web/inicio.html`, cifras sacadas del manifiesto (piezas, tableros,
  pasos, grosores) y las últimas fotos de la galería.
- **Instrucciones** (`instrucciones.html`): descarga del PDF de cada
  elemento del pedido completo y **todos los pasos de montaje de cada
  elemento**, con las mismas imágenes y textos que su PDF (salen de su
  despiece; `instrucciones.textos_paso`, compartido). Se ven los de un
  elemento cada vez: arriba se elige cuál (castillo, banco…) y los demás
  se esconden. Lo hace un script de la página (`web.SCRIPT_MONTAJE`) con
  el ancla: `#montaje-<elemento>` o `#paso-<elemento>-<n>` enseñan ese
  elemento; sin ancla, el primero; sin JavaScript se ven todos. Los SVG de corte no
  se publican sueltos: salen de `cortar.html`, para cualquier pedido.
- Los **tutoriales de FreeCAD** (tarea 12) **no se publican**: hubo una
  página `tutorial.html` con la descarga del PDF de cada elemento, sus
  capítulos y sus VarSets, pero con el árbol de Navidad la web completa
  (53 MB) ya no cabía en los 50 MB del hosting (los tutoriales en PDF son
  ~21 MB; 10 el del castillo) y sin los PDF la página no tenía sentido.
  Siguen en `out/pdf/` y en la carpeta de cada elemento.
- **Galería** (`galeria.html`): fotos y vídeos del montaje real puestos
  en `web/galeria/` (ver su `LEEME.md`): orden por nombre de fichero,
  pie de foto opcional en `<nombre>.txt`, visor a pantalla completa.
  ffmpeg convierte las fotos a WebP (1600 px + miniatura) y los vídeos a
  MP4 H.264 ≤ 1080p; solo se rehace lo que ha cambiado. Los ficheros de
  la galería **no se versionan** (pesan): guardarlos también en otro sitio.

- **Cortar** (`cortar.html`): configurar un pedido (cantidad, juego y corte
  común de cada elemento; la madera de cada grosor, con su grosor real,
  kerf y juego, y su lista de tableros con medidas y cantidad; prueba de
  encaje con varios juegos; margen y separación; registro de la cara B
  (por defecto, el de `laser.ini`);
  versiones por capas para Rhino (marcada por defecto) y vectorial, e
  instrucciones), cortarlo y descargar los SVG (cada uno,
  con vista previa, o todo en un `.zip` con `resumen.txt`, `corte.json`, el
  pedido y las instrucciones). **Todo se ejecuta en el navegador** y la web
  sigue siendo estática: `web/cortar.js` carga Pyodide (Python 3.12
  en WebAssembly, versión fija `web.PYODIDE`, desde jsDelivr: empaquetado
  ocuparía ~15 MB del hosting) y Pillow en un worker y ejecuta el mismo
  `scripts/cortar.py` (su función `cortar_texto`, que usa el despiece tal
  como está: no hay FreeCAD ni modelos), así que los SVG son idénticos a los de la línea
  de órdenes. `web.py` publica en `cortar/`: `programa.zip` (los scripts del
  corte, `web.SCRIPTS_CORTE`, y `laser.ini`), `elementos/<elemento>.zip`
  (manifiesto, unidades e imágenes de grabado de su despiece; se descarga
  solo si el pedido lo lleva) y `<elemento>-vectorial.zip` (trazos, solo si
  se pide la versión vectorial o la de capas: el del castillo, 7 MB), y `datos.json`
  (elementos, valores de `laser.ini`, pedidos de `pedidos/`). Los `.zip`
  tienen fecha fija: si no cambia el despiece, `publicar_web.py` no los
  vuelve a subir. El formulario se convierte en el texto de un pedido
  (mismo formato que `pedidos/*.txt`), que se puede editar, cargar y
  guardar; al aplicarlo lo lee el mismo `comun.leer_pedido` (en el worker). La
  página necesita servirse por http (no vale abrirla como fichero) y
  conexión con cdn.jsdelivr.net.

Reglas:

- Todo lo de `out/web/` se genera; los textos fijos se editan en `web/`.
  Lo que ya no se genera (fotos borradas, tableros que desaparecen) se
  borra de `out/web/` en cada build.
- El servidor no dice cuánto guardar los ficheros en la caché del
  navegador: hoja de estilo, `cortar.js`, los `.zip` del corte y todas las
  imágenes y vídeos (renders de los elementos y de los pasos, portada,
  galería) se enlazan con `?v=<huella>` (`web.con_version`), así un render
  nuevo no se queda escondido detrás del viejo.
- `validar.py` comprueba que están las cuatro páginas, que no hay enlaces
  locales rotos, que las descargas (los PDF de instrucciones) son idénticas
  a las del build, que no se sube ningún vídeo de la animación y que la web
  cabe en los 50 MB del hosting (`CUOTA_WEB`). Como la web y el repositorio
  son públicos, también que ninguna imagen lleva GPS y que no hay rutas
  locales (la carpeta del proyecto o la de casa) en las páginas ni dentro
  de los `.zip`: las rutas que guardan los manifiestos son relativas a la
  raíz (`salidas.pdf.archivo`, `salidas.tutorial.archivo`).
- Publicar: `python3 scripts/publicar_web.py [--simular]`. Servidor y
  carpeta en `web/publicar.ini` (no se versiona) o en
  `CASTILLO_FTP_HOST/_USUARIO/_DIR/_TLS`. Usuario y contraseña en
  `secrets/ftp.ini` (`[ftp]` con `usuario` y `clave`; la carpeta
  `secrets/` está en `.gitignore`), o en `CASTILLO_FTP_CLAVE`, `~/.netrc`
  o por teclado: **nunca en el repositorio**.
  Sube solo lo cambiado (sha256, estado en `out/tmp/web_publicado.json`)
  y solo borra del servidor ficheros que subió él. Borra antes de subir:
  con la cuota del hosting, si la web cambia mucho, la vieja y la nueva no
  caben a la vez (el FTP corta con `451 Input/output error`). La carpeta
  FTP `/web` es la raíz de goda87.com (`https://goda87.com/cortar.html`).
- **GitHub Pages**: `publicar_web.py --pages` (o `pages = si` en
  `web/publicar.ini`) publica además en la rama `gh-pages` del remoto
  `origin` (`https://goda87.github.io/castillo-playmobil/`); `--solo-pages`,
  sin FTP. La rama es un solo commit sin historia con `out/web` y un
  `.nojekyll`, subido con `--force-with-lease`, así el repositorio no crece
  con cada publicación. Lleva siempre los PDF (Pages no tiene la cuota del
  hosting). `--simular` dice qué ficheros cambian. Además,
  `pages.yml` la publica sola en cada push a `main` (ver «Integración continua»).
- Los PDF de instrucciones son opcionales al publicar: `--sin-pdf`
  (o `pdf = no` en `web/publicar.ini`) no los sube y quita de las páginas
  subidas todo lo
  que `web.py` marca entre `<!--pdf-->` y `<!--/pdf-->`, para que no
  queden enlaces rotos. Todo lo nuevo que enlace al PDF debe ir marcado.

### 12. Tutorial para rehacer el modelo en FreeCAD

Estado: **implementado**, **un tutorial por elemento**: el paso `tutorial`
de su despiece (`tutorial.py`, que lanza `tutorial_datos.py` con
freecadcmd), con caché: solo se rehace si cambia su modelo, sus scripts o
el render de su portada. Genera
`out/elementos/<elemento>/pdf/tutorial-<elemento>.pdf` (el build lo copia a
`out/pdf/`). Explica cómo reconstruir ese `.FCStd` a mano, con la misma
documentación generada que el resto: todo sale del modelo, nunca se edita
a mano.

- Contenido: portada con el render de la portada de sus instrucciones (o
  una isométrica si no lo hay); técnicas de FreeCAD 1.1; los VarSets del
  modelo (en un juguete suelto, los compartidos van al final, marcados:
  son copias de los del castillo que pone `preparar.py`); y un capítulo por
  grupo de piezas, con una isométrica sin líneas ocultas (`TechDraw.projectEx`)
  en la que lo nuevo sale en naranja. Cada objeto de diseño tiene su ficha:
  cómo crear y colocar el sketch (plano, `Placement` y expresiones), una
  figura en coordenadas del sketch, las tablas de vértices y cotas con su
  expresión y su nº de restricción de FreeCAD, la extrusión, simetría,
  array o primitiva, y la caja envolvente para comprobar. Al final vienen
  los scripts (`preparar.py`, build) y, en el castillo, un apéndice con la
  plantilla de ventana. No se publican en la web (no caben en el hosting, tarea 11).
- Los vértices fijados con un par de cotas X/Y desde el origen (la mayoría)
  se numeran en magenta y van a una tabla. Las demás cotas se marcan con
  círculos: naranja si tienen expresión, verde si son un número fijo.
- Capítulos: el castillo sigue la lista `CAPITULOS` de
  `tutorial_datos.py` (orden de modelado); un objeto nuevo que no esté en
  ninguno va a «Otras piezas» y `validar.py` lo avisa: hay que añadirlo a
  `CAPITULOS`. Un juguete suelto tiene un capítulo con sus piezas. La figura
  de referencia sale de su grupo; puertas, puente, máquinas de asedio,
  belén y árbol de Navidad (grupos `Puertas`, `PuenteLevadizo`, `Asedio`,
  `Belen`, `Arbol`) los genera un script: no tienen ficha, se listan en el
  capítulo de los scripts (el tutorial del parapeto, del ariete, del belén y
  del árbol explica sus VarSets y cómo generarlos).
- `validar.py` comprueba, para cada elemento del pedido, que su PDF está en
  `out/pdf` y es el de su despiece (al día), que tiene las páginas que dice
  su manifiesto (`salidas.tutorial`) y que nombra todos sus objetos de
  diseño.
- Los textos fijos (técnicas e introducciones de capítulo) están en
  `tutorial.py`. Las cifras que aparecen en ellos se calculan a partir de
  los VarSets.

### 13. Máquinas de asedio: parapetos y ariete

Estado: **implementado** en `scripts/crear_asedio.py` (lo ejecuta
`preparar.py` en el despiece de `parapeto` y `ariete`; también se puede
lanzar solo con `CASTILLO_ELEMENTO`). Idea del niño, a partir de un libro de
castillos. Se generan desde los VarSets `Parapeto` y `Ariete` de sus modelos
(`modelos/parapeto.FCStd`, `modelos/ariete.FCStd`); los objetos del grupo
`Asedio` no se editan a mano (se sobrescriben). Son juguetes sueltos en
3 mm, como los accesorios: una unidad por modelo, cuántos lo dice el pedido.

- **Parapeto** (mantelete): panel
  de `Tablones` tablones de `Tablazon.AnchoTablon` con la parte de arriba
  escalonada (cada tablón baja al azar hasta `VariacionAlto`, reproducible
  con `Semilla`; todas las copias de un pedido son iguales) y una **tronera** a la
  altura de los brazos de una figura (40–62 mm); el panel le tapa la
  cabeza (el tablón más bajo mide ≥ 80 mm). Las medidas del panel van a lo
  largo del panel, que está **inclinado hacia atrás** `Inclinacion` (12°):
  de pie se volcaba hacia delante con nada (había que ladearlo 8°; con 12°
  de inclinación, 19°; el script lo calcula y lo dice al generarlo, y falla
  si el centro de masas no cae sobre el apoyo). Apoya en la mesa por su
  canto de abajo, por detrás. Dos jabalcones triangulares huecos, uno en
  cada extremo y enrasados con él: el panel lleva en cada extremo, hasta
  `AltoJabalcon`, una muesca del grosor de la madera donde entra el
  jabalcón, con lengüetas que entran en las muescas de su canto delantero
  (peine de esquina, a lo largo de X); por encima, el tablón del extremo
  sigue entero y apoya en el lado de arriba del jabalcón, perpendicular al
  panel. Antes iban por detrás, con lengüetas que atravesaban el panel: en
  el panel inclinado entrarían inclinadas, y el planificador solo mueve las
  piezas a lo largo de los ejes. Grabado: trama `Tablones` por las dos
  caras. En el tablero el panel lleva arriba la cara de delante (la
  grabada de la segunda pasada) y los jabalcones, la de fuera
  (`CarasArriba`, la pone el script): con la interior arriba, para
  encajar el borde del jabalcón con el del panel uno de los dos tendría
  que ir boca abajo y no habría corte común. Así cada jabalcón puede ir en
  pareja con el panel (el panel solo cabe en una: la otra queda suelta; los
  tres juntos no, por la inclinación desperdician tablero, `RATIO_CAJA`).
- **Ariete**: suelo (trama `Tarima`) sobre dos largueros con los ejes
  (varilla comprada Ø5 que gira en los largueros) y 3 ruedas por lado
  (2 discos pegados entre sí y a la varilla, con dos agujeros de adorno;
  el de fuera lleva la trama `Tablero`: tablones y dos bandas de hierro).
  Cumbrera, correas y largueros llevan `Viga`; pórticos y jabalcones son
  marcos en triángulo y quedan lisos.
  Sobre el suelo, dos pórticos en A unidos por la cumbrera y una correa
  por lado. Las figuras caben de pie a los lados del tronco, bajo el
  tejado (las correas quedan por encima de su cabeza); se meten levantando
  una mitad del tejado o quitándolo.
  El **tronco** es un palo redondo comprado Ø20 con dos hembrillas (las
  mismas del puente, VarSet `Hembrilla` compartido con el castillo); de cada
  una salen **dos cadenas en V** (`GrosorCadena`), una a cada correa, que
  pasan por un agujero cerca de su canto de abajo: se balancea de verdad
  hacia delante y hacia atrás, pero no se va de lado. La punta se afila a
  mano.
- Las cadenas en V pasan por encima de la cabeza de las figuras: para eso
  los pórticos son más altos (`Alto` 180, `AlturaCorrea` 115). Lo comprueban
  dos figuras de referencia de pie (`ArieteFiguras`, VarSet `Playmobil`)
  con el brazo junto al tronco y debajo de una V, el peor sitio: el script
  falla si su cabeza queda a menos de `HolguraCabeza` de cadenas, correas o
  tejado.
- **Tejado** de quita y pon: dos placas (`ArieteTejadoIzquierdo` y
  `ArieteTejadoDerecho`, `Desmontable`, trama `Tablones` por fuera) apoyadas
  en las barras de los pórticos desde `AlturaAlero` (15 mm sobre el suelo:
  el alero cae casi en el borde del suelo, por encima de las ruedas) y unidas por dentro, en
  la cumbre, por `BisagrasTejado` bisagras compradas (VarSet `Bisagra`
  compartido con el castillo). El eje de las bisagras queda a la misma
  distancia de la cara de dentro de las dos placas y cada placa acaba en la
  perpendicular por el eje: es como atornillarlas con las placas planas y a
  tope y doblarlas; el tejado se dobla para guardarlo y se abre hasta
  quedar plano (se puede levantar un lado). Por fuera, en la cumbre queda
  una ranura de unos 8 mm.
- Las placas del tejado y el panel del parapeto son las únicas inclinadas.
  Solo giran alrededor de X, así que todas sus caras son paralelas o
  perpendiculares a X: `perfiles.tramos_prisma` las parte en prismas a lo
  largo de X, uno entre cada dos caras perpendiculares (el tejado es uno
  solo; el panel, uno por tramo de tablón, muesca o lengüeta), y el
  planificador las trata como las demás (el panel, con sus vóxeles en 3D).
  `juntas.py` solo hace juntas entre placas perpendiculares: el tejado no
  lleva; el panel sí, con los jabalcones.
- El script falla con un error claro si algo no cabe (tronera bajo los
  tablones, tronco por el hueco de los pórticos, ruedas que se tocan,
  correas que asoman por fuera de los pórticos, alero que no apoya en los
  pórticos…) o si alguna pieza toca o pisa otra cosa del modelo.
- Orden de montaje (`MontarDespues`): las ruedas, después del suelo y los
  largueros (→ ejes). Tronco, hembrillas y cadenas van en el mismo paso,
  en ese orden (el alfabético de sus objetos). El tejado va lo último: la
  mitad izquierda, las bisagras (sus anfitrionas son las de esa mitad, así
  se ven antes de poner la otra) y la mitad derecha.
- Pendiente: probar las medidas con figuras reales y que el ariete ruede
  bien; la animación no mueve el tronco.

### 14. Elementos separados, despiece y corte por pedido

Estado: **implementado**. Cada juguete es un modelo propio en `modelos/`
(antes todo iba en un solo fichero con `Copias` y posiciones en los
VarSets); el despiece de cada uno se calcula una vez (`despiece.py`, con
caché) y `cortar.py` hace los SVG de cualquier pedido sin FreeCAD.

- **Añadir un elemento**: entrada en `comun.ELEMENTOS` (nombre, `prefijo` de
  letras A–Z para sus números, títulos ES/EN); su modelo en
  `modelos/<nombre>.FCStd` (dibujado a mano o con un generador al que llame
  `preparar.py`, como `crear_accesorios.py`); y, si debe salir en la
  documentación, una línea en `pedidos/completo.txt`. Sus instrucciones, su
  tutorial y su vídeo salen solos de su despiece.
  Las piezas se etiquetan igual que en el castillo (tarea 1); el modelo debe
  estar sobre la mesa (z = 0) y no tocar nada más.
- **Escena de la documentación**: el castillo en su sitio y cada copia de los
  demás elementos a su izquierda, en columnas (`cortar.disposicion`), solo
  con traslaciones: las direcciones de montaje y las normales de las piezas
  siguen valiendo.
- **Documentación por elemento**: instrucciones (tarea 9), tutorial (tarea
  12) y vídeo (tarea 10) son parte del despiece; la web publica las
  instrucciones de cada elemento del pedido completo, y sus pasos, por
  elemento.
  El `.zip` de `cortar.html` lleva con los SVG un `resumen.txt` (tableros,
  piezas, comprados) y las instrucciones de los elementos pedidos.

### 15. Belén: adorno de Navidad en capas

Estado: **implementado** en `scripts/crear_belen.py` (lo ejecuta
`preparar.py` en el despiece de `belen`; también se puede lanzar solo con
`CASTILLO_ELEMENTO=belen`), a partir del VarSet `Belen` de
`modelos/belen.FCStd`; los objetos del grupo `Belen` no se editan a mano
(se sobrescriben). Idea de una foto de un adorno de belén en capas cortado
con láser; las siluetas son un dibujo propio, no una copia.

- **Cinco capas** de 3 mm pegadas cara con cara, de atrás adelante: `Fondo`
  (disco entero: el cielo, se pinta de azul), `Lejos` (dunas y dos
  palmeras), `Establo` (colina con el establo y la Sagrada Familia: María,
  el pesebre con el Niño y José), `Reyes` (duna con los tres Reyes Magos en
  camello) y `Frente` (suelo delantero con dos ovejas y la mula). La
  `Estrella` es una pieza suelta pegada al fondo, al nivel de las palmeras.
  No llevan juntas (`juntas.py` las lista como «se pegan») ni trama
  grabada: la madera se pinta o se tiñe (lo dice el PDF). Cada pieza
  lleva las propiedades `Pintura` (color `#rrggbb`) y `CaraPintada`
  (normal de la cara pintada: la de delante); `juntas.py` las pasa al
  manifiesto (`pintura` de cada pieza) y los renders y el vídeo pintan esa
  cara (atributo de color `Pintura` de la malla, que mezcla `mat_madera`):
  el cielo azul y la madera más clara cuanto más lejos, como en el
  original. En el tablero, la cara pintada va arriba (la que se ve sale
  con el canto limpio y las capas se reconocen sin espejar). Un color por
  pieza o la pieza entera pintada: ver tarea 16.
- Cada capa es un disco de `Diametro` con la escena recortada dentro de un
  marco redondo de `AnchoMarco`: las siluetas quedan unidas al marco y la
  capa es una sola pieza. Todas llevan arriba el **colgador** con su
  agujero (`DiametroAgujero`), así que el canto se ve macizo y el agujero
  atraviesa el adorno; un **cordel** comprado (`BelenCordel`) pasa por él y
  hace el lazo (`AltoLazo`).
- Las siluetas están en `belen_escena.py` (Python puro con shapely):
  primitivas (elipses, trazos, bandas que se estrechan, curvas de Bézier)
  dibujadas para Ø120 y escaladas con `Diametro`; el marco y el colgador no
  se escalan. Las esquinas entrantes se redondean y se cierran las
  rendijas de menos de 1 mm; los huecos diminutos que dejan las patas que
  se cruzan se rellenan. `belen_escena.vista_previa(ruta)` (con
  freecadcmd, que trae shapely y matplotlib) dibuja el adorno con los
  colores del original y cada capa suelta, para revisar el diseño.
- El modelo está **de pie** sobre la mesa, como cuelga del árbol: el plano
  de las capas es XZ, la de delante mira a −Y (hacia la cámara de los
  renders) y el fondo queda detrás. Así el lazo del cordel cabe por encima.
- Orden de montaje (`MontarDespues`): de atrás adelante, fondo → lejos →
  estrella → establo → reyes → frente, y el cordel al final (su anfitriona es
  la capa de delante: no toca nada).
- El script falla con un error claro si una capa se parte en trozos, si
  alguna silueta queda más fina que `AnchoMinimo` (apertura morfológica:
  un trozo que no es una simple punta; en un adorno pequeño las patas de
  los animales no se pueden cortar), si la estrella toca las palmeras de
  su capa o si el cordel roza el agujero.
- Pendiente: cortarlo y ver si los detalles finos (patas, coronas, el
  cayado) aguantan en contrachapado de 3 mm.

### 16. Árbol de Navidad con peana, bolas y regalos

Estado: **implementado** en `scripts/crear_arbol.py` (lo ejecuta
`preparar.py` en el despiece de `arbol`; también se puede lanzar solo con
`CASTILLO_ELEMENTO=arbol`), a partir del VarSet `Arbol` de
`modelos/arbol.FCStd`; los objetos del grupo `Arbol` no se editan a mano
(se sobrescriben). Un árbol para las figuras, de unos 14 cm con la
estrella (casi dos figuras de alto), en madera de 3 mm.

- **Árbol**: dos siluetas de `Pisos` pisos de ramas (costados un poco
  cóncavos, puntas romas) encajadas en cruz **a media madera**, sin cola:
  `ArbolRanuraArriba` (plano XZ) tiene la ranura desde arriba y
  `ArbolRanuraAbajo` (plano YZ), desde abajo, hasta la misma altura (a
  medio camino entre el fondo de la peana y el corte de arriba de A). A se
  corta arriba donde sus dos puntas, a los lados de la ranura, quedarían
  más finas que `AnchoMinimo` o tocarían la estrella; la punta de B sigue,
  estrechada a dos grosores, hasta el centro de la estrella. Las dos son
  `Desmontable`: el árbol se desmonta para guardarlo plano.
- **Peana**: un cajón de `LadoPeana` × `AltoPeana` con juntas de peine
  (las hace `juntas.py`); su tapa tiene un **agujero en cruz** por el que
  entran los dos troncos, que apoyan en el fondo.
- **Bolas**: discos de `DiametroBola` con su asa, pegados de plano en las
  puntas de las ramas de las dos caras de cada mitad (un objeto por cara:
  así cada paso de las instrucciones pega las de una cara). En cada hueco
  de la cruz se ven dos alas: una lleva bolas en los pisos pares y la otra
  en los impares. Cada bola se pone lo más cerca de la punta y lo más
  colgada que deje apoyar `APOYO_BOLA` de su área en la rama, y lejos de
  la ranura (por ahí pasan la otra mitad y sus bolas).
- **Estrella** de cinco puntas en el plano de A, con una ranura desde
  abajo que abraza la punta de B; `Desmontable`.
- **Regalos**: tres cajas (grande, mediano y pequeño, de `LadoRegalo`; un
  objeto por caja, así se monta una entera cada vez) con juntas de peine,
  en los huecos de delante de la cruz, a `SEPARACION_REGALOS` (6 mm) de la
  peana, de las bolas y entre sí: con 2 mm un costado no podía soltarse de
  sus lengüetas y el planificador sacaba piezas de la peana fuera de orden.
  La **tapa** se quita (`Desmontable`): debajo lleva pegado un tapón que
  entra en la boca de la caja con `HolguraTapa` y encima un **lazo** de pie
  con una espiga en una ranura de la tapa (0,5 mm más corta que la tapa:
  no toca el tapón, así no le hace juntas `juntas.py`).
- Los encajes de las piezas `Desmontable` (media madera, agujero en cruz,
  ranuras de la estrella y del lazo) están dibujados por el script a su
  medida: el juego lo pone el corte. Para que una espiga entre en su ranura,
  el redondeo de las puntas (`buffer(-r).buffer(r)` de shapely) se recorta
  con la silueta: los arcos en cuerdas dejaban unas milésimas de más en las
  esquinas entrantes y el comprobador exacto del montaje lo veía como choque.
- **Pintura entera y un color por pieza**: además de `Pintura` y
  `CaraPintada` (tarea 15), un objeto puede llevar `Pinturas` (un color por
  sólido: las bolas de cada cara, rojas, doradas y azules) y
  `PinturaEntera` (se pinta toda la pieza, las dos caras y los cantos: el
  árbol verde, la estrella dorada, los regalos). `juntas.py` lo pasa al
  manifiesto (`pintura.entera`) y `blender_escena.pintar` pinta todas las
  caras de la malla; en el tablero, la cara de arriba es la interior.
- Orden de montaje (`MontarDespues`): peana → mitad con la ranura arriba →
  la otra mitad → bolas → estrella → cajas (grande, mediano, pequeño) →
  tapones → tapas → lazos. Las bolas, la estrella y los regalos son piezas
  sueltas para el planificador (no tienen juntas con nada): se montan al
  final, por familias, en el orden de los objetos. Como en el belén, lo
  que se pega cara con cara entra desde arriba.
- El script falla con un error claro si alguna silueta (mitades, estrella,
  lazos) se parte o tiene trozos más finos que `AnchoMinimo`, si dos piezas
  se meten una en otra, si una bola no apoya en su rama o queda junto a la
  ranura, si la peana o un regalo son demasiado bajos para sus juntas, si
  el tronco no cabe en la peana o si un regalo queda a menos de
  `SEPARACION_REGALOS` de otra pieza.
- Pendiente: cortarlo y probar con figuras reales el tamaño, el encaje a
  media madera (con el juego del corte) y si la estrella se sujeta sin cola.

## Convenciones de trabajo

- Idioma del proyecto: español (nombres de objetos, parámetros, commits).
- No usar medidas fijas: todo derivado de los VarSets.
- Los scripts deben ser **idempotentes**: ejecutarlos dos veces da el mismo
  resultado y no duplica objetos.
- Todo bucle que pueda tardar más de unos segundos informa de su avance con
  `comun.progreso(iterable, "Tarea")` (o `comun.Progreso(tarea, total)` si
  no es un `for`): así se ve que el script sigue trabajando. Sirve en
  python3, freecadcmd y Blender. Si un script lanza otro, debe pasar su
  salida línea a línea, no al final.
- No modificar a mano los ficheros de `out/`; se regeneran.
- Dependencias (Arch): FreeCAD 1.1.3 (`freecadcmd`) con los módulos de
  Python del sistema `numpy`, `matplotlib` y `shapely`
  (`python-shapely`); Blender 5.2.2 LTS; `ffmpeg`; `rsvg-convert`
  (librsvg); `pdfunite`/`pdfinfo`/`pdftotext` (poppler); `gs` (ghostscript);
  `chromium` (o `google-chrome`) para el tutorial; `potrace` para el
  grabado vectorial; `ffmpeg` también lo usan el PDF y la web.
  `build.py` las comprueba al empezar y
  muestra el comando de instalación de lo que falte. Ojo: dentro de
  `freecadcmd -c`, `importlib.util.find_spec` cuelga el proceso.
- Gestión de paquetes JS (si hiciera falta): `pnpm`.
- Commits pequeños, un cambio de diseño por commit.
