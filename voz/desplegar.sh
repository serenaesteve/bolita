#!/bin/bash
# Instala o actualiza la voz de Bolita (Kokoro) como servicio local.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"
DIR=/opt/bolita-voz
MODELOS=https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0
mkdir -p $DIR/modelos
[ -d $DIR/venv ] || { python3 -m venv $DIR/venv && $DIR/venv/bin/pip install -q kokoro-onnx==0.7.0; }
for f in kokoro-v1.0.onnx voices-v1.0.bin; do [ -s $DIR/modelos/$f ] || curl -sSfL -o $DIR/modelos/$f $MODELOS/$f; done
install -m 644 servicio.py $DIR/servicio.py
install -m 644 bolita-voz.service /etc/systemd/system/bolita-voz.service
systemctl daemon-reload
systemctl enable bolita-voz >/dev/null 2>&1
systemctl restart bolita-voz
for _ in $(seq 20); do sleep 1; curl -s -o /dev/null -m 1 http://127.0.0.1:8119/ && break; done
systemctl is-active bolita-voz
