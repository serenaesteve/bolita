"""Un Ollama de mentira para probar sin gastar el servidor: contesta según lo que se le diga."""

import json
import re
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

GUION = [
    (r"borra", "tranquila", [("borrar", "wifi", "")], ""),
    (r"dentista el jueves", "feliz", [("apuntar_cita", "dentista", "el jueves a las 10")], ""),
    (r"comprar pan y llamar", "feliz", [("apuntar_tarea", "comprar pan", "mañana"), ("apuntar_tarea", "llamar a Marta", "mañana")], ""),
    (r"wifi", "curiosa", [("apuntar_nota", "la wifi es girasol22", "")], ""),
    (r"qué tengo hoy", "curiosa", [("consultar", "", "hoy")], ""),
    (r"cuándo era", "curiosa", [("consultar", "dentista", "")], ""),
    (r"ya he comprado", "feliz", [("marcar_hecha", "comprar pan", "")], ""),
    (r"pasa el dentista", "tranquila", [("cambiar_fecha", "dentista", "el viernes")], ""),
    # el modelo se inventa un encargo: el código lo tiene que parar
    (r"voy a la playa", "feliz", [("apuntar_cita", "playa", "mañana")], "¡Qué bien! Llévate crema y disfruta del mar."),
]


class Falso(BaseHTTPRequestHandler):
    pausa = 0.0

    def log_message(self, *a):
        pass

    def do_POST(self):
        pet = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        ultimo = pet["messages"][-1]["content"].split("\n", 1)[-1].lower()
        animo, ordenes, resp = "carinosa", [], "Aquí estoy, blandita y con «ganas» de ayudarte.\nCuéntame: ¿en qué andas?"
        for patron, a, o, r in GUION:
            if re.search(patron, ultimo):
                animo, ordenes, resp = a, [dict(zip(("hacer", "que", "cuando"), x)) for x in o], r
                break
        crudo = json.dumps({"animo": animo, "ordenes": ordenes, "respuesta": resp}) if pet.get("format") else resp
        self.send_response(200)
        self.end_headers()
        try:
            for i in range(0, len(crudo), 5):
                self.wfile.write(json.dumps({"message": {"content": crudo[i:i + 5]}}).encode() + b"\n")
                self.wfile.flush()
                time.sleep(self.pausa)
            self.wfile.write(json.dumps({"message": {"content": ""}, "done": True}).encode() + b"\n")
        except OSError:
            pass


def arrancar(puerto=0, pausa=0.0):
    return ThreadingHTTPServer(("127.0.0.1", puerto), type("F", (Falso,), {"pausa": pausa}))


if __name__ == "__main__":
    arrancar(int(sys.argv[1]), 0.02).serve_forever()
