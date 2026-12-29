import json
import os
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from datetime import datetime

os.environ["BOLITA_ITERACIONES"] = "1000"
os.environ["BOLITA_SILENCIO"] = "1"

from api import atajos, fechas, ia  # noqa: E402
from api.bolita import Bolita  # noqa: E402
from pruebas import ollama_falso  # noqa: E402
from servidor import crear_servidor  # noqa: E402

MARTES = datetime(2026, 12, 29, 12, 10)


class Fechas(unittest.TestCase):
    def test_frases(self):
        for frase, fecha, hora in [
            ("el jueves a las 10", "2026-12-31", "10:00"), ("mañana por la mañana", "2026-12-30", None),
            ("mañana a las 9 y media", "2026-12-30", "09:30"), ("a las 5", "2026-12-29", "17:00"),
            ("a las 10 menos cuarto de la noche", "2026-12-29", "21:45"), ("el 15 a las 12", "2027-01-15", "12:00"),
            ("dentro de media hora", "2026-12-29", "12:40"), ("el lunes de la semana que viene", "2027-01-04", None),
            ("el viernes a las ocho de la tarde", "2027-01-01", "20:00"), ("hoy a las 12 de la noche", "2026-12-30", "00:00"),
            ("el 31 de febrero", None, None), ("comprar pan", None, None)]:
            r = fechas.entender(frase, MARTES)
            self.assertEqual((r["fecha"], r["hora"]), (fecha, hora), frase)


class Atajos(unittest.TestCase):
    def test_claros_y_dudosos(self):
        cosas = [{"texto": t} for t in ("Dentista", "Comprar pan", "Llamar a Marta", "Llamar al banco")]
        buscar = lambda que, _: Bolita._buscar(cosas, que)  # noqa: E731
        T, C, N = "apuntar_tarea", "apuntar_cita", "apuntar_nota"
        for frase, espera in [
            ("Apúntame dentista el jueves a las 10", [(C, "dentista", "el jueves a las 10")]),
            ("tengo que comprar pan y llamar a Marta mañana", [(T, "comprar pan", "mañana"), (T, "llamar a Marta", "mañana")]),
            ("tengo que comprar pan y leche", [(T, "comprar pan y leche", "")]),
            ("Bolita, recuérdame sacar la basura esta noche", [(T, "sacar la basura", "esta noche")]),
            ("guarda que la wifi de casa es girasol22", [(N, "la wifi de casa es girasol22", "")]),
            ("tengo reunión con Luis el viernes a las 12", [(C, "reunión con Luis", "el viernes a las 12")]),
            ("¿Qué tengo hoy?", [("consultar", "", "hoy")]), ("¿qué tengo esta semana?", [("consultar", "", "esta semana")]),
            ("mis tareas pendientes", [("consultar", "", "")]), ("¿cuándo es el dentista?", [("consultar", "dentista", "")]),
            ("ya he comprado el pan", [("marcar_hecha", "comprado el pan", "")]), ("borra lo del dentista", [("borrar", "lo del dentista", "")]),
            ("pasa el dentista al viernes", [("cambiar_fecha", "el dentista", "al viernes")]),
            ("¿me puedes apuntar lo de llevar el coche al taller, el lunes sobre las 9?", [(T, "llevar el coche al taller", "el lunes sobre las 9")]),
            ("¿puedes recordarme regar las plantas mañana?", [(T, "regar las plantas", "mañana")]),
            ("¿puedes cambiar el dentista al lunes?", [("cambiar_fecha", "el dentista", "al lunes")]),
            # estas son para la IA
            ("¿me puedes recordar cómo se hace una tortilla?", None), ("quiero cambiar de trabajo", None), ("¿puedes guardar un secreto?", None),
            ("mañana voy a la playa, qué ganas", None), ("¿qué tengo que estudiar para ser médico?", None), ("hola", None),
            ("¿cuándo es la feria de Sevilla?", None), ("tengo un examen el viernes y estoy de los nervios", None),
            ("ya he llamado", None), ("recuérdame cómo se hace una tortilla", None), ("cuéntame un chiste", None),
            ("ya he llegado a casa", None), ("borra todo", None), ("¿qué hay de comer?", None), ("tengo hambre", None)]:
            with self.subTest(frase):
                r = atajos.entender(frase, buscar, MARTES)
                self.assertEqual(r and [(o["hacer"], o["que"], o["cuando"]) for o in r], espera, frase)


class Web(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.falso = ollama_falso.arrancar()
        ia.OLLAMA = f"http://127.0.0.1:{cls.falso.server_port}"
        cls.dir = tempfile.TemporaryDirectory()
        cls.srv, cls.app, cls.bd = crear_servidor(cls.dir.name, puerto=0)
        for s in (cls.falso, cls.srv):
            threading.Thread(target=s.serve_forever, daemon=True).start()
        cls.app.hoy = staticmethod(lambda: MARTES)
        cls.app.limite_registro.maximo = 99

    @classmethod
    def tearDownClass(cls):
        for s in (cls.srv, cls.falso):
            s.shutdown()
            s.server_close()
        cls.bd.cerrar()
        cls.dir.cleanup()

    def pedir(self, metodo, ruta, datos=None, galleta=None, cabecera=True):
        pet = urllib.request.Request(f"http://127.0.0.1:{self.srv.server_port}{ruta}", method=metodo,
                                     data=json.dumps(datos).encode() if datos is not None else None)
        if cabecera:
            pet.add_header("X-Bolita", "1")
        if galleta:
            pet.add_header("Cookie", galleta)
        try:
            with urllib.request.urlopen(pet) as r:
                self.galleta = (r.headers.get("Set-Cookie") or "").split(";")[0]
                return r.status, r.read().decode()
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode()

    def cuenta(self, correo):
        estado, cuerpo = self.pedir("POST", "/api/registro", {"nombre": "Ana", "correo": correo, "contrasena": "secreta123"})
        self.assertEqual(estado, 200, cuerpo)
        return self.galleta, json.loads(cuerpo)["rescate"]

    def decir(self, g, texto, conv=None):
        estado, cuerpo = self.pedir("POST", "/api/chat", {"texto": texto, "conversacion": conv}, g)
        self.assertEqual(estado, 200, cuerpo)
        ev = [json.loads(x) for x in cuerpo.splitlines()]
        self.assertEqual(ev[-1]["tipo"], "fin", ev)
        hecho = next((e for e in ev if e["tipo"] == "hecho"), None)
        return (hecho["texto"] if hecho else "".join(e["texto"] for e in ev if e["tipo"] == "texto")), hecho, ev[-1]["conversacion"]

    def cosas(self, g):
        return json.loads(self.pedir("GET", "/api/cosas", galleta=g)[1])["cosas"]

    def test_un_dia_entero(self):
        self._dia('dia@ejemplo.com')

    def test_un_dia_entero_con_la_ia(self):
        directo, atajos.entender = atajos.entender, lambda *a: None
        try:
            self._dia('dia2@ejemplo.com')
        finally:
            atajos.entender = directo

    def _dia(self, correo):
        g, _ = self.cuenta(correo)
        t, _, conv = self.decir(g, "apúntame dentista el jueves a las 10")
        self.assertEqual(t, "Apuntado: dentista, pasado mañana a las 10:00.")
        self.assertEqual(self.decir(g, "tengo que comprar pan y llamar a Marta mañana", conv)[0], "Apuntado: comprar pan y llamar a Marta, mañana.")
        self.decir(g, "guarda que la wifi es girasol22", conv)
        self.assertEqual([(c["tipo"], c["fecha"], c["hora"]) for c in self.cosas(g)],
                         [("cita", "2026-12-31", "10:00"), ("tarea", "2026-12-30", None), ("tarea", "2026-12-30", None), ("nota", None, None)])
        self.assertEqual(self.decir(g, "¿qué tengo hoy?", conv)[0], "No tienes nada apuntado para hoy.")
        self.assertIn("pasado mañana a las 10:00", self.decir(g, "¿cuándo era lo del dentista?", conv)[0])
        self.assertIn("¡Una cosa menos!", self.decir(g, "ya he comprado el pan", conv)[0])
        t, hecho, _ = self.decir(g, "pasa el dentista al viernes", conv)
        self.assertEqual(t, "Cambiado: «Dentista» pasa al viernes 1 de enero a las 10:00.")
        self.assertEqual(hecho["tarjetas"][0]["antes"]["fecha"], "2026-12-31")
        self.decir(g, "borra la wifi", conv)
        self.assertEqual([c["texto"] for c in self.cosas(g) if not c["hecha"]], ["Dentista", "Llamar a Marta"])
        ms = json.loads(self.pedir("GET", f"/api/conversaciones/{conv}", galleta=g)[1])["mensajes"]
        self.assertEqual(len(ms), 16)

    def test_charlar_no_apunta(self):
        g, _ = self.cuenta("charla@ejemplo.com")
        t, hecho, _ = self.decir(g, "mañana voy a la playa, qué ganas")
        self.assertEqual((t, hecho), ("¡Qué bien! Llévate crema y disfruta del mar.", None))
        self.assertIn("«ganas» de ayudarte.\nCuéntame", self.decir(g, "hola")[0])
        self.assertEqual(self.cosas(g), [])

    def test_cada_cuenta_lo_suyo(self):
        a, _ = self.cuenta("a@ejemplo.com")
        b, _ = self.cuenta("b@ejemplo.com")
        _, _, conv = self.decir(a, "apúntame dentista el jueves a las 10")
        cid = self.cosas(a)[0]["id"]
        self.assertEqual(self.cosas(b), [])
        self.assertEqual(self.pedir("PUT", f"/api/cosas/{cid}", {"hecha": True}, b)[0], 404)
        self.pedir("DELETE", f"/api/cosas/{cid}", {}, b)
        self.assertEqual(len(self.cosas(a)), 1)
        self.assertEqual(self.pedir("GET", f"/api/conversaciones/{conv}", galleta=b)[0], 404)
        self.assertEqual(self.pedir("GET", "/api/cosas")[0], 401)

    def test_cifrado_y_recuperacion(self):
        g, rescate = self.cuenta("cifra@ejemplo.com")
        self.pedir("POST", "/api/cosas", {"tipo": "nota", "texto": "palabrasecretisima"}, g)
        for raiz, _, archivos in os.walk(self.dir.name):
            for a in archivos:
                with open(os.path.join(raiz, a), "rb") as f:
                    self.assertNotIn(b"palabrasecretisima", f.read())
        self.assertEqual(self.pedir("POST", "/api/recuperar", {"correo": "cifra@ejemplo.com", "rescate": rescate, "nueva": "otraclave99"})[0], 200)
        self.assertEqual(self.cosas(self.galleta)[0]["texto"], "palabrasecretisima")
        self.assertEqual(self.pedir("GET", "/api/cosas", galleta=g)[0], 401)
        self.assertEqual(self.pedir("POST", "/api/entrar", {"correo": "cifra@ejemplo.com", "contrasena": "secreta123"})[0], 401)

    def test_puertas(self):
        g, _ = self.cuenta("puerta@ejemplo.com")
        self.assertEqual(self.pedir("POST", "/api/cosas", {"texto": "x"}, g, cabecera=False)[0], 403)
        self.assertEqual(self.pedir("POST", "/api/cosas", {"texto": " "}, g)[0], 400)
        self.assertEqual(self.pedir("POST", "/api/cosas", {"texto": "x", "fecha": "2026-02-31"}, g)[0], 400)
        for ruta in ("/../servidor.py", "/%2e%2e/servidor.py", "/datos/x", "/" + "a" * 5000, "/js/%00"):
            self.assertEqual(self.pedir("GET", ruta)[0], 404)
        self.assertEqual(self.pedir("DELETE", "/api/yo", {"contrasena": "mala"}, g)[0], 401)
        self.assertEqual(self.pedir("DELETE", "/api/yo", {"contrasena": "secreta123"}, g)[0], 200)
        self.assertEqual(self.pedir("GET", "/api/cosas", galleta=g)[0], 401)


if __name__ == "__main__":
    unittest.main()
