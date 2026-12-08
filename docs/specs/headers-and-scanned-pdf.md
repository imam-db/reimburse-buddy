# Spec: security headers and scanned PDF receipts

- Decision: [ADR 0017](../adr/0017-security-headers.md) (headers)
- Status: in progress

## 1. Security headers (ADR 0017)

- New module `web/reimburse_web/security_headers.py` with the header table of ADR 0017 as one constant and a function
  that adds every header the response does not already have.
- `web/reimburse_web/app.py`: register it as an HTTP middleware (`@app.middleware("http")`) so it wraps every
  route, including redirects, errors (401/403/404/500 pages produced by the app), `/healthz` and `/static/`. Place it
  so that it also applies to responses from the existing login-gate middleware (it must be the outermost one; in
  Starlette the middleware registered last runs first).
- Tests, new `tests/test_web_security_headers.py`:
  - `/login`, `/healthz`, a static file and a 404 each carry all six headers with the exact values;
  - a redirect (for example `/` to the login page while the gate is on, or the `/logout` redirect) carries them;
  - a response that already sets one of the headers keeps its own value (use a small test route added to a
    TestClient app, or monkeypatch, without changing production routes);
  - the CSP is sent as `Content-Security-Policy-Report-Only`, and no enforced `Content-Security-Policy` header is
    sent.

## 2. Scanned PDF receipts with RapidOCR

Today `RapidOCRExtractor.extract` hands every PDF to `TesseractExtractor.extract`. That first tries `pdftotext`
(poppler, in the image since #75) and, for a PDF without a text layer, renders pages with `pdf2image` and runs
**Tesseract**, which is not installed in production, so a scanned PDF ends as "Could not read this file".

- `web/reimburse_web/extract.py`, `RapidOCRExtractor.extract` for a `.pdf`:
  1. if `pdftotext` is available and the text layer has at least 3 words of 3+ letters (same rule as the Tesseract
     path), return `parse_text(txt, None, "pdf_text")`;
  2. otherwise render pages 1–2 with `pdf2image.convert_from_path(..., dpi=200, first_page=1, last_page=2,
     size=(None, PDF_RENDER_HEIGHT_PX), timeout=PDF_RENDER_TIMEOUT_S)` and run the RapidOCR engine on each page
     image (convert the PIL image to a NumPy array in RGB order expected by RapidOCR; check what `RapidOCR()(...)`
     accepts in the installed version);
  3. join the pages' lines (`boxes_to_lines` per page, line confidences re-indexed with an offset, as the Tesseract
     path does) and return `parse_text(text, conf, "ocr")`;
  4. any exception gives the same empty "Could not read this file" card as today.
- Share the text-layer rule with the Tesseract path through one small helper instead of copying it.
- `DualExtractor` and the Tesseract path keep their behaviour.
- Tests, in `tests/test_dual_ocr.py` or a new `tests/test_rapidocr_pdf.py`, without real OCR engines:
  - a PDF with a text layer is returned from `pdftotext` and RapidOCR is not called (monkeypatch `shutil.which` and
    `subprocess.run`, or the helper);
  - a PDF without one is rendered (monkeypatch `convert_from_path` to return two small PIL images) and the fake
    engine's boxes become the draft's text, source `ocr`, with lines from both pages;
  - a render error gives the empty card with an error message.

## 3. Caddyfile

`deploy/Caddyfile`: keep `import /etc/caddy/sites/*.caddy` so a redeploy on the VPS does not drop other sites on
that server. Already committed on this branch.

## Documentation

`CHANGELOG.md`; ADR index row for 0017; `docs/deploy.md` (Cloudflare section): one line that PDFs with or without a
text layer are read (replace the current note that scanned PDFs are not).

## Checks

- `uv run pytest -q tests` passes.
- After deploy: `curl -sI https://reimbursebuddy.my.id/login` shows the six headers; the login page and an upload
  page still work, with no CSP violation that breaks anything (report-only); a scanned PDF upload fills the card.
