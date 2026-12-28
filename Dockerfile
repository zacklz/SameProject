FROM python:3.12-slim

LABEL org.opencontainers.image.source="https://github.com/zacklz/SameProject" \
      org.opencontainers.image.title="SameProject" \
      org.opencontainers.image.description="Private sync for project handoffs across AI tools."

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app

COPY requirements-server.txt .
RUN pip install --no-cache-dir -r requirements-server.txt \
    && mkdir -m 700 /data /data/projects \
    && chown -R 10001:10001 /data

COPY workspace_fs.py handoff.py sync_transport.py sync_index.py sync_mcp.py web_ui.py sync_server.py .
USER 10001:10001
EXPOSE 8741
VOLUME ["/data"]

HEALTHCHECK --interval=20s --timeout=3s --start-period=5s \
  CMD ["python", "-c", "from urllib.request import urlopen; urlopen('http://127.0.0.1:8741/healthz', timeout=2).close()"]

CMD ["python", "sync_server.py"]
