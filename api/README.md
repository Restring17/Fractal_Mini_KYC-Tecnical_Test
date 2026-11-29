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

`pytest` fails below 90% branch coverage. `tests/integration/` starts MySQL 8.4 with
Testcontainers (Docker required), applies the Alembic migrations as a non-root user, and tests the
schema and stored procedures, including rollbacks. Skip them with `uv run pytest -m "not integration"`. `lint-imports` keeps `app.onboarding.domain` free of
FastAPI, the database driver, the AI SDK and image libraries, and keeps the features independent.

### Mutation testing (RNF-20)

```bash
uv run mutmut run && uv run mutmut results
```

mutmut mutates only `app/onboarding/domain/` (checks, rules and status) and runs the domain tests
against each mutant. The target is a mutation score of at least 80%. Last run (T-15): 191 of 194
mutants killed (98.5%). The 3 survivors drop `strict=True` from the `zip` in the check digit; they
are equivalent because the number is already validated to be exactly 8 digits. It runs locally,
not in CI: the full suite already gates every PR, and the mutation score is a report.

## Docker

`Dockerfile` builds a slim, non-root image with the locked dependencies (no dev tools). The same
image runs the API and, as the `migrate` service in `docker-compose.yml`, the Alembic migrations.
`PORT` defaults to 8000 (Railway sets its own). `ALLOWED_ORIGINS` is a comma-separated allow-list
of browser origins; `*` is rejected at startup.

`spikes/` holds throwaway scripts (T-04) and is not part of the application.
