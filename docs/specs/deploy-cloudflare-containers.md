# Spec: deploy on Cloudflare Containers

- Decision: [ADR 0014](../adr/0014-deploy-on-cloudflare-containers.md)
- Status: in progress

## Goal

The app (`reimbursebuddy.my.id`) and the demo (`demo.reimbursebuddy.my.id`) run on Cloudflare Containers with the
same behaviour as on the VPS today, and nothing is lost when a container sleeps, restarts or is redeployed, apart
from agent runs that are in progress at that moment.

## Out of scope

- Changes to application features, the "Coba demo" link or the demo banner (ADR 0013).
- More than one instance per host, R2, Hyperdrive, WAF or Access rules.
- Removing the VPS files (`deploy/setup.sh`, systemd units, Caddyfile). That happens after the VPS is retired.

## Work items

### 1. Spend ledger in Postgres outside production (code)

- `web/reimburse_web/spend.py`, `ledger()`: choose `PostgresSpendLedger` when `REIMBURSE_AUDIT_DATABASE_URL` is set,
  whatever `APP_ENV` is. JSONL only without a DSN.
- Check that the demo Neon branch has the spend-ledger table (same migration as production). If not, apply it
  there as part of the deploy steps.
- Tests: a test with a DSN and no `APP_ENV=prod` gets the Postgres ledger; a test without a DSN gets JSONL.
  Existing spend tests still pass.

### 2. Container image

- `Dockerfile` and `.dockerignore` at the repo root:
  - base `python:3.11-slim` (or `ghcr.io/astral-sh/uv` with Python 3.11), `--platform=linux/amd64`;
  - `uv sync --frozen --group rapidocr` (root) and `uv --directory agent sync --frozen --extra postgres`;
  - a build step that loads the RapidOCR models once, so they are baked into the image (no fastembed: the agent
    keeps BM25-only search, as on the VPS);
  - non-root user; writable directories only under `/tmp/reimburse/`;
  - `ENV REIMBURSE_PLAN_STORE=/tmp/reimburse/plans REIMBURSE_WEB_UPLOADS=/tmp/reimburse/uploads
    REIMBURSE_AGENT_LOG_DIR=/tmp/reimburse/agent-runs UV_NO_SYNC=1`;
  - `CMD uv run --frozen --group rapidocr uvicorn --app-dir web reimburse_web.app:app --host 0.0.0.0 --port 8080`,
    with SIGTERM handled by uvicorn.
- `.dockerignore` leaves out `.git`, `.venv`, `uploads/`, `recordings/`, `.claude/`, `.commandcode/`, env files.
- Image size goal: under 4 GB (well under the 8 GB disk of `standard-1`).

### 3. Worker and container classes

- `deploy/cloudflare/` with `wrangler.jsonc`, `package.json` (`@cloudflare/containers`), `src/index.ts`.
- Two classes, `AppContainer` and `DemoContainer`, both from the same image, `defaultPort = 8080`,
  `sleepAfter = "45m"`, `max_instances: 1`, `instance_type: "standard-1"` (since ADR 0020: `basic`, 1/4 vCPU, 1 GiB, 4 GB).
- Each class passes its environment to the container: the non-secret values from `vars` and the secrets from Worker
  secrets. The two classes take their values from separate prefixed names (for example `APP_…` and `DEMO_…`), so
  the demo never receives a production secret.
- The Worker's `fetch` picks the class by `Host` (`reimbursebuddy.my.id` → app, `demo.reimbursebuddy.my.id` →
  demo, anything else → 404), gets the instance named `main`, waits for port 8080 and forwards the request.
- Routes: both hostnames as custom domains of the Worker.

### 4. Deploy workflow

- `.github/workflows/deploy-cloudflare.yml`, `workflow_dispatch` only, runs on `ubuntu-latest` (has Docker):
  checkout, set up Node, `npm ci` in `deploy/cloudflare`, `npx wrangler deploy`.
- Repository secrets: `CLOUDFLARE_API_TOKEN` (scoped to this account's Workers, Containers and the zone),
  `CLOUDFLARE_ACCOUNT_ID`. The app's own secrets are set once with `wrangler secret put`, not in GitHub.

### 5. Documentation

- `docs/deploy.md`: a new "Cloudflare Containers" section: Workers Paid plan, moving the DNS of
  `reimbursebuddy.my.id` to Cloudflare, setting the secrets (list of names per instance), running the workflow,
  checks after deploy, cutover and rollback to the VPS.
- `deploy/cloudflare/README.md`: short pointer to that section.

## Tests and checks

- `uv run pytest` and the agent tests pass in CI (item 1).
- The image builds in the workflow and starts locally under Docker when Docker is available:
  `GET /healthz` returns 200.
- After deploy, per host:
  - `/healthz` 200 and the login card (app) / profile picker with banner (demo);
  - one upload with OCR extraction;
  - one agent run to the approval page;
  - **restart test**: force a restart (redeploy or wait for sleep), then the uploaded file still opens, the claim
    and plan state are there, and the demo's spent budget for today is unchanged;
  - measured cold start (time of the first request after sleep), written in `docs/deploy.md`.

## Done when

- Both hosts serve from Cloudflare and pass every check above.
- The demo's LLM budget survives a restart.
- The VPS services are stopped; the VPS stays available for one week as a fallback.
- ADR 0014 is `Accepted`, `CHANGELOG.md` and `docs/deploy.md` are updated.

## Open questions

- Do the Tencent Cloud Hackathon rules require hosting on Tencent Cloud? Answer before cutover.
- Is the demo kept warm during judging (scheduled ping), or is a cold start acceptable?
