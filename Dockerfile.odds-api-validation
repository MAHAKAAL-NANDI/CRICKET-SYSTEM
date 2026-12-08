FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
RUN python -m pip install --no-cache-dir "websocket-client>=1.8,<2"
COPY scripts/odds_api_readonly_probe.py ./odds_api_readonly_probe.py
COPY scripts/odds_api_validation_service.py ./odds_api_validation_service.py
CMD ["python", "odds_api_validation_service.py"]
