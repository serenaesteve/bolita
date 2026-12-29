"""Los encargos dichos con claridad se entienden sin el modelo, al instante. Ante la duda devuelve None
y decide la IA: es mejor esperar unos segundos que apuntar algo mal."""

import re
import unicodedata

from . import fechas

_D = r"(?:lunes|martes|miercoles|jueves|viernes|sabado|domingo)"
_M = r"(?:enero|febrero|marzo|abril|mayo|junio|julio|agosto|sep?tiembre|octubre|noviembre|diciembre)"
_N = fechas._N.replace("(", "(?:", 1)
_HORA = rf"(?:a|sobre|para|hacia) las? {_N}(?:[:.h]\d\d)?(?: y (?:media|cuarto|{_N})| menos (?:cuarto|{_N}))?(?: (?:de|por) la (?:manana|tarde|noche))?|al? mediodia"
_DIA = (rf"pasado manana|(?:por|de|en) la (?:manana|tarde|noche)|esta (?:manana|tarde|noche|semana)|manana|hoy|"
        rf"(?:el |este |para el |del? )?(?:proximo )?{_D}(?: que viene| de la semana que viene)?|(?:el (?:dia )?)?\d{{1,2}} de {_M}(?: del? \d{{4}})?|"
        rf"(?:el (?:dia )?)?\d{{1,2}}/\d{{1,2}}(?:/\d{{2,4}})?|el (?:dia )?\d{{1,2}}|(?:en|dentro de) (?:media|{_N}) (?:minuto|hora|dia|semana|mes)(?:es|s)?|"
        r"(?:la )?(?:semana que viene|proxima semana)|(?:este |el )?(?:finde|fin de semana)|este mes")
CUANDO = re.compile(rf"(?<!\w)(?:para |al? )?(?:{_HORA}|{_DIA})(?!\w)")

_APUNTA = re.compile(r"(?:(?:apunt|anot|agend|guard)(?:a|ar|es|e)(?:me)?|(?:recuerd|record)(?:a|ar|es)(?:me)?|anad(?:e|ir|as)(?:me)?)\b[: ]*(?:lo de(?:l)? )?"
                     r"(?:(?P<tipo>(?:una? )?(?:tarea|cita|nota|recordatorio))(?: de| para| con| que)?\b[: ]*)?(?P<que>que (?:tengo que |hay que )?)?")
_TENGO = re.compile(r"(?:tengo que|hay que|no me puedo olvidar de) ")
_CITA = re.compile(r"(?:tengo|he quedado) (?:una? )?(?=(?:cita|reunion|examen|clase|cena|comida|medico|dentista|vuelo|con)\b)")
_QUE_TENGO = re.compile(r"(?:y )?(?:dime |ensename |a ver )?(?:que|cuales) (?:son )?(?P<tipo>mis |tareas |citas |notas |cosas |planes )?(?:tareas |citas |notas )?(?:tengo|hay|me quedan?|me faltan?)?"
                        r"(?: (?:algo|apuntad[oa]s?|pendientes?|por hacer|que hacer|en la agenda|para))*")
_MIS = re.compile(r"(?:dime |ensename |muestrame |ver )?(?:mis|las) (?P<tipo>tareas|citas|notas)(?: pendientes)?|(?:mi )?agenda|mi dia")
_CUANDO_ES = re.compile(r"(?:cuando|a que hora|que dia) (?:tengo|es|era|tenia) (?:lo )?(?:del? |el |la |los |las |mi )?(?P<que>.+)")
_INFINITIVO = re.compile(r"[a-z]{2,}(?:ar|er|ir)(?:me|te|se|lo|la|le|los|las|les)?\b")


def _liso(texto):
    """Sin tildes ni mayúsculas, pero con la misma longitud, para poder volver al texto original."""
    return "".join(unicodedata.normalize("NFD", c)[0] for c in texto).lower()


def _sin_cuando(original):
    """(asunto sin la fecha, la fecha tal y como la ha dicho)."""
    liso, trozos, quedan, fin = _liso(original), [], [], 0
    for m in CUANDO.finditer(liso):
        trozos.append(original[m.start():m.end()])
        quedan.append(original[fin:m.start()])
        fin = m.end()
    quedan.append(original[fin:])
    asunto = re.sub(r"\s+", " ", " ".join(quedan)).strip(" ,.;:")
    return re.sub(r"\s+(?:y|para|a|el|de|en)$", "", asunto, flags=re.I), " ".join(trozos)


def entender(texto, buscar, momento):
    """Órdenes como las del modelo, o None. `buscar(asunto, abiertas)` dice qué cosas apuntadas encajan."""
    original = re.sub(r"\s+", " ", unicodedata.normalize("NFC", texto)).strip(" ¿?¡!.")
    original = re.sub(r"^(?:(?:oye|hola|bolita|por favor|porfa)[, ]+)+|[, ]+(?:por favor|porfa|gracias|bolita)$", "", original, flags=re.I).strip()
    # «¿me puedes apuntar lo de…?» es un encargo con buenos modales
    cortes = re.match(r"(?:(?:me )?(?:puedes|podrias)|quiero que me|quiero|necesito que me) (?=apunt|anot|record|agend|anad|guard|borr|quit|cancel|pas|cambi|mov)", _liso(original))
    if cortes:
        original = original[cortes.end():]
    liso = _liso(original)
    if not liso or len(liso) > 160 or re.search(r"[.?!\n;]", original):
        return None
    pregunta = "?" in texto and not cortes

    # ---- apuntar ----
    m = _APUNTA.match(liso)
    directo = None if m else (_TENGO.match(liso) or _CITA.match(liso))
    if (m or directo) and not pregunta:
        resto, cuando = _sin_cuando(original[(m or directo).end():])
        r = _liso(resto)
        if not resto or len(resto) < 3 or re.match(r"(?:me|te|esto|eso|cuando|como|si|por que)\b", r):
            return None
        if re.search(r"\b(?:porque|pero|aunque|estoy)\b", r):
            return None
        if cortes and not cuando and not (m and (m["tipo"] or m["que"])) and liso.startswith("guard"):
            return None                # «¿puedes guardar un secreto?» es charla
        tipo = (m.groupdict().get("tipo") or "") if m else ""
        infinitivo = bool(_INFINITIVO.match(r))
        # «comprar pan y llamar a Marta» son dos; «comprar pan y leche», una
        partes = [p.strip() for p in re.split(r"(?:,| y |, y )\s*(?=[a-z]{2,}(?:ar|er|ir)(?:me|te|se|lo|la|le)?\b)", resto) if p.strip()] if infinitivo else [resto]
        hora = fechas._hora(fechas.plano(cuando))[0] or re.search(r"hora|minuto", _liso(cuando))
        if "nota" in tipo or (m and not tipo and not cuando and not infinitivo and (m["que"] or liso.startswith("guarda"))):
            hacer, partes, cuando = "apuntar_nota", [original[m.end():].strip()], ""
        elif "cita" in tipo or (cuando and not infinitivo) or (hora and not infinitivo):
            hacer = "apuntar_cita"
        elif not cuando and directo and not infinitivo:
            return None                # «tengo examen» a secas: que la IA pregunte
        else:
            hacer = "apuntar_tarea"
        if cuando and not fechas.entender(cuando, momento)["fecha"]:
            return None
        # «comprar pan hoy y llamar mañana»: dos fechas distintas las reparte la IA
        if len(partes) > 1 and len(CUANDO.findall(liso)) > 1 and not hora:
            return None
        return [{"hacer": hacer, "que": p, "cuando": cuando} for p in partes[:6]]

    # ---- consultar ----
    asunto, cuando = _sin_cuando(original)
    a = _liso(asunto)
    m = _MIS.fullmatch(a) or (_QUE_TENGO.fullmatch(a) if re.search(r"\b(?:tengo|hay|quedan?|faltan?|son)\b", a) else None)
    if m and (cuando or re.search(r"tareas|citas|notas|pendiente|apuntad|hacer|agenda|mi dia|quedan?$", a)):
        return [{"hacer": "consultar", "que": "", "cuando": cuando or ("hoy" if "mi dia" in a else "")}]
    m = _CUANDO_ES.fullmatch(a)
    if m and buscar(m["que"], False):
        return [{"hacer": "consultar", "que": m["que"], "cuando": ""}]

    # ---- lo que ya está apuntado: solo si encaja con una cosa y nada más ----
    if pregunta:
        return None
    for patron, hacer in ((r"ya (?:he |esta |hice |tengo )(?:hech[oa] )?|marca(?:r|me)? ", "marcar_hecha"),
                          (r"(?:borra|quita|elimina|cancela|anula)(?:me|r)? ", "borrar"),
                          (r"(?:pasa|mueve|move|cambia|aplaza|retrasa|adelanta)(?:me|r)? ", "cambiar_fecha")):
        m = re.match(patron, liso)
        if not m:
            continue
        que, cuando = _sin_cuando(original[m.end():])
        que = re.sub(r"\s+(?:como|de) (?:hech[oa]|la lista)$", "", que)
        if (hacer == "cambiar_fecha") != bool(cuando) or len(buscar(que, True)) != 1:
            return None
        return [{"hacer": hacer, "que": que, "cuando": cuando}]
    return None
