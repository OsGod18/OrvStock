@echo off
title Instalador OrvStock

echo =====================================
echo      INSTALANDO ORVSTOCK
echo =====================================
echo.

python --version >nul 2>&1
if errorlevel 1 (
    echo Python no esta instalado.
    echo Instala Python desde:
    echo https://www.python.org/downloads/
    pause
    exit
)

echo Creando entorno virtual...
python -m venv venv

echo.
echo Activando entorno...
call venv\Scripts\activate

echo.
echo Instalando dependencias...
pip install --upgrade pip
pip install -r requirements.txt

echo.
echo =====================================
echo Instalacion finalizada correctamente
echo =====================================
pause