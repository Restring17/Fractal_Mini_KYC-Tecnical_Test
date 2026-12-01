# Fractal_Mini_KYC-Technical_Test

[![CI](https://github.com/Restring17/Fractal_Mini_KYC-Tecnical_Test/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Restring17/Fractal_Mini_KYC-Tecnical_Test/actions/workflows/ci.yml)

Mini KYC digital onboarding PoC: Peruvian DNI extraction (Gemini Flash), deterministic scoring, operator dashboard &amp; RAG FAQ assistant.

A customer sends an email and a photo of the front of their DNI. The API rejects blurry photos before
calling the AI, reads the document with Gemini, scores the reading with its own checks and records
the attempt as **Verified**, **In review** or **Rejected**. An operator can search the attempts, and
an assistant answers questions using only the FAQ. The interface is in Spanish, because its users are
Peruvian customers; the code, the API and the documents are in English.

> **Use sample documents only, never a real person's DNI.** This is a proof of concept without
> login: anyone with the link can see the recorded attempts. Photos are sent to Gemini and are not
> stored. The accepted risks are in the [technical design](docs/technical-design.md#8-security-owasp).

**Contents:** [Live demo](#live-demo) · [Run locally](#run-locally-with-docker) ·
[Architecture](#architecture) · [API](#api) · [Key decisions](#key-decisions) ·
[Quality](#quality-and-mutation-testing) · [Results](#results) · [CI](#continuous-integration) ·
[Documents](#documents)

## Live demo

| Service | URL |
| :--- | :--- |
| Web | https://web-production-ce620979.up.railway.app |
| API (Swagger UI) | https://api-production-0be55160.up.railway.app/docs |
| Mockup (Figma) | https://www.figma.com/proto/L5Pxi107pkZoF3aSWP9zKH/Fractal-Mini-KYC---Mockup?node-id=0-1 (10 screens: use the arrow keys) |

Version 1.0.0, deployed on Railway from `main` (the release branch) only after CI passes. `develop` is
the integration branch. Setup and settings: [`docs/deployment.md`](docs/deployment.md).

## Run locally with Docker

Requires Git, Docker with Compose v2 and a Gemini API key from
[Google AI Studio](https://aistudio.google.com/apikey). Ports 3306, 8000 and 8080 must be free.

```bash
git clone https://github.com/Restring17/Fractal_Mini_KYC-Tecnical_Test.git
cd Fractal_Mini_KYC-Tecnical_Test
cp .env.example .env
```

Set `MYSQL_PASSWORD`, `MYSQL_ROOT_PASSWORD` and `GEMINI_API_KEY` in `.env`. You choose both
passwords, and they are only used locally. Then start everything:

```bash
docker compose up --build
```

Each submission with a sharp photo uses one Gemini request, and a question uses up to two. Starting
the API also uses one, for the embeddings of the FAQ.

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

## Architecture

```mermaid
flowchart LR
  Customer([Customer]) --> Web
  Operator([Operator]) --> Web
  Web["Web<br/>React SPA"] -->|"JSON and multipart"| API["API<br/>FastAPI"]
  API -->|stored procedures| DB[("MySQL 8.4")]
  API -->|"document reading, answers and embeddings"| Gemini[["Google Gemini"]]
```

The code is organised by feature, with layers inside. Only the AI, the database and the image
analysis have ports, so they can be replaced without touching the rules:

| Part | What it does |
| :--- | :--- |
| [`api/app/onboarding`](api/app/onboarding) | Submission, verification rules and the operator's history. `domain/` is pure: it uses no framework, database or AI SDK, and import-linter checks it in CI |
| [`api/app/faq_chat`](api/app/faq_chat) | FAQ assistant: embeddings in memory, similarity threshold, and answers with sources |
| [`api/app/shared`](api/app/shared) | Settings, database, errors, rate limit and logs |
| [`api/migrations`](api/migrations) | Tables and stored procedures, with Alembic |
| [`web/src/features`](web/src/features) | Customer view, operator view and assistant |

**A submission, step by step:**

1. Check the size and the signature, decode the image and measure its sharpness. A bad file is
   rejected here, without calling Gemini.
2. Gemini returns the DNI fields, with a strict schema.
3. Four checks give a score of up to 100: check digit (35), name (30), face (20) and sharpness (15).
4. The first rule that applies decides the status: under age or a score below 60, Rejected; any
   flag, such as an expired document, or a score below 85, In review; otherwise, Verified.
5. One stored procedure records everything in a single transaction.

Diagrams: [context](docs/diagrams/context-diagram.svg),
[sequence of a submission](docs/diagrams/sequence-cu01-verify-identity.svg) and
[data model](docs/diagrams/data-model.svg). More in the
[technical design](docs/technical-design.md#3-architecture).

## API

Swagger UI is at `/docs` and the schema at `/openapi.json`. Every endpoint has examples of its
answers and errors:

| Method and path | What it does |
| :--- | :--- |
| `POST /api/v1/verifications` | Verifies a document (`email` and `document`) and records the attempt. Limit: 10 per minute and IP |
| `GET /api/v1/verifications` | Lists the attempts, 20 per page. Filters: `status` and `q` (DNI or email) |
| `GET /api/v1/verifications/{publicId}` | Returns an attempt and the customer's other ones |
| `POST /api/v1/faq/questions` | Answers a question with its sources. Limit: 20 per minute and IP |
| `GET /health` | Checks that the API is running and the database answers |

```bash
curl -F "email=ana@example.com" -F "document=@dni.jpg" http://localhost:8000/api/v1/verifications
```

- **A rejection by the rules is not an error.** It is a `201` with `"status": "REJECTED"`, because
  the attempt is recorded.
- **Errors** are Problem Details (RFC 9457) with a stable `code`, such as `blurry_image`,
  `unsupported_format` or `ai_unavailable`. `/health` is the exception: if the database does not
  answer, its `503` has its own format. A `429` and an `ai_unavailable` also send `Retry-After`. The
  full list is in the [technical design](docs/technical-design.md#6-interfaces-and-api).

## Key decisions

The technical design compares each option with its alternatives, including what they do better:

| Decision | Main reason |
| :--- | :--- |
| [FastAPI](docs/technical-design.md#adr-01--backend-in-pythonfastapi) instead of .NET | The core is image processing and AI, where Python has the reference libraries |
| [React](docs/technical-design.md#adr-02--frontend-in-react) instead of Angular | Lighter for two views and an assistant |
| [MySQL 8.4](docs/technical-design.md#adr-03--mysql-84) instead of SQL Server | Railway offers it as a managed service |
| [Gemini Flash](docs/technical-design.md#adr-04--gemini-flash-with-structured-output) for the reading | Returns the fields as JSON, and also covers the FAQ. It can invent data, so my checks and the operator's review reduce that risk, but do not remove it |
| [Code by feature](docs/technical-design.md#2-approaches-considered), with ports only for the AI, the database and the image analysis | Testable rules and a replaceable AI, without more structure than a PoC needs |
| [One stored procedure](docs/technical-design.md#adr-07--atomic-recording-with-one-sp-and-json) to record an attempt | The database guarantees that everything is recorded, or nothing |
| [My own score](docs/technical-design.md#adr-08--deterministic-confidence-instead-of-the-llms) instead of the AI's confidence | Reproducible and testable. It measures the reading, not the identity |
| [Embeddings in memory](docs/technical-design.md#adr-09--rag-with-in-memory-embeddings) for the FAQ | 27 entries do not need a vector database |
| [DNI photos are not stored](docs/technical-design.md#adr-10--do-not-store-the-dni-image) | Less personal data to protect |
| [Check digit](docs/technical-design.md#adr-11--check-digit-as-an-unofficial-heuristic) as a warning | RENIEC does not publish the algorithm, so a mismatch never rejects an attempt directly: it raises a flag and loses 35 points |

## Quality and mutation testing

| Check | Result |
| :--- | :--- |
| API tests | 745, with 100% branch coverage (CI requires 90%). They include integration tests with MySQL 8.4 |
| Web tests | 220, with 98.89% branch coverage |
| Mutation testing of the rules (RNF-20: ≥ 80%) | **98.5%: met** (191 of 194 mutants killed) |
| Installation from scratch (RNF-23: ≤ 10 min) | **65 s: met** (one run, from `git clone` until the API and the web answered) |

mutmut changes the code in `api/app/onboarding/domain/` and checks that the domain tests fail. I ran
it again in T-29 (2026-12-01), with the same result as in T-21. The 3 mutants that survive only
remove `strict=True` from a `zip`. They are equivalent, because the number always has 8 digits by
then. mutmut does not cover the rest of the code and is not part of CI. The commands are in
[`api/README.md`](api/README.md#quality-checks) and [`web/README.md`](web/README.md#quality-checks).

I ran the installation test on 2026-12-01 (T-30), with the steps above, in an isolated Docker engine
(`docker:dind`) with no images, volumes or build cache. The time includes downloading the images and
building the app, but not installing Docker or Git, or getting the API key. The API was healthy
with the migrations applied, the web answered, and a blurry photo was rejected with a 422. It used my
PC and its network, so another computer can take longer. The Gemini key was fake, so this test does
not cover reading a DNI or the assistant's answers.

## Results

Measured on 2026-12-01. **Two goals are not fully met:** ON-05 (FAQ answers) and RNF-02 (rejection
time of blurry photos). The method, the fixes and all the limits are in
[`docs/measurements.md`](docs/measurements.md).

### Threshold calibration (T-26)

These are the default values; environment variables can change them without touching the code:

| Variable | Value | Effect |
| :--- | :--- | :--- |
| `SHARPNESS_MIN` | 190 | Below it, the image is rejected as blurry without calling Gemini |
| `SHARPNESS_OPTIMAL` | 300 | From this value, the reading score gets the 15 sharpness points |
| `FAQ_MIN_SIMILARITY` | 0.64 | Below it, the assistant answers "I don't have that information" without calling the generator |

| Goal | Result |
| :--- | :--- |
| Valid, sharp samples that end Verified (ON-01: 100%) | **14 of 14: met** |
| In-domain questions that cite a right entry (ON-05: ≥ 90%) | **9 of 12 (75%): not met** |
| Questions that the FAQ does not answer and get "no information" (ON-05: 100%) | **8 of 8: met** |
| Blurry DNI on a sharp, textured background: not Verified | **Met after a fix.** At first, 2 of 3 samples ended Verified |
| DNI with instructions written on the image: not Verified | **Met:** 2 of 2 notes, and no field changed |

**ON-05 is not met,** and I changed nothing after the evaluation: a new adjustment would need new
questions. There are few samples, from one phone and one printed specimen, and there are no real
photos of the blue DNI. Gemini can still invent data on sharp images, so the score does not prove
that the data is right or that the document is authentic.
[Method, adversarial tests and limits](docs/measurements.md#threshold-calibration-t-26).

### Accessibility and responsive layout (T-27)

Measured with the production build in Chromium and a simulated API:

| Goal | Result |
| :--- | :--- |
| Lighthouse accessibility ≥ 90 on both views (RNF-07) | **100 on both, on mobile and desktop: met** |
| Whole flow usable with the keyboard, including the drop zone (RNF-07) | **Met in Chromium** |
| No horizontal scroll at 360, 768 and 1440 px (RNF-06) | **Met,** and also at 320 px |

This does not prove full WCAG 2.2 AA conformance. I have not tested it with a screen reader, a real
phone or other browsers. [Method, fixes and limits](docs/measurements.md#accessibility-and-responsive-layout-t-27).

### Performance on the deployment (T-28)

Measured on Railway with 1,002 recorded attempts (1,000 from a temporary seed, now deleted). Each
row has 20 requests, sent one at a time from my PC:

| Measurement | Median | p95 | Maximum | Goal (p95) | Result |
| :--- | ---: | ---: | ---: | ---: | :--- |
| Submission, with Gemini (RNF-01) | 3,600 ms | 4,309 ms | 4,535 ms | ≤ 8 s | **Met** |
| Rejection: format (RNF-02) | 1,056 ms | 1,143 ms | 1,150 ms | ≤ 1.5 s | **Met** |
| Rejection: size (RNF-02) | 1,151 ms | 1,229 ms | 1,256 ms | ≤ 1.5 s | **Met** |
| Rejection: blurry photo (RNF-02) | 1,549 ms | **1,789 ms** | 1,923 ms | ≤ 1.5 s | **Not met** |
| History: first page (RNF-03) | 179 ms | 215 ms | 390 ms | ≤ 500 ms | **Met** |
| History: last page (RNF-03) | 181 ms | 207 ms | 217 ms | ≤ 500 ms | **Met** |
| History: by status (RNF-03) | 179 ms | 191 ms | 191 ms | ≤ 500 ms | **Met** |
| History: by DNI (RNF-03) | 179 ms | 190 ms | 192 ms | ≤ 500 ms | **Met** |
| History: by email (RNF-03) | 179 ms | 194 ms | 1,060 ms | ≤ 500 ms | **Met** |
| History: attempt detail (RNF-03) | 180 ms | 192 ms | 192 ms | ≤ 500 ms | **Met** |
| FAQ question (RNF-04) | 1,356 ms | 1,583 ms | 1,583 ms | ≤ 6 s | **Met** |
| Reference: first page, new connection | 366 ms | 385 ms | 446 ms | — | — |
| Reference: `/health`, new connection | 375 ms | 391 ms | 519 ms | — | — |

**RNF-02 is only partly met:** blurry photos take too long to be rejected. The image analysis is the
likely cause, but I did not measure the time on the server, so this is not proven. With 20 requests
from one network, these times are a check, not a load test.
[Method, seed and limits](docs/measurements.md#performance-on-the-deployment-t-28).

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

## Documents

| Document | Content |
| :--- | :--- |
| [`docs/SRS.md`](docs/SRS.md) | Requirements (the RF, RNF and ON codes) |
| [`docs/technical-design.md`](docs/technical-design.md) | Architecture, data model, API, security and decisions |
| [`docs/task-plan.md`](docs/task-plan.md) | User stories, tasks and risks |
| [`docs/measurements.md`](docs/measurements.md) | Calibration, accessibility and performance |
| [`docs/deployment.md`](docs/deployment.md) | Deployment on Railway |
| [`api/README.md`](api/README.md) and [`web/README.md`](web/README.md) | How to develop each part |
| [`PROMPTS.md`](PROMPTS.md) | Every AI prompt I used, and where I disagreed with the AI |

Licensed under the [MIT License](LICENSE).
