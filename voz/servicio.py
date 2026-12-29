"""La voz de Bolita: Kokoro en local, solo en 127.0.0.1. No guarda ni el texto ni el audio.

    POST /voz {"texto": "...", "voz": "dora"|"clara"|"luna"} → {"audio": mp3 en base64, "dura": segundos}

Necesita kokoro-onnx, ffmpeg y, en ./modelos, kokoro-v1.0.onnx y voices-v1.0.bin.
"""

import base64
import json
import re
import subprocess
import threading
import time
from collections import OrderedDict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import numpy as np
import onnxruntime
from kokoro_onnx import Kokoro

MODELOS = Path(__file__).resolve().parent / "modelos"
PUERTO = 8119
MAX_TEXTO = 420

_opciones = onnxruntime.SessionOptions()
_opciones.intra_op_num_threads = 6
kokoro = Kokoro.from_session(
    onnxruntime.InferenceSession(str(MODELOS / "kokoro-v1.0.onnx"), _opciones, providers=["CPUExecutionProvider"]),
    str(MODELOS / "voices-v1.0.bin"))
_dora, _heart, _bella = (kokoro.get_voice_style(v) for v in ("ef_dora", "af_heart", "af_bella"))
VOCES = {"dora": _dora, "clara": _dora * .6 + _heart * .4, "luna": _dora * .6 + _bella * .4}
cerrojo = threading.Lock()
cache = OrderedDict()

HORAS = "doce una dos tres cuatro cinco seis siete ocho nueve diez once".split()


def _hora(m):
    h, minutos = int(m[1]), int(m[2])
    if h > 23 or minutos > 59:
        return m[0]
    dicho = HORAS[h % 12] + {0: "", 15: " y cuarto", 30: " y media"}.get(minutos, f" y {minutos}")
    if h == 0:
        return dicho + " de la noche"
    return dicho + (" de la tarde" if 13 <= h < 21 else " de la noche" if h >= 21 else "")


def para_leer(t):
    t = re.sub(r"\b(\d{1,2}):(\d\d)\b", _hora, t)
    t = re.sub(r"https?://\S+", "un enlace", t)
    t = re.sub(r"^\s*(?:[-•]|\d+[.)])\s+", "", t, flags=re.M)
    t = re.sub(r"[*_`#>«»“”\"]+", "", t).replace("—", ", ").replace("–", ", ").replace("·", ", ")
    return re.sub(r"\s+", " ", t).strip()[:MAX_TEXTO]


def hablar(texto, voz):
    clave = (voz, texto)
    with cerrojo:
        if clave not in cache:
            audio, frecuencia = kokoro.create(texto, voice=VOCES[voz], speed=1.05, lang="es")
            pcm = (np.clip(audio * 1.25, -1, 1) * 32767).astype(np.int16).tobytes()
            mp3 = subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-f", "s16le", "-ar", str(frecuencia), "-ac", "1", "-i", "-",
                                  "-codec:a", "libmp3lame", "-b:a", "80k", "-f", "mp3", "-"], input=pcm, capture_output=True, check=True).stdout
            cache[clave] = {"audio": base64.b64encode(mp3).decode(), "dura": round(len(audio) / frecuencia, 2)}
            if len(cache) > 100:
                cache.popitem(last=False)
        return cache[clave]


class Manejador(BaseHTTPRequestHandler):
    def responder(self, codigo, datos):
        cuerpo = json.dumps(datos, ensure_ascii=False).encode()
        self.send_response(codigo)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(cuerpo)))
        self.end_headers()
        self.wfile.write(cuerpo)

    def do_POST(self):
        largo = int(self.headers.get("Content-Length") or 0)
        if self.path != "/voz" or not 0 < largo < 20_000:
            return self.responder(404, {"error": "ruta"})
        inicio = time.time()
        try:
            e = json.loads(self.rfile.read(largo))
            texto = para_leer(str(e.get("texto", "")))
            if not texto:
                return self.responder(400, {"error": "vacío"})
            r = hablar(texto, e.get("voz") if e.get("voz") in VOCES else "dora")
            print(f"{len(texto)} letras, {r['dura']} s de audio en {time.time() - inicio:.2f} s", flush=True)
            return self.responder(200, r)
        except Exception as err:  # noqa: BLE001
            print("fallo:", type(err).__name__, flush=True)
            return self.responder(500, {"error": "fallo"})

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    hablar("Hola.", "dora")
    print(f"La voz de Bolita, en 127.0.0.1:{PUERTO}", flush=True)
    ThreadingHTTPServer(("127.0.0.1", PUERTO), Manejador).serve_forever()
