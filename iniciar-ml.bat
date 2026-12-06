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
rem TensorFlow 2.21 no tiene version para Python 3.13 o superior: se exige 3.12.
for %%V in ("py -3.12" "python") do (
  %%~V -c "import sys; sys.exit(0 if sys.version_info[:2] == (3, 12) else 1)" >nul 2>&1 && (set "PYBASE=%%~V" & exit /b 0)
)
echo El servicio ML necesita Python 3.12 (TensorFlow no funciona con versiones mas nuevas).
echo Instala Python 3.12 desde https://www.python.org/downloads/release/python-31210/
echo (puede convivir con el Python que ya tienes) y vuelve a abrir este archivo.
exit /b 1

:fallo
echo.
echo Algo fallo. Revisa el mensaje de arriba.
pause
exit /b 1
