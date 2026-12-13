#!/bin/bash
# User data para AWS Academy Learner Lab (Amazon Linux 2023, t3.medium o t3.small).
# Levanta el servicio desde cero en ~5 minutos: Docker + clon del repositorio + build + run.
# ANTES DE LANZAR: reemplazar CLAVE_AQUI por la clave real (no se guarda en el repositorio)
# y abrir el puerto 8001 en el Security Group SOLO para la IP del equipo (x.x.x.x/32).
set -euxo pipefail
CLAVE="CLAVE_AQUI"
RAMA="feature/tiel26-inferencia-optimizada"
dnf install -y docker git
systemctl enable --now docker
git clone --depth 1 --branch "$RAMA" https://github.com/mercenliam-dotcom/Proyecto-MtFlow.git /opt/mtflow
docker build -t mtflow-ml /opt/mtflow/ml_service
docker run -d --name mtflow-ml --restart unless-stopped -p 8001:8001 \
  --memory 1g --cpus 2 -e ML_SERVICE_API_KEY="$CLAVE" -e ML_LOG_PETICIONES=/tmp/peticiones.jsonl mtflow-ml
