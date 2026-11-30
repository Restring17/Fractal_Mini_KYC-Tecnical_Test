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

## Face detection model

`app/onboarding/adapters/models/face_detection_yunet_2026may.onnx` is YuNet, from
[OpenCV Zoo](https://github.com/opencv/opencv_zoo/tree/eb9f4f2d4b79b58e5513b5d25d5f0243a8357bf4/models/face_detection_yunet)
(commit `eb9f4f2`, MIT license next to the file). It is committed, so neither the build nor the
startup downloads anything. SHA-256:
`ebafce4e3c118d6554634be5c27ab333b4c047a9a8c3faf1d7cf93101c22f0f0`.

When the model loads, OpenCV 5 logs a harmless `setPreferableTarget` warning.
The image tests use a public RENIEC specimen, not a real person's document.

## Document extraction

`OCR_PROVIDER` selects the extractor (only `gemini` for now) in
`app/onboarding/adapters/providers.py`. Gemini needs `GEMINI_API_KEY`; `GEMINI_MODEL` defaults to
`gemini-3.5-flash-lite`. The prompt is in `app/onboarding/adapters/prompts/dni_extraction.txt`.

The tests use the real SDK on a fake HTTP transport, so they need neither network nor a key. Their
answers in `tests/onboarding/adapters/recordings/` were recorded from the API with the specimens
and a plain image. `responseId` and `thoughtSignature` were removed.

## Docker

`Dockerfile` builds a slim, non-root image with the locked dependencies (no dev tools). The same
image runs the API and, as the `migrate` service in `docker-compose.yml`, the Alembic migrations.
`PORT` defaults to 8000 (Railway sets its own). `ALLOWED_ORIGINS` is a comma-separated allow-list
of browser origins; `*` is rejected at startup.

`spikes/` holds throwaway scripts (T-04) and is not part of the application.
