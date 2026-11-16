# Imagen del agente de diagnóstico.
# Sustituir la imagen base por la que apruebe infraestructura y revisar la imagen con Trivy antes de publicarla.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src

# Extras: conectores reales y el SDK del proveedor elegido. Quitar los que no se usen.
RUN pip install ".[k8s,oracle,postgres,anthropic]"

# Usuario sin privilegios; el sistema de archivos de la imagen se monta en solo lectura.
RUN useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin agente
USER 10001

EXPOSE 8000
CMD ["uvicorn", "agente_diagnostico.api.app:crear_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]
