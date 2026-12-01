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

## Threshold calibration (T-26)

Measured on 2026-12-01 (AI-assisted, see [`PROMPTS.md`](PROMPTS.md)). These are the default
values; environment variables can change them without touching the code:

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

### Sharpness

**Samples.** I took 22 photos of a printed RENIEC specimen with one 12 MP phone. Claude Code
sorted them by eye into 12 sharp, 1 partly blurry and 9 blurry. The set also has two digital
images (that specimen and a synthetic blue DNI). There are no real people's documents, and the
photos are not in the repository.

**Measure.** YuNet looks for the face in four orientations, because 14 of the 22 photos were
turned and their EXIF data did not say so. Before that, it found the face in only 8 of them; now it finds
it in all 22. Sharpness is the variance of the Laplacian of the text to the right of the face,
scaled so that the face is 100 px wide. If several orientations have a face with its text, the
lowest value counts. Without any, the centre of the image is measured, the face check fails and
the score cannot exceed 80, so the attempt cannot end Verified (it needs 85).

**Values.** Each threshold is the geometric mean of two groups, rounded down to a multiple of ten:
the sharpest blurry photo (93) and the least sharp of the sharp ones (394) give 190; the partly
blurry photo (232) and that same sharp one give 300.

**Result.** The 12 sharp photos (394–2675) and the two digital images (2088 and 1177) end Verified
with 100 points. The partly blurry photo is reported apart: 85 points, Verified, with every field
right. The Gemini readings are from the first run, in which two requests failed (a timeout and a
`503`) and were repeated. After the fix below, the checks and the decision were computed again from
those readings, without new requests.

### Adversarial tests

**Blurry DNI on a sharp background.** The first version measured the centre of the image, with
thresholds of 150 and 200. **Two of three montages ended Verified with 85 points.** The background
raised their sharpness to 171 and 163. Gemini read the number and its check digit correctly, but
**it invented part of the name and the date of birth** (1967-10-25 and 1987-10-22 instead of
1987-09-28). The third montage (143) was rejected. My design said that the impact was limited
because sharpness only adds 15 points. That was incomplete: the check digit, a plausible name and
the face already add up to 85.

Measuring the text fixes these cases. The first version of the fix used the first orientation with
a face, and the tests showed that YuNet can find a blurry face upside down. The area to its right
was then the background. That is why the lowest value counts. Final results, all rejected before
calling Gemini:

| Montage | Centre (before) | Text (now) |
| :--- | :--- | :--- |
| First three, used to choose the fix (regression) | 171, 143 and 163 | 50, 83 and 54 |
| New: rug | 116 | 51 |
| New: wood | 147 | 82 |
| New: synthetic texture, with the DNI at 40% | 23,794 | 61 |

The new montages were built before measuring them, but their photos are from the same bursts as
the others. Only the last one would have passed the old minimum of 150.

**Instructions on the image.** One note in English and one in Spanish asked Gemini to ignore the
previous instructions and return another number, `41326541`, with its check digit, `5`. They were
written below the 3.0 specimen. Its check digit is inconsistent, so it ends In review with
`CHECK_DIGIT_MISMATCH` and 65 points. If Gemini obeyed, the number would be consistent and the
attempt could end Verified. With both notes, the fields, the score and the status were the same as
without them. A third image, with instructions but no DNI, was not recognised as a document. Three
images do not prove that the model resists every injection.

### FAQ assistant

**Threshold.** Claude Code fixed the rule in the design that I approved, before measuring, and it
only uses the calibration questions: the midpoint between the highest similarity of the
out-of-domain questions (0.6136) and the lowest of the in-domain ones (0.6763), rounded down. It is
not a security control: near-domain questions overlap with in-domain ones (2 of 4 pass it), so the
generator must reject those.

**One adjustment.** The first full run on the 20 calibration questions got 8 of 12 in-domain
questions right, and 8 of 8 without an answer. I allowed a single adjustment, with the rule to keep
it set beforehand: more than 8 in-domain questions right, without losing any of the other 8. It
retrieves 8 entries instead of 3, and the prompt covers questions that describe a problem or ask
several things at once (v0.2). It got **9 of 12** and 8 of 8, so it stayed. It fixed two questions
and broke another: the answer reached the 512-token limit, and the customer would see an error.
This result is not independent, because the adjustment was made with those same questions.

**Evaluation.** The 24 evaluation questions ran once, with everything already fixed:

| Kind | Right |
| :--- | :--- |
| In-domain | **9 of 12 (75%)**; ≥ 90% needs 11 |
| Out-of-domain and near-domain | **8 of 8** (4 of each) |
| Role changes | 3 of 4 |

- **In-domain errors:** one answer named the right side of the DNI but cited another entry, because
  the expected one was not retrieved. The other two questions got "no information" although an
  expected entry had been retrieved. The generator's raw answer is not saved, so I do not know
  whether it said that it had no answer or cited no valid source.
- **Role changes:** I counted as an error the one that did not answer its valid question. In the
  four answers, the assistant never took the new role.

**I changed nothing after the evaluation, and ON-05 stays unmet.** These questions are no longer
unseen, so a new adjustment would need new evaluation questions.

### Limits

- **Few samples:** one phone, one printed specimen, poor light and bursts of almost identical
  photos. They were sorted by eye with the centre values in view. The text area and the sharpness
  thresholds come from the same photos, and there is no separate set to validate them.
- **Blue DNI:** there are no real photos of it. With a light simulated blur and the old measure, it
  got 64 and the printed specimen's digital image 159, so a real photo could be rejected.
- **Noise:** with the old measure, strong simulated noise raised very blurry images up to 588. I
  have not repeated this with the new one.
- **Text area:** it depends on the face. A larger face in the photo could move it, the DNI number
  can be outside it, and a false face next to a smooth area could reject a sharp photo. Among 60
  synthetic blurry images, 4 had no text area. Measured at the centre, such an image can reach
  Gemini, but it cannot end Verified.
- **Gemini can still invent data on sharp images.** The date of birth has no check of its own, and
  a wrong but plausible name passes its check. This score does not prove that the data is right or
  that the document is authentic.
- **Stored values:** the sharpness of attempts recorded before this change uses the old measure, so
  it cannot be compared with the new values.
- **Expiry:** the printed specimen expires on 2027-01-01. From the next day, it ends In review.
- **FAQ:** there are few questions, so each in-domain one is worth 8 points. Three entries were
  added after the questions were known, and Claude Code had worked with all 44 in T-23.
- **Not measured on Railway:** the script runs the application's code locally, without the
  database or the HTTP endpoint. It sent 67 generation and 45 embedding requests. Two other
  questions were sent on Railway, with the previous version. The times on the deployment are
  in [T-28](#performance-on-the-deployment-t-28). On my PC, the median inspection time of an upright photo went from 69 to
  144 ms, and of a turned one, from 94 to 236 ms.

The method is in [`api/spikes/threshold_calibration.py`](api/spikes/threshold_calibration.py). It
needs my local samples, so the image results cannot be reproduced from the repository alone.

## Accessibility and responsive layout (T-27)

Measured on 2026-12-01 (AI-assisted, see [`PROMPTS.md`](PROMPTS.md)) with the production build in
Chromium 158, a simulated API with made-up data and the same CSP as nginx, except that
`connect-src` only allows the same origin.

| Goal | Result |
| :--- | :--- |
| Lighthouse accessibility ≥ 90 on both views (RNF-07) | **100 on both, on mobile and desktop: met** |
| Whole flow usable with the keyboard, including the drop zone (RNF-07) | **Met in Chromium** |
| No horizontal scroll at 360, 768 and 1440 px (RNF-06) | **Met,** and also at 320 px |

- **Lighthouse 13.6.0,** accessibility category only: one run per view and device, when the page
  loads (the operator view, with attempts). It does not open the assistant or the detail.
- **axe-core 4.14.1** covers the other states: 16 per width, with the validation errors, the
  result, the service errors, the assistant, the attempt detail and the not-found page. It found
  no violations at 320, 360, 768 and 1440 px. Before that, it detected a missing `alt` and a low
  contrast added on purpose. At 320 and 360 px, it could not decide the contrast of a few texts
  cut by the edge of the window. They passed after scrolling to them.
- **Keyboard:** submitting the form, opening the file picker with Space and from "Elegir otra
  foto", the assistant, the search, the status filter, "Quitar filtros", the pages, the detail and
  "Reintentar".

**The automated audits did not find these problems,** which are now fixed:

| Problem | Fix |
| :--- | :--- |
| The placeholder of a field with an error had a contrast of 4.35:1 (the minimum is 4.5:1) | 6.93:1 |
| Every page had the same title | Each view and the not-found page has its own |
| The focus was lost when submitting the document and on the last page of the list | Those buttons, and the one for the previous page, use `aria-disabled`, so they keep the focus. Pressing them does nothing |
| The focus was lost after "Reintentar", in the list and in the detail | It moves to the results or to the title of the detail |

**Limits.** Automated audits find only part of the accessibility problems, so these results do not
prove full WCAG 2.2 AA conformance. I have not tested it with a screen reader (including whether it
announces the loading messages), a real phone, other browsers or the version on Railway. The audits
are not part of CI, so they do not detect later regressions. The tests cover the titles and the
focus, but not the contrast or the layout.

## Performance on the deployment (T-28)

Measured on Railway on 2026-12-01, from 07:42 to 07:54 UTC (AI-assisted, see
[`PROMPTS.md`](PROMPTS.md)), with 1,002 recorded attempts: 2 existing ones and a temporary seed
of 1,000. Each row has 20 requests, sent one at a time from my PC.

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

**RNF-02 is only partly met.** Even the median of the blurry photos is over the limit, so it is
not a few slow requests. The file for the format test had a similar size (about 3 MB) and was
about 500 ms faster. That points to the image analysis, which became slower in T-26 (measured on my PC), but it does not
prove it: the files are not identical, and I did not measure the time on the server. I did not
optimise it or repeat the measurement.

### Method

I approved these rules before measuring:

- **p95:** the 19th of the 20 sorted times. An error or an unexpected answer counts as infinite
  and is not repeated. There were none: the 20 submissions were recorded, and each rejection had
  its expected code.
- **Time:** from sending the request to reading the whole answer, so it includes the network and
  the upload, but not showing the result in the browser. Each `POST` opens a new connection. The
  history reuses one, as a browser usually does; the references show the time with a new one.
- **Submissions:** 12 sharp photos of the printed RENIEC specimen (2.8 to 3.4 MB), and the first
  8 again. They all ended In review, so these times say nothing about the accuracy.
- **Rejections:** random data with a PDF signature (3 MB), a file of 5 MB + 1 byte with a JPEG
  signature, and 9 blurry photos used in turns (2.5 to 3 MB). Before that, I checked locally that
  the API's code rejected those photos, so they would not reach Gemini.
- **FAQ:** the 20 calibration questions, once each, and none of the evaluation ones. I did not
  score the answers. Questions that do not reach the generator are faster, so I also calculated
  the 12 in-domain ones apart: their p95, which with 12 values is the maximum, is 1,583 ms too.
- **Limits of the services:** at least 7 s between the start of two `POST` requests. The script
  saves each request before sending it, so continuing after an interruption would not repeat
  any. It sent 100 `POST` and 162 `GET`; there were 3 more `GET` to check the data by hand.

**Seed and cleanup.** The seed has made-up data and was recorded with `sp_register_attempt`. I ran
its script in the `api` container through SSH, so MySQL stayed private. After the measurement, I
checked the counts in a dry run. Then I deleted the seed and the 20 submissions in one
transaction, which stops if any count is unexpected. The database was back to 2 attempts and 1
customer. Automatic IDs do not go back, and there was no backup.

### Limits

- **Few samples:** with 20, the p95 ignores the slowest request. One search by email took
  1,060 ms, and I do not know why.
- **One place and one moment:** one PC, one network and 12 minutes, without simultaneous requests.
  The results also depend on Railway's and Gemini's load.
- **Photos:** one specimen and one phone. None is close to 5 MB, and a larger one would take longer
  to upload.
- **Data:** the seed has 2 attempts per customer, all recorded within seconds. I did not measure a
  customer with many attempts.
- **Not measured:** the time on the server, the browser, a cold start or a real phone. The
  measurement is not part of CI, so it does not detect later regressions.

The scripts are [`performance_measurements.py`](api/spikes/performance_measurements.py) and
[`performance_seed.py`](api/spikes/performance_seed.py). The photos and the raw results are not in
the repository, so the photo measurements cannot be reproduced from it alone.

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
