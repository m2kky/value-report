FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PORT=8000 \
    META_REPORTER_DB_PATH=/data/meta_reporter.db \
    META_REPORTER_STORAGE_DIR=/data/storage \
    META_REPORTER_REPORT_DIR=/data/storage/reports

WORKDIR /app

COPY requirements.txt .
RUN python -m pip install --no-cache-dir --upgrade pip \
    && python -m pip install --no-cache-dir -r requirements.txt

COPY . .

RUN mkdir -p /data/storage/reports

EXPOSE 8000

CMD ["sh", "-c", "python -m uvicorn meta_reporter.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
