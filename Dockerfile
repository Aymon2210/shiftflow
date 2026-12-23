FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --system --uid 10001 appuser && mkdir -p /app/runtime && chown 10001 /app/runtime
COPY . .
USER 10001
EXPOSE 8765
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s CMD ["python","-c","import urllib.request; urllib.request.urlopen('http://127.0.0.1:8765/readyz',timeout=4).read()"]
CMD ["python","server.py","--bind","0.0.0.0"]
