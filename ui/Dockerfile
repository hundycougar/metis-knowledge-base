# Standalone Metis web UI image, built from this repository.
#
# Context is app/apps/api (the same tree as the API image). The image includes
# life_engines and the rest of personal_assistant_api, plus the metis_* UI modules.
# The dashboard plugin is not baked in. ui/run-ui.sh bind-mounts it read-only at /plugin.
#
#   docker build -f ui/Dockerfile -t metis-ui-test:life-engines-ui app/apps/api
#
# Then point ui/run-ui.sh at that tag and rerun it. Do not change the env file.
FROM python:3.14.3-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/src \
    UV_LINK_MODE=copy \
    METIS_UI_HOST=0.0.0.0 \
    METIS_UI_PORT=8787 \
    METIS_UI_ALLOW_PUBLIC_BIND=true

WORKDIR /app

# Same runtime libraries as the API image: PDF export and meeting audio.
RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg \
       libpango-1.0-0 libpangoft2-1.0-0 libharfbuzz-subset0 fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*

RUN pip install --no-cache-dir uv==0.11.8

COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev

COPY src ./src
COPY alembic.ini ./
COPY migrations ./migrations

EXPOSE 8787

CMD ["uv", "run", "--no-sync", "python", "-m", "personal_assistant_api.metis_ui"]
