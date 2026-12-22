FROM python:3.11-slim
WORKDIR /app/backend
COPY backend/requirements.txt backend/requirements-vacancy-cron.txt ./
RUN python -m pip install --no-cache-dir -r requirements-vacancy-cron.txt
COPY backend/lib ./lib
COPY backend/scripts ./scripts
ENV PYTHONUNBUFFERED=1
# The per-service Railway start command selects the worker or its safe probe.
CMD ["python", "-m", "scripts.vacancy_cron", "--help"]
