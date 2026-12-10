from fastapi import APIRouter

from db import crud_contratos

router = APIRouter()


@router.get('/vigentes')
def contratos_vigentes(anio: int, db=None):
    return crud_contratos.listar_vigentes(db, anio)


@router.get('/resumen')
def resumen(db=None):
    return crud_contratos.resumen(db)
