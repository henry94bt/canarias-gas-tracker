// Cálculos de la web, sin DOM ni red: por eso se pueden probar desde pytest con Node.

const RADIO_KM = 6371;
const rad = (g) => (g * Math.PI) / 180;

export const euros = (v, decimales = 3) =>
  v == null ? "sin dato" : v.toFixed(decimales).replace(".", ",");

/** «Diésel» -> «diésel», para usarlo dentro de una frase. Las siglas se quedan igual. */
export const enFrase = (nombre) =>
  nombre === nombre.toUpperCase() ? nombre : nombre[0].toLowerCase() + nombre.slice(1);

export function fechaLarga(iso) {
  const [a, m, d] = iso.split("-").map(Number);
  const meses = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
    "septiembre", "octubre", "noviembre", "diciembre"];
  return `${d} de ${meses[m - 1]} de ${a}`;
}

export function fechaCorta(iso) {
  const [, m, d] = iso.split("-").map(Number);
  const meses = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"];
  return `${d} ${meses[m - 1]}`;
}

/** ¿Se pueden presentar estos precios como actuales? */
export function vigencia(datos, ahora = new Date()) {
  const horas = (ahora - new Date(datos.fuente_actualizada ?? `${datos.fecha}T00:00:00Z`)) / 36e5;
  return { horas, vigente: Number.isFinite(horas) && horas <= datos.horas_vigencia };
}

export function cuartiles(valores) {
  const v = [...valores].sort((a, b) => a - b);
  if (!v.length) return null;
  const q = (p) => {
    const i = (v.length - 1) * p;
    const abajo = Math.floor(i);
    return v[abajo] + (v[Math.ceil(i)] - v[abajo]) * (i - abajo);
  };
  return { bajo: q(0.25), mediana: q(0.5), alto: q(0.75) };
}

export const tramo = (precio, q) =>
  precio == null || !q ? "sin" : precio <= q.bajo ? "barata" : precio >= q.alto ? "cara" : "media";

/** Estaciones con precio, de más barata a más cara. */
export function clasificar(estaciones, combustible, isla = "") {
  return estaciones
    .filter((e) => e.publica && e.precios[combustible] != null && (!isla || e.isla === isla))
    .sort((a, b) => a.precios[combustible] - b.precios[combustible] ||
      a.nombre.localeCompare(b.nombre, "es"));
}

const plano = (t) => t.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();

export function buscar(estaciones, texto, maximo = 8) {
  const palabras = plano(texto).split(/\s+/).filter(Boolean);
  if (!palabras.length) return [];
  return estaciones
    .filter((e) => {
      const todo = plano(`${e.nombre} ${e.localidad} ${e.municipio} ${e.direccion} ${e.isla ?? ""}`);
      return palabras.every((p) => todo.includes(p));
    })
    .slice(0, maximo);
}

// --- Geometría ---------------------------------------------------------------------------------

export function distanciaKm([lat1, lon1], [lat2, lon2]) {
  const a = Math.sin(rad(lat2 - lat1) / 2) ** 2 +
    Math.cos(rad(lat1)) * Math.cos(rad(lat2)) * Math.sin(rad(lon2 - lon1) / 2) ** 2;
  return 2 * RADIO_KM * Math.asin(Math.sqrt(a));
}

/** Distancia de un punto a una línea de [lat, lon], tramo a tramo. */
export function distanciaALineaKm(punto, linea) {
  if (linea.length === 1) return distanciaKm(punto, linea[0]);
  const kx = Math.cos(rad(punto[0])) * rad(1) * RADIO_KM;
  const ky = rad(1) * RADIO_KM;
  let minima = Infinity;
  for (let i = 1; i < linea.length; i++) {
    const ax = (linea[i - 1][1] - punto[1]) * kx, ay = (linea[i - 1][0] - punto[0]) * ky;
    const bx = (linea[i][1] - punto[1]) * kx, by = (linea[i][0] - punto[0]) * ky;
    const dx = bx - ax, dy = by - ay;
    const largo = dx * dx + dy * dy;
    const t = largo ? Math.max(0, Math.min(1, -(ax * dx + ay * dy) / largo)) : 0;
    minima = Math.min(minima, Math.hypot(ax + t * dx, ay + t * dy));
  }
  return minima;
}

/** Isla de un punto: la de su gasolinera más cercana, si está a menos de 25 km. */
export function islaDe(punto, estaciones) {
  let mejor = null, minima = 25;
  for (const e of estaciones) {
    if (e.lat == null || !e.isla) continue;
    const d = distanciaKm(punto, [e.lat, e.lon]);
    if (d < minima) { minima = d; mejor = e.isla; }
  }
  return mejor;
}

// --- ¿Dónde reposto en mi ruta? ----------------------------------------------------------------

/**
 * Gasolineras cerca del recorrido. `sinPrecio` cuenta las que están cerca pero no publican ese
 * combustible: se enseña, no se esconde.
 */
export function candidatas(estaciones, linea, combustible, { radioKm = 4, isla = null, maximo = 40 } = {}) {
  const cerca = estaciones
    .filter((e) => e.publica && e.lat != null && (!isla || e.isla === isla))
    .map((e) => ({ estacion: e, separacion: distanciaALineaKm([e.lat, e.lon], linea) }))
    .filter((c) => c.separacion <= radioKm);
  const con = cerca.filter((c) => c.estacion.precios[combustible] != null);
  const sinPrecio = cerca.length - con.length;
  if (con.length <= maximo) return { candidatas: con, sinPrecio, recortadas: 0 };
  // Si hay demasiadas, entran las más baratas y las más pegadas a la ruta.
  const baratas = [...con].sort((a, b) =>
    a.estacion.precios[combustible] - b.estacion.precios[combustible]);
  const pegadas = [...con].sort((a, b) => a.separacion - b.separacion);
  const elegidas = new Set();
  for (let i = 0; elegidas.size < maximo; i++) {
    elegidas.add(baratas[i]);
    if (elegidas.size < maximo) elegidas.add(pegadas[i]);
  }
  return { candidatas: [...elegidas], sinPrecio, recortadas: con.length - maximo };
}

/**
 * Coste real de repostar en cada candidata: los litros más el combustible del desvío.
 *
 * `tabla` viene de OSRM con los puntos en este orden: origen, destino, candidatas...
 * (distancias en metros y duraciones en segundos).
 */
export function evaluar(lista, tabla, combustible, { litros, consumo, autonomiaKm = null }) {
  const d = tabla.distances, t = tabla.durations;
  const directa = d[0][1], directaT = t[0][1];
  if (directa == null) return [];
  const filas = [];
  lista.forEach(({ estacion }, i) => {
    const ida = d[0][i + 2], vuelta = d[i + 2][1];
    if (ida == null || vuelta == null) return; // sin acceso por carretera: no se inventa
    const precio = estacion.precios[combustible];
    const desvioKm = Math.max(0, (ida + vuelta - directa) / 1000);
    const costeDesvio = (desvioKm * consumo / 100) * precio;
    filas.push({
      estacion, precio, desvioKm,
      desvioMin: Math.max(0, (t[0][i + 2] + t[i + 2][1] - directaT) / 60),
      hastaKm: ida / 1000,
      costeDesvio,
      total: litros * precio + costeDesvio,
      alcanzable: autonomiaKm == null || ida / 1000 <= autonomiaKm * 0.9,
    });
  });
  return filas.sort((a, b) => a.total - b.total || a.desvioKm - b.desvioKm);
}

/**
 * Elige la recomendación y la compara con la que menos desvía. Devuelve null si no hay base
 * para recomendar: precios que no son de hoy o ninguna estación al alcance.
 */
export function recomendar(filas, vigente) {
  const posibles = filas.filter((f) => f.alcanzable);
  if (!vigente || !posibles.length) return null;
  const mejor = posibles[0];
  const dePaso = [...posibles].sort((a, b) => a.desvioKm - b.desvioKm || a.precio - b.precio)[0];
  return { mejor, dePaso, ahorro: dePaso.total - mejor.total };
}

// --- Canarias y península ----------------------------------------------------------------------

/** Une las dos series en los días en que hay datos de ambas. `dias` = 0 es todo. */
export function emparejar({ canarias, peninsula }, dias = 0) {
  const p = new Map(peninsula.map(([f, m]) => [f, m]));
  const pares = canarias.filter(([f]) => p.has(f)).map(([fecha, c]) => {
    const dif = c - p.get(fecha);
    return { fecha, canarias: c, peninsula: p.get(fecha), dif, pct: (dif / p.get(fecha)) * 100 };
  });
  if (!dias || !pares.length) return pares;
  const limite = new Date(pares.at(-1).fecha).getTime() - dias * 864e5;
  return pares.filter((x) => new Date(x.fecha).getTime() >= limite);
}

export function porMeses(pares) {
  const meses = new Map();
  for (const x of pares) {
    const mes = x.fecha.slice(0, 7);
    if (!meses.has(mes)) meses.set(mes, []);
    meses.get(mes).push(x);
  }
  const media = (v) => v.reduce((a, b) => a + b, 0) / v.length;
  return [...meses].map(([mes, v]) => {
    const canarias = media(v.map((x) => x.canarias)), peninsula = media(v.map((x) => x.peninsula));
    const dif = canarias - peninsula;
    return { mes, canarias, peninsula, dif, pct: (dif / peninsula) * 100, dias: v.length };
  });
}

/** Impuestos y precio sin impuestos de un litro. El indirecto va incluido en el precio. */
export function desglosar(precio, { especial, indirecto }) {
  const cuota = precio - precio / (1 + indirecto);
  return { especial, indirecto: cuota, impuestos: especial + cuota, sin: precio - especial - cuota };
}
