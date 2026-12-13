"""
Servicio de inferencia de MTFlow (ADR-0002).

Contrato:
  GET  /salud       -> {"estado": "ok", "version_modelo": "..."}   (alias: GET /health)
  POST /clasificar  (multipart, campo "imagen", cabecera X-API-Key)  (alias: POST /predict)
                    -> versión, siete confianzas del modelo local, estilo sugerido
                       (E-01…E-07 o E-99), confianza máxima y umbral fijo de 0.60

Este servicio NO está pensado para recibir tráfico del público: solo lo
llama el backend Django, con una clave compartida. Igualmente vuelve a
validar la imagen (defensa en profundidad).
"""
import io
import json
import logging
import secrets
import time
import warnings

from fastapi import Depends, FastAPI, File, Header, HTTPException, Request, UploadFile
from starlette.concurrency import run_in_threadpool
from PIL import Image, UnidentifiedImageError

from . import config
from .predictor import PredictorNoDisponible, cargar_predictor
from .decision import construir_respuesta

# Mensajes del servicio visibles en la terminal de uvicorn (motivo de cada 503)
log = logging.getLogger("mtflow.ml")
if not log.handlers:
    _h = logging.StreamHandler()
    _h.setFormatter(logging.Formatter("%(levelname)s:     [mtflow.ml] %(message)s"))
    log.addHandler(_h)
    log.setLevel(logging.INFO)
    log.propagate = False

if config.LOG_PETICIONES:
    _f = logging.FileHandler(config.LOG_PETICIONES, encoding="utf-8")
    _f.setFormatter(logging.Formatter("%(message)s"))
    log.addHandler(_f)

app = FastAPI(title="MTFlow · servicio de inferencia", docs_url=None, redoc_url=None, openapi_url=None)
predictor = cargar_predictor()
log.info("modelo cargado: %s", predictor.version)


@app.middleware("http")
async def registrar_tiempo(request: Request, call_next):
    """Registra cada petición con su tiempo de respuesta y lo devuelve en una cabecera."""
    inicio = time.perf_counter()
    respuesta = await call_next(request)
    ms = (time.perf_counter() - inicio) * 1000
    respuesta.headers["X-Tiempo-Respuesta-ms"] = f"{ms:.1f}"
    log.info(json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "metodo": request.method,
                         "ruta": request.url.path, "estado": respuesta.status_code,
                         "ms": round(ms, 1)}))
    return respuesta


def verificar_clave(x_api_key: str = Header(default="")):
    if not config.API_KEY or not secrets.compare_digest(x_api_key, config.API_KEY):
        raise HTTPException(status_code=401, detail="No autorizado")


@app.get("/salud")
@app.get("/health")
def salud():
    return {"estado": "ok", "version_modelo": predictor.version,
            "umbral_confianza": config.UMBRAL_CONFIANZA,
            "ood_activo": getattr(predictor, "detector_ood", None) is not None,
            "motor": config.MOTOR}


@app.post("/clasificar", dependencies=[Depends(verificar_clave)])
@app.post("/predict", dependencies=[Depends(verificar_clave)])
async def clasificar(imagen: UploadFile = File(...)):
    datos = await imagen.read(config.MAX_BYTES + 1)
    if not datos or len(datos) > config.MAX_BYTES:
        raise HTTPException(status_code=413, detail="Tamaño no permitido")
    if not (datos.startswith(b"\xff\xd8\xff") or datos.startswith(b"\x89PNG\r\n\x1a\n")):
        raise HTTPException(status_code=415, detail="Solo JPG o PNG")
    Image.MAX_IMAGE_PIXELS = config.MAX_PIXELES
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            img = Image.open(io.BytesIO(datos))
            if img.format not in ("JPEG", "PNG") or getattr(img, "is_animated", False):
                raise HTTPException(status_code=415, detail="Solo JPG o PNG estáticos")
            img.load()
    except HTTPException:
        raise
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError,
            Image.DecompressionBombError, Image.DecompressionBombWarning):
        raise HTTPException(status_code=422, detail="Imagen no válida")
    try:
        # La inferencia es bloqueante: dejar libre el bucle de FastAPI.
        ood = None
        if hasattr(predictor, "analizar_bytes"):
            confianzas, ood = await run_in_threadpool(predictor.analizar_bytes, datos)
        elif hasattr(predictor, "predecir_bytes"):
            confianzas = await run_in_threadpool(predictor.predecir_bytes, datos)
        else:
            confianzas = await run_in_threadpool(predictor.predecir, img)
        respuesta = construir_respuesta(predictor.version, confianzas, ood)
    except PredictorNoDisponible as e:
        # Django muestra "servicio no disponible" y la imagen no se pierde.
        log.warning("clasificar -> 503: %s", e)
        raise HTTPException(status_code=503, detail="Modelo no disponible")
    return respuesta
