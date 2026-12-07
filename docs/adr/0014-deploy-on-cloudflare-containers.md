# 0014. Deploy: the app and the demo on Cloudflare Containers

- Status: Accepted
- Date: 2026-12-07
- Changes: [0013](0013-deploy-app-and-demo.md) section 1 (hosting) and section 4 (deploy package). The two-instance
  layout, the "Coba demo" link and the demo banner of 0013 stay as they are.

## Context

ADR 0013 runs two instances of the same code (app and demo) on one VPS, behind Caddy, as systemd services. The VPS
is managed by hand: OS updates, Caddy, `uv` environments, disk, and it is shared with another project. We want to
host on Cloudflare instead.

The app cannot run on plain Workers (Python on Pyodide):

- the claim agent runs as a **subprocess** (`web/reimburse_web/agent_bridge.py`);
- OCR (RapidOCR / onnxruntime), embeddings (fastembed) and `psycopg[binary]` are **native code**;
- agent runs take minutes and wait for a human approval (up to `REIMBURSE_APPROVAL_DEADLINE_MIN`, 30 by default).

Cloudflare **Containers** run an ordinary Linux image (`linux/amd64`) in a microVM, started and addressed through a
Durable Object, with a Worker in front. The same code can run there unchanged. The relevant constraints (docs read
2026-12-07):

- **The disk is ephemeral.** A container that sleeps, restarts, or gets a new image starts from the image again.
- Billing is per 10 ms while running: memory and disk on the provisioned size, CPU on use. Requires Workers Paid
  ($5/month), which includes 25 GiB-hours memory, 375 vCPU-minutes and 200 GB-hours disk per month.
- Instance types: `basic` 1/4 vCPU, 1 GiB, 4 GB disk; `standard-1` 1/2 vCPU, 4 GiB, 8 GB disk; up to `standard-4`.
- Cold start is 1–3 s for the VM, plus our own startup (Python imports, ONNX models).
- Containers are reachable only through the Worker, not from the internet.

What already survives a restart (ADR 0010, 0013): audit log, users, sessions (`revoked_sessions`), plan state,
claim state, LangGraph checkpoints, and **uploaded file bytes** (`claim_state.restore_file` brings a file back to
`UPLOAD_DIR` from Neon). What does not:

- the **LLM spend ledger outside production**: `spend.ledger()` uses Postgres only when `is_production()`, so the
  demo writes `llm_spend.jsonl` to disk. On an ephemeral disk the demo's daily budget would reset on every restart,
  and the demo is public;
- **agent runs in progress** (the subprocess and its in-memory handle) and their log files under
  `REIMBURSE_AGENT_LOG_DIR`;
- the fastembed and RapidOCR **model caches**, which would be downloaded again on every cold start.

## Decision

**Run the app and the demo as two Cloudflare Containers behind one Worker. Each is a singleton. All durable state
stays in Neon; the container disk holds only caches and temporary files.**

### 1. Layout

| Host | Container class | Instance | Env | Neon branch |
|---|---|---|---|---|
| `reimbursebuddy.my.id` | `AppContainer` | one, named `main` | `APP_ENV=prod` | `production` |
| `demo.reimbursebuddy.my.id` | `DemoContainer` | one, named `main` | `REIMBURSE_DEMO_PROFILES=1` | `demo` |

- **One Worker** (`deploy/cloudflare/`) routes by hostname to the instance and forwards the request unchanged. It
  has no application logic.
- **Singleton per instance** (`max_instances: 1`, one fixed name). The app keeps per-process state: locks, the
  running agent subprocesses, the in-memory upload-quota ledger, the login throttle. Two copies would split it.
- **Instance type `standard-1`** (1/2 vCPU, 4 GiB) for both, until measured. `basic` (1 GiB) is too tight for
  OCR + embeddings + an agent subprocess side by side.
- **Inactivity timeout of 45 minutes**, longer than the longest wait in the app (30-minute approval deadline), so
  a container does not sleep while a reviewer is still deciding.
- **One image** for both instances. The difference is only the environment.
- Both domains move to Cloudflare DNS. Hostnames of other projects on the old VPS keep their A records.

### 2. Image

- `Dockerfile` at the repo root, `linux/amd64`, Python 3.11+, `uv`:
  - root environment with `--group rapidocr`, agent environment with `--extra postgres`, as `setup.sh` does today;
  - fastembed and RapidOCR models **downloaded at build time** into the image, so a cold start reads them from disk;
  - runs as a non-root user; `uvicorn --app-dir web reimburse_web.app:app --host 0.0.0.0 --port 8080`;
  - `HEALTHCHECK` / readiness on `GET /healthz`.
- `REIMBURSE_PLAN_STORE`, `REIMBURSE_WEB_UPLOADS` and `REIMBURSE_AGENT_LOG_DIR` point under `/tmp/reimburse/`:
  temporary by design.

### 3. Secrets and environment

- Every value of `deploy/env.{app,demo}.example` becomes a **Worker secret** (secrets) or a `vars` entry
  (non-secrets), per environment, and the Container class passes them to the process as its environment. Secret
  values never enter the repo or the image.
- The startup checks of `APP_ENV=prod` (ADR 0012, 0013) stay. A misconfigured instance refuses to start, as today.

### 4. Required code change: the spend ledger

- `spend.ledger()` uses `PostgresSpendLedger` **whenever `REIMBURSE_AUDIT_DATABASE_URL` is set**, not only in
  production. The JSONL ledger remains for local development and tests with no DSN.
- No other application code changes. `client_ip` keeps ignoring forwarded headers (as behind Caddy today).

### 5. Deploying

- Docker is not installed on the development laptop, so the image is built and deployed by **GitHub Actions**
  (`.github/workflows/deploy-cloudflare.yml`, manual trigger), with a Cloudflare API token as a repository secret.
- A deploy restarts each container with the new image. **Agent runs in progress are lost**; their LangGraph
  checkpoints stay in Neon. Deploy outside reviewing hours.
- **Cutover:** the VPS keeps running until both hosts pass the checks in `docs/deploy.md` on Cloudflare. Then DNS
  is switched and the VPS services are stopped (not removed) for one week as a fallback.

## Options considered

- **Cloudflare Tunnel or proxied DNS in front of the VPS.** Least work, keeps everything warm, gives WAF and DDoS
  protection. Rejected for this ADR because it keeps the VPS to manage, which is the reason for moving.
- **Rewrite for Workers (Python or TypeScript).** Subprocess, native OCR and long runs do not fit. Too much work.
- **Several stateless container instances.** Would need the in-process state (agent runs, locks, quota ledger,
  throttle) moved out first. Not needed at this traffic.
- **R2 for uploads.** Not needed: file bytes are already in Neon (ADR 0010). Revisit if uploads grow.

## Consequences

- No server to maintain: no OS, Caddy or certificate upkeep. HTTPS, DDoS protection and WAF come from Cloudflare.
- **Cold start after 45 minutes idle**: the first visitor waits for the VM and the Python startup (several
  seconds; to be measured). For judging sessions, a scheduled ping can keep the demo warm.
- **Cost depends on uptime.** A `standard-1` instance running all month costs about $27 in memory and disk on top
  of the $5 plan; an instance that sleeps most of the day costs a fraction of that. Both instances count.
- A deploy or a platform restart drops agent runs in progress, and the reviewer has to start them again.
- Logs under `REIMBURSE_AGENT_LOG_DIR` are temporary. Anything that must be kept goes to the audit log, as today.
- **Hosting leaves Tencent Cloud.** The project is a Tencent Cloud Hackathon entry; check the competition rules
  before cutover.
- `deploy/setup.sh`, the systemd units and the Caddyfile stay in the repo until the VPS is retired, then a new ADR
  or this one's follow-up removes them.
