from fastapi import FastAPI

from core.api import api_router

app = FastAPI(title="Servicio de contratos (ejemplo)")
app.include_router(api_router, prefix='/svc-contratos')
