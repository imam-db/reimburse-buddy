# Spec: hardening the Cloudflare deploy

- Decisions: [ADR 0014](../adr/0014-deploy-on-cloudflare-containers.md), [ADR 0016](../adr/0016-client-ip-from-cloudflare.md)
- Status: implemented (pending merge and deploy)

## Goal

Four small improvements to the deploy that is live since 2026-12-07: a login throttle per visitor, a friendlier cold
start, a leaner image that can read PDF receipts, and a deploy that only ships tested code that actually starts.

## 1. Login throttle per visitor (ADR 0016)

- `web/reimburse_web/app.py`, `client_ip()`: when `REIMBURSE_TRUST_CF_CONNECTING_IP` is `1`, return the
  `CF-Connecting-IP` header if `ipaddress.ip_address()` accepts it (stripped); otherwise `request.client.host`.
  Update the docstring. `X-Forwarded-For` stays ignored.
- `deploy/cloudflare/src/index.ts`: forward a new `Request` whose `CF-Connecting-IP` is set from the inbound
  request's own `cf-connecting-ip` (and removed if that is absent); add `REIMBURSE_TRUST_CF_CONNECTING_IP` to
  `APP_VARS`.
- `deploy/cloudflare/wrangler.jsonc`: `"APP_REIMBURSE_TRUST_CF_CONNECTING_IP": "1"` in `vars`, with a comment that it
  is safe only because the container is reachable only through this Worker.
- Tests (new file `tests/test_web_client_ip.py`): flag off → header ignored; flag on + valid IPv4 / IPv6 → used;
  flag on + garbage or missing → falls back; `X-Forwarded-For` never used. Plus one login-throttle test: with the
  flag on, failures from one `CF-Connecting-IP` do not rate-limit a different one.

## 2. Friendlier cold start

- `deploy/cloudflare/src/index.ts`:
  - `startAndWaitForPorts(PORT, { portReadyTimeoutMS: 45_000 })`, so a cold start (about 20 s measured) normally
    completes inside one request.
  - On failure: for a `GET`/`HEAD` whose `Accept` includes `text/html`, return a small Indonesian HTML page
    ("Aplikasi sedang disiapkan…", explanation that it takes up to a minute after a quiet period) with
    `<meta http-equiv="refresh" content="5">`, status 503, `Retry-After: 5`, `Cache-Control: no-store`. Any other
    request keeps the plain-text 503. No external assets; inline CSS only.
- Keep-warm cron is **not** part of this work (cost decision left to the owner; see ADR 0014 consequences).

## 3. Leaner image that reads PDFs

- `Dockerfile`: root sync with `--no-dev --group web --group ocr --group rapidocr` (builder and the `CMD`), instead
  of the default groups. This drops only the test tools (pytest, pytest-asyncio, httpx); `web` and `ocr` were pulled
  in through `dev` and are needed at runtime. Expect a small size gain, not a large one.
- `Dockerfile`, runtime stage: install `poppler-utils`. PDF uploads go through the Tesseract path
  (`RapidOCRExtractor` → `TesseractExtractor.extract`), which first tries `pdftotext`; without poppler every PDF
  upload ends as "Could not read this file" today, on the VPS too. With it, PDFs that have a text layer
  (e-receipts, e-boarding passes) are read. Scanned PDFs still need Tesseract, which stays out of the image.
- No change to the agent environment.

## 4. Deploy only tested code that starts

- `.github/workflows/deploy-cloudflare.yml`:
  - a `test` job identical to the root and agent jobs of `ci.yml` (same setup), and `deploy` with `needs: test`;
  - after `wrangler deploy`, a `verify` step that requests `https://reimbursebuddy.my.id/healthz` until it answers
    `ok`, for at most 6 minutes (new images stay in *provisioning* for a few minutes), and fails the job otherwise.
- The workflow stays manual (`workflow_dispatch`).

## Documentation

- `docs/deploy.md` (Cloudflare section): the flag of ADR 0016; PDF note; the deploy now tests first and verifies
  `/healthz`; the starting page.
- `CHANGELOG.md` entry; ADR index row for 0016.

## Checks

- `uv run pytest -q tests` passes; `npx tsc --noEmit` passes.
- After merge and deploy: the workflow's verify step is green; `/login` works; a wrong password from one machine does
  not block another; a text-layer PDF upload fills the card; after 45 minutes idle the first visit shows the
  starting page or the app, never the plain 503 text.

## Done when

All four items are merged and deployed, the checks above pass, and `docs/deploy.md` describes them.
