# 0017. Security headers on every response

- Status: Accepted
- Date: 2026-12-09

## Context

A check of the live app on 2026-12-09 showed that `/login` answers with `Content-Type` and nothing else: no HSTS,
no framing policy, no `X-Content-Type-Options`, no `Referrer-Policy`, no Content Security Policy. So:

- the login page can be loaded inside another site's frame (clickjacking);
- a browser does not remember to use HTTPS only;
- uploaded files served back to the browser could be content-sniffed;
- full URLs (claim ids in paths and query strings) may leak in the `Referer` header to other sites.

The pages are server-rendered HTML with **inline** `<script>` blocks, a few inline event handlers (`onclick`,
`onchange`) and `data:` images. There are no external scripts, styles, fonts or frames. A strict CSP would block
the inline code today.

## Decision

**A FastAPI middleware adds the same security headers to every response, in every environment.**

| Header | Value | Enforced |
|---|---|---|
| `Strict-Transport-Security` | `max-age=15552000` (180 days, no `includeSubDomains`, no `preload`) | yes (browsers ignore it over plain HTTP, so local development is unaffected) |
| `X-Frame-Options` | `DENY` | yes |
| `X-Content-Type-Options` | `nosniff` | yes |
| `Referrer-Policy` | `same-origin` | yes |
| `Permissions-Policy` | `camera=(), microphone=(), geolocation=(), payment=()` | yes |
| `Content-Security-Policy-Report-Only` | `default-src 'self'; img-src 'self' data:; script-src 'self'; style-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'; object-src 'none'` | **no**, report only |

- A header that a route already set is not overwritten.
- The CSP starts as **report-only, with no report endpoint**: violations show only in the browser console. It
  documents the target policy without breaking the inline code. Enforcing it needs the inline scripts and handlers
  moved to static files first, which is a separate decision.
- The headers are set in the app, not in the Worker, so the VPS and local runs behave the same way.

## Options considered

- **Set the headers in the Cloudflare Worker.** One place for the live site, but the VPS and local development would
  differ, and the tests could not check them. Rejected.
- **Enforce a CSP with `'unsafe-inline'`.** Protects little against script injection and would make the later strict
  policy look done. Rejected.
- **HSTS with `includeSubDomains` and `preload`.** Hard to undo (preload lists), and not every name under the domain
  is known to serve HTTPS. Not now.

## Consequences

- Clickjacking, MIME sniffing and `Referer` leaks to other sites are closed on every page.
- Once a browser has seen HSTS, it will refuse plain HTTP to `reimbursebuddy.my.id` for 180 days. HTTPS is already
  required everywhere this host is served.
- A follow-up can move the inline scripts and handlers to `web/reimburse_web/static/` and switch the CSP to
  enforced.
