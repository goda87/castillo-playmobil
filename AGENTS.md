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
| `Castillo-playmobil-constraints.FCStd` | Modelo principal de FreeCAD (1.1.x). Binario (zip); los cambios se versionan con commits pequeños y descriptivos. |
| `*.FCBak` | Copias de seguridad automáticas de FreeCAD. **No** se versionan. |

Estructura propuesta para lo que falta (crear cuando se implemente):

```
scripts/        # scripts Python ejecutables con freecadcmd
out/svg/        # SVG generados para el láser (no editar a mano; regenerables)
out/stl/        # STL/3MF generados para impresión 3D
out/pdf/        # instrucciones de montaje generadas (PDF)
out/video/      # animación del proceso (MP4)
out/manifest.json  # datos comunes de piezas (ver tarea 10)
```

## Estructura del modelo FreeCAD

- Unidades: **mm**.
- Las piezas son casi todas `Part::Extrusion` de un `Sketch` (una placa de
  madera = un sketch extruido el grosor de la madera), más `Part::Mirroring`
  y arrays (`Part::FeaturePython`) para piezas repetidas.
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

Piezas principales: `Base`, `StructWallDerecha/Izquierda`, `Fachada`,
`TorreFachada`, `ContraFachada`, `TorresContrafachada`, `TorreDerecha`,
`TorreIzquierda`, `TorresInterior(Atras)`, `FachadaIzquierda`,
`FachadaBalcon`, `FrenteBalcon`/`FondoBalcon`, suelos (`Suelo*`),
`TechoTorres`, ménsulas/matacanes (`Mensula*`), almenas (`Almenas*`),
soportes (`Soportes*`), establo (`VallaEstablo`, `PuertaEstablo`).

Para inspeccionar el modelo sin abrir la GUI:
`unzip -p Castillo-playmobil-constraints.FCStd Document.xml` o un script con
`freecadcmd`.

## Tareas pendientes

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
  Propiedades: `Fabricacion`, `Grosor`, `Grabado`, `Desmontable`,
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

Script `scripts/juntas.py` ejecutable con `freecadcmd`:

- Detectar qué placas `Laser` se tocan (caras coplanares en contacto /
  intersección de sólidos) y generar dientes y ranuras alternados a lo largo
  de la arista común.
- Parámetros en un nuevo VarSet `Laser`: `Kerf`, `AnchoDiente`,
  `Holgura`, margen en extremos, `AnchoHoja` (900), `AltoHoja` (600),
  `MargenHoja` (5), `SeparacionPiezas`, `CorteComun` (bool).
- Compensación de kerf y holgura para encaje a presión sin romper la madera.
- Las placas originales **no se modifican**: se generan objetos derivados
  (p. ej. `<Pieza>_Corte`) para que el diseño siga siendo editable.
- Cuando dos placas se cruzan en T (una placa que atraviesa otra) usar
  ranura pasante + lengüetas (tab-and-slot) en vez de peine de esquina.
- Las piezas `Desmontable` no llevan juntas pegadas (ver fachada izquierda).

### 3. Exportación del plot de corte a SVG

Script `scripts/exportar_svg.py`:

- Para cada pieza `Laser` (ya con juntas), proyectarla sobre su plano,
  obtener el contorno 2D y agrupar por material/grosor.
- **Tablero**: hojas de madera de **900 × 600 mm** (tamaño máximo de la
  cortadora). Dejar un **margen mínimo de 5 mm** en todo el perímetro →
  área útil 890 × 590 mm. Ninguna geometría (corte, marcado ni grabado)
  puede salir de esa área; el script debe fallar con un error claro si una
  pieza no cabe.
- Distribuir las piezas en hojas (nesting; empezar con rectángulos
  envolventes, permitir giros de 90°); una hoja = un SVG en
  `out/svg/<grosor>mm_hoja<N>.svg`. Entre piezas no compartidas dejar
  `SeparacionPiezas` (p. ej. 2–3 mm).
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
    desactivarlo con `CorteComun = False`. Documentar la elección y probar
    con una pieza de test.
  - Evitar que el corte común deje piezas pequeñas sueltas antes de
    terminar (orden de corte: interiores → bordes compartidos → contorno
    exterior).
- Convención de capas/colores (confirmar con el software del láser):
  - Rojo `#FF0000`, trazo fino: **corte**.
  - Azul `#0000FF`: **marcado vectorial** (líneas de ayuda, numeración).
  - Negro relleno: **grabado raster** (trama de piedra).
- Grabar un identificador pequeño en cada pieza (cara interior) para el
  montaje.
- Salida en mm reales (`width="…mm"`, `viewBox` en mm).
- Generar también un resumen (lista de piezas, cantidades, hojas).
- El proceso completo debe ser reproducible:
  `freecadcmd scripts/build.py` → etiquetas, juntas, SVG, STL e
  instrucciones de montaje en PDF (ver tarea 9) y animación (tarea 10).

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

- Tablero abatible con eje en la parte inferior de la puerta de `Fachada`,
  dimensionado desde `Puerta.Ancho/Alto`.
- Cadenas o cordel hasta un torno/manivela (candidato a impresión 3D) en el
  interior; cerrado tapa el hueco de la puerta.
- Tope para que al bajar quede horizontal apoyado en el suelo.

### 6. Puertas practicables

- Diseñar las puertas (góticas, arco apuntado) que se abran y cierren:
  puerta principal, establo (`PuertaEstablo`) y las que se definan.
- Opciones de bisagra: eje con varilla/espiga de madera o metálica,
  bisagras impresas en 3D, o bisagra de pivote superior/inferior
  integrada en las placas. Evitar bisagras "living hinge" frágiles.
- Holguras suficientes para el grosor de la madera y el kerf.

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

### 9. Instrucciones de montaje en PDF

Además de los SVG de corte, el build genera
`out/pdf/instrucciones-montaje.pdf`, **siempre coherente con el diseño
actual** (se regenera con el resto; nunca se edita a mano).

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
  - IDs de las piezas que intervienen (los mismos que van grabados en la
    madera);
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

El build genera también `out/video/castillo.mp4`, a partir del diseño
actual (se regenera con todo lo demás).

Guion:

1. **Castillo completo** en 3D, cámara girando lentamente alrededor.
2. **Despiece**: el castillo se separa en sus piezas (vista explosionada,
   en orden inverso a `PasoMontaje`).
3. **Viaje a los tableros**: cada pieza vuela y gira hasta quedar tumbada
   en su posición del nesting sobre tableros de 900 × 600 mm (mostrar el
   margen de 5 mm), agrupados por grosor.
4. **Paso a 2D**: las piezas se aplanan y se funden con el dibujo del SVG
   correspondiente (líneas rojas de corte, azules de marcado, trama de
   grabado). Debe coincidir exactamente con los ficheros `out/svg/`.
5. **Corte láser**: un cabezal con punto luminoso recorre las
   trayectorias en el **orden real de corte** (interiores → bordes
   compartidos/corte común → contorno), dejando la línea quemada; el
   grabado de piedra se muestra como barrido raster. Acelerar el tiempo
   (no tiene que ser tiempo real).
6. **Extracción**: las piezas se separan del tablero.
7. **Montaje**: las piezas vuelven a su sitio siguiendo `PasoMontaje`
   (mismo orden que el PDF), incluyendo imanes, bisagras y puente
   levadizo. Final: castillo montado, puertas y puente levadizo
   moviéndose, LEDs encendidos y alguna figura Playmobil para dar escala.

Implementación:

- **Fuente única de datos**: el build escribe `out/manifest.json` con,
  por cada pieza física: ID, tipo de fabricación, grosor, malla exportada
  (glTF/OBJ/STL), colocación en el montaje (`Placement`), posición en la
  hoja (hoja, x, y, giro, volteo), trayectorias de corte en orden y
  `PasoMontaje`. SVG, PDF y animación leen ese manifiesto, así nunca se
  desincronizan.
- Motor: **Blender en modo headless**
  (`blender -b -P scripts/animacion.py`) con keyframes generados por
  script y render EEVEE (`BLENDER_EEVEE`, probado en headless); montaje
  final con `ffmpeg`. Blender usa su propio Python (3.14): el script de
  animación **no importa FreeCAD**, solo lee `out/manifest.json` y las
  mallas exportadas.
- Estilo: madera teñida oscura con la sillería grabada visible, fondo
  claro y limpio, como en `referencias/`. Rótulos de fase opcionales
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
  partir de los propios ficheros `out/svg/` (misma geometría, mismos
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

## Convenciones de trabajo

- Idioma del proyecto: español (nombres de objetos, parámetros, commits).
- No usar medidas fijas: todo derivado de los VarSets.
- Los scripts deben ser **idempotentes**: ejecutarlos dos veces da el mismo
  resultado y no duplica objetos.
- No modificar a mano los ficheros de `out/`; se regeneran.
- Herramientas instaladas: FreeCAD 1.1.3 (`freecad` / `freecadcmd`),
  Blender 5.2.2 LTS (`blender`), `ffmpeg`.
- Gestión de paquetes JS (si hiciera falta): `pnpm`.
- Commits pequeños, un cambio de diseño por commit.
