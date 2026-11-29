# Mini KYC API

FastAPI backend. Layout and decisions: [`docs/technical-design.md`](../docs/technical-design.md), section 3.2.

## Run locally

Requires [uv](https://docs.astral.sh/uv/). uv installs Python 3.12 if it is missing.

```bash
cd api
uv sync
uv run --env-file ../.env uvicorn app.main:create_app --factory --reload
```

- Health check: http://localhost:8000/health (`503` while MySQL is not reachable)
- Swagger UI: http://localhost:8000/docs
- MySQL: `docker compose up -d db` from the repository root gives a local database on
  `127.0.0.1:3306`; apply migrations with `uv run --env-file ../.env alembic upgrade head`.

## Quality checks

```bash
uv run ruff check . && uv run ruff format --check .
uv run pyright
uv run lint-imports
uv run pytest
```

`pytest` fails below 90% branch coverage. `lint-imports` keeps `app.onboarding.domain` free of
FastAPI, the database driver, the AI SDK and image libraries, and keeps the features independent.

## Docker

`Dockerfile` builds a slim, non-root image with the locked dependencies (no dev tools). The same
image runs the API and, as the `migrate` service in `docker-compose.yml`, the Alembic migrations.
`PORT` defaults to 8000 (Railway sets its own). `ALLOWED_ORIGINS` is a comma-separated allow-list
of browser origins; `*` is rejected at startup.

`spikes/` holds throwaway scripts (T-04) and is not part of the application.
