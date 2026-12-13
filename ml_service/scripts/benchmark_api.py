"""Prueba de carga simple del servicio levantado: latencia de extremo a extremo de /predict.

Mide lo que ve el cliente (Django): subida multipart + validación + inferencia +
OOD + respuesta JSON. Primero en serie (latencia p50/p95/p99) y después con
varias peticiones simultáneas (throughput).

Uso (con el servicio corriendo, p. ej. en Docker en el puerto 8001):
    python scripts/benchmark_api.py --url http://127.0.0.1:8001 --clave $ML_SERVICE_API_KEY
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from benchmark import construir_entradas  # noqa: E402


def main() -> int:
    import httpx

    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://127.0.0.1:8001")
    ap.add_argument("--clave", required=True)
    ap.add_argument("--peticiones", type=int, default=120)
    ap.add_argument("--concurrencia", type=int, default=4)
    ap.add_argument("--salida", type=Path)
    args = ap.parse_args()

    entradas = construir_entradas(None)
    cabecera = {"X-API-Key": args.clave}

    def una(cliente, i):
        datos = entradas[i % len(entradas)]
        t = time.perf_counter()
        r = cliente.post(f"{args.url}/predict", headers=cabecera,
                         files={"imagen": (f"img{i}.jpg", datos, "image/jpeg")})
        ms = (time.perf_counter() - t) * 1000
        r.raise_for_status()
        return ms, float(r.headers.get("X-Tiempo-Respuesta-ms", "nan"))

    with httpx.Client(timeout=30) as cliente:
        salud = cliente.get(f"{args.url}/health").json()
        for i in range(10):  # calentamiento
            una(cliente, i)
        serie = [una(cliente, i) for i in range(args.peticiones)]

    lat = [a for a, _ in serie]
    servidor = [b for _, b in serie]
    q = statistics.quantiles(lat, n=100, method="inclusive")

    t0 = time.perf_counter()
    with ThreadPoolExecutor(args.concurrencia) as pool, httpx.Client(timeout=60) as cliente:
        concurrentes = list(pool.map(lambda i: una(cliente, i)[0], range(args.peticiones)))
    duracion = time.perf_counter() - t0
    qc = statistics.quantiles(concurrentes, n=100, method="inclusive")

    resultado = {
        "fecha": time.strftime("%Y-%m-%d %H:%M"),
        "version_modelo": salud.get("version_modelo"),
        "motor": salud.get("motor"),
        "peticiones": args.peticiones,
        "serie_p50_ms": round(statistics.median(lat), 1),
        "serie_p95_ms": round(q[94], 1),
        "serie_p99_ms": round(q[98], 1),
        "serie_throughput_rps": round(1000 / statistics.fmean(lat), 1),
        "servidor_p50_ms": round(statistics.median(servidor), 1),
        "concurrencia": args.concurrencia,
        "concurrente_p50_ms": round(statistics.median(concurrentes), 1),
        "concurrente_p95_ms": round(qc[94], 1),
        "concurrente_throughput_rps": round(args.peticiones / duracion, 1),
        "peticiones_sobre_300ms": sum(v > 300 for v in lat),
    }
    texto = json.dumps(resultado, indent=2, ensure_ascii=False)
    print(texto)
    if args.salida:
        args.salida.write_text(texto + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
