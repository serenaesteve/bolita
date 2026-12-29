import { $, h, api, flujo, md, aviso, confirmar, errorEnFormulario, limpiarFormulario, sinMovimiento, cuandoEs, isoHoy } from "./util.js";
import * as dia from "./dia.js";
import { Voz, Oido } from "./voz.js";

const NADA = new Proxy({}, { get: () => () => {} });
let bolita = NADA;       // si no hay WebGL, la página funciona igual con el dibujo
let yo = null, conv = null, ocupada = false, oido = null;
const hilo = $("#hilo"), texto = $("#texto"), cuerpo = document.body;

const voz = new Voz({
  alHablar: () => bolita.estado("hablando"),
  alCallar: () => bolita.estado(ocupada ? "pensando" : "quieta"),
  alNivel: (n) => bolita.nivel(n),
});

// ───────────── vistas ─────────────
function vista(v) {
  cuerpo.dataset.vista = v;
  $("#acceso").hidden = v !== "acceso";
  $("#barra").hidden = $("#mesa").hidden = v === "acceso";
  $("#inicio").hidden = v !== "inicio";
  hilo.hidden = v !== "charla";
}
function saludar() {
  const hora = new Date().getHours();
  $("#saludo").textContent = `${hora < 6 ? "¿Aún despierta por aquí" : hora < 13 ? "Buenos días" : hora < 21 ? "Buenas tardes" : "Buenas noches"}, ${yo.nombre.split(" ")[0]}`
    .replace("¿Aún despierta por aquí", "Qué horas");
  resumen();
}
function resumen() {
  const hoy = isoHoy();
  const hoyTengo = dia.lista().filter((c) => !c.hecha && c.tipo !== "nota" && c.fecha === hoy).sort((a, b) => (a.hora || "99").localeCompare(b.hora || "99"));
  $("#resumen").textContent = hoyTengo.length
    ? `Hoy: ${hoyTengo.slice(0, 3).map((c) => c.texto + (c.hora ? ` a las ${c.hora.replace(/^0/, "")}` : "")).join(", ")}${hoyTengo.length > 3 ? ` y ${hoyTengo.length - 3} más` : ""}.`
    : "Cuéntame algo o dime qué te apunto.";
}
dia.alCambiar((cosas) => {
  resumen();
  // las filas que ya están en la conversación también se enteran
  for (const el of hilo.querySelectorAll("[data-cosa]")) {
    const c = cosas.find((x) => String(x.id) === el.dataset.cosa);
    if (c) el.replaceWith(dia.fila(c)); else el.classList.add("borrada");
  }
});

// ───────────── la conversación ─────────────
const abajo = () => hilo.scrollTo({ top: hilo.scrollHeight, behavior: sinMovimiento() ? "auto" : "smooth" });

function mensajeMio(t) { const el = h("div.mio", null, h("p", null, t)); hilo.append(el); return el; }
function mensajeSuyo() { const el = h("div.suyo"); hilo.append(el); return el; }
function pintarSuyo(el, t, tarjetas = [], viva = false) {
  el.replaceChildren(md(t));
  if (!tarjetas.length) return;
  const caja = h("div.tarjetas");
  for (const { que, cosa, antes } of tarjetas) {
    const actual = dia.lista().find((c) => c.id === cosa.id);
    const f = dia.fila(actual || cosa);
    if (!actual) f.classList.add("borrada");
    const linea = h("div.tarjeta", null, f);
    if (viva && que !== "vista") linea.append(h("button.enlace", { type: "button", onclick: async (e) => {
      const boton = e.currentTarget;
      boton.disabled = true;
      try {
        if (que === "apuntada") { await api("DELETE", `/api/cosas/${cosa.id}`, {}); dia.sacar(cosa.id); }
        else if (que === "borrada") { const c = await api("POST", "/api/cosas", antes); dia.poner(c); linea.querySelector(".cosa").replaceWith(dia.fila(c)); }
        else dia.poner(await api("PUT", `/api/cosas/${cosa.id}`, antes));
        boton.replaceWith(h("span.deshecho", null, "Deshecho"));
      } catch (err) { boton.disabled = false; aviso(err.message); }
    } }, "Deshacer"));
    caja.append(linea);
  }
  el.append(caja);
}

/** Tu mensaje vuela hasta Bolita y se lo come. */
function darDeComer(desde, t) {
  if (sinMovimiento() || bolita === NADA) return;
  const a = desde.getBoundingClientRect();
  requestAnimationFrame(() => requestAnimationFrame(() => {
    const b = $("#hueco").getBoundingClientRect();
    const miga = h("div.miga", { "aria-hidden": "true" }, t.slice(0, 60));
    cuerpo.append(miga);
    const m = miga.getBoundingClientRect();
    const x0 = a.left + 24, y0 = a.top, x1 = b.left + b.width / 2 - m.width / 2, y1 = b.top + b.height * .52 - m.height / 2;
    miga.animate([
      { transform: `translate(${x0}px, ${y0}px) scale(1)`, opacity: 1 },
      { transform: `translate(${(x0 + x1) / 2}px, ${Math.min(y0, y1) - 70}px) scale(.8)`, opacity: 1, offset: .55, easing: "ease-in" },
      { transform: `translate(${x1}px, ${y1}px) scale(.06)`, opacity: .9 },
    ], { duration: 620, easing: "cubic-bezier(.3,.7,.4,1)" }).finished.then(() => { miga.remove(); bolita.comer(); });
  }));
}

async function enviar(t) {
  t = t.trim();
  if (!t || ocupada) return;
  ocupada = true;
  voz.callar(); voz.preparar();
  const caja = $("#redactor").getBoundingClientRect();
  if (cuerpo.dataset.vista !== "charla") { hilo.replaceChildren(); vista("charla"); }
  texto.value = ""; ajustar();
  mensajeMio(t);
  const suyo = mensajeSuyo();
  suyo.append(h("p.pensando", { role: "status" }, h("i"), h("i"), h("i"), h("span", null, "")));
  abajo();
  darDeComer({ getBoundingClientRect: () => caja }, t);
  bolita.estado("pensando");
  const largo = setTimeout(() => { const s = suyo.querySelector(".pensando span"); if (s && !s.textContent) s.textContent = "Dame un momento, que lo pienso bien"; }, 9000);
  let dicho = "", animo = "tranquila", quedaba = true;
  try {
    await flujo("/api/chat", { texto: t, conversacion: conv }, (e) => {
      if (e.tipo === "conversacion") conv = e.id;
      else if (e.tipo === "cola") { const s = suyo.querySelector(".pensando span"); if (s) s.textContent = `Estoy con otra persona, te toca ${e.puesto > 1 ? `en ${e.puesto} turnos` : "enseguida"}`; }
      else if (e.tipo === "animo") animo = e.animo;
      else if (e.tipo === "texto") {
        if (!dicho) { bolita.animo(animo); if (!voz.activa) bolita.estado("hablando"); }
        const pegado = hilo.scrollHeight - hilo.scrollTop - hilo.clientHeight < 90;
        dicho += e.texto;
        pintarSuyo(suyo, dicho);
        if (!voz.activa) bolita.nivel(.25 + Math.random() * .5);
        voz.oirTexto(e.texto);
        if (pegado) hilo.scrollTop = hilo.scrollHeight;
      } else if (e.tipo === "hecho") {
        dicho = e.texto;
        for (const x of e.tarjetas) { if (x.que === "borrada") dia.sacar(x.cosa.id); else if (x.que !== "vista") dia.poner(x.cosa); }
        pintarSuyo(suyo, dicho, e.tarjetas, true);
        bolita.animo(e.animo);
        if (e.tarjetas.some((x) => x.que !== "vista")) bolita.saltar(2.6);
        voz.oirTexto(dicho);
      } else if (e.tipo === "error") { quedaba = false; throw new Error(e.error); }
    });
    voz.terminar();
    $("#anuncio").textContent = dicho;
  } catch (err) {
    voz.callar();
    bolita.animo("triste");
    const error = h("p.fallo", { role: "alert" }, err.message + " ", h("button.enlace", { type: "button", onclick: () => { suyo.previousSibling.remove(); suyo.remove(); enviar(t); } }, "Volver a intentarlo"));
    if (dicho) suyo.append(error); else suyo.replaceChildren(error);
  }
  clearTimeout(largo);
  ocupada = false;
  if (!voz.sonando) bolita.estado("quieta");
  ajustar(); abajo();
}

function nueva() { if (ocupada) return; voz.callar(); conv = null; hilo.replaceChildren(); vista("inicio"); saludar(); bolita.animo("tranquila"); bolita.saltar(2); if (matchMedia("(hover: hover)").matches) texto.focus(); }

function ajustar() {
  texto.style.height = "auto";
  texto.style.height = Math.min(texto.scrollHeight, 160) + "px";
  const hay = !!texto.value.trim();
  $("#enviar").hidden = !hay && Oido.posible;
  $("#micro").hidden = hay || !Oido.posible;
  $("#enviar").disabled = !hay || ocupada;
}
texto.addEventListener("input", () => { ajustar(); bolita.despertar(); });
texto.addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); enviar(texto.value); } });
$("#redactor").addEventListener("submit", (e) => { e.preventDefault(); enviar(texto.value); });
$("#ideas").addEventListener("click", (e) => { const b = e.target.closest("button"); if (b) enviar(b.textContent); });
$("#marca").addEventListener("click", (e) => { e.preventDefault(); if (yo) nueva(); });
$("#nueva").addEventListener("click", nueva);

$("#micro").addEventListener("click", async () => {
  if (oido) return oido.parar?.();
  voz.callar();
  oido = new Oido();
  $("#micro").setAttribute("aria-pressed", "true");
  texto.placeholder = "Te escucho…";
  bolita.estado("escuchando");
  try {
    const t = await oido.escuchar((n) => bolita.nivel(n));
    if (t) { oido = null; enviar(t); } else aviso("No he oído nada. Prueba más cerca del micro.");
  } catch (e) { aviso(e.message); }
  oido = null;
  $("#micro").setAttribute("aria-pressed", "false");
  texto.placeholder = "Dime algo";
  if (!ocupada) bolita.estado("quieta");
});

function pintarVoz() {
  $("#voz").setAttribute("aria-pressed", String(voz.activa));
  $("#voz").title = voz.activa ? "Quitarle la voz" : "Darle voz";
}
$("#voz").addEventListener("click", () => { voz.poner(!voz.activa); pintarVoz(); if (voz.activa) voz.saludar(); });
pintarVoz();
for (const r of document.querySelectorAll("[name=cual-voz]")) {
  r.checked = r.value === voz.cual;
  // con «click» también se repite la que ya está elegida
  r.addEventListener("click", () => { voz.elegir(r.value); voz.poner(true); pintarVoz(); voz.saludar("Hola, soy Bolita. ¿Te gusta cómo sueno? Si quieres, me quedo con esta voz."); });
}

// ───────────── hojas ─────────────
document.addEventListener("click", (e) => {
  if (e.target.closest("[data-cerrar]")) e.target.closest("dialog").close();
  else if (e.target instanceof HTMLDialogElement) e.target.close();     // clic fuera de la hoja
});
$("#modal-rescate").addEventListener("cancel", (e) => { if (!$("#rescate-guardada").checked) e.preventDefault(); });
$("#abrir-dia").addEventListener("click", () => $("#hoja-dia").showModal());
$("#abrir-charlas").addEventListener("click", async () => {
  const caja = $("#charlas-cuerpo");
  caja.replaceChildren(h("p.vacio", null, "Un segundo…"));
  $("#hoja-charlas").showModal();
  try {
    const lista = await api("GET", "/api/conversaciones");
    caja.replaceChildren(...(lista.length ? lista.map((c) => {
      const el = h("div.charla", null,
        h("button.charla-abrir", { type: "button", onclick: () => abrir(c.id) }, h("span", null, c.titulo), h("small", null, cuandoEs({ fecha: c.cambiado_en.slice(0, 10), hora: c.cambiado_en.slice(11, 16) }))),
        h("button.enlace", { type: "button", "aria-label": `Borrar «${c.titulo}»`, onclick: async () => {
          if (!await confirmar({ titulo: "¿Borrar esta charla?", texto: "Lo que tengas apuntado en tu día no se borra.", boton: "Borrar" })) return;
          try { await api("DELETE", `/api/conversaciones/${c.id}`, {}); el.remove(); if (c.id === conv) nueva(); } catch (e) { aviso(e.message); }
        } }, "Borrar"));
      return el;
    }) : [h("p.vacio", null, "Todavía no hemos hablado de nada.")]));
  } catch (e) { caja.replaceChildren(h("p.vacio", null, e.message)); }
});
async function abrir(id) {
  if (ocupada) return;
  try {
    const c = await api("GET", `/api/conversaciones/${id}`);
    $("#hoja-charlas").close();
    voz.callar();
    conv = id;
    hilo.replaceChildren();
    vista("charla");
    for (const m of c.mensajes) if (m.rol === "usuario") mensajeMio(m.texto); else pintarSuyo(mensajeSuyo(), m.texto, m.extra.tarjetas);
    hilo.scrollTop = hilo.scrollHeight;
    bolita.saltar(2);
  } catch (e) { aviso(e.message); }
}

// ───────────── cuenta ─────────────
const formularios = ["entrar", "registro", "recuperar"];
function mostrarForm(cual) { for (const f of formularios) $(`#form-${f}`).hidden = f !== cual; limpiarFormulario($(`#form-${cual}`)); bolita.saltar(1.6); }
document.querySelectorAll("[data-form]").forEach((b) => b.addEventListener("click", () => mostrarForm(b.dataset.form)));
// Bolita no mira mientras escribes la contraseña
document.addEventListener("focusin", (e) => bolita.tapar(e.target.matches?.("input[type=password]")));
document.addEventListener("focusout", () => bolita.tapar(false));

for (const f of formularios) $(`#form-${f}`).addEventListener("submit", async (e) => {
  e.preventDefault();
  const form = e.target, boton = form.querySelector("[type=submit]");
  limpiarFormulario(form);
  boton.disabled = true;
  try {
    const r = await api("POST", `/api/${f}`, Object.fromEntries(new FormData(form)));
    form.reset();
    if (r.rescate) await ensenarRescate(r.rescate);
    await entrar();
  } catch (err) { errorEnFormulario(form, err); bolita.animo("triste"); setTimeout(() => bolita.animo("tranquila"), 2500); }
  boton.disabled = false;
});
function ensenarRescate(clave) {
  const d = $("#modal-rescate");
  $("#clave-rescate").textContent = clave;
  $("#rescate-guardada").checked = false;
  $("#rescate-listo").disabled = true;
  d.showModal();
  return new Promise((ok) => d.addEventListener("close", () => { $("#clave-rescate").textContent = ""; ok(); }, { once: true }));
}
$("#rescate-guardada").addEventListener("change", (e) => { $("#rescate-listo").disabled = !e.target.checked; });
$("#rescate-listo").addEventListener("click", () => $("#modal-rescate").close());
$("#copiar-rescate").addEventListener("click", async () => {
  try { await navigator.clipboard.writeText($("#clave-rescate").textContent); aviso("Copiada"); } catch { aviso("No he podido copiarla: selecciónala a mano."); }
});

$("#abrir-cuenta").addEventListener("click", () => { $("#cuenta-correo").textContent = yo.correo; $("#form-nombre").elements.nombre.value = yo.nombre; $("#hoja-cuenta").showModal(); });
$("#form-nombre").addEventListener("submit", async (e) => {
  e.preventDefault();
  const nombre = e.target.elements.nombre.value.trim();
  try { await api("PUT", "/api/yo", { nombre }); yo.nombre = nombre; saludar(); aviso(`Hecho, ${nombre}.`); } catch (err) { errorEnFormulario(e.target, err); }
});
$("#form-clave").addEventListener("submit", async (e) => {
  e.preventDefault();
  try { await api("PUT", "/api/yo", Object.fromEntries(new FormData(e.target))); e.target.reset(); limpiarFormulario(e.target); aviso("Contraseña cambiada."); } catch (err) { errorEnFormulario(e.target, err); }
});
$("#form-baja").addEventListener("submit", async (e) => {
  e.preventDefault();
  if (!await confirmar({ titulo: "¿Borrar tu cuenta?", texto: "Se borran tus charlas, tu agenda y tus notas. No se puede deshacer.", boton: "Borrar todo" })) return;
  try { await api("DELETE", "/api/yo", Object.fromEntries(new FormData(e.target))); e.target.reset(); $("#hoja-cuenta").close(); fuera(); } catch (err) { errorEnFormulario(e.target, err); }
});
$("#salir").addEventListener("click", async () => { try { await api("POST", "/api/salir", {}); $("#hoja-cuenta").close(); fuera(); } catch (e) { aviso(e.message); } });
function fuera() { yo = null; conv = null; voz.callar(); hilo.replaceChildren(); document.querySelectorAll("dialog[open]").forEach((d) => d.close()); dia.vaciar(); vista("acceso"); mostrarForm("entrar"); }
document.addEventListener("bolita:sesion-perdida", () => { if (yo) { fuera(); aviso("Tu sesión ha caducado. Entra otra vez."); } });

// ───────────── avisos de las citas (con la página abierta) ─────────────
function avisarCitas() {
  if (!yo || ocupada) return;
  const ya = new Date(), hoy = isoHoy();
  for (const c of dia.lista()) {
    if (c.hecha || !c.hora || c.fecha !== hoy) continue;
    const faltan = Math.round((new Date(`${c.fecha}T${c.hora}`) - ya) / 6e4), clave = `bolita-avisada-${c.id}-${c.fecha}-${c.hora}`;
    if (faltan < 0 || faltan > 10 || sessionStorage.getItem(clave)) continue;
    sessionStorage.setItem(clave, "1");
    const frase = `${c.texto} ${faltan ? `en ${faltan} minuto${faltan > 1 ? "s" : ""}` : "ahora"}.`;
    bolita.animo("sorprendida");
    aviso(frase);
    voz.oirTexto(frase); voz.terminar();
    setTimeout(() => bolita.animo("tranquila"), 5000);
    return;
  }
}
setInterval(avisarCitas, 20000);

// ───────────── arranque ─────────────
async function entrar() {
  yo = (await api("GET", "/api/yo")).usuario;
  if (!yo) { vista("acceso"); return; }
  await dia.cargar();
  vista("inicio"); saludar(); ajustar();
  bolita.animo("feliz"); bolita.saltar(3);
  setTimeout(() => bolita.animo("tranquila"), 2200);
  if (matchMedia("(hover: hover)").matches) texto.focus();
  api("POST", "/api/precalentar", {}).catch(() => {});
}
import("./cuerpo.js").then(({ crearCuerpo }) => {
  const c = crearCuerpo($("#lienzo"), $("#hueco"));
  if (c) bolita = c; else cuerpo.classList.add("sin-3d");
}).catch(() => cuerpo.classList.add("sin-3d")).finally(() => {
  entrar().catch((e) => { vista("acceso"); aviso(e.message); }).finally(() => cuerpo.classList.add("lista"));
});
