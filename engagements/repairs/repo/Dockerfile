FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 CONFIG_DIR=/app/config PORT=8080
RUN useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin app
WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-cache-dir .
COPY config ./config
USER 10001
EXPOSE 8080
# RESOURCE_URL, TOKENS_FILE (or JWT_ISSUER and JWT_JWKS_URL) and ALLOWED_HOSTS come from the
# deployment. Without them the gateway refuses to start.
CMD ["sh", "-c", "exec uvicorn --factory repairs_line.server:from_env --host 0.0.0.0 --port ${PORT}"]
