# 0016. Client address from `CF-Connecting-IP` behind the Cloudflare Worker

- Status: Accepted
- Date: 2026-12-09

## Context

`client_ip()` in `web/reimburse_web/app.py` is the key of the per-address login throttle (`auth.too_many_failures`).
It deliberately ignores forwarded headers: behind Caddy every request came from `127.0.0.1`, and trusting
`X-Forwarded-For` would let a client pick its own key. The docstring accepts the result, "one address, which only
makes the limit stricter".

Since ADR 0014 the app runs behind a Cloudflare Worker, and the container cannot be reached in any other way. Every
request still shares one address, so the per-address limit is shared by **every visitor**: a few wrong passwords from
one person lock everyone out of `/login` for the throttle window. The per-account limit is not affected.

Cloudflare sets `CF-Connecting-IP` on every request that reaches the Worker and overwrites any value a client sends.
The Worker can pass it on, and nothing but the Worker can reach the container.

## Decision

**When `REIMBURSE_TRUST_CF_CONNECTING_IP=1`, `client_ip()` uses the `CF-Connecting-IP` header. Otherwise nothing
changes.**

- The Worker sets the header on the request it forwards from its own inbound `CF-Connecting-IP`, never from anything
  else the client sent, and sets the flag for the container (`APP_REIMBURSE_TRUST_CF_CONNECTING_IP=1` in `vars`).
- The value is used only if it parses as an IPv4 or IPv6 address (`ipaddress.ip_address`). A missing or malformed
  header falls back to `request.client.host`, as today.
- Without the flag (VPS, local development, tests) `client_ip()` behaves exactly as before. `X-Forwarded-For` is still
  never trusted.

## Options considered

- **Trust `X-Forwarded-For`.** A client can append to it; Cloudflare does not overwrite it. Rejected.
- **Always trust `CF-Connecting-IP`.** On the VPS, a client could send the header directly to the origin and choose
  its own throttle key. Rejected: trust only where the deployment guarantees the header.
- **Rate limit only at the edge (WAF rule).** Useful in addition, but the app's own throttle should not lock out
  everyone in the meantime.

## Consequences

- One person's failed logins no longer block other visitors.
- Turning the flag on outside the Worker setup would let a client choose its throttle key, so it is set only in
  `deploy/cloudflare/wrangler.jsonc` and documented as such.
- The address in `audit_denied("rate_limited", ip=...)` becomes the visitor's real address, which is more useful
  and is personal data in the audit log, as it already was on a direct deployment.
