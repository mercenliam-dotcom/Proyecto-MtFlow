@echo off
setlocal
rem Lanza el servicio de clasificacion (FastAPI + uvicorn) en http://127.0.0.1:8001.
rem Si el entorno .venv-ml falta o se copio desde otro equipo, lo crea de nuevo.
title MTFlow - Servicio ML
set "RAIZ=%~dp0"
set "VENV=%RAIZ%.venv-ml"
set "PY=%VENV%\Scripts\python.exe"

"%PY%" -c "import importlib.util as u, sys; sys.exit(0 if all(u.find_spec(m) for m in ('fastapi', 'uvicorn', 'tensorflow', 'keras')) else 1)" >nul 2>&1
if not errorlevel 1 goto entorno_listo
echo Preparando el entorno .venv-ml con TensorFlow (solo la primera vez, puede tardar 10 minutos)...
call :buscar_python || goto fallo
%PYBASE% -m venv --clear "%VENV%" || goto fallo
"%PY%" -m pip install --upgrade pip || goto fallo
"%PY%" -m pip install -r "%RAIZ%ml_service\requirements.txt" -r "%RAIZ%ml_service\requirements-modelo.txt" || goto fallo

:entorno_listo
"%PY%" "%RAIZ%scripts\preparar_env.py" || goto fallo
cd /d "%RAIZ%ml_service"
echo Servicio ML en http://127.0.0.1:8001   (Ctrl+C para detener)
"%PY%" -m uvicorn app.main:app --host 127.0.0.1 --port 8001
pause
exit /b 0

:buscar_python
rem TensorFlow 2.21 necesita Python 3.12; si no esta, se intenta con el que haya.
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
