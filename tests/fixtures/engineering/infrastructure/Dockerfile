FROM python:3.12-slim AS base
WORKDIR /app

FROM base AS deps
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

FROM deps AS test
COPY . .
RUN python -m pytest

FROM node:20-slim AS apidocs
WORKDIR /site
COPY docs/ .
RUN npx --yes @redocly/cli build-docs openapi.yaml -o index.html

FROM base AS runtime
COPY --from=deps /usr/local/lib/python3.12/site-packages /usr/local/lib/python3.12/site-packages
COPY app/ app/
CMD ["python", "-m", "app.main"]
