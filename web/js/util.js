// Utilidades sin dependencias: crear nodos, hablar con la API y pequeños avisos.

export const $ = (sel, raiz = document) => raiz.querySelector(sel);

/** h("button.boton.boton-suave#id", {type: "button", onclick}, "texto", nodo…) */
export function h(etiqueta, attrs, ...hijos) {
  // etiqueta, y luego #id y .clases en cualquier orden
  const etiq = etiqueta.match(/^[a-z0-9]*/i)[0];
  const el = document.createElement(etiq || "div");
  const clases = [];
  for (const [, tipo, nombre] of etiqueta.slice(etiq.length).matchAll(/([#.])([\w-]+)/g)) {
    if (tipo === "#") el.id = nombre; else clases.push(nombre);
  }
  if (clases.length) el.className = clases.join(" ");
  if (attrs && (typeof attrs !== "object" || attrs instanceof Node || Array.isArray(attrs))) {
    hijos.unshift(attrs);
    attrs = null;
  }
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === undefined || v === null || v === false) continue;
    if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (k === "dataset") Object.assign(el.dataset, v);
    else if (k === "style") for (const [p, val] of Object.entries(v)) el.style.setProperty(p, val);
    else if (k in el && typeof v !== "string") el[k] = v;
    else el.setAttribute(k, v === true ? "" : v);
  }
  for (const hijo of hijos.flat()) {
    if (hijo === null || hijo === undefined || hijo === false) continue;
    el.append(hijo instanceof Node ? hijo : document.createTextNode(String(hijo)));
  }
  return el;
}

export function icono(trazo) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("aria-hidden", "true");
  svg.classList.add("icono");
  svg.innerHTML = trazo;
  return svg;
}
export const ICONOS = {
  papelera: '<path d="M5 7h14M10 11v6M14 11v6M7 7l1 12h8l1-12M9 7V4h6v3"/>',
  nota: '<path d="M6 4h12v11l-5 5H6z"/><path d="M18 15h-5v5M9 9h6M9 12.500h4"/>',
  cita: '<circle cx="12" cy="12" r="8.500"/><path d="M12 7.500V12l3 2"/>',
  hecho: '<path d="m6 12.500 4 4L18 8"/>',
};

export class ErrorApi extends Error {
  constructor(estado, mensaje, campo) { super(mensaje); this.estado = estado; this.campo = campo; }
}

export async function api(metodo, ruta, datos) {
  const opciones = { method: metodo, headers: { "X-Bolita": "1" }, credentials: "same-origin" };
  if (datos !== undefined) {
    opciones.headers["Content-Type"] = "application/json";
    opciones.body = JSON.stringify(datos);
  }
  let r;
  try {
    r = await fetch(ruta, opciones);
  } catch {
    throw new ErrorApi(0, "No hay conexión con el servidor. Comprueba tu red y vuelve a intentarlo.");
  }
  const cuerpo = await r.json().catch(() => ({}));
  if (!r.ok) {
    // un 401 sin campo es que la sesión ha caducado (con campo es una contraseña mal puesta)
    if (r.status === 401 && !cuerpo.campo && ruta !== "/api/entrar")
      document.dispatchEvent(new CustomEvent("bolita:sesion-perdida"));
    throw new ErrorApi(r.status, cuerpo.error || "Algo ha fallado. Vuelve a intentarlo.", cuerpo.campo);
  }
  return cuerpo;
}

/** POST que responde línea a línea (NDJSON): llama a alEvento con cada objeto. */
export async function flujo(ruta, datos, alEvento) {
  const r = await fetch(ruta, {
    method: "POST", credentials: "same-origin",
    headers: { "X-Bolita": "1", "Content-Type": "application/json" }, body: JSON.stringify(datos),
  });
  if (!r.ok) {
    const cuerpo = await r.json().catch(() => ({}));
    throw new ErrorApi(r.status, cuerpo.error || "Algo ha fallado. Vuelve a intentarlo.");
  }
  const lector = r.body.getReader();
  const deco = new TextDecoder();
  let resto = "";
  for (;;) {
    const { value, done } = await lector.read();
    if (done) break;
    resto += deco.decode(value, { stream: true });
    let i;
    while ((i = resto.indexOf("\n")) >= 0) {
      const linea = resto.slice(0, i).trim();
      resto = resto.slice(i + 1);
      if (linea) alEvento(JSON.parse(linea));
    }
  }
  if (resto.trim()) alEvento(JSON.parse(resto));
}

/** Markdown mínimo y seguro: párrafos, saltos, listas con «-» y **negrita**. */
export function md(texto) {
  const frag = document.createDocumentFragment();
  const bloques = texto.replace(/\r/g, "").split(/\n{2,}/);
  for (const bloque of bloques) {
    const lineas = bloque.split("\n");
    if (lineas.every((l) => /^\s*[-*•]\s+/.test(l) || !l.trim())) {
      const ul = h("ul");
      for (const l of lineas) if (l.trim()) ul.append(h("li", null, ...enLinea(l.replace(/^\s*[-*•]\s+/, ""))));
      frag.append(ul);
      continue;
    }
    const p = h("p");
    lineas.forEach((l, n) => {
      if (/^\s*[-*•]\s+/.test(l)) {
        p.append("• ", ...enLinea(l.replace(/^\s*[-*•]\s+/, "")));
      } else p.append(...enLinea(l));
      if (n < lineas.length - 1) p.append(h("br"));
    });
    frag.append(p);
  }
  return frag;
}
function enLinea(texto) {
  return texto.split(/(\*\*[^*]+\*\*)/g).filter(Boolean)
    .map((t) => (t.startsWith("**") && t.endsWith("**") && t.length > 4 ? h("strong", null, t.slice(2, -2)) : t));
}

const DIAS = ["domingo", "lunes", "martes", "miércoles", "jueves", "viernes", "sábado"];
const MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sept", "oct", "nov", "dic"];
export function isoHoy(mas = 0) {
  const d = new Date(); d.setDate(d.getDate() + mas);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}
/** «hoy, 10:00», «jueves 31 dic» */
export function cuandoEs({ fecha, hora }) {
  if (!fecha) return "";
  const f = new Date(fecha + "T12:00");
  const dias = Math.round((f - new Date(isoHoy() + "T12:00")) / 864e5);
  const dia = { "-1": "ayer", 0: "hoy", 1: "mañana" }[dias]
    ?? `${DIAS[f.getDay()]} ${f.getDate()} ${MESES[f.getMonth()]}${f.getFullYear() !== new Date().getFullYear() && dias > 300 ? " " + f.getFullYear() : ""}`;
  return hora ? `${dia}, ${hora}` : dia;
}

let avisoActual = null;
export function aviso(texto, accion) {
  avisoActual?.remove();
  const el = h("div.aviso-flotante", { role: "status" }, h("span", null, texto),
    accion ? h("button", { type: "button", onclick: () => { el.remove(); accion.hacer(); } }, accion.texto) : null);
  document.body.append(el);
  avisoActual = el;
  setTimeout(() => el.remove(), accion ? 7000 : 4000);
}

export function confirmar({ titulo, texto, boton }) {
  const d = $("#modal-confirmar");
  $("#confirmar-titulo").textContent = titulo;
  $("#confirmar-texto").textContent = texto;
  $("#confirmar-si").textContent = boton;
  d.returnValue = "";
  d.showModal();
  return new Promise((ok) => d.addEventListener("close", () => ok(d.returnValue === "si"), { once: true }));
}

export const sinMovimiento = () => matchMedia("(prefers-reduced-motion: reduce)").matches;

/** Muestra los errores de la API en un formulario: en su campo si lo dice, si no en el aviso. */
export function errorEnFormulario(form, err) {
  const caja = form.querySelector(".aviso-form");
  form.querySelectorAll("[aria-invalid]").forEach((e) => e.removeAttribute("aria-invalid"));
  const campo = err.campo && form.elements[err.campo];
  if (campo) { campo.setAttribute("aria-invalid", "true"); campo.focus(); }
  if (caja) { caja.textContent = err.message; caja.hidden = false; }
  else aviso(err.message);
}
export function limpiarFormulario(form) {
  const caja = form.querySelector(".aviso-form");
  if (caja) caja.hidden = true;
  form.querySelectorAll("[aria-invalid]").forEach((e) => e.removeAttribute("aria-invalid"));
}
