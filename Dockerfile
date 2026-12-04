FROM node:22-alpine AS frontend-builder

WORKDIR /app/frontend

COPY frontend/package.json frontend/package-lock.json* ./
RUN if [ -f package-lock.json ]; then npm ci; else npm install; fi

COPY frontend/ /app/frontend/
COPY assets/ /app/assets/
RUN npm run build

FROM python:3.12-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app

RUN pip install --no-cache-dir \
    "fastapi>=0.138,<1" \
    "starlette>=1.3,<2" \
    "uvicorn>=0.49,<1" \
    "pydantic>=2.13,<3" \
    "python-dotenv>=1.2,<2" \
    "google-genai>=3.6.1,<4" \
    "httpx>=0.28,<1"

COPY backend/ ./backend/
COPY seed/seed.json ./seed/seed.json
COPY assets/ ./assets/
COPY --from=frontend-builder /app/frontend/dist ./frontend/dist

RUN mkdir -p /app/sandboxes

EXPOSE 8000

CMD ["python", "-m", "backend.app.main", "--root", "/app", "--host", "0.0.0.0", "--port", "8000"]
