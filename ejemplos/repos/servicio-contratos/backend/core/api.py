from fastapi import APIRouter

from endpoints import contratos

api_router = APIRouter()
api_router.include_router(contratos.router, prefix='/contratos')
