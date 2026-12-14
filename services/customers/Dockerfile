# Imagen base fijada por digest (python:3.12-slim a 2026-12-14): dos builds dan el mismo sistema.
# Para actualizarla, ver el README de la raíz («Actualizar dependencias e imagen base»).
FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016

# Revisión de git con la que se construyó la imagen (docker build --build-arg GIT_SHA=...).
ARG GIT_SHA=desconocida
LABEL org.opencontainers.image.revision=$GIT_SHA

ENV PYTHONDONTWRITEBYTECODE=1     PYTHONUNBUFFERED=1     PYTHONPATH=/srv/customers

WORKDIR /srv/customers

# Dependencias primero, desde el archivo de bloqueo con hashes (pip rechaza cualquier paquete que
# no coincida). Esta capa solo se reconstruye cuando cambian las dependencias, no con cada
# cambio de código.
COPY requirements.txt ./
RUN pip install --no-cache-dir --require-hashes -r requirements.txt

COPY app ./app
COPY alembic.ini ./
COPY alembic ./alembic

RUN useradd --system --no-create-home --uid 10001 customers
USER customers

EXPOSE 8000

# Liveness: no depende de la base de datos (ver README, «Errores y resiliencia»)
HEALTHCHECK --interval=30s --timeout=3s --start-period=10s --retries=3     CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=2).status == 200 else 1)"

CMD ["uvicorn", "app.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]
