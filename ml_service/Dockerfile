# Servicio de inferencia MTFlow (TIEL26): FastAPI + EfficientNetB0 v3 en TFLite fp16.
# Imagen sin TensorFlow completo: solo el intérprete LiteRT, NumPy y Pillow.
#   docker build -t mtflow-ml ml_service
#   docker run --rm -p 8001:8001 -e ML_SERVICE_API_KEY=... --memory 1g --cpus 2 mtflow-ml
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    ML_PREDICTOR=local \
    ML_MOTOR=tflite \
    ML_HILOS=2 \
    MTFLOW_MODEL_DIR=modelos/efficientnet_b0_v3 \
    MTFLOW_TFLITE=modelos/efficientnet_b0_v3/optimizado/mtflow_v3_fp16.tflite \
    MTFLOW_OOD_ENABLED=1 \
    MTFLOW_OOD_CALIBRATION=modelos/efficientnet_b0_v3/ood/calibracion_ood_v3.json

WORKDIR /srv/ml_service
COPY requirements.txt requirements-tflite.txt ./
RUN pip install -r requirements.txt -r requirements-tflite.txt

# Solo lo que necesita la inferencia optimizada (el .keras de 41 MB no entra).
COPY app/ app/
COPY modelos/efficientnet_b0_v3/class_names.json \
     modelos/efficientnet_b0_v3/model_sha256.txt \
     modelos/efficientnet_b0_v3/training_config.json \
     modelos/efficientnet_b0_v3/
COPY modelos/efficientnet_b0_v3/ood/calibracion_ood_v3.json \
     modelos/efficientnet_b0_v3/ood/referencias_knn_v3.npz \
     modelos/efficientnet_b0_v3/ood/
COPY modelos/efficientnet_b0_v3/optimizado/mtflow_v3_fp16.tflite \
     modelos/efficientnet_b0_v3/optimizado/sha256.json \
     modelos/efficientnet_b0_v3/optimizado/

# Usuario sin privilegios; la clave ML_SERVICE_API_KEY llega en tiempo de ejecución.
RUN useradd --system --uid 10001 mtflow && chown -R mtflow /srv/ml_service
USER mtflow
EXPOSE 8001
HEALTHCHECK --interval=30s --timeout=3s --start-period=10s \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8001/health', timeout=2)"
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8001", "--workers", "1"]
