FROM ghcr.io/astral-sh/uv:0.12.7@sha256:95f2aa1fe59274951cfe9b0cbc7972e879ff1004bc8945d130a32eb0dbd85945 AS uv
FROM python:3.12-slim-trixie@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016 AS dependencies
COPY --from=uv /uv /usr/local/bin/uv
WORKDIR /srv
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project --no-cache --python /usr/local/bin/python

FROM python:3.12-slim-trixie@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016
# Security updates available after the pinned base was published.
RUN apt-get update && apt-get install -y --no-install-recommends --only-upgrade \
    libc-bin=2.41-12+deb13u6 libc6=2.41-12+deb13u6 \
    libssl3t64=3.5.10-1~deb13u1 openssl=3.5.10-1~deb13u1 \
    openssl-provider-legacy=3.5.10-1~deb13u1 libzstd1=1.5.7+dfsg-1+deb13u1 \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /srv/apps/api
ENV PATH="/srv/.venv/bin:${PATH}" PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY --from=dependencies /srv/.venv /srv/.venv
COPY app app
COPY migrations migrations
COPY alembic.ini .
USER 65532:65532
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s CMD ["python","-c","import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health',timeout=2).close()"]
CMD ["uvicorn","app.main:create_app","--factory","--host","0.0.0.0","--port","8000","--no-proxy-headers","--no-access-log","--limit-concurrency","48","--timeout-keep-alive","5","--timeout-graceful-shutdown","20"]
