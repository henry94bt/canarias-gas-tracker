import { $, cargar, el } from "./dom.js";
import {
  buscar, candidatas, clasificar, cuartiles, enFrase, euros, evaluar, fechaCorta, fechaLarga, islaDe,
  recomendar, tramo, vigencia,
} from "./nucleo.js";
import { ErrorServicio, localizar, ruta as pedirRuta, tabla as pedirTabla } from "./servicios.js";

const L = window.L;
const CANARIAS = [[27.6, -18.2], [29.45, -13.35]];
const EN_TOTEM = ["g95", "diesel", "g98", "glp"];

let datos, vigente, combustible = "g95", isla = "";
const marcadores = new Map();
const puntos = { origen: null, destino: null };

const mapa = L.map("mapa", { zoomControl: true, minZoom: 6 }).fitBounds(CANARIAS);
L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
  maxZoom: 19,
  attribution: '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>. Precios: <a href="https://geoportalgasolineras.es/">Ministerio (MITECO)</a>. Rutas: <a href="https://project-osrm.org/">OSRM</a>',
}).addTo(mapa);

const icono = (clase, ...contenido) =>
  L.divIcon({ className: "", iconSize: [0, 0], html: el("span", { class: `etiqueta ${clase}` }, ...contenido) });

const grupo = L.markerClusterGroup({
  maxClusterRadius: 55, disableClusteringAtZoom: 14, showCoverageOnHover: false,
  iconCreateFunction(c) {
    const p = c.getAllChildMarkers().map((m) => m.precio).filter((x) => x != null);
    const n = c.getChildCount();
    return icono("grupo", p.length ? euros(Math.min(...p)) : "–", el("small", {}, `${n} gasolineras`));
  },
}).addTo(mapa);
const capaRuta = L.layerGroup().addTo(mapa);

// --- Ficha de una gasolinera -------------------------------------------------------------------

function ficha(e) {
  const filas = Object.entries(datos.combustibles)
    .filter(([c]) => e.precios[c] != null || e.revisar?.includes(c))
    .map(([c, nombre]) => {
      if (e.precios[c] == null) {
        return el("tr", {}, el("td", {}, nombre), el("td", {}, "en revisión", el("small", {}, "el dato publicado es anómalo")));
      }
      const antes = e.antes?.[c];
      const dif = antes ? e.precios[c] - antes[0] : 0;
      return el("tr", {}, el("td", {}, nombre), el("td", {}, `${euros(e.precios[c])} €`,
        antes && el("small", {}, `${dif > 0 ? "▲ sube" : "▼ baja"} ${euros(Math.abs(dif))} desde el ${fechaCorta(antes[1])}`)));
    });
  return el("div", { class: "ficha" },
    el("h2", {}, e.nombre),
    el("p", {}, `${e.direccion}, ${e.municipio}`),
    e.horario && el("p", {}, e.horario),
    !e.publica && el("p", {}, "Venta restringida: no abre a todo el público."),
    el("table", {}, el("tbody", {}, filas)),
    el("p", {}, `Precios del ${fechaLarga(datos.fecha)}${vigente ? "" : ", no actuales"}.`),
    el("a", { href: `https://www.google.com/maps/dir/?api=1&destination=${e.lat},${e.lon}`, target: "_blank", rel: "noopener" }, "Cómo llegar"));
}

function abrir(e) {
  if (e.lat == null) return;
  if (isla && e.isla !== isla) elegirIsla("");
  verPestana("lista");
  const m = marcadores.get(e.id);
  grupo.zoomToShowLayer(m, () => m.openPopup());
}

// --- Pintado -----------------------------------------------------------------------------------

function pintar() {
  const delLugar = datos.estaciones.filter((e) => !isla || e.isla === isla);
  const lista = clasificar(delLugar, combustible);
  const q = cuartiles(lista.map((e) => e.precios[combustible]));

  $("totem").replaceChildren(...EN_TOTEM.map((c) => {
    const [primera] = clasificar(delLugar, c);
    return el("li", {}, el("button", {
      class: "fila", type: "button", "aria-pressed": String(c === combustible),
      onclick: () => { combustible = c; pintar(); },
    }, datos.combustibles[c], el("b", {}, primera ? euros(primera.precios[c]) : "–")));
  }));

  $("resumen").textContent = lista.length
    ? `${lista.length} gasolineras con ${enFrase(datos.combustibles[combustible])}. La mitad vende por debajo de ${euros(q.mediana)} €/l.`
    : `Ninguna gasolinera publica precio de ${enFrase(datos.combustibles[combustible])} aquí.`;
  $("baratas").replaceChildren(...lista.slice(0, 10).map((e) => el("li", {},
    el("button", { type: "button", onclick: () => abrir(e) },
      el("span", { class: "nombre" }, e.nombre),
      el("span", { class: "lugar" }, `${e.direccion}, ${e.municipio}`),
      el("span", { class: "precio" }, euros(e.precios[combustible]))))));

  grupo.clearLayers();
  marcadores.clear();
  for (const e of delLugar) {
    if (e.lat == null) continue;
    const precio = e.publica ? e.precios[combustible] : null;
    const m = L.marker([e.lat, e.lon], {
      icon: icono(`t-${tramo(precio, q)}`, precio == null ? "–" : euros(precio)),
      title: e.nombre, alt: `${e.nombre}, ${euros(precio)}`,
    });
    m.precio = precio;
    m.bindPopup(() => ficha(e), { maxWidth: 320 });
    marcadores.set(e.id, m);
  }
  grupo.addLayers([...marcadores.values()]);
}

function elegirIsla(valor) {
  isla = valor;
  $("isla").value = valor;
  pintar();
  const zona = datos.estaciones.filter((e) => e.lat != null && e.isla === isla).map((e) => [e.lat, e.lon]);
  mapa.fitBounds(zona.length ? zona : CANARIAS, { padding: [30, 30] });
}

function verPestana(nombre) {
  for (const n of ["lista", "ruta"]) {
    const activa = n === nombre;
    $(`t-${n}`).setAttribute("aria-selected", String(activa));
    $(`t-${n}`).tabIndex = activa ? 0 : -1;
    $(`h-${n}`).hidden = !activa;
  }
  const enRuta = nombre === "ruta";
  if (enRuta && capaRuta.getLayers().length) { mapa.removeLayer(grupo); mapa.addLayer(capaRuta); }
  else { mapa.addLayer(grupo); if (!enRuta) mapa.removeLayer(capaRuta); }
}

// --- Ruta --------------------------------------------------------------------------------------

function fijar(cual, punto, texto) {
  puntos[cual] = { punto, texto };
  $(cual).value = texto;
}

async function resolver(cual) {
  const texto = $(cual).value.trim();
  if (puntos[cual]?.texto === texto) return puntos[cual].punto;
  const lugar = await localizar(texto);
  if (!lugar) throw new ErrorServicio(`No encuentro «${texto}» en Canarias. Añade el municipio o márcalo en el mapa.`);
  puntos[cual] = { punto: lugar.punto, texto };
  return lugar.punto;
}

const minutos = (m) => (m < 1 ? "menos de 1 min" : `${Math.round(m)} min`);
const km = (v) => (v < 0.1 ? "sin desvío" : `+${euros(v, 1)} km`);
const dinero = (v) => `${euros(v, 2)} €`;

async function calcularRuta() {
  const opciones = {
    litros: Number($("litros").value), consumo: Number($("consumo").value),
    autonomiaKm: $("autonomia").value ? Number($("autonomia").value) : null,
  };
  const elegido = combustible;
  const origen = await resolver("origen"), destino = await resolver("destino");
  const islaO = islaDe(origen, datos.estaciones), islaD = islaDe(destino, datos.estaciones);
  if (!islaO || !islaD) throw new ErrorServicio("Los dos puntos tienen que estar en Canarias.");
  if (islaO !== islaD) {
    throw new ErrorServicio(`Sales de ${islaO} y vas a ${islaD}: entre islas no hay carretera. Calcula por separado el trayecto de cada isla.`);
  }
  const camino = await pedirRuta(origen, destino);
  const { candidatas: lista, sinPrecio, recortadas } = candidatas(datos.estaciones, camino.linea, elegido, { isla: islaO });
  const filas = lista.length
    ? evaluar(lista, await pedirTabla(origen, destino, lista.map((c) => c.estacion)), elegido, opciones)
    : [];
  mostrarRuta({ camino, filas, sinPrecio, recortadas, opciones, elegido, origen, destino });
}

function mostrarRuta({ camino, filas, sinPrecio, recortadas, opciones, elegido, origen, destino }) {
  const nombre = datos.combustibles[elegido];
  const r = recomendar(filas, vigente);

  capaRuta.clearLayers();
  L.polyline(camino.linea, { color: "#06264f", weight: 7, opacity: .9 }).addTo(capaRuta);
  L.polyline(camino.linea, { color: "#ffcc1a", weight: 3 }).addTo(capaRuta);
  for (const [punto, texto] of [[origen, "Salida"], [destino, "Llegada"]]) {
    L.marker(punto, { icon: icono("extremo", texto), interactive: false }).addTo(capaRuta);
  }
  const q = cuartiles(filas.map((f) => f.precio));
  const enMapa = new Map();
  for (const f of [...filas].reverse()) {
    const mejor = r?.mejor === f;
    enMapa.set(f, L.marker([f.estacion.lat, f.estacion.lon], {
      icon: icono(mejor ? "t-mejor" : `t-${tramo(f.precio, q)}`, euros(f.precio)),
      title: f.estacion.nombre, zIndexOffset: mejor ? 1000 : 0,
    }).bindPopup(() => ficha(f.estacion), { maxWidth: 320 }).addTo(capaRuta));
  }
  verPestana("ruta");
  mapa.fitBounds(camino.linea, { padding: [50, 50] });

  const salida = [];
  salida.push(el("p", { class: "nota" }, `Ruta de ${euros(camino.km, 1)} km, unos ${Math.round(camino.minutos)} minutos.`));
  if (r) {
    const m = r.mejor;
    const compensa = r.ahorro >= 0.1;
    salida.push(el("div", { class: "veredicto" },
      el("h2", {}, `Reposta en ${m.estacion.nombre}`),
      el("p", {}, `${m.estacion.direccion}, ${m.estacion.municipio}.`),
      el("p", {}, `${nombre} a ${euros(m.precio)} €/l, ${m.desvioKm < 0.1 ? "sin desviarte" : `con ${euros(m.desvioKm, 1)} km de desvío (${minutos(m.desvioMin)})`}.`),
      el("p", {}, compensa
        ? `Por ${opciones.litros} litros pagas unos ${dinero(r.ahorro)} menos que en ${r.dePaso.estacion.nombre}, la que menos te desvía, ya descontado el combustible del desvío.`
        : "Es también la que menos te desvía, o la diferencia no llega a 10 céntimos: no compensa dar más vuelta.")));
  } else if (filas.length && !vigente) {
    salida.push(el("p", { class: "error" }, `Los precios son del ${fechaLarga(datos.fecha)}. Te enseño las gasolineras, pero no recomiendo ninguna con datos que no son de hoy.`));
  } else if (filas.length) {
    salida.push(el("p", { class: "error" }, "Con esa autonomía, contando un 10 % de reserva, no llegas a ninguna de estas gasolineras."));
  } else {
    salida.push(el("p", { class: "error" }, `No hay gasolineras con precio de ${enFrase(nombre)} a menos de 4 km de la ruta.`));
  }

  if (filas.length) {
    const lista = el("ol", { class: "lista" });
    const orden = el("select", { id: "orden" },
      el("option", { value: "total" }, "lo que pagas en total"),
      el("option", { value: "precio" }, "precio por litro"),
      el("option", { value: "desvioKm" }, "menor desvío"),
      el("option", { value: "hastaKm" }, "orden de paso"));
    const ordenar = () => lista.replaceChildren(...[...filas]
      .sort((a, b) => a[orden.value] - b[orden.value] || a.total - b.total)
      .map((f) => el("li", {}, el("button", {
        type: "button",
        onclick: () => { mapa.setView([f.estacion.lat, f.estacion.lon], 15); enMapa.get(f).openPopup(); },
      },
      el("span", { class: "nombre" }, f.estacion.nombre),
      el("span", { class: "lugar" }, `${f.estacion.municipio}. ${km(f.desvioKm)}, a ${euros(f.hastaKm, 0)} km de la salida${f.alcanzable ? "" : ". Fuera de tu autonomía"}`),
      el("span", { class: "precio" }, euros(f.precio), el("small", {}, `${dinero(f.total)} total`))))));
    orden.addEventListener("change", ordenar);
    ordenar();
    salida.push(el("div", { class: "orden" }, el("label", { for: "orden" }, "Ordenar por"), orden), lista);
  }
  const notas = [`Precios de ${enFrase(nombre)} del ${fechaLarga(datos.fecha)}.`];
  if (sinPrecio) notas.push(`Otras ${sinPrecio} cerca de la ruta no publican precio de ${enFrase(nombre)}.`);
  if (recortadas) notas.push(`Había ${recortadas} más: se comparan las 40 más baratas o más cercanas.`);
  notas.push("El total suma los litros y el combustible del desvío. Es una estimación: no incluye tráfico ni descuentos de fidelización.");
  salida.push(el("p", { class: "nota" }, notas.join(" ")));
  $("resultado").replaceChildren(...salida);
  $("resultado").scrollIntoView({ block: "start" });
}

// --- Arranque ----------------------------------------------------------------------------------

function conectar() {
  $("isla").append(...datos.islas.map((i) => el("option", { value: i }, i)));
  $("isla").addEventListener("change", (ev) => { elegirIsla(ev.target.value); verPestana("lista"); });

  for (const n of ["lista", "ruta"]) {
    $(`t-${n}`).addEventListener("click", () => verPestana(n));
    $(`t-${n}`).addEventListener("keydown", (ev) => {
      if (ev.key !== "ArrowLeft" && ev.key !== "ArrowRight") return;
      const otra = n === "lista" ? "ruta" : "lista";
      verPestana(otra);
      $(`t-${otra}`).focus();
    });
  }

  $("buscar").addEventListener("input", (ev) => {
    const r = buscar(datos.estaciones, ev.target.value);
    $("hallazgos").hidden = !ev.target.value.trim();
    $("hallazgos").replaceChildren(...(r.length
      ? r.map((e) => el("li", {}, el("button", {
        type: "button", onclick: () => { $("hallazgos").hidden = true; abrir(e); },
      }, e.nombre, el("span", {}, `${e.direccion}, ${e.municipio}`))))
      : [el("li", {}, el("button", { type: "button", disabled: true }, "Ninguna coincide. Prueba con el municipio."))]));
  });
  mapa.on("click", () => { $("hallazgos").hidden = true; });

  // Solo hay un marcado pendiente: empezar otro cancela el anterior y repetir el botón lo anula.
  let pendiente = null;
  const cancelar = () => {
    if (!pendiente) return;
    pendiente.boton.textContent = pendiente.texto;
    mapa.getContainer().style.cursor = "";
    pendiente = null;
  };
  mapa.on("click", ({ latlng: p }) => {
    if (!pendiente) return;
    const cual = pendiente.boton.dataset.marcar;
    cancelar();
    fijar(cual, [p.lat, p.lng], `${p.lat.toFixed(4)}, ${p.lng.toFixed(4)}`);
  });
  for (const b of document.querySelectorAll("[data-marcar]")) {
    b.addEventListener("click", () => {
      const repetido = pendiente?.boton === b;
      cancelar();
      if (repetido) return;
      pendiente = { boton: b, texto: b.textContent };
      b.textContent = "Pulsa el punto en el mapa";
      mapa.getContainer().style.cursor = "crosshair";
      mapa.getContainer().scrollIntoView({ block: "nearest" });
    });
  }
  $("aqui").addEventListener("click", () => {
    if (!navigator.geolocation) return error("Este navegador no da la ubicación. Escribe la dirección.");
    navigator.geolocation.getCurrentPosition(
      ({ coords: c }) => fijar("origen", [c.latitude, c.longitude], "Mi ubicación"),
      () => error("No tengo permiso para ver tu ubicación. Escribe la dirección."));
  });

  $("ruta").addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const boton = $("calcular");
    boton.disabled = true;
    boton.textContent = "Buscando…";
    try {
      await calcularRuta();
    } catch (e) {
      if (!(e instanceof ErrorServicio)) console.error(e);
      error(e instanceof ErrorServicio ? e.message : "No se pudo calcular la ruta. Recarga la página y repite.");
    } finally {
      boton.disabled = false;
      boton.textContent = "Buscar gasolineras en la ruta";
    }
  });
}

const error = (texto) => $("resultado").replaceChildren(el("p", { class: "error" }, texto));

const leyenda = L.control({ position: "bottomright" });
leyenda.onAdd = () => el("div", { class: "leyenda" },
  el("div", {}, el("i", { class: "t-barata" }), "El 25 % más barato"),
  el("div", {}, el("i", { class: "t-media", style: "outline:1px solid #93a3b8" }), "Precio intermedio"),
  el("div", {}, el("i", { class: "t-cara" }), "El 25 % más caro"),
  el("div", {}, el("i", { class: "grupo" }), "Grupo, con su precio más bajo"));
leyenda.addTo(mapa);

try {
  datos = await cargar("datos/web/precios.json");
  ({ vigente } = vigencia(datos));
  $("fecha").textContent = `Precios del ${fechaLarga(datos.fecha)}`;
  if (!vigente) {
    $("aviso").hidden = false;
    $("aviso").textContent = `Estos precios son del ${fechaLarga(datos.fecha)}, no de hoy. La fuente oficial no ha dado datos más recientes.`;
  }
  conectar();
  pintar();
} catch (e) {
  console.error(e);
  $("aviso").hidden = false;
  $("aviso").textContent = "No se pudieron cargar los precios. Recarga la página dentro de unos minutos.";
}
