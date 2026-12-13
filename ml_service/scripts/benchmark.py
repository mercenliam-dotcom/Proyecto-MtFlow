"""Benchmark del modelo original y de sus versiones optimizadas, en el mismo hardware.

Mide, por variante y en un proceso propio (para que la RAM no se mezcle):
  - tamaño del artefacto (MB) y tiempo de carga (arranque en frío)
  - latencia por petición (preprocesado JPEG -> 224x224 + inferencia): p50, p95, p99
  - throughput secuencial (peticiones/s) y RAM residente máxima del proceso (MB)
  - concordancia con el modelo original: misma clase ganadora, misma decisión final
    (estilo o E-99 con umbral 0,60 y detector OOD) y diferencia de probabilidades

Uso (desde ml_service/):
    python scripts/benchmark.py                       # todas las variantes, 120 peticiones
    python scripts/benchmark.py --peticiones 300 --variantes original tflite_int8din
    python scripts/benchmark.py --imagenes ruta/a/carpeta   # usar otras imágenes

Las imágenes por defecto son las referencias de demostración del repositorio
(config/demo/referencias) más variaciones (giro, recorte, brillo), para no repetir
siempre la misma entrada. No tienen etiqueta: la exactitud se mide aparte con
tests/test_model_quality.py sobre el set de validación etiquetado.
"""
from __future__ import annotations

import argparse
import io
import json
import os
import platform
import statistics
import subprocess
import sys
import time
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
BUNDLE = BASE / "modelos" / "efficientnet_b0_v3"
OPT = BUNDLE / "optimizado"
DEMO = BASE.parent / "config" / "demo" / "referencias"
SALIDA = BASE / "resultados"

VARIANTES = {
    "original": BUNDLE / "MTFlow_EfficientNetB0_v3.keras",
    "keras_fp32": BUNDLE / "MTFlow_EfficientNetB0_v3.keras",
    "tflite_fp32": OPT / "mtflow_v3_fp32.tflite",
    "tflite_fp16": OPT / "mtflow_v3_fp16.tflite",
    "tflite_int8din": OPT / "mtflow_v3_int8din.tflite",
    "onnx_fp32": OPT / "mtflow_v3_fp32.onnx",
}
HILOS = int(os.environ.get("MTFLOW_HILOS", "2"))


# ---------------------------------------------------------------- entradas
def construir_entradas(carpeta: Path | None) -> list[bytes]:
    from PIL import Image, ImageEnhance, ImageOps

    rutas = sorted(p for p in (carpeta or DEMO).rglob("*") if p.suffix.lower() in (".jpg", ".jpeg", ".png"))
    if not rutas:
        raise SystemExit(f"No hay imágenes en {carpeta or DEMO}")
    salida = []
    for ruta in rutas:
        base = ImageOps.exif_transpose(Image.open(ruta)).convert("RGB")
        w, h = base.size
        variaciones = [
            base,
            ImageOps.mirror(base),
            base.crop((w // 10, h // 10, w - w // 10, h - h // 10)),
            base.rotate(8, expand=True, fillcolor=(255, 255, 255)),
            ImageEnhance.Brightness(base).enhance(1.25),
            ImageEnhance.Contrast(base).enhance(0.8),
            ImageOps.grayscale(base).convert("RGB"),
            base.resize((w // 2, h // 2)),
            base.crop((0, 0, w, h * 3 // 4)),
        ]
        for img in variaciones:
            buf = io.BytesIO()
            img.save(buf, "JPEG", quality=90)
            salida.append(buf.getvalue())
    return salida


def preparar(datos: bytes):
    """Mismo preprocesado que app/modelo_local.py para v3."""
    import numpy as np
    from PIL import Image, ImageOps

    with Image.open(io.BytesIO(datos)) as imagen:
        rgb = ImageOps.exif_transpose(imagen).convert("RGB")
        return np.asarray(rgb.resize((224, 224), Image.Resampling.BILINEAR), dtype=np.float32)[None, ...]


# ---------------------------------------------------------------- motores
def cargar(variante: str):
    """Devuelve una función x -> (embedding[1280], probabilidades[7])."""
    import numpy as np

    ruta = VARIANTES[variante]
    if variante in ("original", "keras_fp32"):
        os.environ["TF_NUM_INTRAOP_THREADS"] = str(HILOS)
        import tensorflow as tf

        tf.config.threading.set_intra_op_parallelism_threads(HILOS)
        modelo = tf.keras.models.load_model(ruta, compile=False, safe_mode=True)
        if variante == "keras_fp32":  # misma red y pesos, cálculo en float32 (referencia exacta)
            sys.path.insert(0, str(Path(__file__).resolve().parent))
            from optimizar_modelo import a_float32
            modelo = a_float32(modelo)
        dual = tf.keras.Model(modelo.inputs, [modelo.get_layer("global_average_pooling2d").output, modelo.output])

        def correr(x):
            e, p = dual(x, training=False)
            return np.asarray(e[0], dtype=np.float64), np.asarray(p[0], dtype=np.float64)
        return correr

    if variante.startswith("tflite"):
        try:
            from ai_edge_litert.interpreter import Interpreter
        except ImportError:  # entorno con TensorFlow completo
            from tensorflow.lite import Interpreter
        interp = Interpreter(model_path=str(ruta), num_threads=HILOS)
        interp.allocate_tensors()
        entrada = interp.get_input_details()[0]["index"]
        salidas = {d["shape"][-1]: d["index"] for d in interp.get_output_details()}

        def correr(x):
            interp.set_tensor(entrada, x)
            interp.invoke()
            return (interp.get_tensor(salidas[1280])[0].astype(np.float64),
                    interp.get_tensor(salidas[7])[0].astype(np.float64))
        return correr

    if variante.startswith("onnx"):
        import onnxruntime as ort

        opciones = ort.SessionOptions()
        opciones.intra_op_num_threads = HILOS
        sesion = ort.InferenceSession(str(ruta), opciones, providers=["CPUExecutionProvider"])
        nombre = sesion.get_inputs()[0].name
        orden = [o.shape[-1] for o in sesion.get_outputs()]

        def correr(x):
            res = dict(zip(orden, sesion.run(None, {nombre: x})))
            return res[1280][0].astype(np.float64), res[7][0].astype(np.float64)
        return correr
    raise ValueError(variante)


def rss_max_mb() -> float:
    import resource

    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024  # Linux: KiB


def decision(probabilidades, embedding, detector) -> str:
    import numpy as np

    ood = detector.evaluar(np.asarray(embedding, dtype=np.float64))
    if ood["fuera_distribucion"]:
        return "E-99"
    if probabilidades.max() < 0.60:
        return "E-99"
    return f"E-{int(probabilidades.argmax()) + 1:02}"


# ---------------------------------------------------------------- un proceso por variante
def medir_variante(variante: str, peticiones: int, carpeta: Path | None) -> dict:
    sys.path.insert(0, str(BASE))
    from app.ood import DetectorOOD

    entradas = construir_entradas(carpeta)
    rss_antes = rss_max_mb()
    t0 = time.perf_counter()
    correr = cargar(variante)
    correr(preparar(entradas[0]))  # primera inferencia incluida en el arranque en frío
    arranque_s = time.perf_counter() - t0

    for datos in entradas[:10]:  # calentamiento
        correr(preparar(datos))

    latencias, resultados = [], []
    for i in range(peticiones):
        datos = entradas[i % len(entradas)]
        t = time.perf_counter()
        emb, prob = correr(preparar(datos))
        latencias.append((time.perf_counter() - t) * 1000)
        if i < len(entradas):
            resultados.append((emb, prob))

    sha = (BUNDLE / "model_sha256.txt").read_text().strip()
    clases = json.loads((BUNDLE / "class_names.json").read_text(encoding="utf-8"))
    detector = DetectorOOD(BUNDLE / "ood" / "calibracion_ood_v3.json", sha, clases)
    q = statistics.quantiles(latencias, n=100, method="inclusive")
    return {
        "variante": variante,
        "archivo": VARIANTES[variante].name,
        "tamano_mb": round(VARIANTES[variante].stat().st_size / 1e6, 2),
        "arranque_frio_s": round(arranque_s, 2),
        "peticiones": peticiones,
        "p50_ms": round(statistics.median(latencias), 1),
        "p95_ms": round(q[94], 1),
        "p99_ms": round(q[98], 1),
        "media_ms": round(statistics.fmean(latencias), 1),
        "throughput_rps": round(1000 / statistics.fmean(latencias), 1),
        "ram_max_mb": round(rss_max_mb(), 0),
        "ram_base_mb": round(rss_antes, 0),
        "_prob": [p.tolist() for _, p in resultados],
        "_decision": [decision(p, e, detector) for e, p in resultados],
    }


def hardware() -> str:
    cpu = platform.processor() or platform.machine()
    try:
        for linea in Path("/proc/cpuinfo").read_text().splitlines():
            if linea.startswith("model name"):
                cpu = linea.split(":", 1)[1].strip()
                break
    except OSError:
        pass
    return f"{cpu}, {os.cpu_count()} vCPU, {HILOS} hilos de inferencia, {platform.system()} {platform.release()}, Python {platform.python_version()}"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--peticiones", type=int, default=120)
    ap.add_argument("--variantes", nargs="+", default=[v for v in VARIANTES if VARIANTES[v].exists()])
    ap.add_argument("--imagenes", type=Path)
    ap.add_argument("--_una", help=argparse.SUPPRESS)
    args = ap.parse_args()

    if args._una:  # proceso hijo
        print(json.dumps(medir_variante(args._una, args.peticiones, args.imagenes)))
        return 0

    import numpy as np

    filas = []
    for v in args.variantes:
        cmd = [sys.executable, __file__, "--_una", v, "--peticiones", str(args.peticiones)]
        if args.imagenes:
            cmd += ["--imagenes", str(args.imagenes)]
        env = {**os.environ, "TF_CPP_MIN_LOG_LEVEL": "3", "CUDA_VISIBLE_DEVICES": "-1"}
        out = subprocess.run(cmd, capture_output=True, text=True, env=env, check=True).stdout
        filas.append(json.loads(out.strip().splitlines()[-1]))
        print(f"{v:15s} p50 {filas[-1]['p50_ms']:7.1f} ms   p95 {filas[-1]['p95_ms']:7.1f} ms   "
              f"RAM {filas[-1]['ram_max_mb']:6.0f} MB   {filas[-1]['tamano_mb']:6.2f} MB", flush=True)

    # Referencia de fidelidad: la red en float32 (coincide con float64 a 4 decimales).
    # El "original" se sirve con la política mixed_float16 del entrenamiento en GPU;
    # en CPU ese cálculo en float16 se aparta del resultado exacto (ver informe).
    def comparar(f, ref, sufijo):
        p, p_ref = np.array(f["_prob"]), np.array(ref["_prob"])
        f[f"concordancia_clase{sufijo}"] = round(float(np.mean(p.argmax(1) == p_ref.argmax(1))), 4)
        f[f"concordancia_decision{sufijo}"] = round(float(np.mean([a == b for a, b in zip(f["_decision"], ref["_decision"])])), 4)
        f[f"dif_prob_media{sufijo}"] = round(float(np.abs(p - p_ref).mean()), 4)
        f[f"dif_prob_max{sufijo}"] = round(float(np.abs(p - p_ref).max()), 4)

    ref = next((f for f in filas if f["variante"] == "keras_fp32"), filas[0])
    orig = next((f for f in filas if f["variante"] == "original"), None)
    for f in filas:
        comparar(f, ref, "")
        if orig is not None:
            comparar(f, orig, "_vs_original")
        f["imagenes_comparadas"] = len(f["_prob"])
        f["abstenciones_E99"] = sum(d == "E-99" for d in f["_decision"])
    for f in filas:
        del f["_prob"], f["_decision"]

    SALIDA.mkdir(exist_ok=True)
    informe = {"fecha": time.strftime("%Y-%m-%d %H:%M"), "hardware": hardware(), "variantes": filas}
    (SALIDA / "benchmark_modelo.json").write_text(json.dumps(informe, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(informe, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
