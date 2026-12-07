# 0015. Remove the demo instance from the Cloudflare deploy

- Status: Accepted
- Date: 2026-12-07
- Changes: [0013](0013-deploy-app-and-demo.md) (the second instance and the "Coba demo" link) and
  [0014](0014-deploy-on-cloudflare-containers.md) (the `DemoContainer`). The demo profile picker of
  [0012](0012-demo-profiles.md) stays in the code.

## Context

ADR 0013 added a public demo at `demo.reimbursebuddy.my.id` for hackathon judges and visitors: a profile picker
without passwords, synthetic data and Reset demo, linked from the login card by "Coba demo". ADR 0014 moved both
instances to Cloudflare Containers. The owner decided that the public deployment only needs the real app: the demo
is no longer needed, and it costs a second container, a second set of secrets and a second Neon branch to keep.

## Decision

**Deploy only the app on Cloudflare. The demo instance, its hostname and its secrets are removed.**

- `deploy/cloudflare/`: `DemoContainer`, its binding, the `demo.reimbursebuddy.my.id` route and every `DEMO_*` value
  are removed. Migration tag `v2` deletes the `DemoContainer` Durable Object class.
- `APP_REIMBURSE_DEMO_URL` is removed, so the login card no longer shows "Coba demo" (unset is the behaviour from
  before ADR 0013).
- The seven `DEMO_*` Worker secrets are deleted, and the demo DNS record is not recreated.
- **Kept:** the profile-picker code (ADR 0012) and its production guard, `deploy/env.demo.example`, the demo systemd
  unit and the Neon `demo` branch. They cost nothing while unused, and the demo can come back as a local or
  separate setup without code changes. The Neon branch can be deleted later by the owner.

## Options considered

- **Keep the demo, sleeping when unused.** Costs almost nothing while nobody visits, but still needs secrets, a
  database branch and checks on every deploy. Rejected: not needed.
- **Remove the profile-picker code as well.** More churn, and it would lose a useful local demo mode. Not now.

## Consequences

- One container to run, pay for and check.
- Visitors without an account can no longer try the app. A demo needs a new decision.
- Documentation that describes the demo for the VPS (ADR 0013, `docs/deploy.md` sections 1–6) stays as history
  until the VPS is retired.
