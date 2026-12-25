# 0018. An opening page in the Worker, before the container starts

- Status: Accepted
- Date: 2026-12-25

## Context

Cloudflare bills a container's provisioned memory (4 GiB, ADR 0014) for as long as it runs, and it runs for 45 minutes
after the last request. The Worker forwarded every request, so any request started it.

The Worker logs of 18-25 December 2026 show 397 requests, none of them from Indonesia, mostly data centres and
scanners asking for `/`, `/metrics` or WordPress paths. The container went to sleep 60 times in those seven days and
was awake for about 61 hours: about 244 GiB-hours a week, or roughly $9 a month, for nobody.

`sleepAfter` cannot go below the 30-minute approval deadline, and a smaller instance was judged too tight for OCR
(ADR 0014). So the requests themselves have to be kept away.

## Decision

**The Worker answers every request that carries neither the app's session cookie nor its own `rb_open` cookie. Only the
others reach the container.** The code is `deploy/cloudflare/src/gate.ts`.

- `/`, `/login`, `/logout`, `/employee`, `/manager` and `/admin` pages: a small opening page with a "Masuk" button.
- The button is a form that posts to `/_open`. That sets `rb_open` (12 hours, `HttpOnly`, `Secure`) and redirects to
  `/login`, keeping the page that was asked for. A form, because crawlers follow links but rarely submit forms.
- `/robots.txt` disallows everything. Other paths get 404, and writes get 401.
- `/healthz` answers `worker up, app not checked`, never the app's `ok`. The deploy check sends `rb_open=1` to reach the
  app.
- `http://` is redirected to `https://` in the Worker.

This is a cost gate, not a security control. The cookie values are not verified: the app still checks its signed
session cookie on every request, and a client that sends `rb_open=1` only reaches the login form, as before.

## Options considered

- **Allow only visitors in Indonesia.** One line, but it locks out staff who travel or use a VPN, and scanners also
  run from Indonesia.
- **Cloudflare Access.** A second login in front of the app's own, and a user list to keep in two places.
- **WAF or bot rules only.** Useful in addition, but scanners with a browser user agent still get through.
- **A shorter `sleepAfter`.** Would stop the container while an agent run waits for an approval.

## Consequences

- One more click for a visitor without a session; none for someone signed in.
- An uptime monitor on `/healthz` now sees the Worker only. To watch the app it must send the cookie `rb_open=1`, which
  keeps the container running and billed.
- A bot that submits the form or sends the cookie still starts the container. If that shows up in the logs, add
  Turnstile to the form.
- Rollback: remove the `gate()` call in `src/index.ts` and deploy.
