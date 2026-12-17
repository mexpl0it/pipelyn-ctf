# Shared Python runtime for every Pipelyn service. Built once by `make build`.
FROM docker.io/library/python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
COPY requirements.txt /tmp/requirements.txt
COPY vendor/ /tmp/vendor/
RUN pip install -r /tmp/requirements.txt /tmp/vendor/pipelyn-cron && rm -rf /tmp/requirements.txt /tmp/vendor \
 && useradd --create-home --uid 1000 app
WORKDIR /app
