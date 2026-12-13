"""Inferencia con el artefacto optimizado (TensorFlow Lite / LiteRT).

Mismo contrato que PredictorEfficientNetKeras: siete probabilidades + embedding
de 1280 valores para el detector OOD, con el preprocesamiento de entrenamiento
(RGB 224x224, Pillow bilinear, orientación EXIF, rango 0..255 sin dividir).

El artefacto se genera con scripts/optimizar_modelo.py y se verifica por SHA-256
antes de cargarlo. No necesita TensorFlow completo: basta ``ai-edge-litert``.
"""
from __future__ import annotations

import hashlib
import io
import json
import threading
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

from .modelo_local import CLASES_LOCALES, validar_puntuaciones
from .predictor import PredictorNoDisponible, _clave_nombre


def _interprete(ruta: Path, hilos: int):
    try:
        from ai_edge_litert.interpreter import Interpreter
    except ImportError:  # entorno con TensorFlow completo (p. ej. .venv-ml)
        from tensorflow.lite import Interpreter
    return Interpreter(model_path=str(ruta), num_threads=hilos)


class PredictorEfficientNetTFLite:
    def __init__(self, directorio: Path, archivo: Path, hilos: int = 2):
        directorio, archivo = Path(directorio), Path(archivo)
        clases = json.loads((directorio / "class_names.json").read_text(encoding="utf-8-sig"))
        mapa = {_clave_nombre(n): c for n, c in CLASES_LOCALES.items()}
        self.codigos = [mapa.get(_clave_nombre(n)) for n in clases]
        if len(self.codigos) != 7 or set(self.codigos) != set(CLASES_LOCALES.values()):
            raise ValueError("El bundle debe contener exactamente los siete estilos.")

        huellas = json.loads((archivo.parent / "sha256.json").read_text(encoding="utf-8"))
        digest = hashlib.sha256(archivo.read_bytes()).hexdigest()
        if digest != huellas.get(archivo.name):
            raise ValueError("La huella SHA-256 del artefacto optimizado no coincide.")
        sha_keras = (directorio / "model_sha256.txt").read_text(encoding="utf-8-sig").strip().lower()
        if huellas.get("origen_keras_sha256") != sha_keras:
            raise ValueError("El artefacto optimizado no proviene del modelo Keras de este bundle.")

        self._interp = _interprete(archivo, hilos)
        self._interp.allocate_tensors()
        entrada = self._interp.get_input_details()[0]
        if list(entrada["shape"]) != [1, 224, 224, 3]:
            raise ValueError("El artefacto no tiene la entrada RGB 224x224 esperada.")
        self._entrada = entrada["index"]
        salidas = {int(d["shape"][-1]): d["index"] for d in self._interp.get_output_details()}
        if set(salidas) != {1280, 7}:
            raise ValueError("El artefacto debe entregar embedding (1280) y probabilidades (7).")
        self._sal_emb, self._sal_prob = salidas[1280], salidas[7]

        variante = archivo.stem.replace("mtflow_v3_", "")  # fp16, int8din, fp32
        self.version = f"efficientnet_b0:v3-tflite-{variante}:{digest}"
        from . import config
        self.detector_ood = None
        if config.OOD_ACTIVO:
            from .ood import DetectorOOD
            # La calibración está ligada al modelo Keras del que se derivó el artefacto.
            self.detector_ood = DetectorOOD(config.OOD_CALIBRACION, sha_keras, clases)
            self.version += f":ood:{self.detector_ood.version[:16]}"
        self._lock = threading.Lock()

    @staticmethod
    def preparar_bytes(datos: bytes) -> np.ndarray:
        with Image.open(io.BytesIO(datos)) as imagen:
            rgb = ImageOps.exif_transpose(imagen).convert("RGB")
            pixels = np.asarray(rgb.resize((224, 224), Image.Resampling.BILINEAR), dtype=np.float32)
        return pixels[None, ...]/ 255.0  # el reescalado está dentro del modelo: SIN /255

    def predecir_bytes(self, datos: bytes) -> dict[str, float]:
        return self.analizar_bytes(datos)[0]

    def analizar_bytes(self, datos: bytes):
        try:
            x = self.preparar_bytes(datos)
            with self._lock:  # un intérprete no admite llamadas simultáneas
                self._interp.set_tensor(self._entrada, x)
                self._interp.invoke()
                probabilidades = self._interp.get_tensor(self._sal_prob)[0].astype(np.float64)
                embedding = self._interp.get_tensor(self._sal_emb)[0].astype(np.float64)
            ood = self.detector_ood.evaluar(embedding) if self.detector_ood is not None else None
            return validar_puntuaciones(probabilidades.tolist(), self.codigos), ood
        except (ValueError, OSError, RuntimeError) as exc:
            raise PredictorNoDisponible(f"Fallo de inferencia TFLite: {exc}") from exc
