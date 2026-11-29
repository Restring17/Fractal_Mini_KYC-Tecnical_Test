# Fractal_Mini_KYC-Technical_Test

[![CI](https://github.com/Restring17/Fractal_Mini_KYC-Tecnical_Test/actions/workflows/ci.yml/badge.svg?branch=develop)](https://github.com/Restring17/Fractal_Mini_KYC-Tecnical_Test/actions/workflows/ci.yml)

Mini KYC digital onboarding PoC: Peruvian DNI extraction (Gemini Flash), deterministic scoring, operator dashboard &amp; RAG FAQ assistant.

## Live demo

| Service | URL |
| :--- | :--- |
| Web | https://web-production-ce620979.up.railway.app |
| API (Swagger UI) | https://api-production-0be55160.up.railway.app/docs |

Deployed on Railway from `develop`, only after CI passes. Setup and settings: [`docs/deployment.md`](docs/deployment.md).

## Run locally with Docker

Requires Docker with Compose v2.

```bash
cp .env.example .env   # then set MYSQL_PASSWORD, MYSQL_ROOT_PASSWORD and GEMINI_API_KEY
docker compose up --build
```

| Service | URL | What it is |
| :--- | :--- | :--- |
| `web` | http://localhost:8080 | React SPA served by unprivileged nginx (CSP and security headers) |
| `api` | http://localhost:8000/docs | FastAPI (Swagger UI); `/health` checks the database |
| `db` | `127.0.0.1:3306` | MySQL 8.4 (utf8mb4), data in the `db-data` volume |
| `migrate` | — | Runs `alembic upgrade head` once, before the API starts |

Start order: `db` healthy → `migrate` finished → `api` healthy → `web`. Reset the database with
`docker compose down -v`. To run each part without Docker, see [`api/README.md`](api/README.md)
and [`web/README.md`](web/README.md).

All ports are bound to `127.0.0.1`, so the stack is not reachable from the local network.

## Continuous integration

[`.github/workflows/ci.yml`](.github/workflows/ci.yml) runs on every pull request and every push
to `develop` and `main`:

| Job | Checks |
| :--- | :--- |
| Secret scan | gitleaks over the full Git history (RNF-11) |
| API | ruff (lint and format), pyright strict, import-linter contracts, pytest with branch coverage ≥ 90% (RNF-19), including MySQL 8.4 integration tests with Testcontainers, pip-audit |
| Web | ESLint, `tsc -b`, Vitest with coverage, production build, npm audit (moderate and above) |
| Docker | Builds the `api` and `web` images (no push) |

Actions are pinned to commit SHAs. [Dependabot](.github/dependabot.yml) opens weekly update PRs to
`develop` for uv, npm, Docker base images and the actions themselves.
