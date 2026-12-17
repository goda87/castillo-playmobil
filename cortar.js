// cortar.html: configurar un pedido, cortarlo en el navegador y descargar los SVG.
// Lo copia tal cual scripts/web.py. Todo lo que no es la página lo hace Python (Pyodide, en un
// worker que se arranca desde la función `trabajador` de este mismo fichero): leer un pedido de
// texto (comun.leer_pedido) y cortarlo (cortar.cortar_texto, el mismo cortar.py de la línea de
// órdenes). Aquí, el formulario, su texto de pedido, la descarga del despiece de cada elemento
// y los resultados.
"use strict";

// --- worker: Pyodide con los scripts del corte --------------------------------------------
// Mensajes (con `id`; la respuesta lleva el mismo id, y `error` si algo falla):
//   iniciar {pyodide, programa}  carga Pyodide y Pillow y monta programa.zip en /castillo
//   zip {url, destino}           descarga un .zip y lo descomprime en `destino`
//   fichero {ruta, datos}        escribe un fichero (ArrayBuffer); sin datos, lo borra
//   leer {texto, grosores}       el pedido leído por comun.leer_pedido, con la madera y los
//                                tableros de cada grosor (comun.madera_de) → {datos: JSON}
//   cortar {pedido, vectorial, capas}  cortar.cortar_texto → {ok, nombre, archivos, zip}
// y {tipo: "linea", texto} por cada línea que escribe Python.
function trabajador() {
  let py = null;
  const linea = (texto) => postMessage({ tipo: "linea", texto });

  async function montarZip(url, destino) {
    const r = await fetch(url);
    if (!r.ok) throw new Error(`no se puede descargar ${url} (${r.status})`);
    py.FS.writeFile("/tmp/descarga.zip", new Uint8Array(await r.arrayBuffer()));
    py.globals.set("_destino", destino);
    py.runPython("import zipfile\nzipfile.ZipFile('/tmp/descarga.zip').extractall(_destino)");
    py.FS.unlink("/tmp/descarga.zip");
  }

  const acciones = {
    async iniciar(m) {
      importScripts(m.pyodide + "pyodide.js");
      py = await loadPyodide({ indexURL: m.pyodide, stdout: linea, stderr: linea });
      await py.loadPackage("pillow", { messageCallback: () => {} });
      await montarZip(m.programa, "/castillo");
      py.runPython("import sys\nsys.path.insert(0, '/castillo/scripts')\nimport comun, cortar, json");
      linea("Python " + py.runPython("sys.version.split()[0]") + " listo");
    },
    zip: (m) => montarZip(m.url, m.destino),
    fichero(m) {
      if (m.datos) {
        py.FS.mkdirTree(m.ruta.slice(0, m.ruta.lastIndexOf("/")));
        py.FS.writeFile(m.ruta, new Uint8Array(m.datos));
      } else if (py.FS.analyzePath(m.ruta).exists) {
        py.FS.unlink(m.ruta);
      }
    },
    leer(m) {
      py.globals.set("_texto", m.texto);
      py.globals.set("_grosores", JSON.stringify(m.grosores));
      return [{ datos: py.runPython(`
_op = {}
try:
    _pd = comun.leer_pedido(_texto.splitlines(), _op)
    _lz = comun.leer_laser()
    _modos = (comun.leer_corte_comun(_op["corte_comun"], _lz["CorteComun"],
              [e for e, _ in _pd] or None) if _op.get("corte_comun") else None)
    _mat = cortar.leer_material(_op)
    _r = {"pedido": _pd, "opciones": _op, "modos": _modos, "material": _mat,
          "maderas": {f"{g:g}": comun.madera_de(_lz, g, _mat["maderas"]) for g in json.loads(_grosores)},
          "fallo": ""}
except (ValueError, SystemExit) as e:
    _r = {"fallo": str(e.code if isinstance(e, SystemExit) else e)}
json.dumps(_r)`) }, []];
    },
    cortar(m) {
      py.globals.set("_pedido", m.pedido);
      py.globals.set("_vectorial", !!m.vectorial);
      py.globals.set("_capas", !!m.capas);
      const r = py.runPython(`
_r = cortar.cortar_texto(_pedido, vectorial=_vectorial, capas=_capas)
if _r["ok"]:
    open("/tmp/corte.zip", "wb").write(_r["zip"])
json.dumps({k: v for k, v in _r.items() if k != "zip"})`);
      const res = JSON.parse(r);
      if (!res.ok) throw new Error(res.error);
      const archivos = res.archivos.map((ruta) => ({ ruta, datos: py.FS.readFile(`${res.carpeta}/${ruta}`).buffer }));
      const zip = py.FS.readFile("/tmp/corte.zip").buffer;
      return [{ nombre: res.nombre, archivos, zip }, [zip, ...archivos.map((a) => a.datos)]];
    },
  };

  self.onmessage = async (e) => {
    const m = e.data;
    try {
      const [respuesta, transferir] = (await acciones[m.tipo](m)) || [{}, []];
      postMessage({ id: m.id, ...respuesta }, transferir);
    } catch (err) {
      postMessage({ id: m.id, error: String((err && err.message) || err) });
    }
  };
}

(() => {
  // la versión de este fichero (cortar.js?v=…, la pone web.py), para compararla con datos.json
  const VERSION = (document.currentScript && new URL(document.currentScript.src).searchParams.get("v")) || "";
  const $ = (s) => document.querySelector(s);
  const estado = $("#estado"), registro = $("#registro"), formulario = $("#formulario");
  const NOMBRES_MODO = { racimos: "racimos", parejas: "parejas", no: "sin corte común" };
  let datos = null, worker = null, listo = false, ocupado = false;
  const montados = new Set(), conPdf = new Set();
  let siguiente = 1;
  const pendientes = new Map();
  const urls = [];

  const url = (rel) => new URL(rel, location.href).href;
  const mb = (bytes) => (bytes / 1e6).toFixed(bytes < 1e6 ? 2 : 1);
  const num = (v) => String(+(+v).toFixed(4));   // 0.10 → "0.1", como :g en Python

  function decir(texto, clase = "") {
    estado.textContent = texto;
    estado.className = "estado " + clase;
  }

  function anotar(texto) {
    registro.textContent += texto + "\n";
    if (texto.startsWith("[progreso]")) decir(texto.replace("[progreso] ", "Cortando… "), "trabajando");
  }

  function llamar(tipo, carga = {}, transferir = []) {
    const id = siguiente++;
    return new Promise((ok, mal) => {
      pendientes.set(id, { ok, mal });
      worker.postMessage({ id, tipo, ...carga }, transferir);
    });
  }

  function alRecibir(e) {
    const m = e.data;
    if (m.tipo === "linea") return anotar(m.texto);
    const p = pendientes.get(m.id);
    if (!p) return;
    pendientes.delete(m.id);
    if (m.error) p.mal(new Error(m.error));
    else p.ok(m);
  }

  // --- formulario ------------------------------------------------------------------------

  function pintarElementos() {
    const caja = $("#elementos");
    for (const el of datos.elementos) {
      const tarjeta = document.createElement("div");
      tarjeta.className = "elemento";
      const modos = el.corte_comun ? datos.modos.map((m) => `<option value="${m}">${NOMBRES_MODO[m] || m}</option>`).join("")
        : `<option value="no">no hace falta</option>`;
      tarjeta.innerHTML = `
        ${el.imagen ? `<img src="${el.imagen}" alt="" loading="lazy">` : `<div class="sin-imagen"></div>`}
        <div class="datos">
          <b>${el.titulo}</b> <span class="en">${el.titulo_en}</span>
          <small>${el.piezas} piezas${el.prefijo ? ` (${el.prefijo}1…)` : ""} · ${el.grosores.join(" y ")} mm ·
            ${el.medidas[0]} × ${el.medidas[1]} × ${el.medidas[2]} mm</small>
          <div class="controles">
            <label>Cantidad <input type="number" min="0" max="999" step="1" value="0" data-cantidad="${el.nombre}"></label>
            <label>Juego <input type="number" min="0" max="${datos.juego_max}" step="any" data-juego="${el.nombre}"
              title="Juego de las juntas de este elemento (mm); vacío: el de su tablero"></label>
            <label${el.corte_comun ? "" : ' class="apagado" title="Este elemento no tiene piezas que puedan compartir borde"'}>Corte común
              <select data-modo="${el.nombre}"${el.corte_comun ? "" : " disabled"}>${modos}</select></label>
          </div>
        </div>`;
      caja.appendChild(tarjeta);
    }
    const usan = (g) => datos.elementos.filter((e) => e.grosores.some((x) => num(x) === g)).map((e) => e.titulo.toLowerCase());
    for (const g of grosores().map(num)) {
      const campo = (nombre, texto, attrs) =>
        `<label>${texto}<input type="number" step="any" required data-campo="${nombre}" ${attrs}></label>`;
      $("#tableros").insertAdjacentHTML("beforeend", `<div class="madera" data-grosor="${g}">
        <div class="madera-titulo"><b>Madera de ${g} mm</b> <span class="en">${g} mm wood</span>
          <small>${usan(g).join(", ")}</small><small data-uso></small></div>
        <div class="campos">
          ${campo("real", "Grosor real (mm)", `min="${num(+g - datos.real_max)}" max="${num(+g + datos.real_max)}" ` +
            `title="Lo que mide de verdad la madera (con el calibre)"`)}
          ${campo("kerf", "Kerf (mm)", `min="0" max="${datos.kerf_max}" title="Lo que quema el láser en esta madera"`)}
          ${campo("juego", "Juego (mm)", `min="0" max="${datos.juego_max}" title="Juego de las juntas en esta madera"`)}
        </div>
        <div class="lista-tableros" data-lista></div>
        <button type="button" class="boton secundario anadir" data-anadir>Añadir un tablero de ${g} mm</button>
        </div>`);
    }
    const sel = $("#guardados");
    for (const nombre of Object.keys(datos.pedidos)) {
      sel.insertAdjacentHTML("beforeend", `<option value="${nombre}">${nombre}</option>`);
    }
    $("#mb-vectorial").textContent = mb(datos.elementos.reduce((s, e) => s + e.bytes_vectorial, 0));
  }

  function porDefecto() {
    const l = datos.laser;
    ponerMaderas(datos.maderas);
    $("#margen").value = l.MargenHoja;
    $("#separacion").value = l.SeparacionPiezas;
    $("#con-registro").checked = l.Registro;
    $("#prueba").value = "";
    $("#nombre").value = "";
    for (const el of datos.elementos) {
      document.querySelector(`[data-cantidad="${el.nombre}"]`).value = 0;
      document.querySelector(`[data-juego="${el.nombre}"]`).value = "";
      if (el.corte_comun) document.querySelector(`[data-modo="${el.nombre}"]`).value = l.CorteComun[el.nombre] || "racimos";
    }
  }

  const valoresLista = (texto) => texto.split(/[,;]/).map((v) => v.trim()).filter((v) => v !== "");

  const grosores = () => [...new Set(datos.elementos.flatMap((e) => e.grosores))].sort((a, b) => a - b);
  const esPrueba = () => valoresLista($("#prueba").value).length > 1;
  const filas = () => [...document.querySelectorAll("#tableros [data-grosor]")];
  const valor = (fila, campo) => fila.querySelector(`[data-campo="${campo}"]`).value;

  // un tablero de la lista de una madera: medidas y cuántos hay (vacío = los que hagan falta)
  function filaTablero(t) {
    const div = document.createElement("div");
    div.className = "fila-tablero";
    div.innerHTML = `
      <label>Ancho (mm)<input type="number" step="any" required min="${datos.tablero_min}" data-tablero="ancho"></label>
      <label>Alto (mm)<input type="number" step="any" required min="${datos.tablero_min}" data-tablero="alto"></label>
      <label>Cantidad<input type="number" step="1" min="1" data-tablero="cantidad" placeholder="sin límite"
        title="Cuántos tableros de esta medida tienes; vacío: los que hagan falta"></label>
      <button type="button" class="boton secundario" data-quitar title="Quitar este tablero">Quitar</button>`;
    div.querySelector('[data-tablero="ancho"]').value = num(t.ancho);
    div.querySelector('[data-tablero="alto"]').value = num(t.alto);
    div.querySelector('[data-tablero="cantidad"]').value = t.cantidad ? t.cantidad : "";
    return div;
  }

  // {grosor: {real, kerf, juego, tableros: [{ancho, alto, cantidad}]}} → el formulario
  function ponerMaderas(maderas) {
    for (const fila of filas()) {
      const m = maderas[fila.dataset.grosor];
      if (!m) continue;
      for (const campo of ["real", "kerf", "juego"]) fila.querySelector(`[data-campo="${campo}"]`).value = num(m[campo]);
      fila.querySelector("[data-lista]").replaceChildren(...m.tableros.map(filaTablero));
    }
  }

  const tablerosDe = (fila) => [...fila.querySelectorAll(".fila-tablero")].map((t) => ({
    ancho: t.querySelector('[data-tablero="ancho"]').value, alto: t.querySelector('[data-tablero="alto"]').value,
    cantidad: t.querySelector('[data-tablero="cantidad"]').value.trim() }));

  // grosores que usan los elementos del pedido
  function grosoresPedido() {
    const pedidos = new Set(cantidades().map(([n]) => n));
    return new Set(datos.elementos.filter((e) => pedidos.has(e.nombre)).flatMap((e) => e.grosores.map(num)));
  }

  function cantidades() {
    return datos.elementos.map((el) => [el.nombre, Math.max(0, Math.floor(+document.querySelector(
      `[data-cantidad="${el.nombre}"]`).value || 0))]).filter(([, n]) => n > 0);
  }

  // El pedido del formulario, en el formato de pedidos/*.txt (solo lo que cambia de laser.ini).
  function textoPedido() {
    const l = datos.laser;
    const lineas = ["# Pedido hecho en cortar.html (mismo formato que pedidos/*.txt)"];
    for (const [nombre, n] of cantidades()) lineas.push(`${nombre} ${n}`);
    // la madera y los tableros de cada grosor que usa el pedido, enteros (así el pedido guardado
    // no depende de laser.ini)
    const usados = grosoresPedido(), prueba = esPrueba();
    for (const fila of filas().filter((f) => usados.has(f.dataset.grosor))) {
      const g = fila.dataset.grosor, v = (campo) => num(valor(fila, campo));
      lineas.push(`madera ${g}: real ${v("real")}, kerf ${v("kerf")}` + (prueba ? "" : `, juego ${v("juego")}`));
      for (const t of tablerosDe(fila)) {
        lineas.push(`tablero ${g}: ${num(t.ancho)}x${num(t.alto)}` + (t.cantidad ? `, cantidad ${+t.cantidad}` : ""));
      }
    }
    if (+$("#margen").value !== l.MargenHoja) lineas.push(`margen ${num($("#margen").value)}`);
    if (+$("#separacion").value !== l.SeparacionPiezas) lineas.push(`separacion ${num($("#separacion").value)}`);
    const registro = $("#con-registro").checked;
    if (registro !== l.Registro) lineas.push(`registro ${registro ? "sí" : "no"}`);
    const juego = prueba ? valoresLista($("#prueba").value).map(num) : [];
    const propios = prueba ? [] : datos.elementos
      .map((el) => [el.nombre, document.querySelector(`[data-juego="${el.nombre}"]`).value.trim()])
      .filter(([, v]) => v !== "").map(([e, v]) => `${e}=${num(v)}`);
    if (juego.length || propios.length) lineas.push(`juego ${[...juego, ...propios].join(", ")}`);
    const modos = datos.elementos.filter((el) => el.corte_comun)
      .map((el) => [el.nombre, document.querySelector(`[data-modo="${el.nombre}"]`).value])
      .filter(([nombre, modo]) => modo !== (l.CorteComun[nombre] || "racimos"));
    if (modos.length) lineas.push(`corte_comun ${modos.map(([e, m]) => `${e}=${m}`).join(", ")}`);
    const nombre = $("#nombre").value.trim();
    if (nombre) lineas.push(`nombre ${nombre}`);
    return lineas.join("\n") + "\n";
  }

  function actualizarTexto() {
    const texto = textoPedido();
    $("#texto").value = texto;
    const enlace = $("#guardar");
    if (enlace.dataset.url) URL.revokeObjectURL(enlace.dataset.url);
    enlace.dataset.url = URL.createObjectURL(new Blob([texto], { type: "text/plain" }));
    enlace.href = enlace.dataset.url;
    enlace.download = ($("#nombre").value.trim() || "pedido") + ".txt";
    $("#cortar").disabled = !listo || ocupado || cantidades().length === 0;
    // tableros que no usa el pedido, apagados; en una prueba de encaje, los juegos son los de la prueba
    const usados = grosoresPedido(), prueba = esPrueba();
    const juegoDe = Object.fromEntries(filas().map((f) => [f.dataset.grosor, valor(f, "juego")]));
    for (const fila of filas()) {
      const usado = usados.has(fila.dataset.grosor);
      fila.classList.toggle("apagado", usados.size > 0 && !usado);
      fila.querySelector("[data-uso]").textContent = usados.size > 0 && !usado ? "· no la usa este pedido" : "";
      fila.querySelector('[data-campo="juego"]').disabled = prueba;
      const quitar = fila.querySelectorAll("[data-quitar]");
      for (const b of quitar) b.disabled = quitar.length === 1;   // cada madera, al menos un tablero
    }
    const valores = valoresLista($("#prueba").value);
    $("#prueba").setCustomValidity(valores.length === 1 ? "Una prueba de encaje lleva al menos dos juegos" : "");
    // vacío = el de su tablero (o los de sus tableros)
    for (const el of datos.elementos) {
      const campo = document.querySelector(`[data-juego="${el.nombre}"]`);
      campo.disabled = prueba;
      const suyos = [...new Set(el.grosores.map((g) => num(juegoDe[num(g)] || 0)))];
      campo.placeholder = prueba ? "prueba" : suyos.length === 1 ? suyos[0] : "tablero";
    }
  }

  // Un pedido en texto (pedidos/*.txt) → el formulario. Lo lee comun.leer_pedido, en Python.
  async function aplicarTexto(texto) {
    if (!listo) return decir("Espera a que termine de cargar Python para leer el pedido.", "error");
    const r = JSON.parse((await llamar("leer", { texto, grosores: grosores() })).datos);
    if (r.fallo) return decir(r.fallo, "error");
    porDefecto();
    for (const [nombre, n] of r.pedido) {
      const campo = document.querySelector(`[data-cantidad="${nombre}"]`);
      if (campo) campo.value = n;
    }
    const o = r.opciones;
    for (const clave of ["margen", "separacion", "nombre"]) {
      if (o[clave] !== undefined) $("#" + clave).value = o[clave];
    }
    ponerMaderas(r.maderas);
    const { juego } = r.material;
    $("#prueba").value = juego.prueba.map(num).join(", ");
    for (const [nombre, v] of Object.entries(juego.elemento)) {
      const campo = document.querySelector(`[data-juego="${nombre}"]`);
      if (campo) campo.value = num(v);
    }
    const si = (v) => !/^(no|n|false|0)$/i.test(v.trim());
    for (const clave of ["vectorial", "capas"]) {
      if (o[clave] !== undefined) $("#" + clave).checked = si(o[clave]);
    }
    if (o.registro !== undefined) $("#con-registro").checked = si(o.registro);
    for (const [nombre, modo] of Object.entries(r.modos || {})) {
      const sel = document.querySelector(`[data-modo="${nombre}"]`);
      if (sel && !sel.disabled) sel.value = modo;
    }
    actualizarTexto();
    decir("Pedido aplicado. Listo para cortar.", "listo");
  }

  // --- corte -------------------------------------------------------------------------------

  // `vectorial`: si hacen falta los trazos del grabado (las versiones vectorial y por capas)
  async function prepararElementos(nombres, vectorial, instrucciones) {
    const porNombre = Object.fromEntries(datos.elementos.map((e) => [e.nombre, e]));
    for (const nombre of nombres) {
      const el = porNombre[nombre];
      const destino = `/castillo/out/elementos/${nombre}`;
      if (!montados.has(nombre)) {
        decir(`Descargando el despiece de ${el.titulo.toLowerCase()} (${mb(el.bytes)} MB)…`, "trabajando");
        await llamar("zip", { url: url(el.zip), destino });
        montados.add(nombre);
      }
      if (vectorial && el.vectorial && !montados.has(nombre + ":vectorial")) {
        decir(`Descargando los trazos vectoriales de ${el.titulo.toLowerCase()} (${mb(el.bytes_vectorial)} MB)…`, "trabajando");
        await llamar("zip", { url: url(el.vectorial), destino });
        montados.add(nombre + ":vectorial");
      }
      const pdf = `${destino}/pdf/instrucciones-${nombre}.pdf`;
      if (instrucciones && el.instrucciones && !conPdf.has(nombre)) {
        decir(`Descargando las instrucciones de ${el.titulo.toLowerCase()}…`, "trabajando");
        const r = await fetch(url(el.instrucciones));
        if (r.ok) {
          const buf = await r.arrayBuffer();
          await llamar("fichero", { ruta: pdf, datos: buf }, [buf]);
          conPdf.add(nombre);
        }
      } else if (!instrucciones && conPdf.has(nombre)) {
        await llamar("fichero", { ruta: pdf });
        conPdf.delete(nombre);
      }
    }
  }

  async function cortar(ev) {
    ev.preventDefault();
    if (!listo || ocupado) return;
    if (!formulario.reportValidity()) return;
    const pedido = cantidades().map(([n]) => n);
    if (!pedido.length) return decir("Pon al menos un elemento con cantidad mayor que 0.", "error");
    const texto = textoPedido();
    $("#texto").value = texto;
    const vectorial = $("#vectorial").checked, capas = $("#capas").checked;
    const casilla = $("#con-instrucciones");
    ocupado = true;
    actualizarTexto();
    registro.textContent = "";
    const inicio = performance.now();
    try {
      await prepararElementos(pedido, vectorial || capas, !!(casilla && casilla.checked));
      decir("Cortando… (colocando las piezas en los tableros)", "trabajando");
      const r = await llamar("cortar", { pedido: texto, vectorial, capas });
      mostrar(r, (performance.now() - inicio) / 1000);
    } catch (err) {
      $("#resultado").hidden = true;
      // los mensajes de cortar.py hablan de la línea de órdenes
      decir(err.message, "error");
    } finally {
      ocupado = false;
      actualizarTexto();
    }
  }

  function enlaceDescarga(datosArchivo, nombre, tipo, texto, clase = "boton secundario") {
    const u = URL.createObjectURL(new Blob([datosArchivo], { type: tipo }));
    urls.push(u);
    return `<a class="${clase}" href="${u}" download="${nombre}">${texto}</a>`;
  }

  function mostrar(r, segundos) {
    while (urls.length) URL.revokeObjectURL(urls.pop());
    const dec = new TextDecoder();
    const archivos = Object.fromEntries(r.archivos.map((a) => [a.ruta, a.datos]));
    const resumen = archivos["resumen.txt"] ? dec.decode(archivos["resumen.txt"]) : "";
    const avisos = resumen.includes("\nAvisos:\n") ? resumen.split("\nAvisos:\n")[1].trim().split("\n").map((s) => s.trim()) : [];
    const svgs = r.archivos.filter((a) => a.ruta.startsWith("svg/"));
    const vectoriales = r.archivos.filter((a) => a.ruta.startsWith("svg_vectorial/"));
    const porCapas = r.archivos.filter((a) => a.ruta.startsWith("svg_capas/"));
    const pdfs = r.archivos.filter((a) => a.ruta.startsWith("instrucciones/"));
    $("#resumen").textContent = resumen;
    $("#avisos").innerHTML = avisos.length
      ? `<div class="aviso"><b>Avisos</b><ul>${avisos.map((a) => `<li>${a.replace(/</g, "&lt;")}</li>`).join("")}</ul></div>` : "";
    $("#descargas").innerHTML =
      enlaceDescarga(r.zip, `${r.nombre}.zip`, "application/zip", `Descargar todo (${r.nombre}.zip, ${mb(r.zip.byteLength)} MB)`, "boton")
      + pdfs.map((a) => enlaceDescarga(archivos[a.ruta], a.ruta.split("/").pop(), "application/pdf", a.ruta.split("/").pop())).join("")
      + enlaceDescarga(archivos["resumen.txt"] || new Uint8Array(), "resumen.txt", "text/plain", "resumen.txt")
      + enlaceDescarga(new TextEncoder().encode($("#texto").value), `${r.nombre}.txt`, "text/plain", "pedido (.txt)");
    $("#hojas").innerHTML = svgs.map((a) => {
      const nombre = a.ruta.split("/").pop();
      const u = URL.createObjectURL(new Blob([a.datos], { type: "image/svg+xml" }));
      urls.push(u);
      // vista previa: los cortes (0,1 mm) no se verían en pequeño; se engordan y el grabado se aclara
      const vista = URL.createObjectURL(new Blob([dec.decode(a.datos)
        .replace(/(<svg[^>]*>)/, '$1<style>#corte path,#marcado path,#registro *{vector-effect:non-scaling-stroke;' +
          'stroke-width:1.3px}</style>')
        .replace('<g id="grabado"', '<g id="grabado" opacity="0.3"')], { type: "image/svg+xml" }));
      urls.push(vista);
      // las otras versiones del mismo tablero, con su sufijo para no confundirlas al descargarlas
      const otras = [[vectoriales, "vectorial"], [porCapas, "capas"]].map(([lista, sufijo]) => {
        const v = lista.find((x) => x.ruta.endsWith("/" + nombre));
        return v ? " · " + enlaceDescarga(v.datos, nombre.replace(/\.svg$/, `_${sufijo}.svg`), "image/svg+xml", sufijo, "") : "";
      }).join("");
      return `<figure><a href="${u}" target="_blank" rel="noopener"><img src="${vista}" alt="${nombre}"></a>
        <figcaption><b>${nombre}</b> · ${mb(a.datos.byteLength)} MB<br>
        <a href="${u}" download="${nombre}">Descargar SVG</a>${otras}
        </figcaption></figure>`;
    }).join("");
    $("#resultado").hidden = false;
    const tableros = svgs.filter((a) => !a.ruta.includes("_caraB")).length;
    decir(`Hecho en ${segundos.toFixed(0)} s: ${tableros} ${tableros === 1 ? "tablero" : "tableros"}` +
      (avisos.length ? `, ${avisos.length} ${avisos.length === 1 ? "aviso" : "avisos"}` : "") + ".", "listo");
    $("#resultado").scrollIntoView({ behavior: "smooth", block: "start" });
  }

  // --- arranque ------------------------------------------------------------------------------

  async function arrancar() {
    try {
      // sin caché (lo revalida): enlaza los .zip y cortar.js con su versión (?v=…)
      datos = await (await fetch("cortar/datos.json", { cache: "no-cache" })).json();
    } catch (err) {
      return decir("No se pueden leer los datos del cortador (cortar/datos.json). Abre la web desde un " +
        "servidor (p. ej. python3 -m http.server -d out/web), no como fichero.", "error");
    }
    // página vieja de la caché con datos nuevos: se carga otra vez con una dirección nueva
    if (VERSION && datos.cortar_js && VERSION !== datos.cortar_js) {
      const nueva = new URL(location.href);
      if (nueva.searchParams.get("v") !== datos.cortar_js) {
        nueva.searchParams.set("v", datos.cortar_js);
        return location.replace(nueva.href);
      }
      return decir("Hay una versión nueva de esta página: recárgala sin caché (Ctrl+Mayús+R).", "error");
    }
    pintarElementos();
    porDefecto();
    actualizarTexto();
    formulario.addEventListener("input", (e) => {
      if (e.target.id === "texto" || e.target.id === "fichero" || e.target.id === "guardados") return;
      actualizarTexto();
    });
    formulario.addEventListener("submit", cortar);
    $("#tableros").addEventListener("click", (e) => {
      const fila = e.target.closest("[data-grosor]");
      if (e.target.closest("[data-anadir]")) {
        const lista = fila.querySelector("[data-lista]"), ultimo = tablerosDe(fila).pop();
        const nueva = filaTablero({ ancho: ultimo.ancho, alto: ultimo.alto, cantidad: "" });
        lista.appendChild(nueva);
        nueva.querySelector("input").focus();
      } else if (e.target.closest("[data-quitar]")) {
        e.target.closest(".fila-tablero").remove();
      } else {
        return;
      }
      actualizarTexto();
    });
    $("#aplicar").addEventListener("click", () => aplicarTexto($("#texto").value));
    $("#guardados").addEventListener("change", (e) => {
      if (e.target.value) aplicarTexto(datos.pedidos[e.target.value]);
    });
    $("#fichero").addEventListener("change", async (e) => {
      const f = e.target.files[0];
      if (f) aplicarTexto(await f.text());
      e.target.value = "";
    });
    decir(`Cargando Python en el navegador (~12 MB la primera vez; luego queda en la caché)…`, "trabajando");
    const codigo = `(${trabajador.toString()})()`;
    worker = new Worker(URL.createObjectURL(new Blob([codigo], { type: "text/javascript" })));
    worker.onmessage = alRecibir;
    worker.onerror = (e) => decir("Error en el worker: " + e.message, "error");
    try {
      await llamar("iniciar", { pyodide: datos.pyodide, programa: url(datos.programa) });
      listo = true;
      decir("Listo. Elige los elementos y pulsa Cortar.", "listo");
    } catch (err) {
      decir("No se ha podido cargar Python: " + err.message + " (hace falta conexión con cdn.jsdelivr.net).", "error");
    }
    actualizarTexto();
  }

  arrancar();
})();
