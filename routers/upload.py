"""
routers/upload.py

Endpoint para generación de presigned URLs de Amazon S3.
Acción: PUT (put_object) — el cliente sube el archivo directamente al bucket.
"""

import os
import re
import uuid
import logging

import boto3
from botocore.exceptions import BotoCoreError, ClientError
from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Configuración S3
# ---------------------------------------------------------------------------
S3_BUCKET: str = "archivacloud-p02"
S3_REGION: str = "us-east-2"
S3_PUBLIC_BASE_URL: str = f"https://{S3_BUCKET}.s3.{S3_REGION}.amazonaws.com"
PRESIGNED_URL_EXPIRATION: int = 3600  # segundos (1 hora)

# ---------------------------------------------------------------------------
# Router
# ---------------------------------------------------------------------------
router = APIRouter(prefix="/api/upload", tags=["Upload"])

# ---------------------------------------------------------------------------
# Modelos Pydantic
# ---------------------------------------------------------------------------
class PresignedUrlRequest(BaseModel):
    fileName: str = Field(
        ...,
        min_length=1,
        max_length=255,
        description="Nombre original del archivo que se va a subir.",
        examples=["mi-imagen.png"],
    )
    fileType: str = Field(
        ...,
        description="Tipo MIME o extensión del archivo (ej. image/png).",
        examples=["image/png"],
    )
    fileSize: int = Field(
        ...,
        description="Tamaño del archivo en bytes.",
        examples=[5242880],  # 5 MB
    )


class PresignedUrlResponse(BaseModel):
    presignedUrl: str = Field(..., description="URL prefirmada para hacer PUT del archivo.")
    key: str = Field(..., description="Clave (ruta) del objeto dentro del bucket S3.")
    publicUrl: str = Field(..., description="URL pública permanente del objeto en S3.")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def sanitize_filename(filename: str) -> str:
    """
    Limpia el nombre del archivo para uso seguro como clave S3.
    - Conserva la extensión original.
    - Sustituye caracteres no permitidos por guiones bajos.
    - Colapsa guiones bajos múltiples consecutivos.
    """
    filename = filename.strip()
    # Separar nombre y extensión
    if "." in filename:
        *parts, ext = filename.rsplit(".", 1)
        name = ".".join(parts)
        ext = re.sub(r"[^\w]", "", ext)  # extensión solo alfanumérica
    else:
        name, ext = filename, ""

    # Caracteres permitidos en S3 sin necesidad de escape: letras, dígitos, - _ .
    name = re.sub(r"[^\w\-.]", "_", name)
    name = re.sub(r"_+", "_", name).strip("_")  # colapsar y limpiar extremos

    sanitized = f"{name}.{ext}" if ext else name
    return sanitized or "file"


def build_s3_client():
    """
    Instancia un cliente boto3 de S3 usando las credenciales del entorno.
    Se crea por petición para evitar estados compartidos en contextos async.
    """
    return boto3.client(
        "s3",
        region_name=S3_REGION,
        aws_access_key_id=os.getenv("AWS_ACCESS_KEY_ID"),
        aws_secret_access_key=os.getenv("AWS_SECRET_ACCESS_KEY"),
    )


# ---------------------------------------------------------------------------
# Endpoint
# ---------------------------------------------------------------------------
@router.post(
    "/presigned-url",
    response_model=PresignedUrlResponse,
    summary="Generar presigned URL para subida a S3",
    description=(
        "Genera una URL prefirmada (acción `put_object`) para que el cliente "
        "suba un archivo directamente a S3 sin pasar por el servidor. "
        "La URL expira en 1 hora."
    ),
    status_code=status.HTTP_200_OK,
)
async def generate_presigned_url(body: PresignedUrlRequest) -> PresignedUrlResponse:
    """
    Flujo:
    1. Valida la extensión (JPG, PNG, GIF) y el tamaño (15 MB), lanzando HTTP 400 si falla.
    2. Sanitiza el nombre de archivo recibido.
    3. Genera una clave S3 única con prefijo UUID.
    4. Solicita a boto3 una presigned URL con acción put_object.
    5. Devuelve la URL prefirmada, la clave y la URL pública.
    """
    # --- Validaciones Estrictas (HTTP 400) ---
    # 1. Extensiones permitidas: SOLO JPG, PNG, y GIF.
    allowed_extensions = {".jpg", ".jpeg", ".png", ".gif"}
    ext = ""
    if "." in body.fileName:
        ext = body.fileName[body.fileName.rfind("."):].lower()
        
    if ext not in allowed_extensions:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Extensión no permitida. Solo se permiten archivos JPG, PNG y GIF."
        )

    # 2. Tamaño máximo: 15 MB
    max_size_bytes = 15 * 1024 * 1024
    if body.fileSize > max_size_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="El archivo supera el tamaño máximo permitido (15 MB)."
        )
    # ----------------------------------------

    # 3. Sanitiza el 'fileName' recibido.
    sanitized = sanitize_filename(body.fileName)
    key = f"uploads/{uuid.uuid4().hex}/{sanitized}"

    try:
        s3 = build_s3_client()
        presigned_url: str = s3.generate_presigned_url(
            ClientMethod="put_object",
            Params={"Bucket": S3_BUCKET, "Key": key},
            ExpiresIn=PRESIGNED_URL_EXPIRATION,
        )
    except ClientError as exc:
        error_code = exc.response.get("Error", {}).get("Code", "Unknown")
        logger.error(
            "S3 ClientError al generar presigned URL | code=%s | detail=%s",
            error_code,
            exc,
        )
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="No se pudo generar la URL prefirmada. Intenta más tarde.",
        )
    except BotoCoreError as exc:
        logger.error("BotoCoreError al generar presigned URL: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Error de conexión con el servicio de almacenamiento.",
        )
    except Exception:
        logger.exception("Error inesperado al generar presigned URL para key=%s", key)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Error interno del servidor.",
        )

    public_url = f"{S3_PUBLIC_BASE_URL}/{key}"

    return PresignedUrlResponse(
        presignedUrl=presigned_url,
        key=key,
        publicUrl=public_url,
    )
