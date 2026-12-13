"""Exporta EfficientNetB0 v3 a TensorFlow Lite (y ONNX si tf2onnx está disponible).

Genera, junto al bundle Keras, la carpeta ``optimizado/`` con:
  mtflow_v3_fp32.tflite       conversión directa, sin cuantizar (referencia)
  mtflow_v3_fp16.tflite       pesos en float16
  mtflow_v3_int8din.tflite    cuantización post-entrenamiento de rango dinámico
                              (pesos int8, activaciones float)  <- artefacto elegido
  mtflow_v3_fp32.onnx         solo si tf2onnx está instalado (comparación)
  sha256.json                 huellas para verificar en el servicio y en la CI

El modelo exportado tiene DOS salidas: el embedding de global_average_pooling2d
(1280 valores, lo usa el detector OOD) y las siete probabilidades. Así el servicio
optimizado conserva exactamente la misma lógica de abstención que el original.

Uso (desde ml_service/, con el entorno que tiene TensorFlow 2.21):
    python scripts/optimizar_modelo.py
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "2")
os.environ.setdefault("CUDA_VISIBLE_DEVICES", "-1")

BASE = Path(__file__).resolve().parent.parent
BUNDLE = BASE / "modelos" / "efficientnet_b0_v3"
SALIDA = BUNDLE / "optimizado"


def sha256(ruta: Path) -> str:
    h = hashlib.sha256()
    with ruta.open("rb") as f:
        for bloque in iter(lambda: f.read(1 << 20), b""):
            h.update(bloque)
    return h.hexdigest()


def a_float32(modelo):
    """Clona la arquitectura con política float32 y copia los pesos."""
    import keras

    def limpiar(nodo):
        if isinstance(nodo, dict):
            if nodo.get("class_name") == "DTypePolicy":
                return {**nodo, "config": {**nodo.get("config", {}), "name": "float32"}}
            return {k: limpiar(v) for k, v in nodo.items()}
        if isinstance(nodo, list):
            return [limpiar(v) for v in nodo]
        return "float32" if nodo == "mixed_float16" else nodo

    clon = keras.Model.from_config(limpiar(modelo.get_config()))
    clon.set_weights(modelo.get_weights())
    return clon


def main() -> int:
    import tensorflow as tf

    modelo = tf.keras.models.load_model(BUNDLE / "MTFlow_EfficientNetB0_v3.keras",
                                        compile=False, safe_mode=True)
    # El modelo se entrenó con la política mixed_float16 (GPU de Colab). En CPU el
    # float16 no acelera y TFLite no admite esas operaciones: se reconstruye la
    # misma arquitectura en float32 y se copian los pesos (que ya son float32).
    original, modelo = modelo, a_float32(modelo)

    # Grafo solo de inferencia: se omite el bloque "aumentos_train" (identidad fuera
    # del entrenamiento, pero con generadores aleatorios que no se pueden exportar).
    entrada = tf.keras.Input((224, 224, 3), name="image_rgb")
    rasgos = modelo.get_layer("efficientnetb0")(entrada, training=False)
    embedding = modelo.get_layer("global_average_pooling2d")(rasgos)
    probabilidades = modelo.get_layer("styles")(modelo.get_layer("dropout")(embedding, training=False))
    dual = tf.keras.Model(entrada, [embedding, probabilidades], name="mtflow_v3_dual")

    # Comprobación: el grafo reconstruido debe dar lo mismo que el modelo original.
    import numpy as np
    x = np.random.default_rng(42).uniform(0, 255, (1, 224, 224, 3)).astype("float32")
    ref, nuevo = modelo(x, training=False).numpy(), dual(x)[1].numpy()
    diferencia = float(np.max(np.abs(ref - nuevo)))
    if diferencia > 1e-4:
        raise SystemExit(f"El grafo de inferencia no coincide con el modelo float32 ({diferencia})")
    print(f"Grafo de inferencia verificado (dif. máx. {diferencia:.1e}). "
          "La diferencia con el original mixed_float16 se mide en scripts/benchmark.py.")
    del original

    SALIDA.mkdir(parents=True, exist_ok=True)
    huellas = {}
    with tempfile.TemporaryDirectory() as tmp:
        saved = Path(tmp) / "saved_model"
        # Ruta documentada de Keras 3: ExportArchive congela los pesos en el SavedModel.
        dual.export(str(saved), format="tf_saved_model", verbose=False)

        variantes = {
            "mtflow_v3_fp32.tflite": None,
            "mtflow_v3_fp16.tflite": "fp16",
            "mtflow_v3_int8din.tflite": "int8din",
        }
        for nombre, modo in variantes.items():
            conv = tf.lite.TFLiteConverter.from_saved_model(str(saved))
            if modo is not None:
                conv.optimizations = [tf.lite.Optimize.DEFAULT]
            if modo == "fp16":
                conv.target_spec.supported_types = [tf.float16]
            ruta = SALIDA / nombre
            ruta.write_bytes(conv.convert())
            huellas[nombre] = sha256(ruta)
            print(f"{nombre}: {ruta.stat().st_size / 1e6:.2f} MB")

        try:
            import tf2onnx  # noqa: F401
            import subprocess
            ruta = SALIDA / "mtflow_v3_fp32.onnx"
            subprocess.run([sys.executable, "-m", "tf2onnx.convert", "--saved-model", str(saved),
                            "--output", str(ruta), "--opset", "17"], check=True,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            huellas[ruta.name] = sha256(ruta)
            print(f"{ruta.name}: {ruta.stat().st_size / 1e6:.2f} MB")
        except Exception as exc:  # ONNX es opcional: solo para la tabla comparativa
            print(f"ONNX omitido: {exc}")

    huellas["origen_keras_sha256"] = sha256(BUNDLE / "MTFlow_EfficientNetB0_v3.keras")
    (SALIDA / "sha256.json").write_text(json.dumps(huellas, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
