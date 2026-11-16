from fastapi import FastAPI

from core.api import api_router
from core.config import settings

app = FastAPI(title="Servicio de documentos (ejemplo)")
app.include_router(api_router, prefix=settings.CONTEXT_API)
