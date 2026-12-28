# InterviewCoach in one container: FastAPI serves the API and the React build.
#
# No secret is needed to build it. Pass them only when it runs (see README.md).

FROM node:24-slim AS frontend
WORKDIR /frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    # The server refuses to start in this mode without its security settings.
    APP_ENV=production \
    FRONTEND_DIR=/app/frontend

WORKDIR /app/backend
COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/ ./
COPY --from=frontend /frontend/dist /app/frontend

RUN useradd --system --no-create-home app
USER app

EXPOSE 10000

# One worker, because interviews are kept in the memory of the process.
# Render sets PORT.
CMD ["sh", "-c", "exec uvicorn main:app --host 0.0.0.0 --port ${PORT:-10000} --workers 1 --no-server-header --timeout-graceful-shutdown 10"]
