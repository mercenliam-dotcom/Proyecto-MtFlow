"""Pruebas unitarias de la API con los nombres de la pauta: /health y /predict."""
import io

from fastapi.testclient import TestClient
from PIL import Image

from app import config
from app.main import app

cliente = TestClient(app)
CABECERA = {"X-API-Key": config.API_KEY}


def _jpg(lado=300):
    buf = io.BytesIO()
    Image.new("RGB", (lado, lado), (20, 20, 20)).save(buf, "JPEG")
    return buf.getvalue()


def test_health():
    r = cliente.get("/health")
    assert r.status_code == 200
    assert r.json()["estado"] == "ok"
    assert r.json()["version_modelo"]


def test_predict_devuelve_siete_confianzas_y_decision():
    r = cliente.post("/predict", files={"imagen": ("a.jpg", _jpg(), "image/jpeg")}, headers=CABECERA)
    assert r.status_code == 200
    cuerpo = r.json()
    assert list(cuerpo["confianzas"]) == [f"E-{i:02}" for i in range(1, 8)]
    assert abs(sum(cuerpo["confianzas"].values()) - 1) < 1e-4
    assert cuerpo["estilo_sugerido"] in [f"E-{i:02}" for i in range(1, 8)] + ["E-99"]


def test_predict_informa_tiempo_de_respuesta():
    r = cliente.post("/predict", files={"imagen": ("a.jpg", _jpg(), "image/jpeg")}, headers=CABECERA)
    assert float(r.headers["X-Tiempo-Respuesta-ms"]) >= 0


def test_predict_exige_clave():
    r = cliente.post("/predict", files={"imagen": ("a.jpg", _jpg(), "image/jpeg")})
    assert r.status_code == 401


def test_predict_rechaza_archivo_grande():
    grande = _jpg() + b"\0" * (config.MAX_BYTES + 1)
    r = cliente.post("/predict", files={"imagen": ("g.jpg", grande, "image/jpeg")}, headers=CABECERA)
    assert r.status_code == 413


def test_predict_rechaza_formato_no_imagen():
    r = cliente.post("/predict", files={"imagen": ("x.jpg", b"GIF89a" + b"0" * 50, "image/jpeg")}, headers=CABECERA)
    assert r.status_code == 415
