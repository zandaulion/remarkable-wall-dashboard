# One container: renders every 15 minutes and serves the PNG to the tablet.
FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    CHROME_BIN=/usr/bin/chromium \
    DASHBOARD_OUTPUT_DIR=/data/output \
    DASHBOARD_CACHE_DIR=/data/cache

WORKDIR /app
COPY requirements.txt .
# Debian's Chromium: multi-arch (amd64, arm64) and much smaller than Playwright's bundle
RUN apt-get update \
 && apt-get install -y --no-install-recommends chromium fonts-cantarell fonts-dejavu-core \
 && pip install --no-cache-dir -r requirements.txt \
 && rm -rf /var/lib/apt/lists/* /root/.cache

COPY . .
RUN useradd --system --uid 10001 --home /data dashboard \
 && mkdir -p /data/output /data/cache /config \
 && chown -R dashboard /data

USER dashboard
EXPOSE 8119
VOLUME ["/data"]
CMD ["python", "serve.py", "--host", "0.0.0.0", "--render-every", "15m", "--config", "/config/config.yaml"]
