"""Guarda las salidas de referencia (red en float32, TensorFlow completo) para la CI.

La prueba tests/test_model_quality.py compara el artefacto optimizado contra estas
salidas: si una conversión, una cuantización o un cambio de preprocesado altera
las predicciones más allá de la tolerancia, la CI falla.

Uso (desde ml_service/, con TensorFlow 2.21):  python scripts/generar_referencia.py
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "3")
os.environ.setdefault("CUDA_VISIBLE_DEVICES", "-1")
BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))
sys.path.insert(0, str(BASE / "scripts"))

from app.modelo_tflite import PredictorEfficientNetTFLite  # noqa: E402  (mismo preprocesado)
from optimizar_modelo import a_float32  # noqa: E402

IMAGENES = BASE.parent / "config" / "demo" / "referencias"
SALIDA = BASE / "tests" / "referencia" / "salidas_fp32.json"


def main() -> int:
    import numpy as np
    import tensorflow as tf

    bundle = BASE / "modelos" / "efficientnet_b0_v3"
    modelo = a_float32(tf.keras.models.load_model(bundle / "MTFlow_EfficientNetB0_v3.keras",
                                                  compile=False, safe_mode=True))
    filas = []
    for ruta in sorted(IMAGENES.glob("*.jpg")):
        x = PredictorEfficientNetTFLite.preparar_bytes(ruta.read_bytes())
        p = modelo(x, training=False).numpy()[0].astype(np.float64)
        filas.append({"imagen": ruta.name, "probabilidades": [round(float(v), 6) for v in p]})
    SALIDA.write_text(json.dumps({"modelo_sha256": (bundle / "model_sha256.txt").read_text().strip(),
                                  "calculo": "Keras 3 / TensorFlow 2.21, política float32",
                                  "carpeta": "config/demo/referencias", "salidas": filas},
                                 indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{len(filas)} salidas de referencia -> {SALIDA.relative_to(BASE)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
