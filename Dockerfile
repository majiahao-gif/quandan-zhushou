FROM ghcr.io/astral-sh/uv:python3.11-bookworm-slim
WORKDIR /srv
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY app ./app
COPY voucher_agent ./voucher_agent
EXPOSE 8081
CMD ["/srv/.venv/bin/uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8081"]
