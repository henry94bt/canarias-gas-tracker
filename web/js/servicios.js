// Servicios externos: OSRM (rutas) y Nominatim (direcciones), los dos sobre OpenStreetMap.
// Sus condiciones piden, como mucho, una petición por segundo, nada de autocompletar y uso
// moderado. Aquí solo se llaman cuando alguien pulsa el botón, y las direcciones se recuerdan.

const OSRM = "https://router.project-osrm.org";
const NOMINATIM = "https://nominatim.openstreetmap.org/search";
const CANARIAS = "-18.3,29.5,-13.3,27.5";

export class ErrorServicio extends Error {}

const turnos = {};
async function pedir(servicio, url) {
  const espera = Math.max(0, (turnos[servicio] ?? 0) - Date.now());
  turnos[servicio] = Date.now() + espera + 1100;
  if (espera) await new Promise((r) => setTimeout(r, espera));
  let r;
  try {
    r = await fetch(url, { signal: AbortSignal.timeout(15000) });
  } catch {
    throw new ErrorServicio(`El servicio de ${servicio} no responde. Prueba dentro de un rato.`);
  }
  if (r.status === 429) {
    throw new ErrorServicio(`El servicio de ${servicio} está saturado. Espera un minuto y repite.`);
  }
  if (!r.ok) throw new ErrorServicio(`El servicio de ${servicio} dio un error (${r.status}).`);
  return r.json();
}

const recordadas = new Map();
/** Primera coincidencia de una dirección dentro de Canarias, o null. */
export async function localizar(texto) {
  const clave = texto.trim().toLowerCase();
  if (recordadas.has(clave)) return recordadas.get(clave);
  const q = new URLSearchParams({
    q: texto, format: "jsonv2", limit: "1", countrycodes: "es", viewbox: CANARIAS, bounded: "1",
    "accept-language": "es",
  });
  const [r] = await pedir("direcciones", `${NOMINATIM}?${q}`);
  const lugar = r
    ? { punto: [Number(r.lat), Number(r.lon)], nombre: r.display_name.split(",").slice(0, 2).join(",") }
    : null;
  recordadas.set(clave, lugar);
  return lugar;
}

const coordenadas = (puntos) => puntos.map(([lat, lon]) => `${lon.toFixed(6)},${lat.toFixed(6)}`).join(";");

export async function ruta(origen, destino) {
  const r = await pedir("rutas",
    `${OSRM}/route/v1/driving/${coordenadas([origen, destino])}?overview=full&geometries=geojson`);
  if (r.code !== "Ok" || !r.routes?.length) throw new ErrorServicio("No hay ruta por carretera entre esos puntos.");
  const { geometry, distance, duration } = r.routes[0];
  return {
    linea: geometry.coordinates.map(([lon, lat]) => [lat, lon]),
    km: distance / 1000, minutos: duration / 60,
  };
}

/** Distancias y tiempos entre origen, destino y todas las candidatas, en una sola petición. */
export async function tabla(origen, destino, estaciones) {
  const puntos = [origen, destino, ...estaciones.map((e) => [e.lat, e.lon])];
  const r = await pedir("rutas",
    `${OSRM}/table/v1/driving/${coordenadas(puntos)}?annotations=distance,duration`);
  if (r.code !== "Ok") throw new ErrorServicio("No se pudieron calcular los desvíos.");
  return r;
}
