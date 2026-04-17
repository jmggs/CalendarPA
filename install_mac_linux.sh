#!/bin/bash
set -e
echo "=== CalendarPA Alert — Instalação macOS/Linux ==="
echo

# Verificar Python
python3 --version >/dev/null 2>&1 || { echo "ERRO: Python 3 não encontrado."; exit 1; }

echo "A instalar dependências..."
pip3 install -r requirements.txt pyinstaller

echo "A compilar executável..."
pyinstaller --onefile --noconsole --name "CalendarPA_Alert" \
  --add-data "config.json:." \
  --add-data "alert.wav:." \
  --hidden-import googleapiclient \
  --hidden-import google_auth_oauthlib \
  calendar_pa_gui.py

echo
echo "=== Concluído: dist/CalendarPA_Alert ==="
echo "Execute com: ./dist/CalendarPA_Alert"
