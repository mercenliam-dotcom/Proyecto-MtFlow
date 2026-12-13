# Servicio de inferencia MTFlow — EfficientNetB0 v3 optimizado

Servicio FastAPI que clasifica una imagen de referencia de tatuaje en los 7 estilos del
estudio y se abstiene (E-99) cuando la confianza es menor a 0,60 o la imagen queda lejos
del catálogo (detector OOD). Sirve el modelo **EfficientNetB0 v3 exportado a TensorFlow Lite
con pesos float16**, sin TensorFlow completo. El sistema recomienda; la tatuadora decide.

| Endpoint | Uso |
|---|---|
| `GET /health` (alias `/salud`) | Estado, versión y huella del modelo, motor |
| `POST /predict` (alias `/clasificar`) | Multipart, campo `imagen` (JPG/PNG ≤ 10 MB), cabecera `X-API-Key` |

Cada respuesta trae la cabecera `X-Tiempo-Respuesta-ms`, y cada petición queda registrada en
la terminal (y en archivo si se define `ML_LOG_PETICIONES`) como una línea JSON:
`{"ts": "2026-11-24T18:49:27", "metodo": "POST", "ruta": "/predict", "estado": 200, "ms": 40.1}`.

## Ejecutar en local con Docker (opción de la demo)

```bash
docker build -t mtflow-ml ml_service
docker run --rm -p 8001:8001 --memory 1g --cpus 2 -e ML_SERVICE_API_KEY=una-clave mtflow-ml
curl http://127.0.0.1:8001/health
curl -H "X-API-Key: una-clave" -F "imagen=@foto.jpg;type=image/jpeg" -D - http://127.0.0.1:8001/predict
```

La clave llega por variable de entorno; nunca se escribe en el repositorio ni en la imagen.

## Ejecutar sin Docker (desarrollo)

```bash
cd ml_service
python -m venv .venv-lite && source .venv-lite/bin/activate      # Windows: .venv-lite\Scripts\activate
pip install -r requirements.txt -r requirements-tflite.txt
cp .env.example .env    # y poner la misma ML_SERVICE_API_KEY que Django
python -m uvicorn app.main:app --host 127.0.0.1 --port 8001
```

`ML_MOTOR=keras` vuelve al modelo original (requiere `requirements-modelo.txt`, TensorFlow 2.21).

## Nube: AWS Academy Learner Lab (EC2) en menos de 10 minutos

1. Lanzar una instancia Amazon Linux 2023 (t3.small o t3.medium) con el contenido de
   `scripts/ec2_user_data.sh` como *user data*, reemplazando `CLAVE_AQUI`.
2. Security Group: entrada TCP 8001 solo desde la IP del equipo (`x.x.x.x/32`); SSH solo si se necesita.
3. Esperar ~5 min y probar `curl http://IP_PUBLICA:8001/health`.

Como la sesión del Learner Lab expira, el servicio no guarda estado: relanzar la instancia
repite los pasos 1–3 y deja el servicio igual.

## Optimización y mediciones

```bash
pip install -r requirements-modelo.txt ai-edge-litert onnxruntime tf2onnx   # entorno de medición
python scripts/optimizar_modelo.py       # .keras -> TFLite fp32 / fp16 / int8 dinámico (+ ONNX)
python scripts/generar_referencia.py     # salidas float32 de referencia para la CI
python scripts/benchmark.py --peticiones 150            # latencia, RAM, tamaño, concordancia
python scripts/benchmark_api.py --clave una-clave       # extremo a extremo contra el servicio
```

Resultados del 24-nov-2026 (Intel Xeon 2,1 GHz, 2 vCPU, 2 hilos): `resultados/`.

| Medida (servicio completo, 150 peticiones) | Original (.keras, TF) | Optimizado (TFLite fp16) |
|---|---|---|
| Latencia p50 / p95 | 307 / 355 ms | 30 / 42 ms |
| Peticiones sobre 300 ms | 94 de 150 | 0 de 150 |
| RAM máxima del proceso | 944 MB | 263 MB |
| Tamaño del artefacto | 41,0 MB | 8,15 MB |
| Arranque hasta `/health` | 3,3 s | 0,7 s |

## Integración continua

`.github/workflows/ci-ml.yml` corre en cada push o pull request que toque `ml_service/`:
lint (ruff) → pruebas de la API → calidad del modelo → build de la imagen y prueba de humo.

La prueba de calidad (`tests/test_model_quality.py`) falla si:

- el artefacto cambia la clase ganadora o se aparta más de 0,02 en probabilidad de la red en
  float32 sobre las 12 imágenes de `config/demo/referencias` (conversión o preprocesado roto);
- la accuracy cae bajo 0,75 o el F1 macro bajo 0,70 en `tests/datos_validacion/`.

**Antes del primer push**, copiar el set de validación (5 imágenes por estilo de la partición
test del dataset v3, CC BY 4.0) y versionarlo:

```bash
python scripts/preparar_validacion.py RUTA/AL/DATASET_V3 --por-clase 5
git add tests/datos_validacion
```

Sin ese set la CI falla a propósito (`MTFLOW_EXIGIR_VALIDACION=1`).

Falla provocada para la demo: en `app/modelo_tflite.py`, cambiar
`return pixels[None, ...]` por `return pixels[None, ...] / 255.0` y hacer push. La prueba de
fidelidad cambia de clase en 12 de 12 imágenes y la CI queda en rojo.
- Demo de respaldo grabada el 2026-12-13
