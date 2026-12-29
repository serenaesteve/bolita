// «Tu día»: las tareas, las citas y las notas.
import { $, h, icono, ICONOS, api, aviso, cuandoEs, isoHoy, errorEnFormulario, limpiarFormulario } from "./util.js";

let cosas = [];
const oyentes = new Set();
export const alCambiar = (f) => oyentes.add(f);
const avisar = () => { pintar(); oyentes.forEach((f) => f(cosas)); };
export const lista = () => cosas;

export async function cargar() { cosas = (await api("GET", "/api/cosas")).cosas; avisar(); }
export function vaciar() { cosas = []; avisar(); }
export function poner(cosa) {
  const i = cosas.findIndex((c) => c.id === cosa.id);
  if (i < 0) cosas.push(cosa); else cosas[i] = cosa;
  avisar();
}
export function sacar(id) { cosas = cosas.filter((c) => c.id !== id); avisar(); }

export async function cambiar(cosa, cambio) {
  try { poner(await api("PUT", `/api/cosas/${cosa.id}`, cambio)); return true; }
  catch (e) { aviso(e.message); return false; }
}
export async function borrar(cosa) {
  try {
    await api("DELETE", `/api/cosas/${cosa.id}`, {});
    sacar(cosa.id);
    const { id, ...antes } = cosa;
    aviso(`Borrado: ${cosa.texto.slice(0, 40)}`, { texto: "Deshacer", hacer: async () => poner(await api("POST", "/api/cosas", antes)) });
  } catch (e) { aviso(e.message); }
}

/** Una cosa en una línea: sirve en el panel y en la conversación. */
export function fila(cosa) {
  const marca = cosa.tipo === "tarea"
    ? h("button.marca-hecha", { type: "button", role: "checkbox", "aria-checked": String(cosa.hecha), "aria-label": `Hecha: ${cosa.texto}`,
      onclick: () => { const c = cosas.find((x) => x.id === cosa.id) || cosa; cambiar(c, { hecha: !c.hecha }); } }, icono(ICONOS.hecho))
    : h("span.marca-tipo", { "aria-hidden": "true" }, icono(ICONOS[cosa.tipo]));
  const tarde = cosa.tipo === "tarea" && !cosa.hecha && cosa.fecha && cosa.fecha < isoHoy();
  return h(`div.cosa${cosa.hecha ? ".hecha" : ""}${tarde ? ".tarde" : ""}`, { dataset: { cosa: cosa.id } }, marca,
    h("button.cosa-texto", { type: "button", title: "Cambiar", onclick: () => editar(cosas.find((x) => x.id === cosa.id) || cosa) },
      h("span", null, cosa.texto), cosa.fecha ? h("small", null, cuandoEs(cosa)) : null));
}

function pintar() {
  const hoy = isoHoy(), manana = isoHoy(1), semana = isoHoy(7);
  const grupos = [
    ["Se quedó atrás", (c) => c.fecha && c.fecha < hoy], ["Hoy", (c) => c.fecha === hoy], ["Mañana", (c) => c.fecha === manana],
    ["Los próximos días", (c) => c.fecha && c.fecha <= semana], ["Más adelante", (c) => c.fecha], ["Cuando puedas", (c) => c.tipo !== "nota"], ["Notas", () => true]];
  const orden = [...cosas].sort((a, b) => (a.fecha || "9").localeCompare(b.fecha || "9") || (a.hora || "99").localeCompare(b.hora || "99") || a.id - b.id);
  let quedan = orden.filter((c) => !c.hecha && !(c.tipo === "cita" && c.fecha < hoy));
  const caja = $("#dia-cuerpo");
  caja.replaceChildren();
  for (const [titulo, entra] of grupos) {
    const suyas = quedan.filter(entra);
    quedan = quedan.filter((c) => !suyas.includes(c));
    if (suyas.length) caja.append(h("section.grupo", null, h("h3", null, titulo), ...suyas.map(fila)));
  }
  const pasadas = orden.filter((c) => c.hecha || (c.tipo === "cita" && c.fecha < hoy)).sort((a, b) => b.id - a.id);
  if (pasadas.length) caja.append(h("details.grupo", null, h("summary", null, `Ya pasó (${pasadas.length})`), ...pasadas.slice(0, 60).map(fila)));
  if (!caja.children.length) caja.append(h("p.vacio", null, "Aún no hay nada apuntado. Dímelo tal cual te salga: «dentista el jueves a las 10»."));
  const n = cosas.filter((c) => !c.hecha && c.tipo !== "nota" && c.fecha && (c.tipo === "cita" ? c.fecha === hoy : c.fecha <= hoy)).length;
  $("#cuenta-dia").textContent = n || "";
  $("#abrir-dia").setAttribute("aria-label", n ? `Tu día: ${n} para hoy` : "Tu día");
}

let editada = null;
export function editar(cosa) {
  editada = cosa || null;
  const f = $("#form-cosa");
  limpiarFormulario(f);
  $("#cosa-titulo").textContent = cosa ? "Cambiar" : "Apuntar algo";
  $("#cosa-borrar").hidden = !cosa;
  f.elements.tipo.value = cosa?.tipo || "tarea";
  f.elements.texto.value = cosa?.texto || "";
  f.elements.fecha.value = cosa?.fecha || "";
  f.elements.hora.value = cosa?.hora || "";
  $("#hoja-cosa").showModal();
}
$("#form-cosa").addEventListener("submit", async (e) => {
  e.preventDefault();
  const f = e.target;
  const d = { tipo: f.elements.tipo.value, texto: f.elements.texto.value, fecha: f.elements.fecha.value || null, hora: f.elements.hora.value || null };
  if (d.hora && !d.fecha) d.fecha = isoHoy();
  try {
    poner(editada ? await api("PUT", `/api/cosas/${editada.id}`, d) : await api("POST", "/api/cosas", d));
    $("#hoja-cosa").close();
  } catch (err) { errorEnFormulario(f, err); }
});
$("#cosa-borrar").addEventListener("click", () => { $("#hoja-cosa").close(); borrar(editada); });
$("#nueva-cosa").addEventListener("click", () => editar(null));
