import { $, cargar, el } from "./dom.js";
import { desglosar, emparejar, enFrase, euros, fechaCorta, fechaLarga, porMeses } from "./nucleo.js";

const MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
  "septiembre", "octubre", "noviembre", "diciembre"];
// Cambios fiscales que caen dentro del periodo con datos.
const HITOS = [["2026-07-01", "Fin del IVA al 10 %"], ["2026-10-01", "Nueva rebaja estatal"]];
const SERIES = [["canarias", "Canarias"], ["peninsula", "Península"]];

const signo = (v, d = 3) => `${v > 0 ? "+" : v < 0 ? "−" : ""}${euros(Math.abs(v), d)}`;
const svg = (t, atributos = {}, ...hijos) => {
  const e = document.createElementNS("http://www.w3.org/2000/svg", t);
  for (const [k, v] of Object.entries(atributos)) e.setAttribute(k, v);
  e.append(...hijos);
  return e;
};

let datos, fiscal;

function pintar() {
  const c = $("combustible").value;
  const todos = emparejar(datos.medias[c]);
  const pares = emparejar(datos.medias[c], Number($("periodo").value));
  const u = pares.at(-1);
  const casilla = (titulo, valor, nota) => el("div", {}, el("dt", {}, titulo), el("dd", {}, valor, el("small", {}, nota)));
  $("marcador").replaceChildren(
    casilla("Canarias", euros(u.canarias), "euros por litro"),
    casilla("Península", euros(u.peninsula), "euros por litro"),
    casilla("Diferencia", signo(u.dif), `euros por litro: Canarias, un ${euros(Math.abs(u.pct), 1)} % ${u.dif < 0 ? "más barata" : "más cara"}`));
  $("fecha").textContent = `${datos.combustibles[c]}. Precio medio del ${fechaLarga(u.fecha)}.`;
  grafico(pares, enFrase(datos.combustibles[c]));

  $("meses").replaceChildren(...porMeses(pares).reverse().map((m) => {
    const [a, n] = m.mes.split("-");
    return el("tr", {}, el("td", {}, `${MESES[n - 1]} de ${a}`), el("td", { class: "n" }, euros(m.canarias)),
      el("td", { class: "n" }, euros(m.peninsula)), el("td", { class: "n" }, signo(m.dif)),
      el("td", { class: "n" }, signo(m.pct, 1)), el("td", { class: "n" }, m.dias));
  }));
  $("islas").replaceChildren(...[...(datos.por_isla[c] ?? [])].sort((a, b) => a[1] - b[1]).map(([isla, media, minimo, n]) =>
    el("tr", {}, el("td", {}, isla), el("td", { class: "n" }, euros(media)), el("td", { class: "n" }, euros(minimo)), el("td", { class: "n" }, n))));
  $("fecha-islas").textContent = `${datos.combustibles[c]}, ${fechaLarga(datos.fecha_islas)}.`;
  ejemplo(todos.at(-1), c);
}

function grafico(pares, nombre) {
  // Se dibuja al ancho real para que el texto no encoja en el móvil.
  const W = Math.max(300, Math.round($("grafico").clientWidth) || 920), estrecho = W < 600, H = estrecho ? 296 : 340, m = { a: estrecho ? 42 : 26, d: 84, b: 30, i: 48 };
  const t = (f) => new Date(f).getTime();
  const x0 = t(pares[0].fecha), x1 = Math.max(t(pares.at(-1).fecha), x0 + 864e5);
  const valores = pares.flatMap((p) => [p.canarias, p.peninsula]);
  const paso = Math.max(...valores) - Math.min(...valores) > 0.25 ? 0.1 : 0.05;
  const y0 = Math.floor(Math.min(...valores) / paso) * paso, y1 = Math.ceil(Math.max(...valores) / paso) * paso;
  const X = (f) => m.i + ((t(f) - x0) / (x1 - x0)) * (W - m.i - m.d);
  const Y = (v) => H - m.b - ((v - y0) / (y1 - y0)) * (H - m.a - m.b);

  const s = svg("svg", { viewBox: `0 0 ${W} ${H}`, class: "grafico", role: "img", tabindex: "0",
    "aria-label": `Evolución del precio medio de ${nombre} en Canarias y en la península. Los datos están en la tabla por meses.` });
  for (let v = y0; v <= y1 + 1e-9; v += paso) {
    s.append(svg("line", { x1: m.i, x2: W - m.d, y1: Y(v), y2: Y(v), stroke: "#d5deea" }),
      svg("text", { x: m.i - 8, y: Y(v) + 4, "text-anchor": "end" }, euros(v, 2)));
  }
  const marcas = Math.min(Math.max(2, Math.floor((W - 130) / 110)), 6, pares.length);
  const vistas = new Set();
  for (let i = 0; i < marcas; i++) {
    const p = pares[Math.round((i * (pares.length - 1)) / Math.max(1, marcas - 1))];
    if (vistas.has(p.fecha)) continue;
    vistas.add(p.fecha);
    s.append(svg("text", { x: X(p.fecha), y: H - 8, "text-anchor": "middle" }, fechaCorta(p.fecha)));
  }
  for (const [i, [f, texto]] of HITOS.entries()) {
    if (t(f) <= x0 || t(f) >= x1) continue;
    const alto = estrecho && i % 2 === 0 ? 16 : 0; // a distinta altura para que no se pisen
    s.append(svg("line", { x1: X(f), x2: X(f), y1: m.a - 8 - alto, y2: H - m.b, stroke: "#51617a", "stroke-width": 1.5, "stroke-dasharray": "6 4" }),
      svg("text", { x: X(f) + 6, y: m.a - 4 - alto }, texto));
  }
  for (const [clave, titulo] of SERIES) {
    const color = `var(--serie-${clave})`;
    // Si faltan más de 10 días, la línea se corta: no se dibuja lo que no se sabe.
    let d = "", antes = null;
    for (const p of pares) {
      d += `${antes && t(p.fecha) - antes <= 10 * 864e5 ? "L" : "M"}${X(p.fecha).toFixed(1)},${Y(p[clave]).toFixed(1)}`;
      antes = t(p.fecha);
    }
    s.append(svg("path", { d, fill: "none", stroke: color, "stroke-width": 2, "stroke-linejoin": "round", "stroke-linecap": "round" }));
    const fin = pares.at(-1);
    s.append(svg("circle", { cx: X(fin.fecha), cy: Y(fin[clave]), r: 5, fill: color, stroke: "#fff", "stroke-width": 2 }));
    const otra = fin[clave === "canarias" ? "peninsula" : "canarias"];
    const separa = Math.abs(Y(fin[clave]) - Y(otra)) < 18 ? (fin[clave] >= otra ? -7 : 9) : 0;
    s.append(svg("text", { x: X(fin.fecha) + 10, y: Y(fin[clave]) + 4 + separa, style: "fill:var(--tinta)" }, titulo));
  }

  const cruz = svg("line", { y1: m.a, y2: H - m.b, stroke: "#10233f", visibility: "hidden" });
  const puntos = SERIES.map(([clave]) => svg("circle", { r: 5, fill: `var(--serie-${clave})`, stroke: "#fff", "stroke-width": 2, visibility: "hidden" }));
  s.append(cruz, ...puntos);
  const globo = $("globo");
  let actual = pares.length - 1;
  const ver = (i) => {
    actual = Math.max(0, Math.min(pares.length - 1, i));
    const p = pares[actual], x = X(p.fecha);
    cruz.setAttribute("x1", x); cruz.setAttribute("x2", x); cruz.setAttribute("visibility", "visible");
    puntos.forEach((c, k) => {
      c.setAttribute("cx", x); c.setAttribute("cy", Y(p[SERIES[k][0]])); c.setAttribute("visibility", "visible");
    });
    globo.replaceChildren(el("div", {}, fechaLarga(p.fecha)),
      ...SERIES.map(([clave, titulo]) => el("div", {}, el("i", { style: `background:var(--serie-${clave})` }), el("b", {}, euros(p[clave])), ` ${titulo}`)),
      el("div", {}, el("b", {}, signo(p.dif)), ` diferencia (${signo(p.pct, 1)} %)`));
    globo.hidden = false;
    const caja = s.getBoundingClientRect(), marco = s.closest("figure").getBoundingClientRect();
    const px = caja.left - marco.left + (x / W) * caja.width;
    globo.style.left = `${px + 14 + globo.offsetWidth > marco.width ? Math.max(4, px - 14 - globo.offsetWidth) : px + 14}px`;
    globo.style.top = `${caja.top - marco.top + 24}px`;
  };
  const quitar = () => { globo.hidden = true; for (const e of [cruz, ...puntos]) e.setAttribute("visibility", "hidden"); };
  s.addEventListener("pointermove", (ev) => {
    const caja = s.getBoundingClientRect();
    const x = ((ev.clientX - caja.left) / caja.width) * W;
    let mejor = 0;
    pares.forEach((p, i) => { if (Math.abs(X(p.fecha) - x) < Math.abs(X(pares[mejor].fecha) - x)) mejor = i; });
    ver(mejor);
  });
  s.addEventListener("pointerleave", quitar);
  s.addEventListener("focus", () => ver(actual));
  s.addEventListener("blur", quitar);
  s.addEventListener("keydown", (ev) => {
    if (ev.key === "ArrowLeft") ver(actual - 1);
    else if (ev.key === "ArrowRight") ver(actual + 1);
    else return;
    ev.preventDefault();
  });
  $("grafico").replaceChildren(s);
  $("pie-grafico").textContent = `Precio medio de ${nombre}, en euros por litro. El eje no empieza en cero. Hasta diciembre hay un dato de la península por semana; desde el 22 de diciembre de 2026, uno al día.`;
}

/** Desglose fiscal de un litro, solo si hay tipos revisados para esa fecha. */
function ejemplo(u, combustible) {
  const p = fiscal.periodos.find((x) => x.combustible === combustible && u.fecha >= x.desde && u.fecha <= x.hasta);
  if (!p) {
    $("ejemplo").replaceChildren(el("p", { class: "nota" }, `No hay desglose de ${enFrase(datos.combustibles[combustible])} para el ${fechaLarga(u.fecha)}: falta confirmar en la norma qué tipo se aplicó ese día.`));
    return;
  }
  const c = desglosar(u.canarias, p.canarias), n = desglosar(u.peninsula, p.peninsula);
  const fila = (t, a, b) => el("tr", {}, el("td", {}, t), el("td", { class: "n" }, euros(a)), el("td", { class: "n" }, euros(b)), el("td", { class: "n" }, signo(a - b)));
  $("ejemplo").replaceChildren(
    el("p", {}, `Un litro de ${enFrase(datos.combustibles[combustible])} al precio medio del ${fechaLarga(u.fecha)}:`),
    el("div", { class: "tabla" }, el("table", {},
      el("thead", {}, el("tr", {}, el("th", {}, "Euros por litro"), el("th", { class: "n" }, "Canarias"), el("th", { class: "n" }, "Península"), el("th", { class: "n" }, "Diferencia"))),
      el("tbody", {}, fila("Impuesto especial", c.especial, n.especial), fila("IGIC o IVA", c.indirecto, n.indirecto),
        fila("Precio sin impuestos", c.sin, n.sin), fila("Precio final", u.canarias, u.peninsula)))),
    el("p", {}, c.sin > n.sin
      ? `En Canarias se pagan ${euros((n.impuestos - c.impuestos) * 100, 1)} céntimos menos de impuestos por litro, pero el surtidor solo es ${euros((u.peninsula - u.canarias) * 100, 1)} céntimos más barato. Antes de impuestos, el litro sale ${euros((c.sin - n.sin) * 100, 1)} céntimos más caro.`
      : "Antes de impuestos, el litro no sale más caro en Canarias."),
    el("p", { class: "nota" }, `Cálculo propio con los tipos vigentes: ${p.norma}. El IVA se extrae del precio final.`));
}

try {
  [datos, fiscal] = await Promise.all([cargar("datos/web/comparativa.json"), cargar("web/fiscal.json")]);
  $("combustible").append(...Object.entries(datos.combustibles).map(([c, n]) => el("option", { value: c }, n)));
  $("combustible").value = "diesel" in datos.combustibles ? "diesel" : Object.keys(datos.combustibles)[0];
  for (const id of ["periodo", "combustible"]) $(id).addEventListener("change", pintar);
  pintar();
  let ancho = innerWidth;
  addEventListener("resize", () => {
    if (innerWidth === ancho) return; // en el móvil, la barra del navegador solo cambia el alto
    ancho = innerWidth;
    pintar();
  });
} catch (e) {
  console.error(e);
  $("error").hidden = false;
  $("error").textContent = "No se pudieron cargar los datos. Recarga la página dentro de unos minutos.";
}
