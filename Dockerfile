# Demo web del radar (Render free / Cloud Run). Mismo patrón que agente-comercio-whatsapp: una imagen, uvicorn, PORT del entorno.
FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:0.11.13 /uv /bin/uv

RUN useradd --create-home appuser && mkdir /app && chown appuser /app
USER appuser
WORKDIR /app

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_NO_CACHE=1 \
    PYTHONUNBUFFERED=1 \
    VIRTUAL_ENV=/app/.venv

# Solo las dependencias del demo (deploy/demo-requirements.txt), no el pipeline completo.
COPY --chown=appuser deploy/demo-requirements.txt ./
RUN uv venv /app/.venv && uv pip install --no-cache -r demo-requirements.txt

COPY --chown=appuser src ./src
ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONPATH=/app/src

# Render inyecta PORT (10000 por defecto). `exec` para que uvicorn reciba SIGTERM.
CMD exec uvicorn radar_cmf.demo.app:app --host 0.0.0.0 --port ${PORT:-8080} --no-access-log
