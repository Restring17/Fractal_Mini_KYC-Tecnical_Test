# Fractal_Mini_KYC-Technical_Test
Mini KYC digital onboarding PoC: Peruvian DNI extraction (Gemini Flash), deterministic scoring, operator dashboard &amp; RAG FAQ assistant.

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
