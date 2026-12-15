FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY cricket_monitor ./cricket_monitor
COPY config ./config
COPY tests ./tests
RUN python -m py_compile cricket_monitor/odds_api_worker.py \
 && python -m unittest discover -s tests -p 'test_odds_api_worker_config.py' -v
CMD ["python", "-m", "cricket_monitor.odds_api_worker"]
