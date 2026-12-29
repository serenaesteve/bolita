"""Lo que Bolita entiende y dice: una sola llamada a Ollama por mensaje, con el JSON obligado.

El modelo escribe {animo, ordenes, respuesta}. Si hay órdenes (apuntar, consultar, marcar…), se corta
ahí: las cumple el código y el código escribe la confirmación, así Bolita nunca dice haber hecho algo
que no ha hecho. Si no las hay, la respuesta sale en directo.
"""

import json
import os
import re
import sys
import urllib.error
import urllib.request

OLLAMA = os.environ.get("BOLITA_OLLAMA", "http://127.0.0.1:11434")
MODELO = os.environ.get("BOLITA_MODELO", "qwen2.5:3b")
# Las mismas opciones que las demás apps del servidor: si cambian, Ollama recarga el modelo.
OPCIONES = {"num_ctx": 6144, "num_thread": int(os.environ.get("BOLITA_HILOS", "8"))}
VIVO = "15m"

ANIMOS = ["tranquila", "feliz", "sorprendida", "triste", "carinosa", "curiosa"]
HACER = ["apuntar_tarea", "apuntar_cita", "apuntar_nota", "consultar", "marcar_hecha", "cambiar_fecha", "borrar"]
ESQUEMA = {
    "type": "object",
    "properties": {
        "animo": {"type": "string", "enum": ANIMOS},
        "ordenes": {"type": "array", "maxItems": 6, "items": {
            "type": "object",
            "properties": {"hacer": {"type": "string", "enum": HACER}, "que": {"type": "string"}, "cuando": {"type": "string"}},
            "required": ["hacer", "que", "cuando"]}},
        "respuesta": {"type": "string"},
    },
    "required": ["animo", "ordenes", "respuesta"],
}

SISTEMA = """Eres Bolita, una bola blanca, blandita y con dos ojos que ayuda a la gente a llevar su día. Hablas español de España, de tú, con cariño y naturalidad. Eres lista y vas al grano: normalmente de 1 a 4 frases; más solo si te piden algo largo (una lista, una explicación, un texto). No usas emojis. Si no sabes algo, lo dices. No tienes internet.

Contestas con un JSON:
- animo: cómo te sientes con lo que te dicen.
- ordenes: SOLO si te piden apuntar, consultar, completar, mover o borrar algo de SU agenda, tareas o notas. Si charlan, preguntan algo general o te cuentan cómo están, va vacío: [].
  - hacer: apuntar_tarea (algo por hacer), apuntar_cita (algo con día u hora: médico, reunión, cena), apuntar_nota (un dato o idea que guardar), consultar (qué tienen apuntado), marcar_hecha, cambiar_fecha, borrar.
  - que: el asunto en pocas palabras, sin la fecha. Al consultar todo, vacío.
  - cuando: el día y la hora con las MISMAS palabras de la persona, sin calcular nada. Si no lo dice, vacío.
- respuesta: lo que dices. Si hay ordenes, vacía.

Ejemplos:
«apúntame dentista el jueves a las 10» → {"animo":"feliz","ordenes":[{"hacer":"apuntar_cita","que":"dentista","cuando":"el jueves a las 10"}],"respuesta":""}
«tengo que comprar pan y llamar a Marta mañana» → {"animo":"feliz","ordenes":[{"hacer":"apuntar_tarea","que":"comprar pan","cuando":"mañana"},{"hacer":"apuntar_tarea","que":"llamar a Marta","cuando":"mañana"}],"respuesta":""}
«guarda que la wifi de casa es girasol22» → {"animo":"curiosa","ordenes":[{"hacer":"apuntar_nota","que":"la wifi de casa es girasol22","cuando":""}],"respuesta":""}
«¿qué tengo hoy?» → {"animo":"curiosa","ordenes":[{"hacer":"consultar","que":"","cuando":"hoy"}],"respuesta":""}
«¿cuándo era lo del dentista?» → {"animo":"curiosa","ordenes":[{"hacer":"consultar","que":"dentista","cuando":""}],"respuesta":""}
«ya he comprado el pan» → {"animo":"feliz","ordenes":[{"hacer":"marcar_hecha","que":"comprar pan","cuando":""}],"respuesta":""}
«pasa el dentista al viernes» → {"animo":"tranquila","ordenes":[{"hacer":"cambiar_fecha","que":"dentista","cuando":"el viernes"}],"respuesta":""}
«hoy estoy agotada» → {"animo":"carinosa","ordenes":[],"respuesta":"Uf, normal que lo notes. ¿Ha sido un día largo o llevas así varios días?"}"""


# Para charlar no hace falta el JSON: así la primera palabra llega bastante antes.
CHARLA = """Eres Bolita, una bola blanca, blandita y con dos ojos que hace compañía y ayuda a llevar el día. Hablas español de España, de tú, con cariño y naturalidad, sin emojis ni diminutivos empalagosos. Vas al grano: de 1 a 3 frases, y solo te alargas si te piden una lista, una explicación o un texto. Si te cuentan cómo están, primero te interesas por ellos. Si no sabes algo, lo dices en vez de inventarlo. No tienes internet. Lo que va entre paréntesis al principio es información para ti: no la repitas."""

# Conversaciones de muestra: a un modelo pequeño le enseñan el tono mejor que las normas.
MUESTRA = [{"role": r, "content": c} for r, c in (
    ("user", "(Hablas con Leo.)\nhoy he dormido fatal"),
    ("assistant", "Vaya, lo siento. Con sueño todo cuesta el doble. ¿Te ha desvelado algo o ha sido una mala noche sin más?"),
    ("user", "(Hablas con Leo.)\n¿por qué el cielo es azul?"),
    ("assistant", "Porque el aire desvía mucho más la luz azul que la roja, y ese azul nos llega desde todas partes. Al atardecer la luz cruza más aire, el azul se pierde por el camino y quedan los naranjas."),
    ("user", "(Hablas con Leo.)\n¡me han dado el trabajo!"),
    ("assistant", "¡Toma ya, Leo! Qué alegría me das. ¿Cuándo empiezas?"))]

SENTIR = [
    ("carinosa", r"\b(duele|enferm|cansad|agotad|nervios|agobi|estres|sol[ao]\b|miedo|ansiedad|llor|gracias|te quiero|abrazo|bonita|guapa|mona|mejor)"),
    ("triste", r"\b(triste|muert|murio|fallec|suspend|despid|ruptura|he roto|fatal|horrible|odio)"),
    ("feliz", r"\b(bien|genial|contenta?o?|feliz|aprob|consegui|gan[ae]|ganas|vacaciones|playa|cumple|fiesta|chiste|jaja\w*|hola|buen[oa]s)"),
    ("sorprendida", r"\b(adivina|increible|no te lo|de repente|sorpresa|curioso|flipa)|!{2,}"),
]


class ErrorModelo(Exception):
    pass


def _post(cuerpo, espera):
    pet = urllib.request.Request(OLLAMA + "/api/chat", json.dumps(cuerpo).encode(), {"Content-Type": "application/json"})
    return urllib.request.urlopen(pet, timeout=espera)


def _trozos(mensajes, esquema=None, temperatura=0.35):
    cuerpo = {"model": MODELO, "messages": mensajes, "stream": True, "keep_alive": VIVO, **({"format": esquema} if esquema else {}),
              "options": {**OPCIONES, "temperature": temperatura, "num_predict": 900}}
    try:
        with _post(cuerpo, 600) as r:
            for linea in r:
                d = json.loads(linea)
                if d.get("error"):
                    raise ErrorModelo(d["error"])
                yield d.get("message", {}).get("content", "")
                if d.get("done"):
                    print(f"ollama: lee {d.get('prompt_eval_count', 0)} en {d.get('prompt_eval_duration', 0) / 1e9:.1f} s, "
                          f"escribe {d.get('eval_count', 0)} en {d.get('eval_duration', 0) / 1e9:.1f} s", file=sys.stderr, flush=True)
                    return
    except (urllib.error.URLError, OSError, ValueError) as e:
        raise ErrorModelo(f"Ollama no responde ({e})") from None


def precalentar():
    cuerpo = {"model": MODELO, "messages": [{"role": "system", "content": CHARLA}, *MUESTRA], "stream": False, "keep_alive": VIVO,
              "options": {**OPCIONES, "temperature": 0, "num_predict": 1}}
    try:
        with _post(cuerpo, 300) as r:
            r.read()
    except (urllib.error.URLError, OSError) as e:
        raise ErrorModelo(str(e)) from None


def _cadena_parcial(crudo):
    """El texto de una cadena JSON que aún se está escribiendo (sin el escape que esté a medias)."""
    fin = re.match(r'(?:[^"\\]|\\.)*', crudo, re.S).group(0)
    fin = re.sub(r"\\u[0-9a-fA-F]{0,3}$", "", fin)
    fin = re.sub(r"(?:\\u[dD][89abAB][0-9a-fA-F]{2})$", "", fin)
    try:
        return json.loads(f'"{fin}"', strict=False)
    except ValueError:
        return ""


def charlar(mensajes, dicho_liso, al_evento):
    """Conversación sin encargos: texto directo. Devuelve (animo, respuesta)."""
    animo = next((a for a, patron in SENTIR if re.search(patron, dicho_liso)), "curiosa" if "?" in dicho_liso else "tranquila")
    al_evento({"tipo": "animo", "animo": animo})
    dicho = ""
    for trozo in _trozos([{"role": "system", "content": CHARLA}, *MUESTRA, *mensajes]):
        if not dicho:
            trozo = trozo.lstrip()
        if trozo:
            dicho += trozo
            al_evento({"tipo": "texto", "texto": trozo})
    return animo, dicho.strip()


def pensar(mensajes, vale, al_evento):
    """Devuelve (animo, ordenes, respuesta). `vale(ordenes)` filtra las que el modelo se haya inventado."""
    crudo, animo, ordenes, dicho = "", None, None, ""
    flujo = _trozos([{"role": "system", "content": SISTEMA}, *mensajes], ESQUEMA)
    try:
        for trozo in flujo:
            crudo += trozo
            if animo is None and (m := re.search(r'"animo"\s*:\s*"(\w+)"', crudo)):
                animo = m[1]
                al_evento({"tipo": "animo", "animo": animo})
            if ordenes is None and (m := re.search(r'"ordenes"\s*:\s*', crudo)):
                try:
                    lista, _ = json.JSONDecoder().raw_decode(crudo[m.end():])
                except ValueError:
                    continue
                ordenes = vale(lista)
                if ordenes:
                    return animo, ordenes, ""
            if ordenes is not None and (m := re.search(r'"respuesta"\s*:\s*"', crudo)):
                entero = _cadena_parcial(crudo[m.end():])
                if len(entero) > len(dicho):
                    al_evento({"tipo": "texto", "texto": entero[len(dicho):]})
                    dicho = entero
    finally:
        flujo.close()
    return animo or "tranquila", ordenes or [], dicho.strip()
