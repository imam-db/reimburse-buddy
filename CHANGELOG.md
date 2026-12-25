# Changelog

What changed, newest first. Why a large decision was taken lives in [docs/adr/](docs/adr/README.md); technical
details of a feature live in `docs/specs/`.

| Date | PR | Change | Spec / ADR |
|---|---|---|---|
| 2026-12-25 | – | Container 1 GiB (`basic`); photos shrunk before OCR and read one at a time | [ADR 0020](docs/adr/0020-container-1-gib-shrunk-photos.md) |
| 2026-12-25 | #81 | Container memory from 4 GiB to 2 GiB, after measuring OCR and the agent | [ADR 0019](docs/adr/0019-container-memory-2-gib.md) |
| 2026-12-25 | – | Opening page in the Worker: bots no longer start the container | [ADR 0018](docs/adr/0018-opening-page-before-the-container.md) |
| 2026-12-09 | – | UI package A: signed-in `/` goes to the role home, "Reimburse Buddy" brand with icon, no "(fictional)" on pages, time-saved box hidden in production | [spec](docs/specs/ui-paket-a-lepas-demo.md) |
| 2026-12-09 | – | `HEAD` answered like `GET` (uptime monitors) | |
| 2026-12-09 | #77 | Security headers on every response (CSP report-only); scanned PDF receipts read with RapidOCR | [spec](docs/specs/headers-and-scanned-pdf.md), [ADR 0017](docs/adr/0017-security-headers.md) |
| 2026-12-09 | #76 | Deploy check waits for the new image before trusting `/healthz` | [deploy guide](docs/deploy.md) |
| 2026-12-09 | #75 | Harden the Cloudflare deploy: login throttle per visitor, starting page, PDF support and leaner image, tested and verified deploy | [spec](docs/specs/cloudflare-hardening.md), [ADR 0016](docs/adr/0016-client-ip-from-cloudflare.md) |
| 2026-12-07 | #74 | Remove the demo instance from the Cloudflare deploy | [ADR 0015](docs/adr/0015-remove-demo-instance.md) |
| 2026-12-07 | #73 | Deploy on Cloudflare Containers (ADR 0014) | [spec](docs/specs/deploy-cloudflare-containers.md), [ADR 0014](docs/adr/0014-deploy-on-cloudflare-containers.md) |
| 2026-11-07 | #71 | Durable logout: `revoked_sessions` table (migration 009) | |
| 2026-11-07 | #70 | Upload quotas and expiry of unsubmitted drafts | |
| 2026-11-07 | #69 | Agent writes bound to the investigated claim | |
| 2026-11-07 | #66–#68 | Security hardening (login throttle, session key strength, upload bounds); `setup.sh` fixes | |
| 2026-11-07 | #65 | Deploy the app and the demo side by side | [ADR 0013](docs/adr/0013-deploy-app-and-demo.md) |
| 2026-11-06 | #56–#64 | Demo profile picker, demo recorder, demo fixes, architecture diagram | [ADR 0012](docs/adr/0012-demo-profiles.md) |
| 2026-11-04 | #53–#55 | The agent sees the web's claim state; demo script | [ADR 0011](docs/adr/0011-agent-sees-web-claims.md) |
| 2026-11-04 | #51–#52 | Claim state survives a restart in Neon | [ADR 0010](docs/adr/0010-claim-state-in-neon.md) |
| 2026-11-02 | #50 | End-to-end demo fixes | [ADR 0009](docs/adr/0009-end-to-end-demo-fixes.md) |
| 2026-10-29 | #41–#49 | Employee Q&A, UI/UX design layer, new claim flow, employee claim pages, CI with Tesseract | ADR [0005](docs/adr/0005-employee-qa-improvements.md)–[0008](docs/adr/0008-employee-claim-pages.md) |
| 2026-10-28 | #32–#40 | Three roles, email + password login, manager approval requests, plan store in Postgres, daily LLM budget | ADR [0001](docs/adr/0001-three-roles.md)–[0004](docs/adr/0004-seeding-employee-accounts.md) |
| 2026-10-27 | #13–#30 | Version B: LangGraph agent, audit log, injection detection, plan confirmation, employee Q&A | |
| 2026-10-24 | #1–#12 | Version A: rule engine, MCP tools, claim-auditor skill; web simulation with OCR upload | |



## 2026-12-25: container 1 GiB, smaller photos for OCR

### Changed

- Receipt photos and scanned PDF pages are shrunk to at most 2000 px and 2 megapixels before RapidOCR reads them, one
  file at a time and with one OCR thread. A 12 MP photo now peaks at about 560 MiB instead of 860 MiB.
- `deploy/cloudflare/wrangler.jsonc`: instance type `basic` (1/4 vCPU, 1 GiB). Reading a receipt and starting the agent
  are slower, one to two minutes.

### Fixed

- Cloudflare rejected the 2 GiB size below at deploy; it never ran in production.

## 2026-12-25: container memory 2 GiB

### Changed

- `deploy/cloudflare/wrangler.jsonc`: a custom instance type with 2 GiB instead of `standard-1` (4 GiB); CPU and disk
  are unchanged. The heaviest measured case, two 39 MP photos at once with an agent run waiting, peaked at 1.7 GiB.

## 2026-12-25: opening page before the container

### Added

- `deploy/cloudflare/src/gate.ts`: a visitor without a session gets an opening page with a "Masuk" button from the
  Worker. The container starts only after the button, or for a request with a session cookie. Other paths get 404,
  `/robots.txt` disallows crawling, and `http://` goes to `https://`.
- Worker tests (`npm test` in `deploy/cloudflare`), also run by the deploy workflow.

### Changed

- `/healthz` without the cookie `rb_open=1` is answered by the Worker; the deploy check sends the cookie.

## 2026-12-09: UI package A, drop the demo feel

### Changed

- `GET /` redirects (303) a signed-in user to `auth.home_for(role)`; with the login gate off the landing page stays.
- The nav brand is the app icon (20 px, empty `alt`) plus "Reimburse Buddy"; the landing title is "Selamat datang di
  Reimburse Buddy". CSS: `nav .brand` gap and `nav .brand img`.
- `display_purpose()` in `web/reimburse_web/app.py` strips a trailing " (fictional)" from claim purposes shown on
  pages. Audit pages and `data/*.json` keep the raw values.
- The "Perkiraan waktu tersimpan" line and its assumption note on `/admin` render only outside production.
- Meta description and footer (`ui_footer_note`: "Data contoh. Email dan pesan tidak dikirim sungguhan.") reworded.
- Tests: `tests/test_web_ui_paket_a.py`; assertions on the old strings updated.

## 2026-12-09: HEAD requests

### Fixed

- `HEAD /login`, `HEAD /healthz` and every other `GET` page answered 405, so an uptime monitor probing with `HEAD`
  reported a healthy site as down. A middleware in `web/reimburse_web/app.py` now answers `HEAD` as the same `GET`
  (status and headers, repeated ones included, no body). It sits inside the security headers and outside the login
  gate; routes with no `GET` still refuse it. Tests: `tests/test_web_head_requests.py`.
## 2026-12-09: security headers and scanned PDF receipts

### Added

- `web/reimburse_web/security_headers.py` and an outermost HTTP middleware in `app.py`: every response, including
  the login gate's redirects and 401/403 answers, `/healthz` and `/static/`, carries HSTS, `X-Frame-Options`,
  `X-Content-Type-Options`, `Referrer-Policy`, `Permissions-Policy` and a report-only CSP (ADR 0017). A header a
  route sets itself is kept. Tests: `tests/test_web_security_headers.py`.
- `RapidOCRExtractor` reads scanned PDFs: it renders pages 1-2 and runs RapidOCR on each page. Tests:
  `tests/test_rapidocr_pdf.py`.

### Changed

- The "text layer has at least 3 words" rule is one helper, `pdf_text_layer`, used by the Tesseract and RapidOCR
  paths. Tesseract behaviour is unchanged.
- `docs/deploy.md`: PDFs with or without a text layer are read.

## 2026-12-09: deploy check waits for the new image

### Fixed

- `.github/workflows/deploy-cloudflare.yml`: the verify step passed on its first try while the new image was still
  provisioning, because the old container answered `/healthz`. It now records the container version before the
  deploy, waits for the rollout (version up, state not `provisioning`), and passes only when `/healthz` is `ok` and
  the running instance is on the latest version.

### Added

- `deploy/cloudflare/deploy-json.js`: reads `wrangler containers … --json` for that step (no `jq`).
- `docs/deploy.md` C4: how the check works.
## 2026-12-09: harden the Cloudflare deploy (ADR 0016)

### Added

- `REIMBURSE_TRUST_CF_CONNECTING_IP=1`: `client_ip()` uses a valid `CF-Connecting-IP`, so the login throttle is per
  visitor. The Worker forwards the header from its own inbound request; set in `wrangler.jsonc` only.
- A small Indonesian "starting" page (503, auto-refresh) for browser navigations while the container is cold.
- Deploy workflow: root and agent tests run first; after `wrangler deploy` a verify step waits up to 6 minutes for
  `/healthz` to answer `ok`.
- Tests: `tests/test_web_client_ip.py`.

### Changed

- The Worker waits up to 45 s for port 8080 before giving up.
- Image: root sync with `--no-dev --group web --group ocr --group rapidocr` (no test tools); `poppler-utils`
  added so text-layer PDF uploads are read (scanned PDFs still need Tesseract).

## 2026-12-07: remove the demo instance (ADR 0015)

### Removed

- `deploy/cloudflare/`: `DemoContainer`, the `demo.reimbursebuddy.my.id` route and all `DEMO_*` values. Migration
  tag `v2` deletes the Durable Object class.
- `APP_REIMBURSE_DEMO_URL`: the login card no longer shows "Coba demo".

### Changed

- `docs/deploy.md`, Cloudflare section: app only; notes on the provisioning wait and the local DNS cache; secrets
  piped from the VPS instead of pasted (a pasted value broke the first start); measured cold start (about 20 s).

### Kept

- The profile-picker code (ADR 0012), `deploy/env.demo.example`, the demo systemd unit and the Neon `demo` branch.

## 2026-12-07: deploy on Cloudflare Containers (#73)

### Added

- `docs/adr/0014-deploy-on-cloudflare-containers.md` (Accepted): run the app and the demo as two singleton
  Cloudflare Containers behind one Worker, durable state in Neon only.
- `docs/specs/deploy-cloudflare-containers.md`: work items, checks and done criteria for that move.
- This `CHANGELOG.md`, with a summary of the history before it from git.
- `Dockerfile` and `.dockerignore`: one linux/amd64 image for both instances, two uv environments as on the VPS,
  RapidOCR models baked in at build time, non-root user, writable paths only under `/tmp/reimburse/`.
- `deploy/cloudflare/`: Worker that routes by hostname to `AppContainer` / `DemoContainer` (singletons,
  `standard-1`, sleep after 45 minutes); each gets only its own `APP_` / `DEMO_` values.
- `.github/workflows/deploy-cloudflare.yml`: manual deploy (build image, type check, `wrangler deploy`).
- `docs/deploy.md`: "Deploying on Cloudflare Containers" (account and DNS, secrets, deploy, checks, cutover,
  rollback).
- `tests/test_web_spend_backend.py`: which spend ledger backend is chosen.

### Changed

- `spend.ledger()` uses the Postgres ledger whenever `REIMBURSE_AUDIT_DATABASE_URL` is set, not only with
  `APP_ENV=prod`. The demo's daily LLM budget now survives a restart. The demo Neon branch needs migration 005.

### Not verified yet

- The Docker image has not been built (no Docker on the development machine); the first workflow run is its
  first build. Nothing is deployed; the VPS is still live.
