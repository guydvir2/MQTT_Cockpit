FROM python:3.13-slim
RUN apt-get update && apt-get install -y --no-install-recommends tzdata && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
ARG BUILD_BRANCH=unknown
ARG BUILD_COMMIT=
ENV BUILD_BRANCH=$BUILD_BRANCH BUILD_COMMIT=$BUILD_COMMIT COCKPIT_HTTP_PORT=8090
EXPOSE 8090
HEALTHCHECK --interval=15s --timeout=3s --start-period=20s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8090/api/version', timeout=2)"
CMD ["python", "-m", "cockpit"]
