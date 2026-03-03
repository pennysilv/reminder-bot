FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

WORKDIR /app

COPY pyproject.toml /app/pyproject.toml
COPY src /app/src
COPY llms.txt /app/llms.txt
COPY README.md /app/README.md

RUN pip install --no-cache-dir --upgrade pip && pip install --no-cache-dir .

CMD ["reminder-api"]
