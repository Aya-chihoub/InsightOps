FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY data data
COPY insightops insightops
USER 10001
EXPOSE 8765
HEALTHCHECK --interval=30s --start-period=15s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8765/health', timeout=5)"
CMD ["python", "-m", "uvicorn", "insightops.api:app", "--host", "0.0.0.0", "--port", "8765"]
