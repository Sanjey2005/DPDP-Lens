# The app image: the scan worker (task 2.2), the API (task 2.3) and the browser sandbox's
# browser server (task 2.5). Microsoft's official Playwright image gives Python 3.12 and
# the browsers built for the pinned playwright package (uv.lock: 1.65.2); the two
# versions must match, and the worker's client must match the browser server's exactly.
FROM mcr.microsoft.com/playwright/python:v1.65.2-noble

ENV UV_PYTHON=/usr/bin/python3 \
    UV_PYTHON_DOWNLOADS=never \
    UV_LINK_MODE=copy \
    UV_COMPILE_BYTECODE=1 \
    PATH=/app/.venv/bin:$PATH \
    PYTHONUNBUFFERED=1 \
    DPDP_EVIDENCE_ROOT=/app/evidence

RUN pip install --no-cache-dir --break-system-packages uv==0.11.21

WORKDIR /app
# Dependencies first, so a code change does not reinstall them.
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-dev --no-install-project
# .dockerignore keeps private data (sites.csv, deny list), evidence and secrets out.
COPY dpdp_lens ./dpdp_lens
COPY rules ./rules
COPY data ./data
RUN uv sync --frozen --no-dev \
    && mkdir -p /app/evidence \
    && chown -R pwuser:pwuser /app/evidence

USER pwuser
CMD ["dpdp", "worker"]
