# syntax=docker/dockerfile:1
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY pyproject.toml README.md LICENSE NOTICE ./
COPY src ./src
COPY examples ./examples

RUN pip install --no-cache-dir . \
    && useradd --create-home --uid 10001 virtrig

USER virtrig

EXPOSE 5020 9100 9200

ENTRYPOINT ["virtrig"]
CMD ["--help"]
