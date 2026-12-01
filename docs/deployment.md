# Deployment on Railway

Runbook for the public deployment (T-09, ADR-05). Railway runs three services in one project, all
on the project's private network:

| Service | Source | Public | Health check |
| :--- | :--- | :--- | :--- |
| `MySQL` | Railway MySQL template (managed, with a volume) | No | — |
| `api` | `api/Dockerfile` | `https://<api-domain>` | `GET /health` (200 only when MySQL answers) |
| `web` | `web/Dockerfile` | `https://<web-domain>` | `GET /` |

Railway's config-as-code files (`railway.json`) are deprecated and new services can no longer use
them, so I configure the services in the dashboard and record every setting here. The build itself
is in code: both services are built from their Dockerfiles.

## 1. Project and database

1. Create a project and add **MySQL** from the template. Keep the service name `MySQL`, because
   the variables below reference it.
2. Do **not** enable public access on MySQL: only `api` reaches it, through the private network.

## 2. `api` service

Add a service from this GitHub repository and set:

| Setting | Value | Why |
| :--- | :--- | :--- |
| Root directory | `/api` | Monorepo: Railway only pulls this folder and finds `api/Dockerfile` |
| Branch | `main` (`develop` until the 1.0.0 release) | GitFlow |
| Wait for CI | On | A commit deploys only after the GitHub Actions checks pass |
| Watch paths | `/api/**` | Changes in `web/` or `docs/` do not redeploy the API |
| Pre-deploy command | `alembic upgrade head` | Migrations run once per deploy, inside the private network, before the new version goes live |
| Healthcheck path | `/health` | The new deployment only goes live after a 200 |
| Restart policy | On failure | |
| Networking | Generate a public domain | Railway terminates HTTPS and injects `PORT`; the container listens on it |

Variables (`MySQL.*` are reference variables; nothing secret is typed by hand):

```env
PORT=8000
MYSQL_HOST=${{MySQL.MYSQLHOST}}
MYSQL_PORT=${{MySQL.MYSQLPORT}}
MYSQL_DATABASE=${{MySQL.MYSQLDATABASE}}
MYSQL_USER=${{MySQL.MYSQLUSER}}
MYSQL_PASSWORD=${{MySQL.MYSQLPASSWORD}}
ALLOWED_ORIGINS=https://${{web.RAILWAY_PUBLIC_DOMAIN}}
```

`PORT` is fixed so the public domain always targets the port the container listens on.
`GEMINI_API_KEY` (a secret) must be set on the `api` service: the API does not start without it. `GEMINI_MODEL` (default `gemini-3.5-flash-lite`, also used by the FAQ assistant), `OCR_PROVIDER` (default `gemini`), `GEMINI_EMBEDDING_MODEL` (default `gemini-embedding-001`), `FAQ_MIN_SIMILARITY` (default `0.64`), `SHARPNESS_MIN` (default `190`) and `SHARPNESS_OPTIMAL` (default `300`) are optional. A variable set on the service takes priority over its default. If one of these three thresholds is set with a value from before T-26, update or remove it: the old sharpness values do not work with the new measure.

Each start sends the FAQ entries to Gemini, for up to 15 s. If that fails, the API starts anyway and logs `FAQ assistant not ready`. `/health` does not check the assistant, so look for that line after a deployment.

## 3. `web` service

| Setting | Value |
| :--- | :--- |
| Root directory | `/web` |
| Branch | `main` (`develop` until the 1.0.0 release) |
| Wait for CI | On |
| Watch paths | `/web/**` |
| Healthcheck path | `/` |
| Restart policy | On failure |
| Networking | Generate a public domain |

```env
PORT=8080
VITE_API_BASE_URL=https://${{api.RAILWAY_PUBLIC_DOMAIN}}
API_ORIGIN=https://${{api.RAILWAY_PUBLIC_DOMAIN}}
```

`VITE_API_BASE_URL` is a Docker build argument (declared with `ARG` in `web/Dockerfile`), so it is
baked into the bundle. `API_ORIGIN` is read at container start for the CSP `connect-src`. Both
must point to the same API.

Generate both public domains **before** setting these variables, so the references resolve.

## Notes from the first setup

- Connecting the repository creates a service at the repository root and deploys it at once. With
  no `Dockerfile` at the root, that first build fails ("Railpack failed to prepare the build").
  Setting the root directory fixes it; Railway then detects the service's `Dockerfile`.
- If the branch setting shows "Auto deploy unavailable / Could not load branches", the Railway
  GitHub app cannot read the repository: retry, or grant it access in GitHub (Settings →
  Applications → Railway → Configure). "Wait for CI" only appears once auto deploy works.
- Leave Serverless off (cold starts during the demo) and Outbound IPv6 off (not needed).

## 4. Checks after each deploy

```bash
curl -i https://<api-domain>/health                    # 200 {"status":"ok","database":"up"}
curl -sI https://<web-domain>/ | grep -i content-security-policy
curl -si -H "Origin: https://<web-domain>" https://<api-domain>/health | grep -i access-control-allow-origin
```

In the browser, the web shows "Servicio disponible" with no console errors.

The response times on this deployment, with their method and limits, are in the
[measurements](measurements.md#performance-on-the-deployment-t-28) (T-28).

### Temporary seed for the measurements

[`performance_seed.py`](../api/spikes/performance_seed.py) runs in the `api` container, which
reaches the private database, so MySQL does not need public access. It arrives through the
standard input, because the image has no `spikes/` folder. It needs the Railway CLI linked to this
project, and an SSH key registered in Railway. From the repository root:

```bash
railway ssh -s api -- /app/.venv/bin/python - check < api/spikes/performance_seed.py
```

If the key is not one of SSH's default ones, add `-i <private-key>` before `--`. Replace `check`,
which only counts, with one of these:

| Command | Effect |
| :--- | :--- |
| `seed` | Records 1,000 made-up attempts. It stops if there is any marked data |
| `clean --load N` | Dry run: deletes in a transaction, shows the counts and undoes everything |
| `clean --load N --confirm` | **Permanent.** Deletes the seed and the `N` submissions that the measurement recorded. It stops if any count is unexpected |

Run `check` before and after, and review the dry run before adding `--confirm`. If a command is
interrupted, run `check` before anything else. Until the cleanup, the operator view shows the
made-up attempts, and the test email can raise `EMAIL_MISMATCH` in later submissions of the same
DNI.

## 5. Known limits of this PoC deployment

- **Database user:** the app connects with the template's user. In production I would split a
  migration user (DDL, routines) from a runtime user (`EXECUTE` and `SELECT` only).
- **Health checks run only at deploy time.** Railway does not monitor `/health` afterwards; the
  container restarts on crash (restart policy), not on a degraded database.
- **Credits (risk R-05):** the Trial plan is a one-time $5 credit valid for 30 days, with no
  sleeping. I check the usage page daily until the presentation; if the credit would run out, I
  move to the Hobby plan ($5/month).
- **Data:** only sample DNIs are processed (SUP-02). The DNI image is never stored.
