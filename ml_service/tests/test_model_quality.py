"""Prueba de calidad del modelo que se publica (TIEL26, AE3).

1. Fidelidad: el artefacto optimizado debe reproducir a la red en float32 sobre
   imágenes fijas del repositorio (misma clase ganadora y probabilidades dentro de
   la tolerancia). Detecta conversiones o cuantizaciones defectuosas y cambios de
   preprocesado.
2. Exactitud: sobre el set de validación etiquetado tests/datos_validacion/<estilo>/,
   accuracy y F1 macro no pueden caer bajo los umbrales del plan de acción.
   En la CI (MTFLOW_EXIGIR_VALIDACION=1) la ausencia del set es un fallo.
"""
import json
import os
from pathlib import Path

import pytest

from app import config

AQUI = Path(__file__).resolve().parent
REPO = AQUI.parent.parent
REFERENCIA = AQUI / "referencia" / "salidas_fp32.json"
VALIDACION = Path(os.environ.get("MTFLOW_VALIDACION", AQUI / "datos_validacion"))

TOLERANCIA_PROB = float(os.environ.get("MTFLOW_TOL_PROB", "0.02"))
UMBRAL_ACCURACY = float(os.environ.get("MTFLOW_UMBRAL_ACCURACY", "0.75"))
UMBRAL_F1_MACRO = float(os.environ.get("MTFLOW_UMBRAL_F1", "0.70"))


@pytest.fixture(scope="module")
def predictor():
    pytest.importorskip("numpy")
    try:
        import ai_edge_litert  # noqa: F401
    except ImportError:
        pytest.importorskip("tensorflow")
    from app.modelo_tflite import PredictorEfficientNetTFLite
    return PredictorEfficientNetTFLite(config.MTFLOW_MODEL_DIR, config.MTFLOW_TFLITE)


def test_artefacto_publicado_es_el_esperado(predictor):
    assert predictor.version.startswith("efficientnet_b0:v3-tflite-")
    assert predictor.detector_ood is not None


def test_fidelidad_con_red_float32(predictor):
    ref = json.loads(REFERENCIA.read_text(encoding="utf-8"))
    carpeta = REPO / ref["carpeta"]
    peor, cambios = 0.0, []
    for fila in ref["salidas"]:
        conf, _ = predictor.analizar_bytes((carpeta / fila["imagen"]).read_bytes())
        obtenido = list(conf.values())
        esperado = fila["probabilidades"]
        peor = max(peor, max(abs(a - b) for a, b in zip(obtenido, esperado)))
        if obtenido.index(max(obtenido)) != esperado.index(max(esperado)):
            cambios.append(fila["imagen"])
    print(f"\nFidelidad: dif. máx. de probabilidad {peor:.4f} (tolerancia {TOLERANCIA_PROB}); "
          f"cambios de clase: {len(cambios)}/{len(ref['salidas'])}")
    assert not cambios, f"El artefacto cambia la clase ganadora en: {cambios}"
    assert peor <= TOLERANCIA_PROB, f"Diferencia de probabilidad {peor:.4f} > {TOLERANCIA_PROB}"


def _set_validacion():
    from app.modelo_local import CLASES_LOCALES
    from app.predictor import _clave_nombre
    mapa = {_clave_nombre(n): c for n, c in CLASES_LOCALES.items()}
    muestras = []
    if VALIDACION.is_dir():
        for carpeta in sorted(p for p in VALIDACION.iterdir() if p.is_dir()):
            codigo = mapa.get(_clave_nombre(carpeta.name))
            assert codigo, f"Carpeta de validación sin estilo conocido: {carpeta.name}"
            muestras += [(r, codigo) for r in sorted(carpeta.iterdir())
                         if r.suffix.lower() in (".jpg", ".jpeg", ".png")]
    return muestras


def test_exactitud_en_validacion(predictor):
    muestras = _set_validacion()
    if not muestras:
        if os.environ.get("MTFLOW_EXIGIR_VALIDACION") == "1":
            pytest.fail(f"Falta el set de validación etiquetado en {VALIDACION} "
                        "(ver scripts/preparar_validacion.py)")
        pytest.skip("Sin set de validación local")
    reales, predichas = [], []
    for ruta, codigo in muestras:
        conf, _ = predictor.analizar_bytes(ruta.read_bytes())
        reales.append(codigo)
        predichas.append(max(conf, key=conf.get))
    accuracy = sum(a == b for a, b in zip(reales, predichas)) / len(reales)
    f1 = []
    for c in sorted(set(reales)):
        tp = sum(r == c and p == c for r, p in zip(reales, predichas))
        fp = sum(r != c and p == c for r, p in zip(reales, predichas))
        fn = sum(r == c and p != c for r, p in zip(reales, predichas))
        f1.append(0.0 if tp == 0 else 2 * tp / (2 * tp + fp + fn))
    f1_macro = sum(f1) / len(f1)
    print(f"\nValidación: n={len(reales)}  accuracy={accuracy:.4f}  F1 macro={f1_macro:.4f}")
    assert accuracy >= UMBRAL_ACCURACY, f"accuracy {accuracy:.3f} < {UMBRAL_ACCURACY}"
    assert f1_macro >= UMBRAL_F1_MACRO, f"F1 macro {f1_macro:.3f} < {UMBRAL_F1_MACRO}"
