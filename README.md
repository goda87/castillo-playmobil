# Castillo gótico Playmobil

**Un castillo de juguete en madera cortada con láser, a escala de las figuras
Playmobil, diseñado de forma paramétrica en FreeCAD.**
*A laser‑cut wooden Gothic castle for Playmobil figures, fully parametric in FreeCAD.*

[**Web del proyecto**](https://goda87.github.io/castillo-playmobil/) ·
[**Cortar en el navegador**](https://goda87.github.io/castillo-playmobil/cortar.html) ·
[**Instrucciones de montaje**](https://goda87.github.io/castillo-playmobil/instrucciones.html) ·
[Galería](https://goda87.github.io/castillo-playmobil/galeria.html)

<p align="center">
  <img src="https://goda87.github.io/castillo-playmobil/media/portada.webp"
       alt="Render del castillo gótico montado, con el puente levadizo bajado"
       width="720">
</p>

Un castillo para que los niños jueguen dentro con sus figuras (≈ 75 mm de
alto): pasos de ronda con almenas donde caben figuras de pie, torres con
matacanes, naves abiertas por un lado, un establo, nueve puertas que se
abren de verdad y un **puente levadizo** que sube con un torno y su
trinquete. Las piedras, las tablas y las losas grabadas en la madera son
**dibujos hechos a mano por un niño**, escaneados con el móvil.

Todo sale de los modelos de FreeCAD: un script genera las juntas de peine,
los planos de corte en SVG, las instrucciones de montaje en PDF, un vídeo
del montaje, un tutorial para rehacer el modelo y la web. Si cambia el
diseño, se vuelve a generar todo lo demás, sin trabajo manual.

> **In English.** A toy Gothic castle sized for Playmobil figures, made almost
> entirely of 3–4 mm laser‑cut plywood held together by finger joints. Every
> toy is a parametric FreeCAD model; a Python build turns it into finger
> joints, nested SVG cut sheets (with kerf/clearance compensation,
> common‑line cutting and raster engraving), illustrated assembly PDFs, a
> Blender animation and a static website. Orders can be cut **in the browser**
> (the same Python code runs in Pyodide) and downloaded as SVG, no install
> needed. The stone, plank and floor textures are hand‑drawn by a child and
> read back from phone photos. The code, comments and docs are in Spanish;
> assembly instructions are bilingual ES/EN.

## Los juguetes

Cada juguete es un modelo propio (`modelos/<elemento>.FCStd`) con sus piezas,
sus instrucciones y su vídeo. Un **pedido** dice cuántos se cortan de cada uno.

| | | |
|:---:|:---:|:---:|
| <img src="https://goda87.github.io/castillo-playmobil/media/elementos/castillo.webp" width="240" alt="Castillo"><br>**Castillo** · puertas practicables, puente levadizo y torno | <img src="https://goda87.github.io/castillo-playmobil/media/elementos/ariete.webp" width="240" alt="Ariete"><br>**Ariete** · ruedas que giran, tronco colgado de cadenas, tejado de quita y pon | <img src="https://goda87.github.io/castillo-playmobil/media/elementos/parapeto.webp" width="240" alt="Parapeto"><br>**Parapeto** · mantelete de asedio con tronera |
| <img src="https://goda87.github.io/castillo-playmobil/media/elementos/banco.webp" width="240" alt="Banco"><br>**Banco** | <img src="https://goda87.github.io/castillo-playmobil/media/elementos/mesa.webp" width="240" alt="Mesa"><br>**Mesa** | <img src="https://goda87.github.io/castillo-playmobil/media/elementos/silla.webp" width="240" alt="Silla"><br>**Silla** |
| <img src="https://goda87.github.io/castillo-playmobil/media/elementos/abrevadero.webp" width="240" alt="Abrevadero"><br>**Abrevadero** | <img src="https://goda87.github.io/castillo-playmobil/media/elementos/belen.webp" width="240" alt="Belén"><br>**Belén** · adorno de Navidad en cinco capas | <img src="https://goda87.github.io/castillo-playmobil/media/elementos/arbol.webp" width="240" alt="Árbol de Navidad"><br>**Árbol de Navidad** · con peana, bolas, estrella y regalos que se abren |

El pedido completo del proyecto ([`pedidos/completo.txt`](pedidos/completo.txt):
el castillo, 6 bancos, 4 abrevaderos, 2 mesas, 8 sillas, 4 parapetos, un
ariete, un belén y un árbol) son unas 370 piezas en 7 tableros de
900 × 600 mm.

## Cómo funciona

```mermaid
flowchart LR
    A["Modelos FreeCAD<br/>modelos/*.FCStd"] --> B["Despiece de cada elemento<br/>(scripts/despiece.py)"]
    F["Dibujos a mano<br/>(fotos de las plantillas)"] --> B
    B --> C["Juntas de peine<br/>perfiles 2D · números<br/>trama grabada"]
    B --> D["Instrucciones PDF<br/>tutorial FreeCAD<br/>vídeo Blender"]
    C --> E["Corte de un pedido<br/>(scripts/cortar.py)"]
    P["Pedido + laser.ini<br/>kerf · juego · tableros"] --> E
    E --> S["SVG para el láser<br/>raster · vectorial · capas Rhino"]
    C --> W["Web<br/>cortar.html con Pyodide"]
    D --> W
```

1. **Modelo paramétrico.** Cada pieza es un sketch extruido el grosor de la
   madera, con todas sus medidas ligadas por expresión a VarSets
   (`Madera`, `MedidasGlobales`, `Almena`, `Ventana`, `Puerta`…). Las piezas
   llevan propiedades que dicen cómo se fabrican (`Laser`, `Comprado`,
   `Referencia`…), si van grabadas y con qué trama.
2. **Despiece** (una vez por elemento, con caché: solo se rehace lo que cambia):
   - **Juntas de peine** automáticas donde dos placas se tocan canto contra
     cara: peines de esquina o lengüeta y mortaja en las juntas en T.
   - **Perfiles 2D** de cada pieza con su **número grabado fuera del
     material** (en un hueco que se desecha o junto a la pieza), igual en
     las instrucciones y en el tablero.
   - **Corte común**: las piezas que comparten un borde se pueden desplegar
     juntas, como el desarrollo de una caja, y cortar ese borde una sola vez.
   - **Grabado**: sillería, tablones, bandas de hierro, losas y tarima
     montadas con los dibujos hechos a mano, en la cara que se ve, y por las
     dos caras si hace falta (con una primera pasada boca abajo).
   - **Orden de montaje** calculado «desmontando» el modelo, renders de cada
     paso en Blender, **PDF de instrucciones**, **tutorial de FreeCAD** y
     **vídeo** (despiece → corte → montaje).
3. **Corte de un pedido** (Python puro, segundos): kerf y juego de cada
   madera, grosor real del tablero, nesting MaxRects en los tableros que
   haya, SVG con el grabado y un `resumen.txt` con tableros, piezas y
   comprados.
4. **Validación**: comprueba los SVG contra las piezas 3D (contornos,
   separaciones, márgenes, números, grabado), las instrucciones, el tutorial
   y la web.

<p align="center">
  <img src="https://goda87.github.io/castillo-playmobil/media/pasos/castillo/paso_040.webp"
       alt="Paso de montaje: puerta principal con tablones y piedras grabadas a partir de dibujos a mano"
       width="640"><br>
  <em>Un paso de las instrucciones: la puerta principal y los muros con los dibujos del niño grabados.</em>
</p>

## Cortar un pedido (sin instalar nada)

La página [**cortar.html**](https://goda87.github.io/castillo-playmobil/cortar.html) ejecuta en el
navegador el mismo `scripts/cortar.py` que el build (con
[Pyodide](https://pyodide.org/)):

1. Elige cuántos quieres de cada juguete.
2. Indica la madera de cada grosor (lo que mide de verdad, el kerf de tu
   láser y el juego de las juntas) y los tableros que tienes.
3. Pulsa **Cortar** y descarga los SVG, o todo en un `.zip` con el resumen y
   las instrucciones de montaje en PDF.

Un pedido también se puede escribir como texto (la página los carga y los
guarda). Los tableros se usan en el orden de la lista, así que los retales
van primero:

```text
castillo 1
silla 4
ariete 1
madera 3: real 3.2, kerf 0.15, juego 0.1
tablero 3: 600x400, cantidad 2
tablero 3: 900x600
tablero 4: 900x600
```

Cada SVG sale en tres versiones: con el grabado como imagen, con el grabado
trazado en vectores y **por capas para Rhino** (`area`, `grabado`,
`registro`, `corte`). Colores: rojo = corte, azul = marcado (números),
negro = grabado.

### Ajustar el encaje a tu láser

Las juntas van a presión: hay que conocer el **kerf** (lo que quema el láser)
y el **juego** (cuánto más ancha que su lengüeta sale cada mortaja).

1. **Kerf**: corta una silla con kerf 0 y juego 0, mide con el calibre una
   cota exterior: *kerf = medida del modelo − medida real*.
2. **Juego**: en «Pedidos del proyecto», `prueba-juego-silla` corta cuatro
   sillas con juegos 0, 0,05, 0,1 y 0,15 mm, cada una con el suyo grabado.
   Monta las cuatro en seco y quédate con la que entra con una presión suave
   y no se suelta sola.

Ponlos en [`laser.ini`](laser.ini) o en el pedido. Las piezas cortadas en
corte común quedan más flojas y van **encoladas** (lo dicen el resumen y las
instrucciones).

## Construir desde el código

El build completo hace el despiece y la documentación de todo, corta el
pedido completo, genera la web y la valida.

**Dependencias** (`build.py` las comprueba al empezar y dice qué falta):

- FreeCAD 1.1 o posterior (`freecadcmd`) con `numpy`, `matplotlib` y `shapely`
- Python 3 con Pillow
- Blender 5
- `ffmpeg`, `potrace`, `rsvg-convert` (librsvg), poppler (`pdfunite`,
  `pdfinfo`, `pdftotext`), Ghostscript (`gs`) y Chromium o Chrome (para
  imprimir el tutorial)

```sh
python3 scripts/build.py                 # todo, calidad final (~1 h desde cero)
python3 scripts/build.py --sin-video     # todo menos los vídeos (~20 min)
python3 scripts/build.py --preview       # vídeos rápidos de baja resolución
python3 scripts/build.py --desde corte   # continuar desde un paso
python3 scripts/build.py --solo validar  # un único paso

python3 scripts/despiece.py --estado     # qué despieces están al día
python3 scripts/despiece.py silla        # rehacer el despiece de un elemento
```

Todo lo generado queda en `out/` (no se versiona): SVG de corte en
`out/svg/`, instrucciones en `out/pdf/`, vídeos en `out/video/` y la web en
`out/web/`. Para probar la web en local (la página de corte no funciona
abierta como fichero):

```sh
python3 -m http.server -d out/web    # y abrir http://localhost:8000/cortar.html
```

### Dibujar tus propias piedras

Imprime las plantillas de [`in/`](in/) (`plantilla-piedras.pdf`,
`plantilla-madera.pdf`, `plantilla-suelos.pdf`), dibuja una piedra, tablón o
losa en cada casilla con rotulador o lápiz y haz una foto de cada hoja. Pon
las fotos en `referencias/piedras…/`, `madera…/` o `suelos…/`: el lector
(`scripts/leer_piedras.py`) encuentra las marcas de las esquinas, endereza la
hoja, borra la cuadrícula impresa y recorta cada dibujo. Revisa las hojas de
control en `out/piedras/control/`.

## Estructura del repositorio

```text
modelos/      modelos de FreeCAD, uno por juguete (castillo, banco, mesa, silla…)
pedidos/      pedidos de corte: completo.txt (el del build) y la prueba de encaje
laser.ini     cortadora y tableros: kerf, juego, corte común, tamaño, margen
scripts/      build: despiece, juntas, grabado, corte, instrucciones, vídeo, web, validación
web/          textos fijos de la web, estilo y la página de corte (cortar.html/js)
in/           plantillas A4 para dibujar piedras, madera y suelos
referencias/  imágenes de estilo y fotos de los dibujos hechos a mano
out/          todo lo generado (no se versiona)
```

La documentación técnica completa (decisiones de diseño, formato de los
pedidos, kerf y juego, corte común, grabado, caché del despiece, notas de
cada juguete) está en [**AGENTS.md**](AGENTS.md).

## Estado

Hecho: juntas de peine, corte común, nesting en varios tableros, grabado de
dibujos a mano por una o dos caras, puertas practicables, puente levadizo con
torno, máquinas de asedio, belén, árbol de Navidad, instrucciones, tutoriales,
vídeos y la página de corte en el navegador.

Pendiente:

- Fachada izquierda desmontable con imanes.
- Iluminación LED de 5 V.
- Probar en la cortadora los ajustes del grabado raster y de la cara B, y
  cortar el belén y el árbol para ver si aguantan los detalles finos.
- Comprobar las medidas con figuras reales.

## Seguridad

Es un juguete para niños, pero el montaje lo hace un adulto. Lleva **piezas
pequeñas** (bolas, imanes, pasadores): no es apto para menores de 3 años. Los
**imanes de neodimio son peligrosos si se tragan**: guárdalos lejos de los
niños durante el montaje y comprueba que quedan bien pegados. Lija los cantos
quemados por el láser y prueba los encajes en seco antes de encolar. Las
instrucciones de cada juguete incluyen sus avisos.
