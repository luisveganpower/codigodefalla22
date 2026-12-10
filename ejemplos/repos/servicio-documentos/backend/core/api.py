from fastapi import APIRouter

from endpoints import documentos

api_router = APIRouter()
api_router.include_router(documentos.router, prefix='/documentos', tags=['documentos'])
