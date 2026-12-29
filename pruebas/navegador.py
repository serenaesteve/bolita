"""Recorrido en el navegador con el Ollama de mentira. Uso: python pruebas/navegador.py <carpeta de capturas>"""

import subprocess
import sys
import tempfile
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

RAIZ = Path(__file__).resolve().parent.parent
CAPTURAS = Path(sys.argv[1])
CAPTURAS.mkdir(parents=True, exist_ok=True)
entorno = {"PATH": "/usr/bin:/bin", "BOLITA_OLLAMA": "http://127.0.0.1:9919", "BOLITA_VOZ": "http://127.0.0.1:9", "BOLITA_OIDO": "http://127.0.0.1:9", "BOLITA_ITERACIONES": "1000", "BOLITA_SILENCIO": "1"}
datos = tempfile.TemporaryDirectory()
procesos = [subprocess.Popen(["/usr/bin/python3", str(RAIZ / "pruebas/ollama_falso.py"), "9919"]),
            subprocess.Popen(["/usr/bin/python3", str(RAIZ / "servidor.py"), "--puerto", "9918", "--datos", datos.name, "--sin-copias"], env=entorno)]
time.sleep(1.5)
errores = []


def foto(p, nombre):
    p.screenshot(path=str(CAPTURAS / f"{nombre}.png"))


try:
    with sync_playwright() as pw:
        nav = pw.chromium.launch(args=["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
        p = nav.new_page(viewport={"width": 1280, "height": 800})
        p.set_default_timeout(15000)
        p.on("pageerror", lambda e: errores.append(str(e)))
        p.on("console", lambda m: errores.append(m.text) if m.type == "error" and "503" not in m.text else None)
        p.goto("http://127.0.0.1:9918/")
        p.wait_for_selector("#form-entrar h1")
        p.wait_for_timeout(1800)
        foto(p, "1-entrar")
        p.click("[data-form=registro]")
        p.fill("#form-registro [name=nombre]", "Lucía")
        p.fill("#form-registro [name=correo]", "lucia@ejemplo.com")
        p.fill("#form-registro [name=contrasena]", "secreta123")
        p.wait_for_timeout(1200)
        foto(p, "2-no-mira")
        p.click("#form-registro [type=submit]")
        p.check("#rescate-guardada")
        p.click("#rescate-listo")
        p.wait_for_selector("#saludo:not(:empty)")
        p.wait_for_timeout(900)
        foto(p, "3-inicio")

        def decir(t):
            p.fill("#texto", t)
            p.press("#texto", "Enter")
            p.wait_for_selector(".suyo:last-child:not(:has(.pensando))")
        decir("Apúntame dentista el jueves a las 10")
        p.wait_for_selector(".tarjeta")
        p.wait_for_timeout(1000)
        foto(p, "4-apuntado")
        decir("tengo que comprar pan y llamar a Marta mañana")
        decir("hola, ¿cómo estás?")
        p.wait_for_selector(".suyo:last-child:has-text('¿en qué andas?')")
        decir("ya he comprado el pan")
        assert p.locator(".suyo:last-child .cosa.hecha").count() == 1
        p.click(".suyo:last-child .tarjeta .enlace")
        p.wait_for_selector(".deshecho")
        assert p.locator(".suyo:last-child .cosa.hecha").count() == 0
        p.wait_for_timeout(1000)
        foto(p, "5-charla")
        p.click("#abrir-dia")
        p.wait_for_timeout(600)
        assert p.locator("#dia-cuerpo .cosa").count() == 3
        foto(p, "6-dia")
        p.click("#hoja-dia [data-cerrar]")
        p.set_viewport_size({"width": 390, "height": 844})
        p.wait_for_timeout(1500)
        foto(p, "7-movil-charla")
        assert p.evaluate("document.documentElement.scrollWidth <= innerWidth")
        p.click("#nueva")
        p.wait_for_timeout(1500)
        foto(p, "8-movil-inicio")
        p.set_viewport_size({"width": 1280, "height": 800})
        p.emulate_media(color_scheme="dark")
        p.wait_for_timeout(800)
        c = p.locator("#hueco").bounding_box()
        p.mouse.move(c["x"] + c["width"] * .3, c["y"] + c["height"] * .35)
        p.mouse.down()
        p.wait_for_timeout(500)
        foto(p, "9-oscuro-toque")
        p.mouse.up()
        p.click("#abrir-charlas")
        p.click(".charla-abrir")
        p.wait_for_selector(".suyo .tarjeta")
        nav.close()
    print("ERRORES:", errores if errores else "ninguno")
finally:
    for x in procesos:
        x.terminate()
        x.wait()
    datos.cleanup()
