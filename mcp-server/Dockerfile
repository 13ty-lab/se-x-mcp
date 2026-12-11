FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY mcp-server/requirements.txt ./requirements.txt
COPY constraints.txt ./constraints.txt
RUN python -m pip install --no-cache-dir -r requirements.txt -c constraints.txt \
    && python -m pip check

COPY mcp-server/*.py ./

RUN useradd --create-home --uid 1000 app \
    && mkdir -p /vault \
    && chown -R app:app /app /vault

USER app

EXPOSE 8890

CMD ["python", "server.py"]
