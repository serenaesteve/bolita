"""La lógica de Bolita (sin HTTP): conversaciones, las cosas de cada día y lo que hace cuando se lo piden."""

import re
import threading
from datetime import date, datetime

from . import atajos, cifrado, fechas, ia
from .cifrado import ClaveIncorrecta
from .cuentas import ZONA, Cuentas, ErrorApi, Limitador, Turno, ahora, entero

TIPOS = ("tarea", "cita", "nota")
MAX_MENSAJE = 3000
MAX_COSAS = 2000
MAX_TEXTO = 400
VENTANA = 8                   # mensajes anteriores que ve el modelo
HISTORIAL_CHARS = 600

# Sin una de estas pistas, «mañana voy a la playa» no es un encargo aunque el modelo lo crea.
PIDE_APUNTAR = re.compile(
    r"\b(apunt|anot|guard|recuerd|record|anad|agend|agreg|pon(?:me|er|lo|la)?\b|crea|mete(?:me)?\b|no (?:se )?me olvid|que no se me|"
    r"tengo (?:que|cita|una? (?:cita|reunion|cena|comida|examen|clase|entrega|vuelo))|hay que|he quedado|debo\b|necesito|me toca|"
    r"tarea|nota\b|lista\b|cita\b|reunion)")
PIDE_CONSULTAR = re.compile(
    r"\b(que tengo|tengo algo|que hay|que me (?:queda|falta)|me (?:queda|falta)|cuando|a que hora|pendiente|agenda|tareas?|citas?|notas?|"
    r"apunt|anot|guard|dime|ensena|muestra|recuerda|repas|mi dia|mi semana|planes\b|plan\b)")
PIDE_HECHO = re.compile(r"\b(ya|hech[oa]s?|termin|acab|complet|list[oa]|tach|marc|he )")
PIDE_MOVER = re.compile(r"\b(cambi|mueve|muev|mover|pasa|pasal|pasar|aplaz|adelant|retras|pospon|mejor (?:el|la|a|al|para|manana|otro)\b|pon)")
PIDE_BORRAR = re.compile(r"\b(borr|elimin|quit|cancel|anul|olvida|fuera)")
NECESITA = {"apuntar_tarea": PIDE_APUNTAR, "apuntar_cita": PIDE_APUNTAR, "apuntar_nota": PIDE_APUNTAR,
            "consultar": PIDE_CONSULTAR, "marcar_hecha": PIDE_HECHO, "cambiar_fecha": PIDE_MOVER, "borrar": PIDE_BORRAR}
VACIAS = set("el la los las un una unos unas de del a al en con por para lo que y o mi mis tu tus me se su sus es era ya cita "
             "tarea nota tareas citas notas todo todas todos algo cosas cosa agenda pendiente pendientes hoy manana semana".split())


def raices(texto):
    return {p[:5] for p in re.findall(r"[a-z0-9]+", fechas.plano(texto)) if p not in VACIAS and len(p) > 1}


def juntar(partes):
    return partes[0] if len(partes) == 1 else ", ".join(partes[:-1]) + " y " + partes[-1]


class Bolita(Cuentas):
    def __init__(self, bd, iteraciones=None):
        super().__init__(bd, iteraciones)
        self.turno = Turno()
        self.limite_mensajes = Limitador(60, 3600)
        self.limite_voz = Limitador(200, 600)
        self.limite_oir = Limitador(20, 600)
        self.limite_calentar = Limitador(1, 240)

    @staticmethod
    def hoy():
        return datetime.now(ZONA)

    # ================= las cosas del día =================

    def _cosas(self, con, yo):
        salida = []
        for f in con.consultar("buscar cosas donde usuario_id = ? ordenar id mostrar id, contenido", [yo["id"]]):
            try:
                salida.append({"id": f["id"], **cifrado.descifrar_json(yo["_clave"], f["contenido"], f"cosa:{yo['id']}")})
            except ClaveIncorrecta:
                continue
        return salida

    def cosas(self, yo):
        with self.bd.conexion() as con:
            return {"cosas": self._cosas(con, yo), "hoy": self.hoy().date().isoformat()}

    @staticmethod
    def _valida(datos, antes=None):
        c = {**(antes or {"tipo": "tarea", "texto": "", "fecha": None, "hora": None, "hecha": False}),
             **{k: datos[k] for k in ("tipo", "texto", "fecha", "hora", "hecha") if k in datos}}
        c.pop("id", None)
        c["texto"] = re.sub(r"\s+", " ", str(c["texto"] or "")).strip()[:MAX_TEXTO]
        if not c["texto"]:
            raise ErrorApi(400, "Escribe qué quieres apuntar.", "texto")
        if c["tipo"] not in TIPOS:
            raise ErrorApi(400, "Eso no es una tarea, una cita ni una nota.", "tipo")
        try:
            c["fecha"] = date.fromisoformat(str(c["fecha"])).isoformat() if c["fecha"] else None
            c["hora"] = datetime.strptime(str(c["hora"]), "%H:%M").strftime("%H:%M") if c["hora"] and c["fecha"] else None
        except ValueError:
            raise ErrorApi(400, "Esa fecha o esa hora no es válida.", "fecha") from None
        c["hecha"] = bool(c["hecha"])
        return c

    def _guardar(self, con, yo, cosa, cid=None):
        sobre = cifrado.cifrar_json(yo["_clave"], cosa, f"cosa:{yo['id']}")
        if cid is None:
            if con.valor("buscar cosas donde usuario_id = ? mostrar contar()", [yo["id"]]) >= MAX_COSAS:
                raise ErrorApi(409, "Tienes demasiadas cosas apuntadas. Borra alguna antes de añadir más.")
            cid = con.ejecutar("insertar en cosas { usuario_id: ?, contenido: ?, creado_en: ?, cambiado_en: ? } devolver id",
                               [yo["id"], sobre, ahora(), ahora()]).scalar()
        else:
            con.ejecutar("actualizar cosas poner contenido = ?, cambiado_en = ? donde id = ? y usuario_id = ?",
                         [sobre, ahora(), cid, yo["id"]])
        return {"id": cid, **cosa}

    def crear_cosa(self, yo, datos):
        with self.bd.conexion("cosas") as con:
            return self._guardar(con, yo, self._valida(datos))

    def cambiar_cosa(self, yo, cid, datos):
        with self.bd.conexion("cosas") as con:
            antes = next((c for c in self._cosas(con, yo) if c["id"] == cid), None)
            if not antes:
                raise ErrorApi(404, "Eso ya no está apuntado.")
            return self._guardar(con, yo, self._valida(datos, antes), cid)

    def borrar_cosa(self, yo, cid):
        with self.bd.conexion("cosas") as con:
            con.ejecutar("borrar de cosas donde id = ? y usuario_id = ?", [cid, yo["id"]])
        return {"ok": True}

    # ================= cumplir lo que piden =================

    def _vale(self, texto):
        dicho = fechas.plano(texto)
        raiz = raices(texto)

        def filtrar(lista):
            buenas = []
            for o in lista if isinstance(lista, list) else []:
                que = re.sub(r"\s+", " ", str(o.get("que") or "")).strip(" .,;:«»\"'")
                hacer = o.get("hacer")
                if hacer not in NECESITA or not NECESITA[hacer].search(dicho):
                    continue
                if hacer != "consultar" and not que:
                    continue
                # el asunto tiene que salir de lo que ha dicho la persona, no de los ejemplos
                if hacer.startswith("apuntar") and raices(que) and not raices(que) & raiz:
                    continue
                orden = {"hacer": hacer, "que": que, "cuando": str(o.get("cuando") or "").strip()}
                if orden not in buenas:
                    buenas.append(orden)
            return buenas
        return filtrar

    @staticmethod
    def _buscar(cosas, que):
        """Las que mejor encajan con lo que dice; varias si empatan."""
        pedidas = raices(que)
        if not pedidas:
            return []
        notas = [(len(pedidas & raices(c["texto"])) / len(pedidas), c) for c in cosas]
        mejor = max((n for n, _ in notas), default=0)
        return [c for n, c in notas if n == mejor] if mejor >= 0.5 else []

    def cumplir(self, yo, ordenes, texto):
        """Hace las órdenes y devuelve (lo que dice Bolita, tarjetas para enseñar)."""
        momento = self.hoy()
        hoy = momento.date()
        dicho, tarjetas, apuntadas = [], [], []

        def fecha_de(orden):
            r = fechas.entender(orden["cuando"], momento)
            if len(ordenes) == 1:       # si el modelo se ha dejado algo, está en el mensaje
                entero = fechas.entender(texto, momento)
                if not r["fecha"] or (entero["hora"] and not r["hora"]):
                    r = entero
            return r

        with self.bd.conexion("chat") as con, con.transaccion():
            for o in ordenes:
                cosas = self._cosas(con, yo)
                if o["hacer"].startswith("apuntar"):
                    tipo = o["hacer"].removeprefix("apuntar_")
                    r = fecha_de(o) if tipo != "nota" else {"fecha": None, "hora": None}
                    if tipo == "cita" and not r["fecha"]:
                        tipo = "tarea"
                    que = o["que"][0].upper() + o["que"][1:]
                    c = self._guardar(con, yo, self._valida({"tipo": tipo, "texto": que, "fecha": r["fecha"], "hora": r["hora"]}))
                    apuntadas.append((c, fechas.en_palabras(c["fecha"], c["hora"], hoy)))
                    tarjetas.append({"que": "apuntada", "cosa": c})
                elif o["hacer"] == "consultar":
                    d, t = self._consultar(cosas, o, fecha_de(o), hoy, fechas.plano(texto))
                    dicho.append(d)
                    tarjetas += [{"que": "vista", "cosa": c} for c in t]
                else:
                    abiertas = [c for c in cosas if not c["hecha"]] if o["hacer"] != "borrar" else cosas
                    if o["hacer"] == "marcar_hecha":
                        abiertas = [c for c in abiertas if c["tipo"] != "nota"]
                    halladas = self._buscar(abiertas, o["que"])
                    if not halladas:
                        dicho.append(f"No encuentro nada apuntado como «{o['que']}».")
                        continue
                    if len(halladas) > 1:
                        dicho.append("Hay varias que encajan. ¿Cuál de estas?")
                        tarjetas += [{"que": "vista", "cosa": c} for c in halladas[:6]]
                        continue
                    c = halladas[0]
                    antes = {k: v for k, v in c.items() if k != "id"}
                    if o["hacer"] == "marcar_hecha":
                        nueva = self._guardar(con, yo, {**antes, "hecha": True}, c["id"])
                        dicho.append(f"¡Una cosa menos! «{c['texto']}», hecho.")
                        tarjetas.append({"que": "hecha", "cosa": nueva, "antes": antes})
                    elif o["hacer"] == "borrar":
                        con.ejecutar("borrar de cosas donde id = ? y usuario_id = ?", [c["id"], yo["id"]])
                        dicho.append(f"He borrado «{c['texto']}».")
                        tarjetas.append({"que": "borrada", "cosa": c, "antes": antes})
                    else:
                        r = fecha_de(o)
                        if not r["fecha"]:
                            dicho.append(f"¿A qué día paso «{c['texto']}»?")
                            continue
                        # «pásalo a las 6»: solo cambia la hora; «pásalo al viernes»: conserva la hora
                        solo_hora = r["hora"] and not fechas.entender(re.sub(r"\ba las? \S+", "", fechas.plano(o["cuando"] or texto)), momento)["fecha"]
                        nueva = self._guardar(con, yo, {**antes, "fecha": c["fecha"] if solo_hora and c["fecha"] else r["fecha"],
                                                        "hora": r["hora"] or c["hora"]}, c["id"])
                        dicho.append(f"Cambiado: «{c['texto']}» pasa a {fechas.en_palabras(nueva['fecha'], nueva['hora'], hoy)}.".replace(" a el ", " al "))
                        tarjetas.append({"que": "movida", "cosa": nueva, "antes": antes})
        if apuntadas:
            nombres = [c["texto"][0].lower() + c["texto"][1:] if c["texto"][1:2].islower() else c["texto"] for c, _ in apuntadas]
            cuandos = [p for _, p in apuntadas]
            if len(set(cuandos)) == 1:
                frase = juntar(nombres) + (f", {cuandos[0]}" if cuandos[0] else "")
            else:
                frase = "; ".join(n + (f", {p}" if p else "") for n, p in zip(nombres, cuandos))
            dicho.insert(0, f"Apuntado: {frase}.")
        return " ".join(dicho), tarjetas

    def _consultar(self, cosas, orden, r, hoy, dicho):
        vivas = [c for c in cosas if not c["hecha"]]
        if r["fecha"]:
            fin = r["hasta"] or r["fecha"]
            vistas = [c for c in vivas if c["fecha"] and r["fecha"] <= c["fecha"] <= fin]
            if r["fecha"] == hoy.isoformat():        # lo atrasado también cuenta para hoy
                vistas += [c for c in vivas if c["tipo"] == "tarea" and c["fecha"] and c["fecha"] < r["fecha"]]
            cuando = fechas.en_palabras(r["fecha"], None, hoy)
            if r["hasta"]:
                cuando = f"de {'hoy' if cuando == 'hoy' else cuando} {fechas.en_palabras(fin, None, hoy)}".replace(" el ", " al ", 2).replace("de al", "del")
            nada = f"No tienes nada apuntado {'para ' if not r['hasta'] else ''}{cuando}."
            entrada = f"{'Para ' if not r['hasta'] else ''}{cuando} tienes"
        elif raices(orden["que"]):
            vistas = self._buscar(cosas, orden["que"])
            nada, entrada = f"No tengo nada apuntado sobre «{orden['que']}».", "Tengo esto"
        else:
            tipo = "nota" if re.search(r"\bnotas?\b", dicho) else "cita" if re.search(r"\bcitas?\b|agenda", dicho) \
                else "tarea" if re.search(r"\btareas?\b|hacer|pendiente", dicho) else None
            vistas = [c for c in vivas if (c["tipo"] == tipo if tipo else c["tipo"] != "nota")
                      and not (c["tipo"] == "cita" and c["fecha"] < hoy.isoformat())]
            nada, entrada = {"nota": "Todavía no tienes notas.", "cita": "No tienes citas por delante."}.get(tipo, "No te queda nada pendiente."), "Tienes"
        if not vistas:
            return nada, []
        vistas.sort(key=lambda c: (c["fecha"] or "9", c["hora"] or "99"))
        partes = []
        for c in vistas[:4]:
            t = c["texto"][0].lower() + c["texto"][1:] if c["texto"][1:2].islower() else c["texto"]
            if r["fecha"] and not r["hasta"] and c["fecha"] == r["fecha"]:
                t += fechas.en_palabras(c["fecha"], c["hora"], date.fromisoformat(c["fecha"])).removeprefix("hoy")
            elif c["fecha"]:
                t += ", " + fechas.en_palabras(c["fecha"], c["hora"], hoy)
            partes.append(t)
        if len(vistas) > 4:
            partes.append(f"{len(vistas) - 4} más")
        frase = f"{entrada}: " + ("; ".join(partes) if any("," in p for p in partes) else juntar(partes)) + "."
        return frase[0].upper() + frase[1:], vistas[:20]

    # ================= conversaciones =================

    def _abrir(self, yo, texto, lugar, si_no=""):
        try:
            return cifrado.descifrar_texto(yo["_clave"], texto, f"{lugar}:{yo['id']}")
        except ClaveIncorrecta:
            return si_no

    def conversaciones(self, yo):
        with self.bd.conexion() as con:
            filas = con.consultar("""buscar conversaciones donde usuario_id = ? ordenar cambiado_en desc, id desc limite 200
                                     mostrar id, titulo, cambiado_en""", [yo["id"]])
        return [{**f, "titulo": self._abrir(yo, f["titulo"], "titulo", "Conversación")} for f in filas]

    def _mia(self, con, yo, cid):
        if not con.una("buscar conversaciones donde id = ? y usuario_id = ? mostrar id", [cid, yo["id"]]):
            raise ErrorApi(404, "Esa conversación ya no existe.")

    def _mensajes(self, con, yo, cid):
        filas = con.consultar("buscar mensajes donde conversacion_id = ? ordenar id mostrar id, rol, texto, extra", [cid])
        for f in filas:
            f["texto"] = self._abrir(yo, f["texto"], "mensaje")
            f["extra"] = cifrado.descifrar_json(yo["_clave"], f["extra"], f"extra:{yo['id']}") if f["extra"] else {}
        return filas

    def conversacion(self, yo, cid):
        with self.bd.conexion() as con:
            self._mia(con, yo, cid)
            return {"id": cid, "mensajes": self._mensajes(con, yo, cid)}

    def borrar_conversacion(self, yo, cid):
        with self.bd.conexion() as con:
            self._mia(con, yo, cid)
            con.ejecutar("borrar de conversaciones donde id = ?", [cid])
        return {"ok": True}

    def _decir(self, con, yo, cid, rol, texto, extra=None):
        con.ejecutar("actualizar conversaciones poner cambiado_en = ? donde id = ?", [ahora(), cid])
        return con.ejecutar("insertar en mensajes { conversacion_id: ?, rol: ?, texto: ?, extra: ?, creado_en: ? } devolver id",
                            [cid, rol, cifrado.cifrar_texto(yo["_clave"], texto, f"mensaje:{yo['id']}"),
                             cifrado.cifrar_json(yo["_clave"], extra, f"extra:{yo['id']}") if extra else None, ahora()]).scalar()

    def _situacion(self, yo, cosas):
        """Lo que el modelo necesita saber en este momento: la hora, el nombre y lo próximo de la agenda."""
        momento = self.hoy()
        hoy = momento.date()
        proximas = sorted((c for c in cosas if not c["hecha"] and c["tipo"] != "nota" and (c["fecha"] or "9") >= hoy.isoformat()),
                          key=lambda c: (c["fecha"] or "9", c["hora"] or "99"))[:6]
        lista = "; ".join(f"{c['texto'][:60]} ({fechas.en_palabras(c['fecha'], c['hora'], hoy) or 'sin fecha'})" for c in proximas)
        return f"(Ahora es {fechas.larga(momento)}. Hablas con {yo['nombre']}. Tiene apuntado: {lista or 'nada'}.)"

    def enviar(self, yo, datos, al_evento):
        texto = str(datos.get("texto") or "").strip()
        if not texto:
            raise ErrorApi(400, "Escribe algo primero.")
        if len(texto) > MAX_MENSAJE:
            raise ErrorApi(400, f"Es un mensaje muy largo: {MAX_MENSAJE} caracteres como mucho.")
        cid = datos.get("conversacion")
        with self.bd.conexion("chat") as con, con.transaccion():
            if cid is None:
                titulo = re.sub(r"\s+", " ", texto)
                titulo = titulo if len(titulo) <= 52 else titulo[:50].rsplit(" ", 1)[0] + "…"
                cid = con.ejecutar("insertar en conversaciones { usuario_id: ?, titulo: ?, creado_en: ?, cambiado_en: ? } devolver id",
                                   [yo["id"], cifrado.cifrar_texto(yo["_clave"], titulo, f"titulo:{yo['id']}"), ahora(), ahora()]).scalar()
            else:
                cid = entero(cid, "La conversación")
                self._mia(con, yo, cid)
            antes = self._mensajes(con, yo, cid)[-VENTANA:]
            self._decir(con, yo, cid, "usuario", texto)
            cosas = self._cosas(con, yo)
        al_evento({"tipo": "conversacion", "id": cid})
        ordenes = atajos.entender(texto, lambda que, abiertas: self._buscar([c for c in cosas if not (abiertas and c["hecha"])], que), self.hoy())
        animo, respuesta, tarjetas = "curiosa", "", []
        if not ordenes:
            animo, ordenes, respuesta = self._pensar(yo, texto, antes, cosas, al_evento)
        if ordenes:
            respuesta, tarjetas = self.cumplir(yo, ordenes, texto)
            if any(t["que"] in ("apuntada", "hecha") for t in tarjetas):
                animo = "feliz"
            al_evento({"tipo": "hecho", "animo": animo, "texto": respuesta, "tarjetas": tarjetas})
        elif not respuesta:
            respuesta = "Me he quedado en blanco. ¿Me lo dices de otra forma?"
            al_evento({"tipo": "texto", "texto": respuesta})
        with self.bd.conexion("chat") as con, con.transaccion():
            if con.una("buscar conversaciones donde id = ? mostrar id", [cid]):
                self._decir(con, yo, cid, "asistente", respuesta, {"animo": animo, "tarjetas": tarjetas})
        return {"conversacion": cid, "animo": animo}

    def _pensar(self, yo, texto, antes, cosas, al_evento):
        mensajes = [{"role": "user" if m["rol"] == "usuario" else "assistant", "content": m["texto"][:HISTORIAL_CHARS]} for m in antes]
        mensajes.append({"role": "user", "content": f"{self._situacion(yo, cosas)}\n{texto}"})
        liso = fechas.plano(texto)
        with self.turno.esperar(al_evento):
            if not any(p.search(liso) for p in NECESITA.values()):
                # sin la agenda delante: el modelo pequeño la recita aunque no venga a cuento
                fecha = f" Ahora es {fechas.larga(self.hoy())}." if re.search(r"\b(dia|hora|fecha|mes|ano)\b", liso) else ""
                mensajes[-1]["content"] = f"(Hablas con {yo['nombre']}.{fecha})\n{texto}"
                animo, respuesta = ia.charlar(mensajes, liso, al_evento)
                return animo, [], respuesta
            return ia.pensar(mensajes, self._vale(texto), al_evento)

    def precalentar(self):
        """Al abrir la página, que el modelo vaya leyendo sus instrucciones (como mucho una vez cada 4 minutos)."""
        if self.limite_calentar.permitir("todos"):
            def calentar():
                try:
                    with self.turno.esperar():
                        ia.precalentar()
                except ia.ErrorModelo:
                    pass
            threading.Thread(target=calentar, daemon=True).start()
        return {"ok": True}

    def exportar(self, yo):
        with self.bd.conexion() as con:
            convs = con.consultar("buscar conversaciones donde usuario_id = ? ordenar id mostrar id, titulo, creado_en", [yo["id"]])
            return {"nombre": yo["nombre"], "correo": yo["correo"], "cosas": self._cosas(con, yo),
                    "conversaciones": [{"titulo": self._abrir(yo, c["titulo"], "titulo"), "creado_en": c["creado_en"],
                                        "mensajes": [{"rol": m["rol"], "texto": m["texto"]} for m in self._mensajes(con, yo, c["id"])]}
                                       for c in convs]}
