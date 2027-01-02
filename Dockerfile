# opensteuer for the own computer or the server at home: docs/app/e5c-home-install.md
FROM node:24-slim AS web
WORKDIR /src
RUN npm install --global pnpm@12
ARG OPENSTEUER_SOURCE_URL
COPY package.json pnpm-lock.yaml pnpm-workspace.yaml ./
COPY web/package.json web/
RUN pnpm install --frozen-lockfile
COPY web web
RUN pnpm --dir web build

FROM python:3.15-slim AS program
COPY --from=ghcr.io/astral-sh/uv:0.9 /uv /usr/local/bin/uv
WORKDIR /src
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PROJECT_ENVIRONMENT=/opt/opensteuer UV_PYTHON_DOWNLOADS=never
COPY pyproject.toml uv.lock ./
COPY pakete pakete
COPY regeln regeln
COPY tipps tipps
RUN uv sync --locked --no-dev --all-packages --no-editable \
  # Every rule file is checked once here instead of at each start.
  && cd / && /opt/opensteuer/bin/python -m opensteuer_app.rule_package check-bundled

# Only the knowledge for other assistants, without cases and without a database: docs/app/e9-assistants.md
#   docker build --target knowledge -t opensteuer-knowledge .
FROM python:3.15-slim AS knowledge
RUN useradd --uid 1000 --no-create-home steuer
COPY --from=program /opt/opensteuer /opt/opensteuer
COPY LICENSES /opt/licenses
ENV PATH=/opt/opensteuer/bin:$PATH PYTHONDONTWRITEBYTECODE=1
USER steuer
EXPOSE 8100
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s \
  CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8100/health', timeout=4)"]
ENTRYPOINT ["opensteuer-app", "mcp-public", "--host", "0.0.0.0", "--port", "8100"]

FROM python:3.15-slim
RUN apt-get update \
  && apt-get install --yes --no-install-recommends tesseract-ocr tesseract-ocr-deu \
  && rm -rf /var/lib/apt/lists/* \
  && useradd --uid 1000 --create-home steuer && install --directory --owner steuer --mode 700 /data
COPY --from=program /opt/opensteuer /opt/opensteuer
COPY --from=web /src/web/dist /opt/web
COPY LICENSES /opt/licenses
ENV PATH=/opt/opensteuer/bin:$PATH PYTHONDONTWRITEBYTECODE=1 \
  OPENSTEUER_DATABASE=sqlite:////data/opensteuer.db OPENSTEUER_PASSWORD_FILE=/data/password.json
USER steuer
WORKDIR /data
VOLUME /data
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s \
  CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/access', timeout=4)"]
CMD ["opensteuer-app", "serve", "--host", "0.0.0.0", "--port", "8000", "--web", "/opt/web"]
