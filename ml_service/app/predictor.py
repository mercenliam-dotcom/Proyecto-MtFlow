"""Predictor local de EfficientNetB0 v3: artefacto TFLite optimizado o Keras original."""
import unicodedata
from . import config

class PredictorNoDisponible(Exception):
    """El modelo no pudo producir una respuesta válida."""

def _clave_nombre(nombre: str) -> str:
    normalizado = unicodedata.normalize("NFKD", nombre).encode("ascii", "ignore").decode()
    return "".join(c for c in normalizado.lower() if c.isalnum())

def cargar_predictor():
    if config.MODO_PREDICTOR != "local":
        raise ValueError("Este servicio solo admite ML_PREDICTOR=local (EfficientNet Keras).")
    if config.MOTOR == "tflite":
        from .modelo_tflite import PredictorEfficientNetTFLite
        return PredictorEfficientNetTFLite(config.MTFLOW_MODEL_DIR, config.MTFLOW_TFLITE,
                                           config.HILOS_INFERENCIA)
    if config.MOTOR == "keras":
        from .modelo_local import PredictorEfficientNetKeras
        return PredictorEfficientNetKeras(config.MTFLOW_MODEL_DIR)
    raise ValueError("ML_MOTOR debe ser 'tflite' o 'keras'.")
