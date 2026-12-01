# Software Requirements Specification (SRS)
## Mini KYC Digital Onboarding — Proof of Concept

> **What** the system must do and **why**. No technologies, except the imposed ones (section 4.1, with their reason).
> The **how** is in [technical-design.md](technical-design.md) and the **when** in [task-plan.md](task-plan.md).
> Source: Fractal technical challenge DTP-L3-2026 (Developer Training Program, level 3).

**Version:** 1.3 · **Status:** approved

**ID legend.** IDs are stable and shared with the GitHub issues: `ON` business objective · `UC` use case · `RES` imposed constraint · `SUP` assumption · `DEP` external dependency · `RF` functional requirement · `RNF` non-functional requirement · `PA` open question.

## 0 DOCUMENT CONTROL

| Version | Date | Author | Change |
| :--- | :--- | :--- | :--- |
| 0.1 | 2026-11-27 | Adrian Ramírez (AI-assisted, see `PROMPTS.md`) | Initial draft from the Day 0 brainstorming |
| 0.2 | 2026-11-28 | Adrian Ramírez | PA-01 resolved: user interface in Spanish |
| 1.0 | 2026-11-28 | Adrian Ramírez | Approved (PA-02 and PA-03 still open) |
| 1.1 | 2026-11-28 | Adrian Ramírez | Spike T-04: PA-02 answered for both formats; RF-VER-02 states that the check digit algorithm is not official |
| 1.2 | 2026-11-30 | Adrian Ramírez (AI-assisted, see `PROMPTS.md`) | SUP-04: Claude Code drafts the FAQ and I review it; I write the test questions |
| 1.3 | 2026-12-01 | Adrian Ramírez (AI-assisted, see `PROMPTS.md`) | T-26: sharpness is measured on the text next to the face (definition and RF-VER-04) |

---

## 1 INTRODUCTION

### 1.1 Purpose
This document fixes what the PoC I deliver for Fractal's technical phase must do, so that I can:
- design the solution (Day 2 sequence diagram and data model) without reopening the scope;
- trace every requirement to its test and to the rubric criterion it covers;
- defend in front of the committee (PM, frontend lead and backend lead) what I built, what I left out and why.

### 1.2 Scope
Web application for a fictional digital bank with two views and an assistant:
- **Customer view:** the customer enters an email and a photo of the front of their Peruvian DNI. The system validates the image, extracts the data with an AI/OCR service, computes a reading score, applies business rules and risk flags, records the attempt and shows the result (Verified, In review or Rejected) with its breakdown.
- **Operator view:** list of attempts with filters and search, plus the detail of each attempt, so that manual review is limited to doubtful cases.
- **FAQ assistant:** answers questions about the onboarding process using only a knowledge base of frequently asked questions, and cites its source.

Single version (PoC). Final delivery on Day 5 (2026-12-02), deployed at a public URL.

### 1.3 Out of scope

| Excluded | Reason |
| :--- | :--- |
| Real authentication and roles (operator login) | Not scored by the rubric and would cost about 1 of 5 days. The operator role exists only in the UI. |
| Operator changing an attempt's status (manual approve/reject) | Without authentication there is no auditable identity behind the decision; approving without an audit trail would be bad practice. Moved to the waiting room. |
| Storing the document image | Data minimisation in a PoC with sample data. In production, the SBS anti-money-laundering regulation would require keeping the evidence (encrypted storage, restricted access and retention). |
| Biometric comparison (selfie vs. DNI) and liveness | The PoC validates **data quality**, not the **identity** of the holder. It needs camera capture and a biometric provider. |
| Reading the DNIe chip | Impossible from a photo: requires NFC on a mobile device and the holder's PIN. |
| Querying RENIEC | Service restricted to entities with an agreement. |
| Back of the DNI and other documents (foreign ID card, passport) | The challenge is limited to the identity document; every new format multiplies extraction and test cases. |
| Automatic compliance decision based on internal policies | Not requested; an AI model approving or rejecting a customer is hard to explain and audit before the regulator. |
| Email verification (link or OTP) and notifications | Not requested; adds a dependency on an email service. |

### 1.4 Objectives
* **Pass the technical phase with the top score:** cover the 12 rubric items (100 pts) and the full bonus (+15).
* **Show engineering judgement:** every scope, architecture and technology decision has a reason I can defend in English before the committee.
* **Show business value:** make visible how manual review is reduced and how risk signals are detected.

---

## 2 PROBLEM DOMAIN

### 2.1 Introduction
A digital bank wants to speed up customer registration. Today an operator reviews every identity document by hand: reads it, transcribes the name and number, and decides whether it is valid. That process is slow, error-prone and scales linearly with the number of applications. A classic OCR returns loose text and forces fragile rules to know which line is the name and which the number. The PoC extracts the fields automatically, evaluates with explainable rules how much to trust the reading, and sends only doubtful cases to the operator.

### 2.2 Glossary
* **KYC (Know Your Customer):** process by which a financial institution identifies and verifies a customer before doing business with them.
* **Digital onboarding:** registering a new customer without visiting a branch.
* **DNI:** Peruvian national identity document, issued by RENIEC. 8-digit number.
* **Check digit:** character printed next to the DNI number, computed from the 8 digits. It detects reading errors; it is **not** an anti-fraud measure.
* **Verification attempt:** each processed submission of email + image. A customer can have several.
* **Sharpness:** variance of the Laplacian of the text to the right of the face. Without that text, it is measured on the centre of the image, and the face check fails.
* **Check:** individual test on what was read (check digit, name, face, sharpness) that adds points.
* **Reading score:** sum of the points of the passed checks, from 0 to 100. It measures how much to trust the reading, not the identity.
* **Business rule:** eligibility condition (for example, being of legal age).
* **Flag:** risk signal that forces a person to review the attempt.
* **Status:** outcome of the attempt: Verified, In review or Rejected.
* **Operator:** bank employee who reviews doubtful attempts.
* **FAQ knowledge base:** set of written questions and answers about the onboarding process.
* **RAG (retrieval-augmented generation):** technique that retrieves the relevant fragments of a knowledge base and gives them to the model so that it answers only with them.

### 2.3 Business entities

| Entity | Description | Key data | Relationships |
| :--- | :--- | :--- | :--- |
| Customer | Person identified by their DNI | DNI number (unique), full name, birth date, registration date | Has 1..N attempts |
| Verification attempt | One processed submission | email, extracted data (name, number, check digit, dates), score, status, reason, timestamp | Belongs to 1 customer; has 1..N checks and 0..N flags |
| Check | Result of one test on the reading | type, passed (yes/no), points earned | Belongs to 1 attempt |
| Flag | Detected risk signal | type (email mismatch, check digit mismatch, expired document, age or validity unverifiable) | Belongs to 1 attempt |
| FAQ entry | Frequent question with its answer | question, answer, topic | None (independent knowledge base) |

---

## 3 BUSINESS NEEDS

### 3.1 Business objectives

| ID | Objective | Benefit | Success metric |
| :--- | :--- | :--- | :--- |
| **ON-01** | Reduce manual review | The operator only reviews In review attempts, not all of them. | With the test set, 100% of valid, sharp images end Verified without human intervention. |
| **ON-02** | Speed up customer registration | The customer knows the result in seconds, not hours. | Time from submission to result: p95 ≤ 8 s (RNF-01). |
| **ON-03** | Detect risk signals | Suspicious cases reach the operator with an explained reason. | 100% of the test cases with email mismatch, check digit mismatch, expired document or under-age holder get the expected flag or status. |
| **ON-04** | Process traceability | Every attempt is recorded with its decision evidence. | 100% of processed attempts are recorded with score, checks, flags, status, reason and timestamp. |
| **ON-05** | Answer questions without the operator | The customer gets reliable answers about the process. | ≥ 90% of the test questions are answered citing the right entry; 100% of out-of-domain questions get "I don't have that information". |

### 3.2 Actors

| Actor | Description | Responsibilities |
| :--- | :--- | :--- |
| Customer | Person who wants to open an account at the digital bank | Enter their email, upload the DNI photo, see the result and ask the assistant |
| Operator | Bank employee | Browse the attempt history and review the detail of doubtful cases |
| AI/OCR service | External system | Extract the document fields; generate answers and semantic representations for the assistant |

### 3.3 Use cases

| ID | Use case | Primary actor | Main flow | Alternative and error flows | Objective |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **UC-01** | Verify identity | Customer | 1. Enters their email. 2. Attaches the DNI photo and sees the preview. 3. Submits. 4. The system validates the file and its sharpness. 5. Extracts the fields. 6. Computes the score, applies rules and flags, and assigns the status. 7. Records the attempt. 8. Shows status, score, breakdown and extracted data. | A1. Invalid email → the field is pointed out. A2. Unsupported format or file > 5 MB → rejected, nothing recorded. A3. Blurry image → rejected without calling the AI. A4. Not an identity document or number unreadable → rejected, nothing recorded. A5. AI service unavailable → retry message. A6. DNI already exists → attempt linked to the existing customer. A7. DNI exists with another email → flag and In review. A8. Under-age holder → Rejected. A9. Recording fails → controlled error. | ON-01, ON-02, ON-03, ON-04 |
| **UC-02** | Browse attempt history | Operator | 1. Opens the operator view. 2. Sees attempts from newest to oldest. 3. Filters by status or searches by DNI or email. 4. Selects an attempt. 5. Sees its detail: checks, flags, reason and other attempts of the same customer. | A1. No results → empty-list message. A2. Invalid filter → controlled message. A3. Query fails → controlled error. | ON-01, ON-03, ON-04 |
| **UC-03** | Ask frequent questions | Customer | 1. Opens the assistant. 2. Types a question. 3. The system retrieves the relevant entries. 4. Generates an answer using only them. 5. Shows the answer and the entries used as source. | A1. No relevant entry → "I don't have that information" and a contact suggestion. A2. Empty or too long question → rejected. A3. Attempt to change the assistant's role → answers within its domain. A4. AI service unavailable → retry message. | ON-05 |

---

## 4 CONSTRAINTS, ASSUMPTIONS AND DEPENDENCIES

### 4.1 Imposed constraints

| ID | Constraint | Imposed by / reason |
| :--- | :--- | :--- |
| **RES-01** | Frontend in Angular or React. | Challenge statement, §4 |
| **RES-02** | Backend in .NET (C#) or Python. | Challenge, §4 |
| **RES-03** | SQL Server or MySQL database, relational design. | Challenge, §4 and R3.5 |
| **RES-04** | Onboarding records are persisted through stored procedures. | Challenge, R3.6 |
| **RES-05** | AI/OCR service: Google Cloud / Gemini Flash, AWS Rekognition, Azure AI or a standard OCR library. | Challenge, §4 |
| **RES-06** | Public deployment on Railway (recommended), AWS or Azure. | Challenge, §4 and R3.7 |
| **RES-07** | REST API receiving the submission as `multipart/form-data`. | Challenge, R3.2 |
| **RES-08** | API documented with Swagger (OpenAPI). | Challenge, R3.12 |
| **RES-09** | Code, comments, commits, README and API docs in English. | Challenge, "English First" rule |
| **RES-10** | Public repository with a clear, progressive commit history, including frontend, backend and stored procedures. | Challenge, R3.11 and rule 3 |
| **RES-11** | No API key or connection string in the code: environment variables only. | Challenge, R3.3 and rule 2 |
| **RES-12** | `PROMPTS.md` with every prompt used with the AI service and with any coding assistant. | Challenge, R3.4 and acceptance terms |
| **RES-13** | The backend answers invalid input in a controlled way, never with a generic 500. | Challenge, rule 4 |
| **RES-14** | JPG or PNG images of 5 MB at most. | Reference prototype in the challenge |
| **RES-15** | Bonus: RAG FAQ assistant, containers (`Dockerfile` + `docker-compose.yml`) and at least two unit tests. | Challenge, bonus (+15); I decided to go for the maximum |
| **RES-16** | Deadlines: Day 2 (2026-11-29) sequence diagram and data model; Day 3 (2026-11-30) repository with the functional core; Day 5 (2026-12-02) final delivery. | Challenge, §7 (Day 0 = 2026-11-27) |
| **RES-17** | Personal data handled according to Peruvian Law No. 29733. | Peruvian regulation |

### 4.2 Assumptions
* **SUP-01:** The document is the front of a Peruvian DNI (blue or electronic) and shows the check digit. If a format does not show it, that check adds no points and the attempt goes to review (see PA-02).
* **SUP-02:** The demo and the tests use only sample or fictitious DNIs, never real third-party data. That is why the free tier of the AI service is acceptable for the PoC.
* **SUP-03:** Load is low: the committee and me, fewer than 10 concurrent users.
* **SUP-04:** Claude Code drafts the FAQ knowledge base (20–30 entries) from this SRS, the code and the UI texts, and I review it. I write the test questions myself, before reading the FAQ.
* **SUP-05:** The committee uses a modern browser (last two versions of Chrome, Firefox, Edge or Safari).

### 4.3 External dependencies
* **DEP-01:** AI/OCR service to extract the document fields.
* **DEP-02:** AI service to generate the assistant's answers and the semantic representations of the FAQ entries.
* **DEP-03:** Cloud platform for deployment and the managed database.
* **DEP-04:** Repository platform (GitHub) for code and continuous integration.

---

## 5 FUNCTIONAL REQUIREMENTS

> EARS syntax, one requirement per row. **Priority:** Must / Should / Could. **Risk:** High / Medium / Low.
> **Verification:** Test / Inspection / Analysis / Demonstration. **Origin:** UC or ON it comes from.
> The user-facing messages quoted here are shown in Spanish in the UI (PA-01).

### 5.1 ONB — Submission intake and validation

| ID | Requirement | Priority | Risk | Verification | Origin |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **RF-ONB-01** | The system SHALL let the customer enter an email address. | Must | Low | Test | UC-01 |
| **RF-ONB-02** | The system SHALL let the customer attach an image by dragging or selecting it. | Must | Low | Test | UC-01 |
| **RF-ONB-03** | WHEN the customer attaches an image, the system SHALL show its preview. | Must | Low | Test | UC-01 |
| **RF-ONB-04** | WHILE a submission is being processed, the system SHALL show a progress indicator. | Must | Low | Test | UC-01 |
| **RF-ONB-05** | WHILE a submission is being processed, the system SHALL prevent a second submission. | Should | Low | Test | UC-01 |
| **RF-ONB-06** | IF the customer attaches a file that is not JPG or PNG or exceeds 5 MB, THEN the UI SHALL warn before submitting. | Should | Low | Test | UC-01 A2 |
| **RF-ONB-07** | IF the email is not well formed, THEN the system SHALL reject the submission pointing out the field in error. | Must | Low | Test | UC-01 A1 |
| **RF-ONB-08** | IF the file content is not JPG or PNG, THEN the system SHALL reject the submission with the reason "unsupported format". | Must | Medium | Test | UC-01 A2 |
| **RF-ONB-09** | IF the file exceeds 5 MB, THEN the system SHALL reject the submission with the reason "file too large". | Must | Low | Test | UC-01 A2 |
| **RF-ONB-10** | IF the image sharpness is below the configured minimum, THEN the system SHALL reject the submission with the reason "blurry image" without calling the AI/OCR service. | Must | High | Test | UC-01 A3 |
| **RF-ONB-11** | IF a submission is rejected by validation, THEN the system SHALL NOT record any attempt. | Must | Low | Test | UC-01 A2–A4 |

### 5.2 EXT — Data extraction

| ID | Requirement | Priority | Risk | Verification | Origin |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **RF-EXT-01** | WHEN a submission passes validation, the system SHALL request the document fields from the AI/OCR service. | Must | High | Test | UC-01 |
| **RF-EXT-02** | The system SHALL extract the holder's full name. | Must | High | Test | UC-01 |
| **RF-EXT-03** | The system SHALL extract the DNI number. | Must | High | Test | UC-01 |
| **RF-EXT-04** | The system SHALL extract the check digit. | Must | Medium | Test | UC-01 |
| **RF-EXT-05** | The system SHALL extract the birth date. | Must | Medium | Test | UC-01, ON-03 |
| **RF-EXT-06** | The system SHALL extract the document expiry date. | Must | Medium | Test | UC-01, ON-03 |
| **RF-EXT-07** | The system SHALL determine whether the image contains a face. | Must | Medium | Test | UC-01 |
| **RF-EXT-08** | IF the service reports that the image is not an identity document, THEN the system SHALL reject the submission with the reason "document not recognized". | Must | Medium | Test | UC-01 A4 |
| **RF-EXT-09** | IF no 8-digit DNI number is obtained, THEN the system SHALL reject the submission with the reason "document number could not be read". | Must | Medium | Test | UC-01 A4 |
| **RF-EXT-10** | IF the AI/OCR service does not respond within 15 s, THEN the system SHALL report that the service is unavailable and invite the customer to retry. | Must | High | Test | UC-01 A5 |
| **RF-EXT-11** | IF the AI/OCR response does not match the expected format, THEN the system SHALL treat it as service unavailable. | Must | High | Test | UC-01 A5 |

### 5.3 VER — Attempt evaluation

| ID | Requirement | Priority | Risk | Verification | Origin |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **RF-VER-01** | The system SHALL compute the reading score as the sum of the points of the passed checks: consistent check digit (35), plausible name (30), face detected (20) and optimal sharpness (15). | Must | Medium | Test | ON-01 |
| **RF-VER-02** | The system SHALL pass the check digit check when the digit read matches the one computed from the DNI number. RENIEC does not publish the algorithm: I use the community weighted modulo 11 variant (weights 3, 2, 7, 6, 5, 4, 3, 2 and the table 6, 7, 8, 9, 0, 1, 1, 2, 3, 4, 5), which matched 3 out of 3 real DNIs I checked locally. A mismatch adds a flag that sends the attempt to review (RF-VER-09); it never rejects it on its own. | Must | Medium | Test | ON-01 |
| **RF-VER-03** | The system SHALL pass the name check when the name has at least two words made only of letters (including accents and ñ), apostrophes or hyphens. | Must | Low | Test | ON-01 |
| **RF-VER-04** | The system SHALL pass the face check when a face is detected with the text area to its right, in any of the four orientations of the image. | Must | Medium | Test | ON-01 |
| **RF-VER-05** | The system SHALL pass the sharpness check when sharpness reaches the configured optimal threshold. | Must | Low | Test | ON-01 |
| **RF-VER-06** | IF the holder is under 18 on the attempt date, THEN the system SHALL assign the status Rejected with the reason "under age". | Must | Medium | Test | UC-01 A8, ON-03 |
| **RF-VER-07** | IF the expiry date is earlier than the attempt date, THEN the system SHALL add the flag "expired document". | Must | Low | Test | ON-03 |
| **RF-VER-08** | IF the DNI already has attempts with a different email, THEN the system SHALL add the flag "email mismatch". | Must | Medium | Test | UC-01 A7, ON-03 |
| **RF-VER-09** | IF the check digit read does not match the computed one, THEN the system SHALL add the flag "check digit mismatch". | Must | Low | Test | ON-03 |
| **RF-VER-10** | IF the birth date is not obtained, THEN the system SHALL add the flag "age unverifiable". | Must | Low | Test | ON-03 |
| **RF-VER-11** | IF the expiry date is not obtained, THEN the system SHALL add the flag "validity unverifiable". | Must | Low | Test | ON-03 |
| **RF-VER-12** | WHEN the score is below the rejection threshold (60 by default), the system SHALL assign the status Rejected. | Must | Medium | Test | ON-01 |
| **RF-VER-13** | WHEN the score reaches the rejection threshold without reaching the verification threshold (85 by default), the system SHALL assign the status In review. | Must | Medium | Test | ON-01 |
| **RF-VER-14** | WHEN the attempt has at least one flag and is not Rejected, the system SHALL assign the status In review. | Must | Medium | Test | ON-03 |
| **RF-VER-15** | WHEN the score reaches the verification threshold with no flags, the system SHALL assign the status Verified. | Must | Medium | Test | ON-01 |
| **RF-VER-16** | The system SHALL apply statuses with this precedence: rejecting business rule > low score > flags > verified. | Must | Medium | Test | ON-01, ON-03 |
| **RF-VER-17** | The system SHALL record the reason for the assigned status. | Must | Low | Test | ON-04 |
| **RF-VER-18** | The system SHALL read the rejection, verification and sharpness thresholds from configuration, without code changes. | Should | Low | Inspection | ON-01 |

### 5.4 REG — Recording and response to the customer

| ID | Requirement | Priority | Risk | Verification | Origin |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **RF-REG-01** | WHEN an attempt is evaluated, the system SHALL record it with email, extracted data, score, checks, flags, status, reason and timestamp. | Must | Medium | Test | ON-04 |
| **RF-REG-02** | WHEN the DNI does not exist, the system SHALL create the customer. | Must | Low | Test | UC-01 |
| **RF-REG-03** | WHEN the DNI already exists, the system SHALL link the attempt to the existing customer. | Must | Low | Test | UC-01 A6 |
| **RF-REG-04** | The system SHALL record customer, attempt, checks and flags as a single atomic operation. | Must | Medium | Test | ON-04 |
| **RF-REG-05** | The system SHALL record the attempt through a stored procedure. | Must | Medium | Inspection | RES-04 |
| **RF-REG-06** | The system SHALL NOT store the document image. | Must | Low | Inspection | RES-17 |
| **RF-REG-07** | WHEN the attempt is recorded, the system SHALL show the customer the status, score, check breakdown, flags, extracted data and timestamp. | Must | Low | Test | UC-01 |
| **RF-REG-08** | IF recording fails, THEN the system SHALL report a controlled error without technical details. | Must | Medium | Test | UC-01 A9 |

### 5.5 OPE — Operator history

| ID | Requirement | Priority | Risk | Verification | Origin |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **RF-OPE-01** | The system SHALL show the operator the attempts ordered from newest to oldest. | Must | Low | Test | UC-02 |
| **RF-OPE-02** | The system SHALL show for each attempt: timestamp, email, name, DNI, score, status and a flag indicator. | Must | Low | Test | UC-02 |
| **RF-OPE-03** | The system SHALL paginate the list in pages of 20 attempts. | Should | Low | Test | UC-02 |
| **RF-OPE-04** | The system SHALL allow filtering attempts by status. | Must | Low | Test | UC-02 |
| **RF-OPE-05** | The system SHALL allow searching attempts by DNI or email. | Should | Low | Test | UC-02 |
| **RF-OPE-06** | WHEN the operator selects an attempt, the system SHALL show its checks, flags and reason. | Must | Low | Test | UC-02 |
| **RF-OPE-07** | WHEN the operator views an attempt's detail, the system SHALL list the other attempts of the same customer. | Could | Low | Test | UC-02, ON-03 |
| **RF-OPE-08** | The system SHALL query the history through a stored procedure. | Should | Low | Inspection | RES-04 |
| **RF-OPE-09** | IF the query returns no attempts, THEN the system SHALL show an empty-list message. | Must | Low | Test | UC-02 A1 |
| **RF-OPE-10** | IF a filter, search or page parameter is invalid, THEN the system SHALL reject the query with a controlled message. | Must | Low | Test | UC-02 A2 |

### 5.6 FAQ — Frequent questions assistant

| ID | Requirement | Priority | Risk | Verification | Origin |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **RF-FAQ-01** | The system SHALL offer the assistant from the customer view. | Must | Low | Demonstration | UC-03 |
| **RF-FAQ-02** | The system SHALL keep a knowledge base of at least 20 FAQ entries about the onboarding process. | Must | Low | Inspection | UC-03 |
| **RF-FAQ-03** | WHEN the customer sends a question, the system SHALL retrieve the most relevant FAQ entries by meaning. | Must | High | Test | UC-03 |
| **RF-FAQ-04** | The system SHALL generate the answer using only the retrieved entries. | Must | High | Analysis | UC-03, ON-05 |
| **RF-FAQ-05** | The system SHALL show the entries used as the source of the answer. | Should | Low | Test | ON-05 |
| **RF-FAQ-06** | IF no entry reaches the relevance threshold, THEN the system SHALL answer that it does not have that information and suggest contacting the bank. | Must | Medium | Test | UC-03 A1 |
| **RF-FAQ-07** | IF the question is empty or exceeds 500 characters, THEN the system SHALL reject it with a controlled message. | Must | Low | Test | UC-03 A2 |
| **RF-FAQ-08** | IF the question tries to change the assistant's instructions or role, THEN the system SHALL answer within the onboarding domain. | Should | Medium | Test | UC-03 A3 |
| **RF-FAQ-09** | IF the AI service does not respond within 15 s, THEN the system SHALL report that the assistant is unavailable. | Must | Medium | Test | UC-03 A4 |
| **RF-FAQ-10** | The system SHALL NOT include customer or attempt data in the assistant's context. | Must | Medium | Inspection | RES-17 |

---

## 6 NON-FUNCTIONAL REQUIREMENTS

| ID | Category (ISO 25010) | Requirement | Metric / threshold | Verification |
| :--- | :--- | :--- | :--- | :--- |
| **RNF-01** | Performance efficiency | Time from submission to result (AI/OCR included) | p95 ≤ 8 s with 20 submissions of images ≤ 5 MB on the deployment | Light load test |
| **RNF-02** | Performance efficiency | Validation rejection (format, size or sharpness) | p95 ≤ 1.5 s | Test |
| **RNF-03** | Performance efficiency | History query | p95 ≤ 500 ms with 1,000 recorded attempts | Test |
| **RNF-04** | Performance efficiency | Assistant answer | p95 ≤ 6 s | Test |
| **RNF-05** | Compatibility | Documented API contract | 100% of endpoints in the OpenAPI docs, with error responses and examples | Inspection |
| **RNF-06** | Interaction capability | Responsive UI | No horizontal scroll between 360 px and 1440 px wide | Manual test at 3 widths |
| **RNF-07** | Interaction capability | WCAG 2.2 AA accessibility | Score ≥ 90 in an automated accessibility audit of both views; whole flow usable with the keyboard | Test |
| **RNF-08** | Interaction capability | Understandable error messages | 100% of the rejections in section 5 shown in user language, without technical codes | Test |
| **RNF-09** | Reliability | Controlled errors | 0 generic 500 responses for the set of invalid inputs and simulated AI failures | Test |
| **RNF-10** | Reliability | Demo availability | The public URL answers the health check from Day 5 until the defense | Daily manual check |
| **RNF-11** | Security | Secrets out of the repository | 0 findings in the secret scan of the full history | CI test |
| **RNF-12** | Security | File validated by content | Type decided by the file signature, not by extension or declared header | Test |
| **RNF-13** | Security | No internal information leaks | No error response exposes stack traces, paths or SQL | Test |
| **RNF-14** | Security | Restricted origin | The API only accepts browser requests from the deployed frontend origin | Test |
| **RNF-15** | Security | AI usage limit | At most 10 submissions and 20 questions per minute per IP; the excess gets a controlled response | Test |
| **RNF-16** | Security | Privacy in technical logs | Logs contain no images and show the DNI masked (last 3 digits only) | Inspection |
| **RNF-17** | Security | Encrypted transport | 100% of public traffic over HTTPS | Inspection |
| **RNF-18** | Maintainability | Business logic separated from the HTTP layer | No controller contains business rules or data access | Inspection (code review) |
| **RNF-19** | Maintainability | Backend test coverage | ≥ 90% branch coverage | CI test |
| **RNF-20** | Maintainability | Quality of the core tests | Mutation score ≥ 80% in the evaluation rules module | Test |
| **RNF-21** | Maintainability | Frontend tests | ≥ 3 tests of the loading, error and result states | CI test |
| **RNF-22** | Flexibility | Replaceable AI/OCR provider | Switching provider does not change the evaluation rules or the use case orchestration | Analysis |
| **RNF-23** | Flexibility | Reproducible local run | The whole system starts with a single command following the README in ≤ 10 min on a clean machine | Test |
| **RNF-24** | Flexibility | Configuration per environment | Credentials, thresholds and allowed origins are read from environment variables | Inspection |

**Category review**

| Category | Covered? | RNF or reason for N/A |
| :--- | :--- | :--- |
| Functional suitability | Yes | Covered by section 5 and the ON-01 to ON-05 metrics |
| Performance efficiency | Yes | RNF-01 to RNF-04 |
| Compatibility (API contracts, integrations) | Yes | RNF-05 |
| Interaction capability (usability, WCAG 2.2 AA) | Yes | RNF-06 to RNF-08 |
| Reliability (availability, recovery) | Yes | RNF-09, RNF-10. No disaster recovery requirements: it is a PoC with sample data. |
| Security (authentication, authorisation, encryption, audit) | Partial | RNF-11 to RNF-17. Authentication and authorisation out of scope (1.3); audit covered by recording every attempt (RF-REG-01). |
| Maintainability (modularity, testability) | Yes | RNF-18 to RNF-21 |
| Flexibility (deployment, scalability) | Yes | RNF-22 to RNF-24. No scalability requirements (SUP-03). |
| Safety | N/A | The system controls no physical devices and cannot harm people. |

---

## 7 OPEN QUESTIONS AND WAITING ROOM

### 7.1 Open questions

| ID | Question | Affects | Status |
| :--- | :--- | :--- | :--- |
| **PA-01** | UI language: Spanish (Peruvian customers, like the mockup) or English (the committee)? | RF-ONB, RF-OPE, RF-FAQ, FAQ base | **Resolved (2026-11-28):** UI and FAQ base in Spanish, because the users are Peruvian customers and the mockup is in Spanish. Code, API, README, Swagger and these documents in English (RES-09). |
| **PA-02** | Do both DNI formats (blue and electronic) show the check digit on the front? To be checked with sample documents. | SUP-01, RF-VER-02 | **Answered (2026-11-28):** yes. Both electronic versions (DNIe 2.0 and 3.0) show it after the hyphen, next to "CUI", and Gemini reads it (spike T-04). The blue DNI shows it in the same place, top right, as `DNI XXXXXXXX - d`. I confirmed the layout myself; no image of a real card is stored. |
| **PA-03** | What is the exact retention period for KYC evidence under SBS regulation (Res. 2660-2015)? For the defense only. | 1.3 | Open |
| **PA-04** | Are these documents translated into English when copied to the repository? | RES-09 | **Resolved (2026-11-28):** yes, everything in the repository is in English. |

### 7.2 Waiting room
* The operator approves or rejects In review attempts, with authentication and an audit log.
* Selfie with biometric comparison and liveness.
* Reading the DNIe chip via NFC from a mobile app.
* Validation against RENIEC.
* Storing the encrypted image with an SBS retention policy.
* Back of the DNI, foreign ID card and passport.
* Operator metrics dashboard (automatic verification rate, frequent reasons).
* Email verification with OTP.

---

## 8 QUALITY GATE (before approval)

| Criterion | Met |
| :--- | :---: |
| Every requirement is **necessary** (originates in a UC or ON). | ✅ |
| Every requirement is **singular** (one action, no "and"). | ✅ |
| None is **ambiguous** ("if possible", "fast", "easy", "etc."). | ✅ |
| None contains **TBD**; doubts are in 7.1. | ✅ |
| Every requirement has a **verification method**. | ✅ |
| Every module has at least one **error** requirement (`IF … THEN`). | ✅ |
| Every RNF has a **metric** and the 9 ISO 25010 categories are reviewed. | ✅ |
| No **technologies** outside 4.1. | ✅ |
| 1.3 *Out of scope* is filled in. | ✅ |
| The introduction (1) was reviewed **last**, against the written requirements. | ✅ |
