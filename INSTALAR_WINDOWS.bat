@echo off
title Instalar Calendar PA Alert
echo.
echo ============================================
echo   Calendar PA Alert - Instalacao Windows
echo ============================================
echo.
python --version >nul 2>&1
if errorlevel 1 (
    echo [ERRO] Python nao encontrado.
    echo Instale em https://www.python.org/downloads/
    echo Marque "Add Python to PATH".
    pause & exit /b 1
)
echo A instalar dependencias...
pip install -r requirements.txt pyinstaller --quiet
echo A compilar executavel...
pyinstaller --onefile --noconsole --name "CalendarPA_Alert" ^
  --add-data "config.json;." ^
  --add-data "alert.wav;." ^
  --hidden-import googleapiclient ^
  --hidden-import google_auth_oauthlib ^
  calendar_pa_gui.py
if errorlevel 1 ( echo [ERRO] Compilacao falhou. & pause & exit /b 1 )
echo.
echo ============================================
echo   CONCLUIDO: dist\CalendarPA_Alert.exe
echo ============================================
pause
