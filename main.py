"""
main.py - FastAPI application entry point.

Estructura inicial de la API REST.
Incluye: CORS restrictivo, carga de variables de entorno,
endpoint /healthz y generación de presigned URLs para S3.
"""

import os
import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv

from routers import upload

# ---------------------------------------------------------------------------
# Carga de variables de entorno
# ---------------------------------------------------------------------------
load_dotenv()  # Lee el archivo .env en la raíz del proyecto

AWS_ACCESS_KEY_ID: str | None = os.getenv("AWS_ACCESS_KEY_ID")
AWS_SECRET_ACCESS_KEY: str | None = os.getenv("AWS_SECRET_ACCESS_KEY")

# ---------------------------------------------------------------------------
# Instancia de la aplicación
# ---------------------------------------------------------------------------
app = FastAPI(
    title="Cloud API",
    description="API REST con subida directa a Amazon S3 mediante presigned URLs.",
    version="0.2.0",
    docs_url="/docs",
    redoc_url="/redoc",
)

# ---------------------------------------------------------------------------
# Middleware: CORS restrictivo
# ---------------------------------------------------------------------------
# TODO: reemplaza el placeholder por el dominio real del frontend en producción
# Ejemplo: "https://mi-frontend.com"
ALLOWED_ORIGINS: list[str] = [
    "http://localhost:3000",          # Desarrollo local (frontend)
    "https://PLACEHOLDER_FRONTEND",  # <- sustituir por dominio real
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "PATCH"],
    allow_headers=["Authorization", "Content-Type"],
)

# ---------------------------------------------------------------------------
# Routers
# ---------------------------------------------------------------------------
app.include_router(upload.router)

# ---------------------------------------------------------------------------
# Rutas
# ---------------------------------------------------------------------------

@app.get(
    "/healthz",
    summary="Health check",
    description="Verifica que el servicio esté en línea.",
    tags=["Infraestructura"],
    status_code=200,
)
async def health_check() -> dict[str, str]:
    """Retorna el estado operativo de la API."""
    return {"status": "ok"}


# ---------------------------------------------------------------------------
# Entry point (ejecución directa)
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=8000,
        reload=True,   # Desactivar en producción
        log_level="info",
    )
