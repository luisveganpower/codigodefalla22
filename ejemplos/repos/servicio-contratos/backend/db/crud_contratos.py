from sqlalchemy import text


def listar_vigentes(db, anio: int):
    consulta = text("""
        SELECT c.ID_CONTRATO, c.NUMERO, c.FECHA_PUBLICACION_DOF, c.MONTO
          FROM ESQ_CONTRATOS.CONTRATO c
         WHERE c.ANIO = :anio
           AND c.ESTATUS = 'VIGENTE'
    """)
    return db.execute(consulta, {"anio": anio}).mappings().all()


def resumen(db):
    consulta = text("SELECT COUNT(*) AS total FROM ESQ_CONTRATOS.CONTRATO")
    return db.execute(consulta).mappings().one()
