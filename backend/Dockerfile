# Backend image. Build from the repository root (the campus data lives in frontend/src/data):
#   docker build -f backend/Dockerfile -t tiet-navigator-api .
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    CAMPUS_DATA_DIR=/app/data

WORKDIR /app

# Dependencies first, so code changes don't reinstall them. Exact versions from requirements.txt,
# so every build installs what was tested. The app itself runs from /app/app.
COPY backend/requirements.txt ./
RUN pip install -r requirements.txt

COPY backend/app ./app
COPY backend/alembic ./alembic
COPY backend/alembic.ini ./
COPY backend/scripts/docker-entrypoint.sh ./
# The same version-controlled JSON the frontend is built from.
COPY frontend/src/data/campus.json frontend/src/data/edits.json frontend/src/data/manual.json ./data/

# Never run as root inside the container.
RUN useradd --create-home --uid 1000 appuser && chmod +x docker-entrypoint.sh
USER appuser

EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=3s --start-period=10s --retries=5 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health', timeout=2)"

ENTRYPOINT ["./docker-entrypoint.sh"]
CMD ["uvicorn", "app.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000", "--workers", "2", "--proxy-headers"]
