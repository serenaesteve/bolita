# Bolita

Una bola blanca en 3D, con dos ojos y mofletes, que charla contigo y te lleva el día. Le hablas como te salga y ella responde, por escrito y en voz alta, y te apunta las tareas, las citas y las notas.

## Qué hace

- **Charla** contigo con un modelo que funciona en tu propio servidor.
- **Apunta lo que le dices**: «dentista el jueves a las 10», «tengo que comprar pan y llamar a Marta mañana», «guarda que la wifi es…». También consulta, marca como hecho, cambia de día y borra, siempre con «Deshacer».
- **Tiene cuerpo**: se aplasta si la tocas, sigue el cursor, se come tus mensajes, piensa, se alegra, aparta la vista mientras escribes la contraseña y se duerme si la dejas sola.
- **Habla y escucha**, con tres voces para elegir, y se le puede quitar la voz con un botón.
- **Avisa** de las citas unos minutos antes, con la página abierta.

## Cómo funciona

1. Los encargos claros los entiende el código (`api/atajos.py`), sin esperar al modelo.
2. Los que se dicen de otra forma los interpreta el modelo, que solo contesta qué hay que hacer y sobre qué.
3. Las fechas las calcula siempre el código (`api/fechas.py`), y también escribe la confirmación. Así Bolita nunca dice que ha apuntado algo que no ha apuntado.
4. Lo demás es charla, y la respuesta va apareciendo según se escribe.

El cuerpo es una esfera de Three.js deformada en el shader y movida con muelles (`web/js/cuerpo.js`). La base de datos es SBD, embebida. Las charlas y la agenda se guardan cifradas (AES-256-GCM) con una clave propia de cada cuenta.

## Ponerla en marcha

Necesita Python 3.10 o posterior, el paquete `cryptography` y [Ollama](https://ollama.com) con `qwen2.5:3b`.

```
ollama pull qwen2.5:3b
python3 servidor.py
```

Se abre en http://127.0.0.1:8118.

| Variable | Para qué | Por defecto |
|---|---|---|
| `BOLITA_MODELO` | El modelo de Ollama | `qwen2.5:3b` |
| `BOLITA_OLLAMA` | Dónde está Ollama | `http://127.0.0.1:11434` |
| `BOLITA_VOZ` | Servicio de voz (Kokoro, en la carpeta `voz`), opcional | `http://127.0.0.1:8119` |
| `BOLITA_OIDO` | Servicio de oído (Whisper), opcional | `http://127.0.0.1:8113` |

## Pruebas

```
python3 -m unittest pruebas.test_bolita
python3 pruebas/navegador.py capturas     # necesita Playwright
```

Usan un Ollama simulado, así que no hace falta el modelo.
