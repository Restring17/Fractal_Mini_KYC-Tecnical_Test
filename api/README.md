# Mini KYC API

FastAPI backend. Layout and decisions: [`docs/technical-design.md`](../docs/technical-design.md), section 3.2.

## Run locally

Requires [uv](https://docs.astral.sh/uv/). uv installs Python 3.12 if it is missing.

```bash
cd api
uv sync
uv run --env-file ../.env uvicorn app.main:create_app --factory --reload --log-config app/logging.json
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
against each mutant. The target is a mutation score of at least 80%. Last run (T-29): 191 of 194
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

## Image inspection

`app/onboarding/adapters/opencv_image.py` looks for the face in four orientations and measures the
sharpness of the text to its right. With several, the lowest value counts. Without that text,
it measures the centre and reports no face. `SHARPNESS_MIN` (190) and `SHARPNESS_OPTIMAL` (300)
only make sense with this measure: if you change it, calibrate them again. The method and its
limits are in the [measurements](../docs/measurements.md#threshold-calibration-t-26).

## Document extraction

`OCR_PROVIDER` selects the extractor (only `gemini` for now) in
`app/onboarding/adapters/providers.py`. Gemini needs `GEMINI_API_KEY`; `GEMINI_MODEL` defaults to
`gemini-3.5-flash-lite`. The prompt is in `app/onboarding/adapters/prompts/dni_extraction.txt`.

The tests use the real SDK on a fake HTTP transport, so they need neither network nor a key. Their
answers in `tests/onboarding/adapters/recordings/` were recorded from the API with the specimens
and a plain image. `responseId` and `thoughtSignature` were removed.

## Verification endpoint

```bash
curl -F "email=ana@example.com" -F "document=@dni.jpg" http://localhost:8000/api/v1/verifications
```

`201` returns the recorded attempt, including those rejected by the business rules
(`"status": "REJECTED"`). Every error code has an example in Swagger. Each valid image uses one
Gemini request. Use sample documents only, never a real person's DNI.

- `app/main.py` wires everything: to replace a piece, implement its port (`app/onboarding/ports.py`).
- Uploads stay in memory (`app/onboarding/uploads.py`): do not read them from another route
  without a size limit (`app/shared/body_limit.py`).
- `tests/integration/test_verification_flow.py` runs the whole flow against a real MySQL and
  OpenCV, with a recorded Gemini answer. The other tests use the fakes in
  `tests/onboarding/fakes.py`, so no test needs a key.

## FAQ assistant

```bash
curl -H "Content-Type: application/json" -d '{"question": "¿Qué formato debe tener la foto?"}' \
  http://localhost:8000/api/v1/faq/questions
```

`200` returns `{answered, answer, sources}`. With `answered: false`, the FAQ does not have the
information and the text is fixed. Never write personal data in a question: it is sent to Gemini.

- `app/faq_chat/data/faq.es.json` holds the entries. Their embeddings are computed at startup with
  one request and kept in memory (`retrieval.py`).
- If that request fails, the API logs `FAQ assistant not ready` and starts anyway. A later question
  tries again, at least 30 s after the previous attempt started. Until then, the answer is a `503`.
- `GEMINI_EMBEDDING_MODEL` must be a model with the same API as `gemini-embedding-001`.
  `gemini-embedding-2` needs changes in `gemini_embedder.py`, and is rejected until then.
- Each question retrieves the 8 most similar entries (`_TOP_K` in `service.py`).
- Below `FAQ_MIN_SIMILARITY` (0.64, calibrated in T-26), the generator is not called. A question
  uses one embedding request and, if it reaches the threshold, one request of `GEMINI_MODEL`,
  which shares its quota with the document extraction.
- The prompt is in `app/faq_chat/adapters/prompts/faq_answer.txt`.
- The tests use the fakes in `tests/faq_chat/fakes.py`, or the real SDK on a fake HTTP transport.

## Rate limit

Each client IP can send 10 submissions and 20 questions per minute (`_RATE_LIMITS` in
`app/main.py`, indexed by method and path). The excess gets a `429` with `rate_limited` and
`Retry-After`, before its body is read (`app/shared/rate_limit.py`). To limit another route, add
it to `_RATE_LIMITS` and add `RATE_LIMITED_RESPONSES` to its `responses`.

- Invalid requests also count; `GET`, preflight and rejected (`429`) requests do not.
- The client IP is a single valid `X-Real-IP` (set by Railway's edge); otherwise, the
  connection's IP. Anyone who reaches the API without going through that edge can forge it, so
  check the IP before exposing the API through a TCP proxy or an internal proxy. Railway can also
  change its headers.
- The middleware never reads `X-Forwarded-For`. By default, Uvicorn only uses it for connections
  from `127.0.0.1` and `::1`. Do not set `FORWARDED_ALLOW_IPS=*`: any client could then forge
  the connection's IP.
- IPv6 addresses are grouped by /64. The IP is never logged.
- The counters are in memory. They restart with each deployment and only work with one process
  and one replica. `limits` keeps an empty entry per IP and route until the restart.
- It does not guarantee Gemini's quota for the whole application (15 requests per minute). That
  case is a `503`.

## Errors and logs

Every error is an RFC 9457 Problem Details response (`application/problem+json`) with a stable
`code` and a `requestId` (also in the `X-Request-ID` header). To add an error, define a `Problem`
next to the feature's router and return `problem_response(...)`. The full list is in the technical
design, section 6.

`app/logging.json` writes every log as one JSON line. **Always start the API with
`--log-config app/logging.json`** (the Docker image does): without it, Uvicorn writes query
strings and unmasked data. Search the logs by `requestId` to find what happened in a request.

- Numbers of 8 or more digits are masked (`*****678`), except in `requestId`.
- Exceptions are logged with their type, numeric code and stack, but **without their message**,
  because it can quote personal data. To log a cause, write a fixed text.
- Never log bodies, emails, names or images: only document numbers are masked.

## Docker

`Dockerfile` builds a slim, non-root image with the locked dependencies (no dev tools). The same
image runs the API and, as the `migrate` service in `docker-compose.yml`, the Alembic migrations.
`PORT` defaults to 8000 (Railway sets its own). `ALLOWED_ORIGINS` is a comma-separated allow-list
of browser origins; `*` is rejected at startup.

`spikes/` is not part of the application: it has a throwaway script (T-04), the calibration one
(T-26) and two for the measurements on the deployment (T-28). The calibration script needs local
samples, and its last three steps use Gemini's quota. `performance_measurements.py` also needs
them, and its `run` step sends real requests that use the quota and record attempts.
`performance_seed.py` writes to the database and deletes from it, so read
[its instructions](../docs/deployment.md#temporary-seed-for-the-measurements) first. Its
integration tests run it against MySQL 8.4.
