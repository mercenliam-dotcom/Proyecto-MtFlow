"""Copia un set de validación pequeño y etiquetado a tests/datos_validacion/.

Toma N imágenes por estilo de la partición test del dataset v3 (la carpeta
descargada de Roboflow / Drive con la estructura test/<estilo>/<imagen>.jpg).
El dataset es CC BY 4.0 (Roboflow Universe); el set copiado se versiona para que
la CI pueda medir la exactitud del modelo en cada push.

Uso:  python scripts/preparar_validacion.py RUTA/DEL/DATASET --por-clase 5
"""
import argparse
import shutil
from pathlib import Path

DESTINO = Path(__file__).resolve().parent.parent / "tests" / "datos_validacion"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("dataset", type=Path)
    ap.add_argument("--particion", default="test")
    ap.add_argument("--por-clase", type=int, default=5)
    args = ap.parse_args()
    origen = args.dataset / args.particion
    clases = sorted(p for p in origen.iterdir() if p.is_dir())
    if len(clases) != 7:
        raise SystemExit(f"Se esperaban 7 carpetas de estilo en {origen}, hay {len(clases)}")
    for clase in clases:
        imagenes = sorted(p for p in clase.iterdir() if p.suffix.lower() in (".jpg", ".jpeg", ".png"))
        (DESTINO / clase.name).mkdir(parents=True, exist_ok=True)
        for img in imagenes[: args.por_clase]:
            shutil.copy2(img, DESTINO / clase.name / img.name)
        print(f"{clase.name}: {min(len(imagenes), args.por_clase)} imágenes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
