# Single CPU container: API + built web app. Run the worker as a second service (docker-compose.yml).
FROM node:22-slim AS web
WORKDIR /web
COPY apps/web/package*.json ./
RUN npm ci
COPY apps/web/ ./
RUN npm run build

FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.13 /uv /usr/local/bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock LICENSE ./
RUN uv sync --frozen --no-dev --no-install-project
COPY src ./src
COPY docs ./docs
RUN uv sync --frozen --no-dev
COPY --from=web /web/dist ./apps/web/dist
ENV NORDGRID_DATA_DIR=/data HOST=0.0.0.0 PORT=8000
VOLUME /data
EXPOSE 8000
CMD ["uv", "run", "--no-sync", "nordgrid-api"]
