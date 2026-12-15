FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY cricket_monitor ./cricket_monitor
COPY config ./config
CMD ["python", "-m", "cricket_monitor.odds_api_worker"]
