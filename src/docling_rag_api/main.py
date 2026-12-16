from fastapi import FastAPI

from docling_rag_api.config.settings import get_settings
from docling_rag_api.views.conversion_routes import router as conversion_router

settings = get_settings()

app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    debug=settings.debug,
)

app.include_router(conversion_router, prefix=settings.api_prefix)


@app.get("/health", tags=["Health"])
async def health_check() -> dict[str, str]:
    """Verifica se a API está em execução."""
    return {"status": "ok"}