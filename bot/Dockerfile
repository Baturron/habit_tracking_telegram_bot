FROM python:3.11-slim

WORKDIR /app

RUN pip install --no-cache-dir poetry==2.1.3
COPY pyproject.toml ./
RUN poetry config virtualenvs.create false \
    && poetry install --only main --no-root --no-interaction

COPY bot ./bot

CMD ["python", "-m", "bot.main"]
