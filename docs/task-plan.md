# Task Plan
## Mini KYC Digital Onboarding — Proof of Concept

> **When** and **in what order**, derived from [SRS.md](SRS.md) (1.0) and [technical-design.md](technical-design.md) (1.0).
> Each task is a GitHub issue with the same number (`T-04` = #4), labelled with its user story and assigned to its milestone (exception: T-32 = #37, added after the initial issues). Live status is on the [project board](https://github.com/users/Restring17/projects/3); this document is the map.

**Version:** 1.6 · **Status:** approved

## 0 DOCUMENT CONTROL

| Version | Date | Author | Change |
| :--- | :--- | :--- | :--- |
| 0.1 | 2026-11-28 | Adrian Ramírez (AI-assisted, see `PROMPTS.md`) | Initial draft: stories per use case, tasks per phase and day, risks and traceability |
| 1.0 | 2026-11-28 | Adrian Ramírez | Approved; `PROMPTS.md` structure added to T-10 |
| 1.1 | 2026-11-28 | Adrian Ramírez (AI-assisted, see `PROMPTS.md`) | Mockup moved forward: new T-32 before T-19 (Day 2–3); T-30 only adjusts and links it |
| 1.2 | 2026-11-28 | Adrian Ramírez (AI-assisted, see `PROMPTS.md`) | Peer review hardening (technical design 1.3): central-region sharpness in T-16, LLM01 controls in T-17, capture guidance in T-19, adversarial samples in T-26 |
| 1.3 | 2026-11-30 | Adrian Ramírez (AI-assisted, see `PROMPTS.md`) | T-20 uses `limits` and `X-Real-IP` (technical design 1.10) |
| 1.4 | 2026-11-30 | Adrian Ramírez (AI-assisted, see `PROMPTS.md`) | T-23: who writes what, and separate calibration and evaluation questions (technical design 1.13) |
| 1.5 | 2026-12-01 | Adrian Ramírez (AI-assisted, see `PROMPTS.md`) | T-26: sharpness of the text next to the face (T-16) and top-8 (T-24), see technical design 1.16 |
| 1.6 | 2026-12-01 | Adrian Ramírez (AI-assisted, see `PROMPTS.md`) | T-30: task status taken from GitHub. T-26 and T-28 stay open, because ON-05 and RNF-02 are not fully met |

---

## 1 MILESTONES

Challenge calendar (§7): Day 0 = 2026-11-27.

| Milestone | Deliverable | Target date | GitHub milestone |
| :--- | :--- | :--- | :--- |
| H0 | Planning approved: SRS, technical design and this plan | 2026-11-28 (Day 1) | — |
| H1 | **Day 2 delivery:** UC-01 sequence diagram and data model | 2026-11-29 (Day 2) | `Day 2 - Design` |
| H2 | **Public repo with the core:** UC-01 end-to-end locally (Docker), green CI, skeleton deployed | 2026-11-30 (Day 3) | `Day 3 - Core` |
| H3 | Operator view and FAQ assistant working on the deployment | 2026-12-01 (Day 4) | `Day 4 - Features` |
| H4 | **Final delivery:** public URL, README + Swagger in English, `PROMPTS.md`, mockup, release `v1.0.0` | 2026-12-02 (Day 5) | `Day 5 - Delivery` |
| H5 | Defense in English before the committee | to be confirmed | — |

## 2 USER STORIES

> One story per user-visible goal. Tasks in section 3 reference it in the **Story** column; on GitHub each story is a label (`story:HU-01`…). Criteria in short Gherkin; they become tests.

| ID | Story | UC | Acceptance criteria (summary) | Requirements |
| :--- | :--- | :--- | :--- | :--- |
| **HU-01** | As a **customer**, I want to upload my email and a photo of my DNI to know in seconds whether my identity was verified. | UC-01 | *Given* a sharp sample DNI and a valid email, *when* I submit, *then* I see status, score, breakdown, flags and extracted data, and the attempt is recorded. Same DNI with another email → In review with the "email mismatch" flag. Under-age holder → Rejected. | RF-ONB-01–05, RF-EXT-01–07, RF-VER-01–18, RF-REG-01–07 |
| **HU-02** | As a **customer**, I want to understand why my submission was not accepted so I can fix it and retry. | UC-01 A1–A5, A9 | Invalid email, unsupported format, file > 5 MB, blurry image, document not recognised, unreadable number, AI down and recording failure each show a Spanish message without technical details, and none records an attempt. | RF-ONB-06–11, RF-EXT-08–11, RF-REG-08, RNF-08, RNF-09, RNF-13 |
| **HU-03** | As an **operator**, I want to see attempts filtered by status or search by DNI or email so I only review the doubtful ones. | UC-02 | Newest first, 20 per page, with flag indicator; status filter; exact search; empty list and invalid parameters with a controlled message. | RF-OPE-01–05, RF-OPE-08–10 |
| **HU-04** | As an **operator**, I want to open an attempt and see its checks, flags, reason and the customer's other attempts to decide with context. | UC-02 step 5 | The detail shows checks with points, flags, reason and other attempts of the same DNI; an unknown `publicId` gives "not found". | RF-OPE-06–08 |
| **HU-05** | As a **customer**, I want to ask the assistant about the process and get answers with their source so I don't depend on the bank. | UC-03 | In-domain question → answer with cited entries; out-of-domain → "I don't have that information" without calling the LLM; empty or > 500 characters → rejected; role-change attempt → answers within the domain. | RF-FAQ-01–10 |

Technical tasks without a story (setup, CI, deployment, documentation) carry `type:chore` or `type:docs`.

## 3 TASKS BY PHASE

> Order: Setup → Foundations (block everything else) → Must features → Bonus and Should/Could → Polish and delivery.
> Status: pending | in progress | done | blocked. **Day** = challenge day by which the task must be closed.
> Every backend task is done with TDD and enters through a PR to `develop` (branch `feature/T-xx-…`); the coding-assistant prompts used go to `PROMPTS.md` in the same PR (RES-12).

### Phase 0 — Setup and risk reduction (Day 1–2)

| ID | Task | Story | Requirements | Depends on | Day | Status |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| [T-01](https://github.com/Restring17/Fractal_Mini_KYC-Tecnical_Test/issues/1) | Deliver the ER diagram and the UC-01 sequence (exported PNG/SVG in `docs/diagrams/`) | — | RES-16 | — | 2 | done |
| [T-02](https://github.com/Restring17/Fractal_Mini_KYC-Tecnical_Test/issues/2) | Repository setup: `main` + `develop`, license, `.gitignore`, issue and PR templates, labels, milestones and project board | — | RES-10 | — | 2 | done |
| [T-03](https://github.com/Restring17/Fractal_Mini_KYC-Tecnical_Test/issues/3) | Add the SRS, technical design and task plan to `docs/` in English | — | RES-09 | T-02 | 2 | done |
| [T-04](https://github.com/Restring17/Fractal_Mini_KYC-Tecnical_Test/issues/4) | **Gemini spike:** structured output with 3–5 sample DNIs (blue and electronic); confirm the model ID and whether the check digit appears on both formats | HU-01 | RF-EXT-02–06, PA-02 | — | 2 | done |
| [T-05](https://github.com/Restring17/Fractal_Mini_KYC-Tecnical_Test/issues/5) | Backend skeleton: uv, FastAPI, feature packages, pydantic-settings, `/health`, ruff, pyright, pytest-cov, import-linter | — | RNF-10, RNF-18, RNF-24 | T-02 | 2 | done |
| [T-06](https://github.com/Restring17/Fractal_Mini_KYC-Tecnical_Test/issues/6) | Frontend skeleton: Vite + React 19 + strict TS, Tailwind, React Router, TanStack Query, Vitest + Testing Library + MSW, ESLint | — | RES-01 | T-02 | 2 | done |
| [T-07](https://github.com/Restring17/Fractal_Mini_KYC-Tecnical_Test/issues/7) | Docker: `api` and `web` Dockerfiles, `docker-compose.yml` (MySQL 8.4 + migrations + api + web), `.env.example` without values | — | RES-15, RNF-23, RES-11 | T-05, T-06 | 2 | done |
| [T-08](https://github.com/Restring17/Fractal_Mini_KYC-Tecnical_Test/issues/8) | GitHub Actions CI: lint, types, tests, branch coverage ≥ 90%, gitleaks (full history), pip-audit, npm audit; Dependabot | — | RNF-11, RNF-19 | T-05, T-06 | 2 | done |
| [T-09](https://github.com/Restring17/Fractal_Mini_KYC-Tecnical_Test/issues/9) | **Deploy the skeleton** to Railway (3 services: `web`, `api`, MySQL), environment variables and health check | — | RES-06, RNF-10, RNF-17 | T-07 | 2 | done |
| [T-10](https://github.com/Restring17/Fractal_Mini_KYC-Tecnical_Test/issues/10) | Create `PROMPTS.md` with the structure below and add the planning prompts | — | RES-12 | T-02 | 2 | done |

**`PROMPTS.md` structure (T-10).** Written in English; prompts are copied in their original language.

| Part | Content |
| :--- | :--- |
| Inclusion criteria (at the top) | Every prompt used to build the deliverables (code, SPs, tests, diagrams, repository documents) and the product prompts. Anything unrelated to the project is out. The criteria are stated in the file. |
| 1. Product prompts | DNI extraction prompt (with its output schema) and FAQ assistant system prompt, each with its version and model. |
| 2. Coding-assistant prompts | Grouped by phase (planning → backend → frontend → deployment) and by task `T-xx`. Each block: **Purpose** (one line), the prompts **verbatim**, and **Outcome** (what I accepted, what I corrected and why). |
| 3. Where I pushed back on the AI | Decisions where I corrected the AI: RAG without a KYC compliance verdict; deterministic score instead of the LLM's `confidence_score`; Laplacian variance instead of `is_blurry`; real RAG instead of the whole FAQ in the prompt. Extended during development. |

### Phase 1 — Foundations (Day 2–3)

| ID | Task | Story | Requirements | Depends on | Day | Status |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| [T-11](https://github.com/Restring17/Fractal_Mini_KYC-Tecnical_Test/issues/11) | Migrations (Alembic, raw SQL): 4 tables, constraints and indexes from design 5.1–5.2 | HU-01 | RES-03, RF-REG-02/03 | T-07 | 3 | done |
| [T-12](https://github.com/Restring17/Fractal_Mini_KYC-Tecnical_Test/issues/12) | SPs `sp_get_customer_emails` and `sp_register_attempt` (JSON + `JSON_TABLE`, transaction, `EXIT HANDLER`) + Testcontainers integration test, rollback included | HU-01 | RF-REG-01–05, RF-VER-08, RES-04 | T-11 | 3 | done |
| [T-13](https://github.com/Restring17/Fractal_Mini_KYC-Tecnical_Test/issues/13) | `shared`: Problem Details (RFC 9457) with stable `code`, global handler, CORS allow-list, logging with masked DNI and correlation ID | HU-02 | RES-13, RNF-09, RNF-13, RNF-14, RNF-16 | T-05 | 3 | done |
| [T-14](https://github.com/Restring17/Fractal_Mini_KYC-Tecnical_Test/issues/14) | Pure domain (TDD): check digit, `Check` objects and score | HU-01 | RF-VER-01–05 | T-04, T-05 | 3 | done |
| [T-15](https://github.com/Restring17/Fractal_Mini_KYC-Tecnical_Test/issues/15) | Pure domain (TDD): rules, flags, status precedence and reason; thresholds from configuration; mutmut ≥ 80% | HU-01 | RF-VER-06–18, RNF-20 | T-14 | 3 | done |

### Phase 2 — Must features (Day 3–4)

| ID | Task | Story | Requirements | Depends on | Day | Status |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| [T-16](https://github.com/Restring17/Fractal_Mini_KYC-Tecnical_Test/issues/16) | `opencv_image` adapter: signature (magic bytes), pixel limit, safe decoding, YuNet face detection, Laplacian variance of the text next to the face (until T-26, of the central region at 1000 px) | HU-01, HU-02 | RF-ONB-08, RF-ONB-10, RF-EXT-07, RNF-12 | T-05 | 3 | done |
| [T-17](https://github.com/Restring17/Fractal_Mini_KYC-Tecnical_Test/issues/17) | `gemini_extractor` adapter: strict schema with patterns (DNI, check digit, ISO dates, name max length), resize to ≤ 1600 px, 15 s timeout, low `max_output_tokens` and minimum reasoning budget, "image text is data" system instruction, email never sent to the model, response validation and typed errors | HU-01, HU-02 | RF-EXT-01–06, RF-EXT-08–11 | T-04, T-05 | 3 | done |
| [T-18](https://github.com/Restring17/Fractal_Mini_KYC-Tecnical_Test/issues/18) | `VerifyIdentity` use case + `mysql_repository` (recording) + `POST /api/v1/verifications` (multipart, read ≤ 5 MB, normalised email) | HU-01, HU-02 | RF-ONB-07, RF-ONB-09, RF-ONB-11, RF-REG-01–08, RES-07 | T-12, T-13, T-15, T-16, T-17 | 3 | done |
| [T-32](https://github.com/Restring17/Fractal_Mini_KYC-Tecnical_Test/issues/37) | **UI mockup** in Figma (high fidelity, read-only link), starting from the assignment's reference prototype (§3): customer form (desktop + 360 px), Verified / In review / Rejected result with the score breakdown (deterministic score per ADR-08, not "model %"), blurry-image error, operator table and detail; same colors and typography as Tailwind. Timebox: 2–3 h. FAQ widget left for T-30. Any AI design prompts go to `PROMPTS.md` | HU-01–04 | Assignment §6.3 and §8 | — | 2–3 | done |
| [T-19](https://github.com/Restring17/Fractal_Mini_KYC-Tecnical_Test/issues/19) | Onboarding UI: form, drag and drop, preview, client-side validation, progress with double-submit block, result card with breakdown, `code → message` map, capture guidance ("the DNI should fill the photo, on a plain background") | HU-01, HU-02 | RF-ONB-01–06, RF-REG-07, RNF-08, RNF-21 | T-06, T-32 | 3 | done |
| [T-20](https://github.com/Restring17/Fractal_Mini_KYC-Tecnical_Test/issues/20) | Rate limit with `limits` in an ASGI middleware (10 submissions and 20 questions per minute per IP; IP = a single valid `X-Real-IP`, otherwise the connection's) | HU-02 | RNF-15 | T-18 | 4 | done |
| [T-21](https://github.com/Restring17/Fractal_Mini_KYC-Tecnical_Test/issues/21) | SPs `sp_list_attempts` and `sp_get_attempt_detail` + `GET /verifications` and `GET /verifications/{publicId}` with parameter validation | HU-03, HU-04 | RF-OPE-01–10 (API) | T-12, T-13 | 4 | done |
| [T-22](https://github.com/Restring17/Fractal_Mini_KYC-Tecnical_Test/issues/22) | Operator UI: table (cards below 640 px), status filter, search, pagination, empty list, detail panel with other attempts | HU-03, HU-04 | RF-OPE-01–07, RF-OPE-09, RNF-06 | T-19, T-21 | 4 | done |

### Phase 3 — Bonus (FAQ assistant) and calibration (Day 4)

| ID | Task | Story | Requirements | Depends on | Day | Status |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| [T-23](https://github.com/Restring17/Fractal_Mini_KYC-Tecnical_Test/issues/23) | Claude Code drafts `faq.es.json` (≥ 20 onboarding entries) and I review it; before reading it, I write the test questions (in-domain, out-of-domain, near-domain and role changes), split into calibration and evaluation | HU-05 | RF-FAQ-02, SUP-04 | — | 3 | done |
| [T-24](https://github.com/Restring17/Fractal_Mini_KYC-Tecnical_Test/issues/24) | `faq_chat`: batch embeddings at startup, numpy index, cosine top-8 (top-3 until T-26), threshold short-circuit, generation with `{answered, answer, sourceIds}` output, source filter, 15 s timeout, `POST /faq/questions` | HU-05 | RF-FAQ-03–10 | T-13, T-23 | 4 | done |
| [T-25](https://github.com/Restring17/Fractal_Mini_KYC-Tecnical_Test/issues/25) | Assistant widget in the customer view with cited sources and loading and error states | HU-05 | RF-FAQ-01, RF-FAQ-05, RF-FAQ-07, RF-FAQ-09 | T-19, T-24 | 4 | done |
| [T-26](https://github.com/Restring17/Fractal_Mini_KYC-Tecnical_Test/issues/26) | Calibrate `SHARPNESS_MIN`, `SHARPNESS_OPTIMAL` and `FAQ_MIN_SIMILARITY` with the test sets, including a blurry DNI on a sharp, textured background; adversarial prompt-injection sample (must not end Verified); document values, method and both adversarial results in the README | HU-01, HU-05 | RF-VER-18, ON-01, ON-05 | T-18, T-24 | 4 | in progress |

### Phase 4 — Polish and delivery (Day 5)

| ID | Task | Story | Requirements | Depends on | Day | Status |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| [T-27](https://github.com/Restring17/Fractal_Mini_KYC-Tecnical_Test/issues/27) | Accessibility and responsive: Lighthouse ≥ 90 on both views, keyboard walkthrough, 360/768/1440 px | HU-01, HU-03 | RNF-06, RNF-07 | T-22, T-25 | 5 | done |
| [T-28](https://github.com/Restring17/Fractal_Mini_KYC-Tecnical_Test/issues/28) | Measurements on the deployment: 20 submissions (p95), seed of 1,000 attempts, 20 questions; results in the README | — | RNF-01–04 | T-09, T-26 | 5 | in progress |
| [T-29](https://github.com/Restring17/Fractal_Mini_KYC-Tecnical_Test/issues/29) | Complete Swagger (examples and error responses per endpoint) and English README: local run, architecture, decisions, calibration, mutation and p95 | — | RES-08, RES-09, RNF-05, RNF-23 | T-28 | 5 | done |
| [T-30](https://github.com/Restring17/Fractal_Mini_KYC-Tecnical_Test/issues/30) | Delivery wrap-up: final mockup adjustments (T-32: FAQ widget and changes) and its link, complete `PROMPTS.md`, secret scan of the history, clean `docker compose up`, release `v1.0.0` and reply to Fractal with the URLs | — | RES-10–12, RNF-11, RNF-23 | T-27, T-29 | 5 | in progress |
| [T-31](https://github.com/Restring17/Fractal_Mini_KYC-Tecnical_Test/issues/31) | Defense in English: architecture diagram, slide-by-slide script, "hardest challenge", prepared answers (ADR-01/02, privacy, RAG) and rehearsal | — | SRS 1.4 | T-29 | 5 | pending |

## 4 RISKS

| ID | Risk | Probability | Impact | Mitigation | Trigger |
| :--- | :--- | :--- | :--- | :--- | :--- |
| R-01 | Gemini misreads fields, or the check digit does not appear on one DNI format (PA-02) | Medium | High | Early spike (T-04); if the digit is missing, the check adds no points and the attempt goes to review (SUP-01) | The spike fails on ≥ 2 of 5 samples |
| R-02 | Gemini free-tier quota or limits during tests or the demo | Medium | High | Fail-fast before the AI, rate limit, fakes in tests (no network); backup key or minimal paid tier for the demo | 429 responses from the provider |
| R-03 | 5 days are not enough for everything including the bonus | High | High | Must first; predefined cuts in this order: RF-OPE-07 (Could) → RF-OPE-05 and RF-ONB-05/06 (Should) → minimal seed and measurements | H2 not closed by the end of Day 3 |
| R-04 | Deployment fails on the last day (OpenCV libraries in the image, YuNet ONNX model, MySQL private network) | Medium | High | Deploy the skeleton on Day 2 (T-09) and redeploy on every merge to `develop` | Red build or health check on Railway |
| R-05 | Railway trial credit runs out before the defense | Low | High | Check limits (ADR-05) in T-09; RNF-10 with a daily check | Railway usage warning |
| R-06 | The `JSON_TABLE` SP behaves differently locally and on managed MySQL | Low | Medium | Testcontainers with the same version (8.4); try the SP on Railway in T-12 | Integration test green but failing on the deployment |
| R-07 | Badly calibrated thresholds: valid images end In review (ON-01) | Medium | Medium | Calibration with a test set (T-26); configurable thresholds (RF-VER-18) | < 100% of valid sharp samples Verified |
| R-08 | Not reaching 90% branch coverage in time | Medium | Medium | TDD on the domain from T-14; adapters tested with fakes and SDK doubles | CI below the threshold at H2 |
| R-09 | Defense in English with little room to improvise | Medium | High | Script and prepared answers (T-31), timed rehearsal; expected questions already in the design (ADR-01/02) | — |

## 5 TRACEABILITY MATRIX

| ON | UC | RF / RNF | Component / endpoint | Task | Test |
| :--- | :--- | :--- | :--- | :--- | :--- |
| ON-02 | UC-01 | RF-ONB-01–06 | `web/features/onboarding` | T-19 | Vitest + MSW: form, preview, progress, file warnings |
| ON-04 | UC-01 A1–A4 | RF-ONB-07–11 | `POST /verifications`, `opencv_image` | T-16, T-18 | pytest: invalid email, renamed PNG, renamed PDF, > 5 MB, blurry image without calling the AI fake; nothing recorded |
| ON-01 | UC-01 | RF-EXT-01–07 | `gemini_extractor`, `opencv_image` | T-04, T-16, T-17 | pytest with recorded SDK responses; face test with a sample image |
| ON-02 | UC-01 A4–A5 | RF-EXT-08–11 | `gemini_extractor` | T-17 | pytest: not a document, unreadable DNI, timeout, invalid JSON → 422/503 |
| ON-01, ON-03 | UC-01 A7–A8 | RF-VER-01–17 | `onboarding/domain` | T-14, T-15 | Unit tests with the status truth table + mutmut ≥ 80% |
| ON-01 | — | RF-VER-18, RNF-24 | `shared/config` | T-15, T-26 | Inspection + settings test |
| ON-04 | UC-01 A6, A9 | RF-REG-01–05, RF-REG-08 | `sp_register_attempt`, `mysql_repository` | T-12, T-18 | Testcontainers: new customer, existing customer, rollback on error; controlled API 500 |
| ON-04 | — | RF-REG-06 | Whole backend | T-16, T-18 | Inspection: no disk writes, no image column |
| ON-02 | UC-01 | RF-REG-07 | Result card | T-19 | Vitest: result render with breakdown |
| ON-01, ON-03 | UC-02 | RF-OPE-01–10 | `GET /verifications[/{id}]`, read SPs, `web/features/operator` | T-21, T-22 | Testcontainers for the SPs; pytest for invalid parameters and 404; Vitest for the empty list |
| ON-05 | UC-03 | RF-FAQ-01–10 | `faq_chat`, widget | T-23, T-24, T-25 | pytest: threshold short-circuit without calling the generator, non-retrieved `sourceIds` discarded, empty/long question, timeout; test set ≥ 90% |
| ON-02 | — | RNF-01–04 | Deployment | T-28 | Light load script, p95 in the README |
| — | — | RNF-05, RES-08 | `/docs` | T-29 | Inspection |
| — | — | RNF-06, RNF-07 | Frontend | T-22, T-27 | Lighthouse + 3 widths + keyboard |
| — | — | RNF-08, RNF-09, RNF-13 | `shared`, message map | T-13, T-19 | Test over every `code`; failing AI fakes |
| — | — | RNF-11, RNF-19 | CI | T-08 | gitleaks + `--cov-fail-under=90` |
| — | — | RNF-12 | `opencv_image` | T-16 | Renamed files |
| — | — | RNF-14, RNF-15 | `shared` | T-13, T-20 | Preflight test; 11 submissions → 429 |
| — | — | RNF-16 | Logging | T-13 | Masking filter test |
| — | — | RNF-10, RNF-17 | Railway | T-09 | `/health` + HTTPS inspection |
| — | — | RNF-18 | Architecture | T-05 | import-linter in CI |
| — | — | RNF-20 | `onboarding/domain` | T-15 | mutmut |
| — | — | RNF-21 | Frontend | T-19 | ≥ 3 state tests |
| — | — | RNF-22 | Ports | T-17, T-18 | Extractor fake without touching service or domain |
| — | — | RNF-23 | Docker | T-07, T-30 | Clean `docker compose up` |
| — | — | RES-12 | `PROMPTS.md` | T-10, T-30 | Inspection |

## 6 GATE BEFORE CODING

| Criterion | Met |
| :--- | :---: |
| SRS and technical design **approved**. | ✅ |
| Every **Must** requirement has at least one task and one test in the matrix. | ✅ |
| No design component lacks a requirement that justifies it. | ✅ |
| No contradictions between SRS and technical design. | ✅ |
| High risks have a mitigation or an early task that attacks them. | ✅ |
| This plan is approved. | ✅ |

Non-blocking open items: PA-02 (resolved by T-04), PA-03 (defense only) and what "mockup delivered" exactly requires (affects T-32 and T-30; to be confirmed with the instructor).

## 7 DEFINITION OF DONE
Tests green, ≥ 90% branch coverage on the backend, mutation testing only on `onboarding/domain`, OWASP review of the task, prompts added to `PROMPTS.md`, everything in English, PR merged into `develop` and issue closed.
