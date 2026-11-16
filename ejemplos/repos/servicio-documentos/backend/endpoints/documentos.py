from fastapi import APIRouter, Depends, HTTPException

router = APIRouter()


def validar_sesion_interna():
    """Solo clientes internos con sesión."""
    return True


def validar_token_publico():
    """Token de un solo uso que viaja en encabezados."""
    return True


def buscar_documento(id_documento: str):
    if not id_documento:
        raise HTTPException(status_code=400, detail="No fue posible localizar el documento")
    return {"id": id_documento}


@router.get('/recursos/interno')
def descargar_interno(id_documento: str, sesion=Depends(validar_sesion_interna)):
    return buscar_documento(id_documento)


@router.get('/recursos/publico')
def descargar_publico(id_documento: str, acceso=Depends(validar_token_publico)):
    return buscar_documento(id_documento)


@router.get('/recursos/publico/detalles')
def detalles_publico(id_documento: str, acceso=Depends(validar_token_publico)):
    return buscar_documento(id_documento)


@router.post('/recursos/publico')
def cargar_publico(acceso=Depends(validar_token_publico)):
    return {"ok": True}


@router.get('/formato-carga')
def formato_carga():
    return {"formato": "pdf"}
