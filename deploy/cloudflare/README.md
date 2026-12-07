# Cloudflare Worker and containers

The Worker in `src/index.ts` routes `reimbursebuddy.my.id` to `AppContainer` and `demo.reimbursebuddy.my.id` to
`DemoContainer`. Both run the image built from the `Dockerfile` at the repo root. See ADR 0014
(`docs/adr/0014-deploy-on-cloudflare-containers.md`) and the "Cloudflare Containers" section of `docs/deploy.md`
for secrets, deploy, checks and rollback.

Deploy only through the manual workflow `.github/workflows/deploy-cloudflare.yml`.

Environment variables reach a container from Worker values prefixed `APP_` (app) or `DEMO_` (demo); the prefix is
stripped. Non-secret ones are in `wrangler.jsonc` `vars`; secrets are set with `npx wrangler secret put APP_NAME`.
The expected names are the two lists at the top of `src/index.ts`.

Local type check: `npm ci && npx tsc --noEmit`.
