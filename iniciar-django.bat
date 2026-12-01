@echo off
setlocal
rem Lanza Django en http://127.0.0.1:8000. Funciona en cualquier PC y carpeta:
rem si el entorno .venv falta o se copio desde otro equipo, lo crea de nuevo.
title MTFlow - Django
set "RAIZ=%~dp0"
set "VENV=%RAIZ%.venv"
set "PY=%VENV%\Scripts\python.exe"

"%PY%" -c "import django" >nul 2>&1
if not errorlevel 1 goto entorno_listo
echo Preparando el entorno .venv (solo la primera vez, tarda unos minutos)...
call :buscar_python || goto fallo
%PYBASE% -m venv --clear "%VENV%" || goto fallo
"%PY%" -m pip install --upgrade pip || goto fallo
"%PY%" -m pip install -r "%RAIZ%requirements.txt" || goto fallo

:entorno_listo
"%PY%" "%RAIZ%scripts\preparar_env.py" || goto fallo
cd /d "%RAIZ%config"
echo Aplicando migraciones pendientes...
"%PY%" manage.py migrate --noinput || goto fallo
echo.
echo Django en http://127.0.0.1:8000   (Ctrl+C para detener)
"%PY%" manage.py runserver 127.0.0.1:8000
pause
exit /b 0

:buscar_python
for %%V in ("py -3.12" "py -3" "python") do (
  %%~V -c "import sys" >nul 2>&1 && (set "PYBASE=%%~V" & exit /b 0)
)
echo No encuentro Python. Instala Python 3.12 desde https://www.python.org/downloads/
echo marcando "Add python.exe to PATH" y vuelve a abrir este archivo.
exit /b 1

:fallo
echo.
echo Algo fallo. Revisa el mensaje de arriba.
pause
exit /b 1
