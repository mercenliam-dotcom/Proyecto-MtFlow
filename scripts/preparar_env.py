"""Crea config/.env y ml_service/.env a partir de los .env.example si faltan.

Lo usan los lanzadores iniciar-*.bat. Genera claves aleatorias solo para
desarrollo local y nunca sobrescribe un .env que ya exista.
"""
import secrets
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
ENV_DJANGO = RAIZ / "config" / ".env"
ENV_ML = RAIZ / "ml_service" / ".env"


def leer(ruta):
    valores = {}
    if ruta.exists():
        for linea in ruta.read_text(encoding="utf-8").splitlines():
            if "=" in linea and not linea.lstrip().startswith("#"):
                clave, valor = linea.split("=", 1)
                valores[clave.strip()] = valor.strip()
    return valores


def crear(destino, valores):
    ejemplo = destino.with_name(".env.example")
    lineas = []
    for linea in ejemplo.read_text(encoding="utf-8").splitlines():
        clave = linea.split("=", 1)[0].strip()
        if "=" in linea and not linea.lstrip().startswith("#") and clave in valores:
            linea = f"{clave}={valores[clave]}"
        lineas.append(linea)
    destino.write_text("\n".join(lineas) + "\n", encoding="utf-8")
    print(f"Creado {destino.relative_to(RAIZ)} con claves locales nuevas.")


def main():
    clave_ml = (leer(ENV_DJANGO).get("ML_SERVICE_API_KEY")
                or leer(ENV_ML).get("ML_SERVICE_API_KEY")
                or secrets.token_urlsafe(32))
    if not ENV_DJANGO.exists():
        crear(ENV_DJANGO, {"DJANGO_SECRET_KEY": secrets.token_urlsafe(64),
                           "ML_SERVICE_API_KEY": clave_ml})
    if not ENV_ML.exists():
        crear(ENV_ML, {"ML_SERVICE_API_KEY": clave_ml})


if __name__ == "__main__":
    main()
