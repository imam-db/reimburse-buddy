# Cloudflare Worker and container

The Worker in `src/index.ts` routes `reimbursebuddy.my.id` to `AppContainer`, which runs the image built from the
`Dockerfile` at the repo root. Any other host gets 404. See ADR 0014
(`docs/adr/0014-deploy-on-cloudflare-containers.md`), ADR 0015 (the demo instance was removed) and the
"Cloudflare Containers" section of `docs/deploy.md` for secrets, deploy, checks and rollback.

Deploy only through the manual workflow `.github/workflows/deploy-cloudflare.yml`.

Environment variables reach the container from Worker values prefixed `APP_`; the prefix is stripped. Non-secret
ones are in `wrangler.jsonc` `vars`; secrets are set with `npx wrangler secret put APP_NAME`. The expected names
are the list at the top of `src/index.ts`.

`src/gate.ts` answers visitors without a session, so bots do not start the container
(`docs/adr/0018-opening-page-before-the-container.md`).

Local checks: `npm ci && npx tsc --noEmit && npm test` (Node 22.18 or later).
