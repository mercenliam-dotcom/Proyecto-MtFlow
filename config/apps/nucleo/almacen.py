"""Acceso unificado al almacenamiento privado de imágenes (disco local o Amazon S3).

Cuando USE_S3=0 (desarrollo local y pruebas automatizadas), usa FileSystemStorage
apuntando a settings.MEDIA_ROOT para respetar override_settings(MEDIA_ROOT=...).
Cuando USE_S3=1 (producción en AWS EC2), usa el almacenamiento por defecto de Django
(Amazon S3 privado vía django-storages y boto3 con LabInstanceProfile/IAM Role).
"""
import io
from pathlib import Path, PurePosixPath

from django.conf import settings
from django.core.files.storage import FileSystemStorage, default_storage

try:
    from botocore.exceptions import BotoCoreError, ClientError
    ERRORES_ALMACEN = (OSError, BotoCoreError, ClientError)
except ImportError:
    ERRORES_ALMACEN = (OSError,)

EXTENSIONES_IMAGEN = (".jpg", ".jpeg", ".png")


def usar_s3() -> bool:
    return bool(getattr(settings, "USE_S3", False))


def obtener_almacen():
    if usar_s3():
        return default_storage
    return FileSystemStorage(location=settings.MEDIA_ROOT)


def ruta_segura(ruta: str, prefijo: str | None = None, extensiones=EXTENSIONES_IMAGEN) -> str | None:
    """Valida que la ruta relativa sea segura (sin traversal '../') y tenga extensión válida."""
    if not ruta or not isinstance(ruta, str):
        return None
    limpia = ruta.strip()
    if not limpia or limpia.startswith("/") or "\\" in limpia:
        return None
    partes = PurePosixPath(limpia).parts
    if not partes or ".." in partes or "." in partes:
        return None
    if prefijo and not limpia.startswith(prefijo):
        return None
    ext = PurePosixPath(limpia).suffix.lower()
    if extensiones and ext not in extensiones:
        return None
    if not usar_s3():
        raiz = Path(settings.MEDIA_ROOT).resolve()
        destino = (raiz / limpia).resolve()
        if raiz not in destino.parents:
            return None
    return limpia


def tipo_contenido(ruta: str) -> str:
    return "image/png" if PurePosixPath(ruta).suffix.lower() == ".png" else "image/jpeg"


def existe_archivo(ruta: str, prefijo: str | None = None, extensiones=EXTENSIONES_IMAGEN) -> bool:
    limpia = ruta_segura(ruta, prefijo=prefijo, extensiones=extensiones)
    if not limpia:
        return False
    if not usar_s3():
        return (Path(settings.MEDIA_ROOT).resolve() / limpia).is_file()
    try:
        return obtener_almacen().exists(limpia)
    except ERRORES_ALMACEN:
        return False


def abrir_archivo(ruta: str, prefijo: str | None = None, extensiones=EXTENSIONES_IMAGEN):
    """Devuelve (BytesIO, content_type) o (None, None) si no existe o es inválida.

    Se lee en memoria y se cierra el descriptor de archivo (o conexión S3) de inmediato
    para evitar bloqueos de archivos en Windows (WinError 32) y fugas de streams S3.
    """
    limpia = ruta_segura(ruta, prefijo=prefijo, extensiones=extensiones)
    if not limpia:
        return None, None
    if not usar_s3():
        destino = Path(settings.MEDIA_ROOT).resolve() / limpia
        if not destino.is_file():
            return None, None
        try:
            contenido = destino.read_bytes()
            return io.BytesIO(contenido), tipo_contenido(limpia)
        except OSError:
            return None, None
    almacen = obtener_almacen()
    try:
        if not almacen.exists(limpia):
            return None, None
        with almacen.open(limpia, "rb") as f:
            contenido = f.read()
        return io.BytesIO(contenido), tipo_contenido(limpia)
    except ERRORES_ALMACEN:
        return None, None


def borrar_archivo(ruta: str, prefijo: str | None = None) -> None:
    limpia = ruta_segura(ruta, prefijo=prefijo, extensiones=None)
    if not limpia:
        return
    try:
        obtener_almacen().delete(limpia)
    except ERRORES_ALMACEN:
        pass
