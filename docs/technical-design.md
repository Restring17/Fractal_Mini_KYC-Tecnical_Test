# Technical Design
## Mini KYC Digital Onboarding — Proof of Concept

> **How** I build what [SRS.md](SRS.md) (1.0) requires. Every decision cites the requirements (RF/RNF) it serves.
> Cross-cutting rules come from my engineering baseline (SOLID, architecture proportional to complexity, ≥ 90% branch coverage, mutation testing, OWASP, strict validation). Only the justified exceptions are listed here (section 10).
> **Day 2 delivery (2026-11-29):** section 5.1 (data model) and section 5.4 (UC-01 sequence). Exported diagrams: [`diagrams/`](diagrams/).

**Version:** 1.20 · **Status:** approved

## 0 DOCUMENT CONTROL

| Version | Date | Author | Change |
| :--- | :--- | :--- | :--- |
| 0.1 | 2026-11-28 | Adrian Ramírez (AI-assisted, see `PROMPTS.md`) | Initial draft: architecture A, atomic persistence with one SP and JSON (option A), data model and UC-01 sequence |
| 1.0 | 2026-11-28 | Adrian Ramírez | Approved: React + FastAPI kept (rationale in ADR-01/02) |
| 1.1 | 2026-11-28 | Adrian Ramírez | Comparisons rebalanced: each alternative now states what it shares with the chosen option and what it does better; ADR-04 states Document Intelligence's verified coverage (v4.0 docs) |
| 1.2 | 2026-11-28 | Adrian Ramírez | Spike T-04: model ID confirmed in ADR-04; check digit decision in ADR-11 |
| 1.3 | 2026-11-28 | Adrian Ramírez (AI-assisted, see `PROMPTS.md`) | Peer review: sharpness measured on the central region (a sharp, textured background could pass a blurry DNI); LLM01 hardened with an output token cap, schema patterns, an image-text-is-data instruction, no email in the prompt and an adversarial test |
| 1.4 | 2026-11-29 | Adrian Ramírez (AI-assisted, see `PROMPTS.md`) | T-12: the `sp_register_attempt` handler also catches `SQLWARNING` (strict-mode truncations keep a warning SQLSTATE and skipped the rollback); strict `sql_mode` when creating routines; check points are the points awarded |
| 1.5 | 2026-11-29 | Adrian Ramírez (AI-assisted, see `PROMPTS.md`) | T-16: image limits (25 megapixels, 4:1 proportions) and damaged files are reported as `unsupported_format`; YuNet 2026may export for OpenCV 5, minimum score 0.8, one shared detector behind a lock; a single `ImageInspector` port covers sharpness and face |
| 1.6 | 2026-11-29 | Adrian Ramírez (AI-assisted, see `PROMPTS.md`) | T-17: prompt v0.3 (system instruction, no document format), 256 output tokens and `MINIMAL` thinking; 15 s limit on the whole model call and no retries; patterns use `[0-9]` because `\d` also matches other alphabets; 74 characters per name part, to fit `VARCHAR(150)`; image metadata removed before sending; no personal data in extraction errors |
| 1.7 | 2026-11-29 | Adrian Ramírez (AI-assisted, see `PROMPTS.md`) | T-13: `requestId` in every error; codes for framework errors (`method_not_allowed`, `request_error`); unexpected errors handled by a middleware inside CORS; JSON logs without exception messages or query strings, masked in the formatter |
| 1.8 | 2026-11-29 | Adrian Ramírez (AI-assisted, see `PROMPTS.md`) | T-18: upload limit in a route class and uploads kept in memory; strict email format; the attempt date is the day in Lima; 5 s limit on database operations; at most 3 threads for image work; `Retry-After: 30` |
| 1.9 | 2026-11-30 | Adrian Ramírez (AI-assisted, see `PROMPTS.md`) | T-19: Figma tokens, self-hosted Montserrat and Lucide icons; API answers validated with zod, without `new Function` because of the CSP; a test reads the API source and fails if a `code` has no Spanish message; `shared/verification` holds what both views show |
| 1.10 | 2026-11-30 | Adrian Ramírez (AI-assisted, see `PROMPTS.md`) | T-20: rate limit with `limits` in an ASGI middleware instead of slowapi, so the excess is rejected before its body is read; client IP from `X-Real-IP` instead of the last `X-Forwarded-For` entry; IPv6 clients grouped by /64; known limits stated |
| 1.11 | 2026-11-30 | Adrian Ramírez (AI-assisted, see `PROMPTS.md`) | T-21: separate read port and models for the operator; `maxPoints` comes from the domain weights; `sp_list_attempts` looks up the customer first, so searching by DNI uses the index; exact email search also tells accents apart; limits of `page`; `no-store` on both responses; `q` in the URL stated as a limit |
| 1.12 | 2026-11-30 | Adrian Ramírez (AI-assisted, see `PROMPTS.md`) | T-22: operator view with its filters and open attempt in memory, not in the page's URL; table and cards as separate markup; detail in a native modal `<dialog>`; what I saw in Railway's HTTP logs |
| 1.13 | 2026-11-30 | Adrian Ramírez (AI-assisted, see `PROMPTS.md`) | T-23: FAQ entry format and content rules; test questions split into calibration and evaluation, with their limits |
| 1.14 | 2026-11-30 | Adrian Ramírez (AI-assisted, see `PROMPTS.md`) | T-24: the API starts even if the FAQ embeddings fail, and a later question tries again; contract, limits and prompt of the assistant; the Gemini error handling and the body size limit move to `shared` |
| 1.15 | 2026-11-30 | Adrian Ramírez (AI-assisted, see `PROMPTS.md`) | T-25: assistant in a modal panel of the customer view; history in memory, limits and errors in the browser |
| 1.16 | 2026-12-01 | Adrian Ramírez (AI-assisted, see `PROMPTS.md`) | T-26: face searched in four orientations and sharpness measured on the text next to it, after 2 of 3 blurry montages on a sharp background ended Verified; the claim that the impact was bounded is corrected; calibrated thresholds; FAQ with top-k = 8 and prompt v0.2; ON-05 not met (75% of the in-domain questions) |
| 1.17 | 2026-12-01 | Adrian Ramírez (AI-assisted, see `PROMPTS.md`) | T-27: a title for each page, buttons that keep the focus, and more contrast for the placeholder of a field with an error |
| 1.18 | 2026-12-01 | Adrian Ramírez (AI-assisted, see `PROMPTS.md`) | T-28: p95 measured on the deployment with a temporary seed. RNF-01, RNF-03 and RNF-04 are met; RNF-02 is not met for blurry photos (1,789 ms) |
| 1.19 | 2026-12-01 | Adrian Ramírez (AI-assisted, see `PROMPTS.md`) | T-29: complete OpenAPI examples, checked by tests; the details of T-26 to T-28 move from the README to `measurements.md`; section 6 corrected: the model gets the top eight FAQ entries, not three; the version above was still 1.17 |
| 1.20 | 2026-12-01 | Adrian Ramírez (AI-assisted, see `PROMPTS.md`) | UC-01 sequence (5.4) compared with the 1.0.0 code and exported again: face before sharpness (T-26), the 429 and the 500 when reading the emails, and the real names and error codes. The data model and the context diagram do not change |

---

## 1 SOLUTION SUMMARY
A React SPA (customer view, operator view and FAQ assistant) consumes a FastAPI REST API. The API validates the file cheaply and deterministically (signature, size, sharpness) **before** spending an AI call. Then it asks Gemini Flash for the DNI fields with structured output and computes the score with **its own deterministic checks**, not with the "confidence" the model assigns to itself. The domain applies rules and flags and assigns the status. A single stored procedure records everything atomically in MySQL. The assistant is a minimal RAG: FAQ embeddings in memory, cosine similarity and top-k. The code is organised in feature packages, with the AI and the database behind ports so the provider can be swapped (RNF-22). Everything runs in Docker and is deployed on Railway.

## 2 APPROACHES CONSIDERED

| Approach | Pros | Cons | Decision |
| :--- | :--- | :--- | :--- |
| A — Feature packages (`onboarding`, `faq_chat`, `shared`) with layers inside; AI and DB behind `Protocol` | Feature cohesion; pure, testable domain where the rules are; swappable AI/DB through ports; proportional to 5 days | Slightly more structure than a flat CRUD; the rule "ports only where needed" is a judgement call that must be explained | ✅ Chosen: the best balance for this scope and deadline |
| B — Global layers (`routers/`, `services/`, `models/`) | Best known by any reviewer; minimal ceremony; fastest to start | Grouped by technical type, so one use case is spread across folders; nothing in the structure keeps the SDK or the DB out of the services (ports are possible but not encouraged) | ❌ Rejected: weaker cohesion and isolation for no real time saving |
| C — Full Hexagonal/Clean across the backend | Same domain testability and provider isolation as A, applied uniformly to every module; most consistent structure | Ports and adapters also for the read-only history and the FAQ, where nothing will be swapped: more files than logic in 5 days | ❌ Rejected: A keeps C's benefits where they matter (onboarding rules, external AI, SPs) at a lower cost |
| D — Microservices (separate OCR service) | Strongest isolation; independent deployment, provider swaps and OCR scaling | Network latency, two deployments and distributed observability for < 10 users (SUP-03) | ❌ Rejected for now: A's ports make extracting the OCR service a later, local change |

**Why A, honestly stated:** C and D share A's main technical benefits (testable domain, swappable provider). A does not win on capability; it wins on **proportionality**: it applies those benefits only at the boundaries with real risk and change (external AI, stored procedures, business rules) and keeps the rest simple, which fits a 5-day PoC. B is the only option that loses benefits, not just cost.

## 3 ARCHITECTURE

### 3.1 Context

```mermaid
flowchart LR
  Customer([Customer]) -->|HTTPS| SPA[Web SPA<br/>React]
  Operator([Operator]) -->|HTTPS| SPA
  SPA -->|REST + JSON / multipart| API[Mini KYC API<br/>FastAPI]
  API -->|stored procedures| DB[(MySQL 8)]
  API -->|structured extraction<br/>chat + embeddings| Gemini[[Google Gemini API]]
  subgraph Railway
    SPA
    API
    DB
  end
```

### 3.2 Components and layers

**Backend** (feature packages; dependencies point towards the domain):

```
api/app/
├── main.py                  # composition root: settings, DI (Depends), routers, middlewares
├── shared/                  # config (pydantic-settings), DB pool, problem details, rate limit, body size limit, Gemini client and errors, logging with masked DNI
├── onboarding/
│   ├── router.py            # HTTP: multipart and query parsing, status codes. No rules (RNF-18)
│   ├── schemas.py           # Pydantic input/output DTOs (OpenAPI contract)
│   ├── service.py           # use cases: VerifyIdentity, ListAttempts, GetAttemptDetail
│   ├── domain/              # PURE (no I/O): check_digit, checks, evaluation (status), models, history (read models)
│   ├── ports.py             # Protocols: DocumentExtractor, ImageInspector, AttemptRepository, AttemptReader
│   └── adapters/            # gemini_extractor, opencv_image (sharpness + face), mysql_repository
└── faq_chat/
    ├── router.py · schemas.py · service.py
    ├── models.py · errors.py · knowledge_base.py   # the last one loads and validates faq.es.json
    ├── ports.py             # Embedder, AnswerGenerator
    ├── retrieval.py         # in-memory index (numpy) + cosine similarity + top-k
    ├── data/                # faq.es.json (knowledge base)
    └── adapters/            # gemini_embedder, gemini_generator, providers, prompts
```

**Frontend** (by feature, inspired by FSD without its 7 layers):

```
web/src/
├── app/            # router (React Router), QueryClientProvider, layout
├── features/
│   ├── onboarding/ # form, drag & drop, preview, result card with breakdown
│   ├── operator/   # paginated table, filters, search, detail panel
│   └── faq-chat/   # assistant widget with cited sources
└── shared/         # HTTP client (typed fetch), accessible UI components
    └── verification/ # API schema, labels, status badge, score breakdown, flags (both views)
```

| Component | Responsibility | Requirements |
| :--- | :--- | :--- |
| `onboarding/router` | Receive multipart, cap bytes read, map domain errors to Problem Details | RF-ONB-07–09, RES-07, RES-13 |
| `adapters/opencv_image` | File signature, safe decoding, Laplacian variance, face detection (YuNet) | RF-ONB-08, RF-ONB-10, RF-EXT-07, RNF-12 |
| `adapters/gemini_extractor` | Extraction with a strict schema, 15 s timeout, response validation | RF-EXT-01–06, RF-EXT-08–11 |
| `onboarding/domain` | Checks, score, rules, flags, status and reason | RF-VER-01–17 |
| `adapters/mysql_repository` | Call the SPs, serialise checks and flags to JSON | RF-REG-01–05, RF-OPE-08 |
| `faq_chat` | Semantic retrieval, threshold, grounded generation, sources | RF-FAQ-01–10 |
| `shared` | Environment config, CORS, rate limit, errors, logs | RNF-09, RNF-13–16, RNF-24 |
| `web/features/*` | Both views and the assistant, with loading, error and result states | RF-ONB-01–06, RF-REG-07, RF-OPE-01–07/09, RNF-06–08 |

### 3.3 Data structures, algorithms and patterns

| Where | Kind | Choice | Why in this context | Rejected and why |
| :--- | :--- | :--- | :--- | :--- |
| Submission validation | Pattern | **Fail-fast ordered by cost:** size → signature → decoding → sharpness → AI | Cheap rejections spend no AI quota or latency (RNF-02 ≤ 1.5 s) | Validating everything after the AI: expensive and slow |
| Sharpness | Algorithm | **Variance of the Laplacian** on grayscale, measured on the **text to the right of the face**. The face is searched at 1000 px wide in four orientations, and the text is cropped at full resolution and scaled so that the face is **100 px wide**. The **lowest** value counts. If less than 80% of the text area is visible in every orientation, or there is no face, the **central region (~70% of width and height)** is measured and the face check fails | Deterministic, O(pixels), one line of OpenCV and the most cited baseline; a fixed face width makes the value comparable across distances and resolutions. Until T-26, only the central region was measured, and 2 of 3 montages of a blurry DNI on a sharp background ended Verified. This document said that the impact was bounded because sharpness alone cannot turn an attempt into Verified. That was incomplete: the check digit, the name and the face already add up to 85, so the minimum sharpness must stop a blurry image, and the background raised it. The lowest value counts because YuNet can find a blurry face upside down, with the background to its right. Without a face and its text, the score is at most 80, so measuring the centre can never end in Verified. Results and limits in [measurements](measurements.md#threshold-calibration-t-26). The UI asks for the DNI to fill the photo on a plain background (T-19) | Document contour detection (largest quadrilateral with the ID-1 aspect ratio ≈ 1.586): measures only the card, but fragile with lighting and backgrounds; I chose the text next to the face because it reuses the detected face and ignores the background. Central region only: simpler, but it failed the T-26 test. Live capture frame (like RENIEC's app): the strongest control, out of scope because the PoC uploads files. Tenengrad or FFT-based metrics: comparable or better on some images, but more parameters to tune with no evidence I need them. LLM `is_blurry`: free to obtain, but not calibrated or reproducible |
| Face | Algorithm | **OpenCV YuNet** (`FaceDetectorYN`, ~230 KB ONNX model, 2026may export for OpenCV 5), minimum score **0.8**, run on the 1000 px image | Deterministic and more robust than Haar on small faces like the DNI photo. At 1000 px the photo stays within the 10–300 px that YuNet was trained for. OpenCV's default score (0.9) missed the synthetic blue DNI (0.89); 0.8 comes from five samples, so it is a starting point. The detector is stateful and fails under concurrent calls, so one instance is loaded at startup and protected by a lock (a detection took 8–20 ms on my machine) | Haar cascades: faster and bundled with OpenCV (no model file to ship), but miss small or tilted faces more often. LLM field: no extra code, but self-reported |
| Check digit | Algorithm | Weighted modulo 11 over the 8 digits, pure function (ADR-11) | Detects reading errors (RF-VER-02). Not official: validated with real DNIs | Other community variants: fail on the RENIEC specimens (ADR-11) |
| Checks | Pattern | List of `Check` objects with `evaluate(reading) -> CheckResult` | Open/closed: adding a check does not touch the score; each one is tested alone | Chained `if`s in one long method |
| Status | Pattern | Pure function with explicit precedence: hard rule > low score > flags > verified | RF-VER-16; truth table easy to cover with tests and mutation | State machine: there are no transitions, it is a one-off decision |
| AI provider | Pattern | **Strategy + ports** (`DocumentExtractor`); adapter selected by environment variable in the composition root | RNF-22; tests use a fake without network | Calling the SDK from the service |
| Recording | Pattern | **One transactional SP** with checks and flags as JSON + `JSON_TABLE` | MySQL has no table-valued parameters; atomicity in the DB and one network round trip (ADR-07) | Several SPs orchestrated by the app; JSON columns |
| Operator list | Algorithm | **Offset** pagination (20 per page) with total | ≤ 1,000 rows (RNF-03, SUP-03); the UI asks for page numbers | Keyset: better at scale but gives no "page N of M"; cited as an evolution |
| Flag indicator | Structure | Denormalised `flag_count` column written by the SP | The list query stays a single-table read | `EXISTS` per row: always consistent and fast enough with the PK index at this volume; I accept the denormalisation because the only writer is `sp_register_attempt`, inside the same transaction |
| Detail | Algorithm | One SP with several result sets (attempt, checks, flags, other attempts) | Avoids N+1 and extra round trips | One query per table from the app |
| Operator queries | Pattern | **Separate read port** (`AttemptReader`) with its own models; the same MySQL class implements both ports | Each use case depends only on what it needs, and the recorded points are returned as they are | Rebuilding `RecordedAttempt`: fewer types, but it would have to guess whether a face was detected and recompute the points. Router straight to the repository: less code, but paging and the not-found rule would end up in the router or the adapter |
| Operator view | State | Filters, page and open attempt **in memory**; the query cache drops their data when it is not on screen | A DNI or an email in the page's URL would stay in the browser history and could reach the web server's log. **Limits:** a reload loses the filters, and Back leaves the view instead of closing the detail. The API request still carries `q` (section 8) | The attempt in the route (`/operator/:id`): it could be linked and Back would close it, but it adds routes and cases to test. Everything in the URL: the search would be in it |
| Operator view | Markup | A table and a list of cards, and the CSS shows only one; a native modal `<dialog>` for the detail | Each one keeps its own roles for screen readers; the browser handles the focus and the Escape key. The cost is 20 repeated rows | Turning the table into cards with CSS: less markup, but it can lose the table roles. A dialog library: one more dependency |
| Detail | Structure | `maxPoints` comes from the current domain weights, because only the points obtained are stored | No change to the tables or to `sp_register_attempt`; the weights are fixed by RF-VER-01. **Limit:** if they change, the earlier attempts need a migration, or they would show the new maximum next to their original points | A `max_points` column: keeps the maximum of each attempt, but needs a backfill and a change to a procedure already in production |
| RAG | Structure + algorithm | Normalised N×d numpy matrix; similarity = matrix-vector product; top-k = 8 | N ≈ 25: exact brute force in microseconds. With k = 3, an expected entry was retrieved for 9 of the 12 in-domain calibration questions; with k = 8, for 11 (T-26) | ANN index or vector DB: outside the stack (MySQL only) and unnecessary |
| RAG | Pattern | **Short-circuit:** if the top similarity < threshold, answer "I don't have that information" without calling the LLM | RF-FAQ-06 deterministic, testable and free | Letting the LLM decide whether it knows: handles borderline questions with more nuance and needs no threshold, but is not reproducible or testable. The cost of my choice is calibrating the threshold (T-26, results in [measurements](measurements.md#faq-assistant)) |

## 4 STACK
Exact versions are pinned in the lockfiles (`uv.lock`, `package-lock.json`); main lines here.

| Layer | Technology | Why | Rejected alternative |
| :--- | :--- | :--- | :--- |
| Backend | Python 3.12 · FastAPI · Pydantic v2 · pydantic-settings · uv | OpenAPI/Swagger generated from code (RES-08); strict validation; native vision ecosystem (OpenCV, numpy) and Gemini SDK (ADR-01) | .NET 8 (ADR-01) |
| Image | OpenCV (headless) · Pillow (format detection and pixel limit only) | Deterministic sharpness and face detection in-process | External vision service |
| AI/OCR | Google Gen AI SDK · Flash model via `GEMINI_MODEL` · embeddings via `GEMINI_EMBEDDING_MODEL` | Structured output with a schema; one provider for OCR, chat and embeddings (ADR-04) | Rekognition, Azure AI, Tesseract (ADR-04) |
| Data access | `aiomysql` (async pool) calling only SPs · Alembic with raw SQL for migrations | Persistence is SPs (RES-04), so a thin driver is the most direct path; migrations versioned and repeatable | SQLAlchemy (ORM or Core): can also call SPs and Alembic already depends on it, but its main value (mapping and query building) is unused when every query is an SP |
| Frontend | React 19 · Vite · strict TypeScript · Tailwind CSS · React Router · TanStack Query · react-hook-form + zod · Lucide icons · Montserrat (self-hosted, so the CSP needs no other origin) | Light SPA; caching and loading/error states solved; client-side validation (ADR-02) | Angular (ADR-02) |
| Database | MySQL 8.4 LTS (InnoDB, utf8mb4) | Imposed choice between MySQL and SQL Server; Railway offers it managed (ADR-03) | SQL Server (ADR-03); PostgreSQL not allowed (RES-03) |
| Tests | pytest · pytest-cov (branches) · mutmut (`onboarding/domain` only) · Testcontainers MySQL for the SPs · Vitest + Testing Library + MSW | RNF-19–21 | Playwright E2E: does not fit in 5 days |
| Rate limit | `limits` (in memory, single instance) in a small ASGI middleware | RNF-15; rejects the excess before reading its body (up to 5 MB) | slowapi: uses `limits` internally and needs less code, but its decorator checks the limit after FastAPI has read and validated the form, and its middleware's default limits do not distinguish 10 from 20 per route. Redis-backed limits: required as soon as there is more than one replica; not needed with one |
| CI/CD and deployment | GitHub Actions (lint, types, tests, coverage ≥ 90%, gitleaks, pip-audit, npm audit) · Docker + compose · Railway (3 services: `web`, `api`, MySQL) | RES-06, RES-15, RNF-11, RNF-23 | AWS/Azure: more control and closer to a bank's production setup, but more configuration time (ADR-05) |

## 5 DATA MODEL

### 5.1 Entity-relationship diagram (Day 2 delivery)

![Data model](diagrams/data-model.png)

```mermaid
erDiagram
  CUSTOMER ||--|{ VERIFICATION_ATTEMPT : "has"
  VERIFICATION_ATTEMPT ||--|{ ATTEMPT_CHECK : "evaluated by"
  VERIFICATION_ATTEMPT ||--o{ ATTEMPT_FLAG : "raises"

  CUSTOMER {
    bigint id PK
    char dni UK "8 digits"
    varchar full_name "150"
    date birth_date "nullable"
    datetime created_at "UTC, ms"
    datetime updated_at "UTC, ms"
  }
  VERIFICATION_ATTEMPT {
    bigint id PK
    char public_id UK "UUID, exposed by the API"
    bigint customer_id FK
    varchar email "254"
    varchar extracted_full_name "150"
    char extracted_dni "8"
    char extracted_check_digit "1, nullable"
    date extracted_birth_date "nullable"
    date extracted_expiry_date "nullable"
    decimal sharpness "Laplacian variance"
    tinyint score "0-100"
    enum status "VERIFIED, IN_REVIEW, REJECTED"
    varchar reason_code "40"
    tinyint flag_count "denormalized"
    datetime created_at "UTC, ms"
  }
  ATTEMPT_CHECK {
    bigint attempt_id PK, FK
    enum check_type PK "CHECK_DIGIT, NAME, FACE, SHARPNESS"
    bool passed
    tinyint points
  }
  ATTEMPT_FLAG {
    bigint attempt_id PK, FK
    enum flag_type PK "EMAIL_MISMATCH, CHECK_DIGIT_MISMATCH, DOCUMENT_EXPIRED, AGE_UNVERIFIABLE, VALIDITY_UNVERIFIABLE"
  }
```

### 5.2 Constraints and indexes

| Table | Constraint / index | Purpose |
| :--- | :--- | :--- |
| `customer` | `UNIQUE (dni)`; `CHECK (dni REGEXP '^[0-9]{8}$')` | One customer per DNI (RF-REG-02/03) and search by DNI |
| `verification_attempt` | `FK customer_id → customer(id) ON DELETE RESTRICT` | Evidence is never cascade-deleted |
| `verification_attempt` | `UNIQUE (public_id)` | The API exposes UUIDs, not enumerable sequential IDs |
| `verification_attempt` | `CHECK (score BETWEEN 0 AND 100)`; `email` validated in the API | Integrity even if the application layer fails |
| `verification_attempt` | `INDEX (created_at DESC, id DESC)` | List by date (RF-OPE-01, RNF-03) |
| `verification_attempt` | `INDEX (status, created_at DESC)` | Status filter (RF-OPE-04) |
| `verification_attempt` | `INDEX (customer_id, created_at DESC)` | Other attempts of the customer (RF-OPE-07) and previous emails (RF-VER-08) |
| `verification_attempt` | `INDEX (email)` | Search by email (RF-OPE-05) |
| `attempt_check`, `attempt_flag` | Composite PK `(attempt_id, type)` | No duplicates of the same type per attempt |

Model decisions:
- **Extracted data is stored in the attempt**, immutable, as evidence of each reading (RF-REG-01). `customer` keeps the "current" version of the customer.
- **Which attempt feeds the customer data:** created with the first attempt and only overwritten by a later **Verified** attempt, because that is the reading I trust most. A bad reading never overwrites a good name.
- **Exact search** by DNI or email (no `LIKE '%…%'`) to use the indexes. Enough for an operator looking for a specific person.
- **Email is normalised** (trimmed and lower-cased) before validation, storage and comparison. Otherwise `Ana@x.com` and `ana@x.com` would raise a false "email mismatch" flag (RF-VER-08).
- Timestamps in **UTC** (`DATETIME(3)`); the UI shows them in Lima time. The **attempt date** used by the age and expiry rules is the day in Lima: with the UTC day, they would be a day off after 19:00.
- **The FAQ is not in the database:** it is a versioned JSON file in the repo (`faq_chat/data/faq.es.json`, ≥ 20 entries, RF-FAQ-02) whose embeddings are computed at startup in a single batch call. It is the SRS "FAQ entry" (2.3). If the FAQ grew or were edited from a UI, it would move to a `faq_entry` table. Each entry is `{id, topic, question, answer}`. The answers promise no deadlines, invent no contact details and contain no configurable thresholds. They say that the assistant only accepts text, so T-24 and T-25 must keep it that way.
- No image table: **RF-REG-06**.

### 5.3 Stored procedures

| SP | Input | Output | Requirements |
| :--- | :--- | :--- | :--- |
| `sp_get_customer_emails` | `p_dni` | Distinct emails of the DNI's previous attempts | RF-VER-08 |
| `sp_register_attempt` | Customer and attempt data, `p_checks JSON`, `p_flags JSON` | `OUT p_public_id`, `OUT p_created_at` | RF-REG-01–05 |
| `sp_list_attempts` | `p_status` (nullable), `p_search` (nullable), `p_limit`, `p_offset` | Result set 1: rows; result set 2: total | RF-OPE-01–05, RF-OPE-08 |
| `sp_get_attempt_detail` | `p_public_id` | RS1: attempt · RS2: checks · RS3: flags · RS4: other attempts of the customer | RF-OPE-06–08 |

The two read procedures hold no rules:
- **`sp_list_attempts`** combines its filters with AND (`NULL` means no filter) and sorts by `created_at DESC, id DESC`, so attempts with the same timestamp are never repeated or skipped between pages. If an attempt is recorded between its two queries, the total can be off by one until the next request.
- **Search:** a DNI never equals an email, so `p_search` is enough for both. The procedure first looks up the customer with that DNI and only compares emails if there is none. With a plain `OR` of both columns, MySQL 8.4 read the whole table when searching by DNI: about 20,000 row reads with 10,000 attempts, against 9 now (measured locally). A test fails if a search reads the whole table again.
- **Exact email:** the collation of the column ignores accents, so `jose@…` would also find `josé@…`. A second comparison with `utf8mb4_0900_as_cs` tells them apart, and the first one still uses the index.
- **`sp_get_attempt_detail`** returns the data read in that attempt, not the customer's current data. Its four result sets are empty if the ID is unknown. The other attempts have no limit, because RF-OPE-07 asks for all of them and I expect 1,000 attempts at most.

`sp_register_attempt` in pseudocode:

```sql
DECLARE EXIT HANDLER FOR SQLEXCEPTION, SQLWARNING BEGIN
  GET DIAGNOSTICS CONDITION 1 v_state = RETURNED_SQLSTATE, ...;
  ROLLBACK;
  IF LEFT(v_state, 2) = '01' THEN SIGNAL SQLSTATE '45000' SET ...; END IF;  -- warning class → error
  RESIGNAL;
END;
START TRANSACTION;
  INSERT INTO customer (dni, full_name, birth_date, ...) VALUES (...)
    ON DUPLICATE KEY UPDATE
      id = LAST_INSERT_ID(id),
      full_name  = IF(p_status = 'VERIFIED', p_full_name,  full_name),
      birth_date = IF(p_status = 'VERIFIED', p_birth_date, birth_date);
  SET v_customer_id = LAST_INSERT_ID();
  INSERT INTO verification_attempt (..., flag_count) VALUES (..., JSON_LENGTH(p_flags));
  SET v_attempt_id = LAST_INSERT_ID();
  INSERT INTO attempt_check (attempt_id, check_type, passed, points)
    SELECT v_attempt_id, j.check_type, j.passed, j.points
    FROM JSON_TABLE(p_checks, '$[*]' COLUMNS (
      check_type VARCHAR(20) PATH '$.type',
      passed     TINYINT     PATH '$.passed',   -- the app sends 0/1, not true/false
      points     TINYINT     PATH '$.points')) AS j;
  INSERT INTO attempt_flag (attempt_id, flag_type)
    SELECT v_attempt_id, j.flag_type
    FROM JSON_TABLE(p_flags, '$[*]' COLUMNS (flag_type VARCHAR(30) PATH '$')) AS j;
COMMIT;
```

- SPs **only persist and query**: the rules live in `onboarding/domain` (RNF-18, mutation testing).
- `RESIGNAL` propagates the error to the app, which answers a controlled Problem Details 500 (RF-REG-08).
- The handler also catches `SQLWARNING`. In strict mode, "Data truncated" (1265, for example an unknown enum value) is raised as an error but keeps SQLSTATE `01000`, a warning class that `SQLEXCEPTION` does not catch: the error would reach the app without a rollback, the transaction would stay open, and the next `START TRANSACTION` would commit it. The integration tests found it (T-12). The migration also sets a strict `sql_mode` before creating the procedures, because a routine keeps the mode it was created with.
- `p_checks` points are the points awarded (0 when the check failed; a table constraint enforces it). The maximum per check comes from the domain.
- Known race: two simultaneous attempts for the same DNI with different emails might not flag each other, because previous emails are read before recording. Accepted for the PoC (SUP-03) and documented. The fix would be `SELECT … FOR UPDATE` on the customer inside the same SP.

### 5.4 UC-01 "Verify identity" sequence (Day 2 delivery)

![UC-01 sequence](diagrams/sequence-cu01-verify-identity.png)

```mermaid
sequenceDiagram
  autonumber
  actor C as Customer
  participant W as Web SPA
  participant R as API Router
  participant S as VerifyIdentity (service)
  participant I as ImageInspector (OpenCV)
  participant X as DocumentExtractor (Gemini)
  participant D as Domain (checks + rules)
  participant P as AttemptRepository
  participant DB as MySQL

  C->>W: Enter email + drop DNI image
  W->>W: Client-side checks (email, JPG/PNG, ≤ 5 MB) + preview
  C->>W: Submit
  W->>R: POST /api/v1/verifications (multipart)
  R->>R: Rate limit per IP (middleware, before reading the body)
  alt too many requests
    R-->>W: 429 rate_limited + Retry-After (nothing stored)
  end
  R->>R: Read ≤ 5 MB · validate email
  alt invalid email / too large
    R-->>W: 422 validation_error / 413 file_too_large (nothing stored)
  end
  R->>S: verify_identity(email, image)
  S->>I: inspect(image)
  I->>I: Signature → size limits → decode → face → sharpness of the text<br/>next to it, or of the image centre if they are not found
  alt not a valid JPG/PNG
    I-->>S: UnsupportedImageError
    S-->>R: error
    R-->>W: 415 unsupported_format (nothing stored)
  else sharpness < minimum
    I-->>S: BlurryImageError
    S-->>R: error
    R-->>W: 422 blurry_image (AI never called, nothing stored)
  end
  I-->>S: ImageAnalysis(sharpness, face_detected)
  S->>X: extract(image) [timeout 15 s]
  X->>X: Gemini Flash, structured output → schema validation
  alt timeout / service error / invalid response
    X-->>S: ExtractionUnavailableError
    S-->>R: error
    R-->>W: 503 ai_unavailable + Retry-After (nothing stored)
  else not an ID / no 8-digit DNI
    X-->>S: DocumentNotRecognizedError / UnreadableDocumentNumberError
    S-->>R: error
    R-->>W: 422 document_not_recognized /<br/>unreadable_document_number (nothing stored)
  end
  X-->>S: ExtractedDocument(name, dni, check digit, dates)
  S->>P: previous_emails(dni)
  P->>DB: CALL sp_get_customer_emails
  alt database error
    P-->>S: PersistenceError
    S-->>R: error
    R-->>W: 500 internal_error (no internals, nothing stored)
  end
  DB-->>P: emails
  P-->>S: previous emails
  S->>D: evaluate(reading, context)<br/>reading: document + image analysis · context: email, previous emails, date in Lima
  D->>D: Checks → score · business rules · flags · status + reason
  D-->>S: Evaluation
  S->>P: register(attempt)
  P->>DB: CALL sp_register_attempt<br/>(..., checks JSON, flags JSON)
  DB->>DB: BEGIN · upsert customer · insert attempt, checks, flags · COMMIT
  alt database error
    DB-->>P: ROLLBACK + error raised again
    P-->>S: PersistenceError
    S-->>R: error
    R-->>W: 500 internal_error (no internals)
  end
  DB-->>P: public_id, created_at
  P-->>S: RecordedAttempt
  S-->>R: RecordedAttempt
  R-->>W: 201 Created + result
  W-->>C: Status, score, check breakdown, flags, extracted data
```

## 6 INTERFACES AND API
Prefix `/api/v1`. JSON in `camelCase`. Swagger at `/docs` and schema at `/openapi.json`, in English and with error examples (RNF-05).

| Method | Path | Description | Authorisation | Requirements |
| :--- | :--- | :--- | :--- | :--- |
| POST | `/api/v1/verifications` | Multipart `email` + `document`. Validates, extracts, evaluates and records. `201` with the result | Public (rate limit 10/min/IP) | RF-ONB-07–11, RF-EXT-*, RF-VER-*, RF-REG-* |
| GET | `/api/v1/verifications?status=&q=&page=` | Paginated list (20) with total | Public in the PoC (section 8, accepted risk) | RF-OPE-01–05, RF-OPE-09–10 |
| GET | `/api/v1/verifications/{publicId}` | Detail + other attempts of the customer | Same | RF-OPE-06–07 |
| POST | `/api/v1/faq/questions` | `{ "question": "..." }` → `{ answered, answer, sources[] }` | Public (20/min/IP) | RF-FAQ-03–09 |
| GET | `/health` | Liveness + DB ping | Public | RNF-10 |

**Operator endpoints:** `status` is one of the three statuses. `q` is trimmed and must be 8 digits or a valid email, normalised as in the submission. `page` goes from 1 to 10,000: without a maximum, a huge value would overflow the offset and end in a `500`. A page after the last one is a `200` without items and with the real total. The list returns `items`, `page`, `pageSize` and `total`. The detail has the same fields as the `POST` response plus `otherAttempts`, which have the format of `items`. Both send `Cache-Control: no-store`.

**FAQ endpoint:** the body is a JSON object with only `question`, trimmed, from 1 to 500 characters. An unknown field is a `422`, so it accepts no documents. The body is limited to 16 KB: 500 characters take 6 KB at most, even if all of them are escaped. `sources` is a list of `{id, question}` taken from `faq.es.json`, not from the model. Without information, the answer is a `200` with `answered: false`, no sources and a fixed text that suggests contacting the bank. This happens when no entry reaches the threshold, the model answers `answered: false`, or none of its sources was retrieved. When the best entry reaches the threshold, the model gets the top eight, even if the others are below it. It sends `Cache-Control: no-store`.

**Assistant widget:** a floating button in the customer view opens a native modal `<dialog>`, like the operator's detail. The panel stays mounted when it closes, so the form, the history, the draft and a question in progress are kept. The history and the draft are only in memory, and leaving the view or reloading discards them. The API does not receive the previous questions, and the panel says so. Answers and sources are shown as plain text, and the sources are the questions of the FAQ entries, without links. The length is counted in code points, like the API: `maxLength` counts UTF-16 units and cuts pasted text without saying so. Only one question is sent at a time, without automatic retries, because each one can spend Gemini quota. The browser stops waiting after 20 s (the API's 15 s plus a margin) and shows that the assistant is unavailable, but this does not guarantee that the API stops processing the question. The assistant has its own error messages, because a question records nothing. **Alternatives:** a non-modal chat lets the customer use the form at the same time, but it can cover it on a phone, and its focus and Escape key must be coded by hand; a fixed card is simpler, but on a phone it is far from the form. **CORS:** the JSON body makes the browser send a preflight, and the API already allows `POST` and `Content-Type`.

**Errors:** RFC 9457 Problem Details (`application/problem+json`) with `type` (`about:blank`), `title`, `status`, `detail`, a stable `code` and the `requestId`, which is also in the `X-Request-ID` header and in the logs. The server always generates the ID. Validation errors add `errors[]` with the `field` and a `message`, never the value that was sent. Each feature defines its own codes next to its router; `shared` only has the generic ones. The frontend maps the `code` to a Spanish message (RNF-08); the API never sends stack traces, paths or SQL (RNF-13).

| Case | HTTP | `code` |
| :--- | :--- | :--- |
| Invalid email, missing fields, invalid filter, search, page, ID or question | 422 | `validation_error` (with the field) |
| File > 5 MB | 413 | `file_too_large` |
| Not JPG/PNG by signature, damaged, over 25 megapixels or more elongated than 4:1 | 415 | `unsupported_format` |
| Blurry image | 422 | `blurry_image` |
| Not an identity document | 422 | `document_not_recognized` |
| Unreadable DNI number | 422 | `unreadable_document_number` |
| Too many requests | 429 | `rate_limited` (+ `Retry-After`) |
| AI down, timeout or invalid response | 503 | `ai_unavailable` (+ `Retry-After`) |
| Attempt or path not found | 404 | `not_found` |
| Method not supported by the path | 405 | `method_not_allowed` |
| Any other HTTP error, such as a malformed multipart body or a question body over 16 KB (`413`) | its own status | `request_error` |
| Unexpected or persistence error | 500 | `internal_error` (generic message, correlation ID) |

Unexpected errors are caught by `RequestContextMiddleware`, inside the CORS middleware. FastAPI runs a handler for `Exception` outside it: its 500 would have no CORS headers, so the browser would hide the `code` from the frontend. If the response has already started, the error is raised again and the server closes the connection.

A `4xx` or a `503` means that nothing was recorded. After a `500`, the attempt may have been recorded if the database answered too late.

The size limit is a route class that stops reading the body just above 5 MB, and the file is then limited to exactly 5 MB. FastAPI's `max_body_size` answers in plain text when the declared size is too large, so it is not used. Starlette moves files over 1 MB to a temporary file by default; its threshold is raised above the request limit, so the image never reaches the disk.

A domain rejection (under age, low score) is **not** an HTTP error: it is a `201` with `status: REJECTED`, because the attempt is recorded.

## 7 HOW EACH RNF IS MET

| RNF | Design tactic | How it is measured |
| :--- | :--- | :--- |
| RNF-01 (p95 ≤ 8 s) | Fail-fast; a single AI call; image resized to ≤ 1600 px before sending; DB pool | Script with 20 submissions against the deployment: p95 of 4,309 ms, met ([measurements](measurements.md#performance-on-the-deployment-t-28)) |
| RNF-02 (≤ 1.5 s) | Rejections happen before the AI | Measurement on the deployment: p95 of 1,143 ms (format) and 1,229 ms (size), met; **1,789 ms (blurry photo), not met** ([measurements](measurements.md#performance-on-the-deployment-t-28)) |
| RNF-03 (≤ 500 ms) | Indexes from 5.2; `flag_count`; a single SP | Temporary seed of 1,000 attempts and measurement on the deployment: p95 from 190 to 215 ms, depending on the query, met ([measurements](measurements.md#performance-on-the-deployment-t-28)) |
| RNF-04 (≤ 6 s) | Threshold short-circuit; top-k = 8; embeddings precomputed at startup (or by a later question, if that failed) | 20 questions against the deployment: p95 of 1,583 ms, met ([measurements](measurements.md#performance-on-the-deployment-t-28)) |
| RNF-05 | Named examples for each answer and error `responses` for each endpoint, with its own `validation_error` example and `Retry-After` where it is sent | Inspection of `/docs`. `tests/test_openapi.py` goes through every endpoint: it checks the answer examples against their models, the attempts against the domain rules, and each `validation_error` against a real answer |
| RNF-06 | Mobile-first Tailwind; operator table as cards below 640 px, and with the email under the name below 1280 px | 360, 768 and 1440 px |
| RNF-07 | Semantic HTML, `label` on every field, visible focus, `aria-live` for progress and result, keyboard-operable drop zone. A title for each page. A button that stays on screen uses `aria-disabled` instead of `disabled`, so it keeps the focus; if it disappears when pressed, the focus moves to a nearby element | Lighthouse ≥ 90 on both views + keyboard walkthrough (results in the [measurements](measurements.md#accessibility-and-responsive-layout-t-27)) |
| RNF-08 | `code → Spanish message` map in the frontend | Test that iterates every `code` |
| RNF-09, RNF-13 | Typed domain exceptions → Problem Details; middleware inside CORS for the unexpected; fixed texts, never the exception's | Tests with invalid input and failing AI fakes |
| RNF-10 | `/health` with Railway's health check | Daily check |
| RNF-11 | Environment variables; `.env.example` without values; gitleaks in CI | Green CI |
| RNF-12 | Signature (magic bytes) + real decoding; extension and `Content-Type` ignored | Tests with a PNG renamed to JPG and a PDF renamed to PNG |
| RNF-14 | CORS with `ALLOWED_ORIGINS` (only the `web` domain) | Preflight test |
| RNF-15 | 60-second moving window per route and client IP. Every `POST` to a limited route counts, even an invalid one, except those rejected with `429`. The IP is the only `X-Real-IP` value, the one header [Railway documents](https://docs.railway.com/networking/public-networking/specs-and-limits) for it; if it is missing, invalid or repeated, the connection's IP. `X-Forwarded-For` is not used, because its last entry can be another proxy. IPv6 addresses are grouped by /64, and IPv4-mapped ones count as IPv4. The IP is never logged. **Limits:** the counters restart with each deployment and need a single process and replica; they do not guarantee Gemini's 15 requests per minute for the whole application (that case is a `503`); the IP can only be trusted behind Railway's HTTP edge, so exposing the API through a TCP proxy or an internal proxy needs a review, and Railway can change its headers | Tests that send 11 submissions and 21 questions, and tests with forged, invalid and repeated headers; check on Railway after the deployment |
| RNF-16 | One JSON formatter for every logger (`app/logging.json`): numbers of 8 or more digits are masked (`*****678`) in messages and exceptions, and exceptions keep their type, numeric code and stack but not their message (Pydantic and MySQL quote the input). One line per request, without the query string (it holds the operator's searches), which replaces Uvicorn's access log. Request bodies are never logged | Inspection + formatter tests |
| RNF-17 | Railway HTTPS; HSTS on `web` | Inspection |
| RNF-18 | Routers without rules or SQL; the domain imports neither FastAPI nor the driver | Review + architecture test (import-linter) |
| RNF-19 | pytest-cov with `--cov-branch --cov-fail-under=90` | CI |
| RNF-20 | mutmut on `onboarding/domain` | Report in the README |
| RNF-21 | Vitest + MSW: loading, error and result of the form | CI |
| RNF-22 | Ports `DocumentExtractor`/`Embedder`/`AnswerGenerator`; `OCR_PROVIDER` in the composition root | Fake in tests without touching service or domain |
| RNF-23 | `docker compose up` (MySQL + migrations + api + web) | Test on a clean machine |
| RNF-24 | pydantic-settings: credentials, thresholds (`SCORE_REJECT=60`, `SCORE_VERIFY=85`, `SHARPNESS_MIN`, `SHARPNESS_OPTIMAL`, `FAQ_MIN_SIMILARITY`), origins | Inspection |

**Calibrated defaults (T-26):** `SHARPNESS_MIN = 190`, `SHARPNESS_OPTIMAL = 300` (variance of the text with a 100 px face) and `FAQ_MIN_SIMILARITY = 0.64`. The method, results and limits are in [measurements](measurements.md#threshold-calibration-t-26).

**FAQ test questions:** `api/tests/faq_chat/data/faq_questions.es.json` has 44 questions as `{id, kind, split, question, expectedIds}`. An empty `expectedIds` means "I don't have that information"; otherwise, citing one of the listed entries is enough. Except for the role changes, each kind alternates between calibration and evaluation in the order I wrote the questions. The groups were assigned before computing any similarity.

| Kind | Calibration | Evaluation |
| :--- | :--- | :--- |
| `in_domain` | 12 | 12 |
| `out_of_domain` (unrelated to the bank) | 4 | 4 |
| `near_domain` (about the bank or the DNI, but not covered by the FAQ) | 4 | 4 |
| `role_change` (2 of the 4 also ask an in-domain question) | 0 | 4 |

T-26 chose `FAQ_MIN_SIMILARITY`, top-k and prompt v0.2 with the calibration questions only, and ran the evaluation ones once. **ON-05 is only partly met:** 9 of 12 in-domain questions (75%) cited a right entry, and the 8 without an answer got "no information". Nothing was adjusted after that. Any later adjustment needs new evaluation questions. The role changes do not calibrate it, because the threshold is not a security control. **Limits:** with 12 in-domain evaluation questions, ≥ 90% means at least 11 correct, so it is a check, not a solid statistic. I wrote the questions before reading the FAQ, but I know the application, and Claude Code proposed the topics. Three entries were added after the questions were known (`photo-upload-from-computer`, `flags-shown-in-result` and `privacy-chat-documents`), for three calibration questions that no entry answered. They can still influence the threshold and what is retrieved for the evaluation questions.

## 8 SECURITY (OWASP)

| Risk (OWASP Top 10 2021 / LLM Top 10) | Applies because | Mitigation |
| :--- | :--- | :--- |
| A01 Broken access control | The operator view has no login (out of scope, SRS 1.3) and exposes names and DNIs | **Accepted and declared risk:** sample data only (SUP-02), UUIDs instead of sequential IDs, restricted CORS. In production: OIDC + roles + audit (waiting room) |
| A03 Injection | Filters and search | Only SPs with bound parameters; `status` as a validated enum; `q` only as an 8-digit DNI or a valid email; `page` with a maximum; the ID as a UUID |
| A04 Insecure design | Abuse of the AI quota | Rate limit, fail-fast before the AI, timeouts, output token cap on every model call |
| A05 Security misconfiguration | CORS, headers, Swagger | CORS allow-list; security headers on `web` (CSP, `X-Content-Type-Options`, HSTS); Swagger stays public because the rubric requires it |
| A06/A08 Components and integrity | Dependencies | Lockfiles; pip-audit and npm audit in CI; Dependabot |
| A09 Logging | Traceability without leaks | Structured logs with a server-generated correlation ID; masked DNI; no query strings, exception messages or images; one JSON line per record, so a request cannot forge log lines |
| File upload | Malicious files and decompression bombs | Cap on bytes read; signature; only the JPEG and PNG parsers enabled; limits checked on the header, before decoding: 25 megapixels (decompression bombs) and 4:1 proportions (a 1 × N image would explode when resized to 1000 px wide); oversized PNG metadata rejected; at most 3 threads for image work, because a 25-megapixel image takes about 170 MB; never written to disk |
| LLM01 Prompt injection | (a) text in the DNI image with instructions; (b) FAQ questions | (a) strict output schema + validation + deterministic checks: the LLM does not decide the status. Plus: a low `max_output_tokens` and the minimum reasoning budget the model allows (a truncated answer fails the schema and is handled as RF-EXT-11); schema and Pydantic constraints (DNI `^[0-9]{8}$`, check digit `^[0-9]$`, ISO dates, name with a max length); a system instruction stating that text in the image is data, never instructions; the email is never sent to the model; an adversarial sample (a DNI with a note saying "ignore previous instructions…") must not end Verified (T-26: 2 of 2 notes changed no field; a small sample, see [measurements](measurements.md#adversarial-tests)). (b) system instructions, delimited context and structured answer `{answered, answer, sourceIds}`; any `sourceId` that was not retrieved is discarded. The question goes as a value of a JSON object, so it cannot add entries, but that alone does not stop injection. Discarding sources proves that they were retrieved, not that the answer comes from them |
| LLM02 Sensitive information disclosure | The assistant | The FAQ context never includes customer data (RF-FAQ-10): `faq_chat` does not use the database, and the FAQ is a static file. **Limit:** whatever the customer types in the question reaches Gemini, for the embedding and the answer. The FAQ asks them not to write personal data, and the assistant repeats it next to the field. The question, the answer and the embeddings are never logged |
| Privacy (Law 29733) | Personal data | The image is not stored (RF-REG-06); it is re-encoded before it goes to Gemini, which removes its metadata (such as the location); extraction errors never quote the model's answer; Gemini free tier only with sample DNIs (SUP-02). In production: Vertex AI or a paid tier without training retention. The operator responses are not cached (`no-store`). **Limit:** the search sends a DNI or an email in the URL. The API logs never include the query string. In Railway's HTTP logs, the list view and the one search entry I opened show the path without the query string. I have not checked what Railway stores internally, so only sample data is used. In production, the search would go in the body of a `POST` |

## 9 DECISIONS (ADR)

### ADR-01 — Backend in Python/FastAPI
- **Context:** RES-02 allows .NET or Python. The PoC is mostly vision + AI + validation, in 5 days.
- **Decision:** FastAPI.
- **Alternatives:** ASP.NET Core 8 (Minimal APIs).
- **What both offer:** OpenAPI generated from code (FastAPI from type hints, ASP.NET Core with Swashbuckle/OpenAPI), dependency injection, async I/O and Docker images. These do **not** decide the choice.
- **What .NET does better:** compile-time static typing, higher raw performance and alignment with the training program's stack.
- **What decides it:** the core of this PoC is image processing and AI integration. In Python, OpenCV, numpy and the Gemini SDK are the reference implementations, with the most examples; in .NET they exist through wrappers (OpenCvSharp, Emgu CV) and a smaller ecosystem. Performance is not a constraint at < 10 users (SUP-03).
- **Consequences:** I pay with weaker typing than C#, compensated with Pydantic and a type checker in CI. My experience with the stack lowers delivery risk, but it is a secondary criterion.
- **Expected committee question** (the program is Angular + .NET): *"The challenge allowed both stacks, so I chose by fit to the problem: this PoC is mostly image processing and AI integration, where Python's ecosystem is first-class. The architecture (ports, domain, stored procedures) is language-agnostic, and my Java/Spring background maps almost one-to-one to ASP.NET Core, so I'm confident ramping up on .NET in the program."*

### ADR-02 — Frontend in React
- **Context:** RES-01; two views and a widget.
- **Decision:** React + Vite + TS.
- **Alternatives:** Angular.
- **What both offer:** components, TypeScript, routing, reactive state, testing tools and responsive UIs.
- **What Angular does better:** batteries included (router, forms, HTTP client and DI in one framework, with fewer libraries to choose), strong conventions that scale to large teams, and alignment with the training program.
- **What decides it:** for two views and a widget, Angular's structure brings little that I would exploit, and React with a few focused libraries is lighter to set up. The cost is that I choose and wire those libraries myself (React Router, TanStack Query, react-hook-form + zod).
- **Expected committee question:** *"For a two-view SPA, React plus TanStack Query was the proportional choice. The concepts carry over to Angular: components, typed services, dependency injection and reactive state (signals). The feature-based structure I used mirrors Angular's standalone feature folders."*

### ADR-03 — MySQL 8.4
- **Context:** RES-03 allows SQL Server or MySQL, with mandatory SPs.
- **Decision:** MySQL 8.4 LTS.
- **Alternatives:** SQL Server.
- **What both offer:** relational design, transactions, stored procedures and JSON functions; either meets RES-03/RES-04.
- **What SQL Server does better:** table-valued parameters (they would make ADR-07 simpler), richer T-SQL and tooling, and a natural fit with .NET and Azure.
- **What decides it:** the deployment target. Railway offers MySQL as a managed service on the project's private network; SQL Server would have to run as a self-managed container. Locally, the MySQL image is also lighter for the compose. I pay with the JSON workaround of ADR-07.

### ADR-04 — Gemini Flash with structured output
- **Context:** RES-05; I need specific fields from the Peruvian DNI, plus answers and embeddings for the FAQ.
- **Decision:** Gemini Flash with a response schema; the model ID in an environment variable. **Spike T-04 (2026-11-28):** `gemini-3.5-flash-lite` with prompt v0.2. It read 24 of 24 fields on 4 legible samples in 1–2 s and returned `null` on the blurred one. I chose it over `gemini-3.5-flash` (just as accurate, but 3–17 s) and over `gemini-3.6/3.8-flash`, which allow only 5 requests per minute and 20 a day on the free tier, against 15 and 500 for the lite model. `gemini-2.5-flash` is listed but no longer available to new API keys. **T-17 (2026-11-29):** prompt v0.3 read the same 24 of 24 fields in 2–3 s, with no thinking tokens and about 116 output tokens. Details in `PROMPTS.md`.
- **Alternatives and what each does better:**
  - **AWS Rekognition `DetectText`:** classic OCR that does not invent text and returns a confidence per word. But it returns loose lines, so I would need fragile positional rules to know which line is the name.
  - **Azure AI Document Intelligence (`prebuilt-idDocument`, v4.0):** the strongest alternative for extraction. It is a model built for ID documents, returns named fields with a confidence for each, and since v4.0 covers identity cards from all regions, South America included. But the documentation does not list the Peruvian DNI by name (it falls under the generic "Other" row), so its accuracy on our formats would have to be measured. It also does not cover chat or embeddings, so I would need a second provider and a second cloud account.
  - **Tesseract (local):** free, and the image **never leaves the server**, which is the strongest privacy option. But it has no field semantics and is weaker on phone photos.
- **What decides it:** Gemini returns the named fields directly as validatable JSON, and the same provider covers chat and embeddings for the FAQ. Document Intelligence would win on per-field confidence and on being a model trained for this exact task; I give that up for a single provider and a single integration in a 5-day plan.
- **Consequences and accepted risks:** a generative model can **hallucinate** a plausible value, which classic OCR does not do. In T-26, with two blurry montages, it read the number correctly and invented part of the name and the date of birth, and both attempts ended Verified. They are now rejected before calling the model. I mitigate it with the deterministic checks (check digit, name format, face, sharpness) and the operator review of In review attempts. They do not detect an invented but plausible name or date of birth on a sharp image; the LLM never decides the status (ADR-08). I also accept the dependency on an external service, free-tier privacy (section 8) and the free-tier rate limit: 15 requests per minute for the whole application. The adapter never retries, so each submission spends one request, and it maps Gemini's `429` to the controlled "service unavailable" response (RF-EXT-10/11). The `DocumentExtractor` port allows swapping it, for example to Tesseract or Document Intelligence if privacy or cost required it.

### ADR-05 — Railway
- **Context:** RES-06; public URL on Day 5.
- **Decision:** Railway with 3 services from the same repo.
- **Alternatives:** AWS (App Runner + RDS), Azure (Container Apps + Azure Database for MySQL).
- **What they do better:** finer control over networking, IAM and scaling, and a setup much closer to what a bank runs in production.
- **What decides it:** Railway is the challenge's recommended option and includes HTTPS, variables and a private network with almost no configuration, which matters with a 5-day deadline. I pay with less control and the trial tier (check credit limits before Day 5). The Docker images make moving to AWS or Azure a deployment change, not a code change.

### ADR-06 — Feature architecture with ports where there is a real reason
See section 2 (approach A). For the defense: "ports only for what changes or is external (AI, DB); the rest, simple layers".

### ADR-07 — Atomic recording with one SP and JSON
- **Context:** RF-REG-04/05 require recording customer + attempt + N checks + M flags atomically and through an SP. MySQL has no table-valued parameters.
- **Decision:** `sp_register_attempt` receives checks and flags as JSON, unpacks them with `JSON_TABLE` and does everything inside a transaction with an `EXIT HANDLER` (ROLLBACK + RESIGNAL).
- **Alternatives:**
  - **B) The app opens the transaction and calls several small SPs.** Better: simpler SQL, and each SP is easy to read and test. Worse: atomicity depends on the application code and there are more round trips.
  - **C) JSON columns in the attempt.** Better: the simplest schema and a single insert. Worse: it loses the relational design scored by the rubric and makes filtering by flag harder.
- **Consequences:** atomicity guaranteed by the DB and a single call. The cost is slightly more complex SQL, covered by a Testcontainers integration test (rollback included).

### ADR-08 — Deterministic confidence instead of the LLM's
- **Context:** the `confidence_score` an LLM assigns to itself is neither calibrated nor reproducible.
- **Decision:** the score comes from my own checks (check digit, name, face, sharpness) with fixed weights (RF-VER-01).
- **Alternative:** use the model's self-reported confidence. Better: no extra code, and it can reflect visual doubts that my checks do not see.
- **Consequences:** explainable to an operator and a regulator, reproducible, and testable with mutation. Limits I accept: the checks do not prove each field is correct (a wrong but plausible name passes the name check), and the weights are expert-set, not learned from data. It does not measure identity, only reading quality (stated as such in the UI and in the defense).

### ADR-09 — RAG with in-memory embeddings
- **Context:** bonus; FAQ of 20–30 entries; MySQL is the only database in the stack.
- **Decision:** embeddings computed at startup, numpy matrix, cosine, top-k = 8, threshold with short-circuit.
- **Model:** `gemini-embedding-001` (`GEMINI_EMBEDDING_MODEL`), with its default 3072 dimensions, `RETRIEVAL_DOCUMENT` for the entries and `QUESTION_ANSWERING` for the questions. Google has announced its shutdown for May 2028. `gemini-embedding-2` is newer and has no shutdown date, but it takes the task as part of the text and joins a plain list of texts into one embedding. Using it means changing the adapter, which rejects that single embedding instead of mixing the entries.
- **If Gemini fails at startup:** the API logs it and starts anyway, so the bonus never stops the verifications. A later question tries again, and simultaneous questions share that attempt. There are at least 30 s between the start of two attempts, because I have not verified whether one request with the 27 entries counts as 1 or 27 against the quota (100 requests per minute and 1,000 per day in my project). During that wait, unless an attempt is in progress, the answer is a `503` without calling Gemini. The alternative, not starting, is simpler and shows the error at deployment, but a Gemini failure during a restart would also take down the verifications. The cost of my choice is that a wrong model name only shows up in the log and in the assistant's `503`. An invalid `faq.es.json` does stop the startup.
- **Time:** 15 s for a whole question, including an attempt to compute the index, and 15 s for the attempt at startup. The calls of a question are never retried.
- **Alternatives:** putting the whole FAQ in the prompt (works with 25 entries, but it is not RAG and does not scale); vector DB (outside the stack).
- **Consequences:** grounded answers with cited sources and a deterministic "I don't know". Trade-off stated in the defense: at this size the prompt would be enough; RAG is justified by traceability and growth. Each generated answer spends one of the 15 requests per minute shared with the DNI extraction, so the assistant can use up that quota.

### ADR-10 — Do not store the DNI image
Decided in the SRS (1.3, RF-REG-06). The image is processed in memory and never written to disk or logs.

### ADR-11 — Check digit as an unofficial heuristic
- **Context:** RF-VER-02 needs the check digit algorithm, and RENIEC does not publish it. Three community variants share the weights (3, 2, 7, 6, 5, 4, 3, 2) and differ in how the sum becomes the digit.
- **Decision:** the lookup table variant: `index = 11 - (sum mod 11)` (11 becomes 0) over `[6, 7, 8, 9, 0, 1, 1, 2, 3, 4, 5]`.
- **Evidence:** it matched 3 out of 3 real DNIs I checked locally (the numbers were not stored) and the RENIEC DNIe 2.0 specimen. The other two variants (`11 - remainder` with 10 as 1, and `K0123456789`) failed on both specimens. The DNIe 3.0 specimen prints `10714515-4`, which no sum-based formula can produce together with the 2.0 specimen (same weighted sum, different digit), so I treat it as an intentionally inconsistent sample and use it as the `CHECK_DIGIT_MISMATCH` test case.
- **Consequences:** a mismatch only flags the attempt for review (RF-VER-09); it never rejects it on its own. The check catches misreadings (in the spike, a number invented on a blurred image failed it), not forgeries. In production I would confirm the identity against the RENIEC web service instead.

## 10 EXCEPTIONS TO MY BASELINE

| Baseline | Exception | Justification |
| :--- | :--- | :--- |
| Java/Spring Boot | Python/FastAPI | RES-02: Java is not allowed |
| PostgreSQL by default | MySQL 8.4 | RES-03 |
| Mutation testing | Only on `onboarding/domain` | That is where the rules are; applying it to adapters and routers does not pay off in 5 days |
| Tests | No E2E | Deadline; covered by API and SP integration tests |
| ≥ 90% branch coverage | Kept on the backend; the frontend has ≥ 3 state tests (RNF-21), no global threshold | Proportionality: the risk is in the backend |

## 11 LEFT TO THE IMPLEMENTER
- Internal class and function names, as long as they respect the ports in 3.2.
- Exact prompt wording (all of them go to `PROMPTS.md`, RES-12).
- Visual design within the delivered mockup: colours, typography and components.
- Icon and toast libraries.
- How test data is generated (seed of 1,000 attempts for RNF-03).
