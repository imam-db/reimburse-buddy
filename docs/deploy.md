# Deploying to a VPS (the app and the demo side by side)

Decision and reasons: [ADR 0013](adr/0013-deploy-app-and-demo.md). Two instances of the same code run on one VPS:

| Host | systemd unit | Port | Env file | Neon branch | Sign-in |
|---|---|---|---|---|---|
| `reimbursebuddy.my.id` | `reimburse-app` | 8000 | `/etc/reimburse-buddy/app.env` | `production` | email + password (`APP_ENV=prod`) |
| `demo.reimbursebuddy.my.id` | `reimburse-demo` | 8001 | `/etc/reimburse-buddy/demo.env` | `demo` | profile picker ([ADR 0012](adr/0012-demo-profiles.md)) |

Caddy terminates HTTPS and proxies to the two ports. The files are in [deploy/](../deploy/).

**Privilege separation.** The code and both virtualenvs under `/opt/reimburse-buddy` are owned by `root`; the
services can read and run them but never change them (so a compromised service cannot rewrite `setup.sh` or code
that root later runs). Each instance runs as its own system user, `reimburse-app` and `reimburse-demo`, and can
write only its own state root, `/var/lib/reimburse-buddy/app` or `/var/lib/reimburse-buddy/demo` (mode 750), so a
compromised public demo cannot read the real app's uploads or state. The managed Python lives in the root-owned
`/opt/uv-python`.

## 1. The VPS

- Ubuntu 22.04 or 24.04, at least **2 vCPU, 4 GB RAM, 20 GB SSD**, plus **2 GB swap** (two web processes, an agent
  subprocess and OCR can run at once). Tencent Cloud Lighthouse fits; any provider with this spec works.
- Add swap if the image has none:

  ```bash
  fallocate -l 2G /swapfile && chmod 600 /swapfile && mkswap /swapfile && swapon /swapfile
  echo '/swapfile none swap sw 0 0' >> /etc/fstab
  ```
- No GPU is needed. The Python environments take about 0.5 GB; the databases stay on Neon.
- Open only ports 22, 80 and 443 (`setup.sh` configures `ufw`; also check the provider's firewall).

## 2. DNS

Create two **A** records at the domain's DNS, both pointing to the VPS's public IPv4 address:

| Type | Name | Value |
|---|---|---|
| A | `@` | VPS IP |
| A | `demo` | VPS IP |

Caddy can only get certificates once both names resolve to the server. Check with `dig +short reimbursebuddy.my.id`
and `dig +short demo.reimbursebuddy.my.id`.

## 3. Databases (before the first start)

Do this from your own machine (or on the VPS) with a checkout of the repo, **once per Neon branch**. The owner DSN
is only for these steps; it never goes into `app.env` or `demo.env`. The services start with the **application**
role (`reimburse_app`). Use Neon's direct (unpooled) endpoint. Repeat the steps for the `production` branch and the
`demo` branch; each branch has its own `reimburse_app` password.

1. **Migrations 001 to 009**, in numeric order, as the owner role (see the notes in the
   [README](../README.md#environment-variables) on why the order matters):

   ```bash
   for f in agent/migrations/00[1-9]_*.sql; do psql "$OWNER_DATABASE_URL" -f "$f"; done
   ```

   The `demo` branch was copied from `production` and already has 001 to 008. Re-applying is not needed there.
   `009_revoked_sessions.sql` (durable logout) is newer: apply it on **both** branches:

   ```bash
   psql "$OWNER_DATABASE_URL" -f agent/migrations/009_revoked_sessions.sql
   ```

   Until it is applied, each instance logs a warning and keeps logouts in memory only (lost on restart).
2. **Checkpoint tables** (plan graph), once per database, as the owner role. Safe to re-run:

   ```bash
   cd agent
   NEON_OWNER_DSN='postgresql://OWNER:PASSWORD@HOST/DB' uv run python -m reimburse_agent.office.checkpoint_setup
   ```
3. **Accounts**, as the owner role. Passwords are prompted with `getpass`, never passed as arguments.
   - `production`: real accounts, for example `uv --directory web run python -m reimburse_web.seed_users --dsn "$OWNER_DATABASE_URL" --employee EMP-100 --role reviewer`
     (or `--all` to create everyone in `data/employees.json`).
   - `demo`: `--all --same-password`. EMP-101 (Hendra) is in the Finance department in `data/employees.json`,
     so `seed_users` makes him `finance` by itself (the self-approval scene needs that); no extra step.

     ```bash
     uv --directory web run python -m reimburse_web.seed_users --dsn "$OWNER_DATABASE_URL" --all --same-password
     ```

     A demo database seeded earlier with the old extra `--employee EMP-101 --role finance` step needs no
     change. Sari (EMP-003) is now in Sales under Dewi (EMP-100); `manager_id` is read from the data file at
     run time, so nothing is re-seeded for that.

     The demo password is never used by visitors (they use the profile cards); keep it in a password manager.
4. **Audit log self-test**, with the **application** DSN (never the owner) in `REIMBURSE_AUDIT_DATABASE_URL`:

   ```bash
   cd agent
   uv sync --extra postgres
   uv run --extra postgres python -m reimburse_agent.audit_selftest
   ```

   Every line must say PASS (append and list roundtrip, duplicate `event_key`, UPDATE/DELETE/TRUNCATE denied,
   no unmatched executions, `prepare_threshold=None`). It exits non-zero otherwise.

## 4. Install

On the VPS, as root:

```bash
git clone https://github.com/imam-db/reimburse-buddy.git /opt/reimburse-buddy
/opt/reimburse-buddy/deploy/setup.sh
```

The first run installs `uv` and Caddy, creates the `reimburse-app` and `reimburse-demo` users and
`/var/lib/reimburse-buddy/{app,demo}`, makes `/opt/reimburse-buddy` root-owned, builds both Python environments
as root (`uv sync --group rapidocr` and `uv --directory agent sync --extra postgres`, with
`UV_PYTHON_INSTALL_DIR=/opt/uv-python`), installs the units and the Caddyfile, and opens the firewall. It never writes env values. If an env file is
missing it stops and lists it. Then:

1. Copy each example and fill in the values. Both need an LLM budget and prices: the demo is public, and outside
   production an unset budget means no cap.

   ```bash
   cp /opt/reimburse-buddy/deploy/env.app.example  /etc/reimburse-buddy/app.env
   cp /opt/reimburse-buddy/deploy/env.demo.example /etc/reimburse-buddy/demo.env
   $EDITOR /etc/reimburse-buddy/app.env /etc/reimburse-buddy/demo.env
   ```

   Use a different `REIMBURSE_DEMO_SESSION_KEY` in each file, generated with `openssl rand -hex 32` (production
   refuses to start with a `CHANGE_ME` placeholder or a key under 32 characters). `app.env` has `APP_ENV=prod` and no
   `REIMBURSE_DEMO_PROFILES`; `demo.env` has `REIMBURSE_DEMO_PROFILES=1` and no `APP_ENV`.
2. Run `/opt/reimburse-buddy/deploy/setup.sh` again. It fixes the file mode (`root:root`, `600`), enables both
   services and reloads Caddy. It is safe to run as often as needed.

## 5. Checks after deploy

```bash
systemctl status reimburse-app reimburse-demo --no-pager
curl -fsS http://127.0.0.1:8000/healthz && curl -fsS http://127.0.0.1:8001/healthz   # both answer: ok
curl -fsS https://reimbursebuddy.my.id/healthz && curl -fsS https://demo.reimbursebuddy.my.id/healthz
journalctl -u reimburse-app -u reimburse-demo -n 50 --no-pager
```

Then, in a browser, on **each** instance:

- **app**: `/login` shows the email form and the "Coba demo →" button; sign in as a real account; upload one
  receipt on a claim; run one agent investigation.
- **demo**: `/login` shows the profile picker and the banner "Mode demo · data sintetis · bisa di-reset kapan
  saja"; click a card; upload one receipt; run one agent investigation.

A startup that aborts shows its reason in `journalctl` (for example a missing `LLM_DAILY_BUDGET_USD` or a bad
`REIMBURSE_DEMO_URL`). The messages never contain a DSN.

## 6. Updating

```bash
cd /opt/reimburse-buddy
sudo git pull --ff-only                     # as root: the checkout is root-owned
sudo ./deploy/setup.sh                      # rebuilds both environments as root (with UV_PYTHON_INSTALL_DIR=/opt/uv-python) and refreshes the units
sudo systemctl restart reimburse-app reimburse-demo
```

Never run `uv sync` as a service user: the services run with `UV_NO_SYNC=1` and cannot write the virtualenvs. To
sync by hand, run it as root with `UV_PYTHON_INSTALL_DIR=/opt/uv-python uv sync --frozen ...`, exactly as
`setup.sh` does.

If the release adds a migration, apply it to **both** Neon branches as the owner role before the restart. An
update restarts both services. Reset demo (`POST /admin/reset`) only exists on the demo instance; it is refused
in production.

### Migrating an existing VPS (one time, from the shared `reimburse` user)

Older installs ran both services as one `reimburse` user that owned the checkout and a single state directory.
To move to the separated layout:

```bash
sudo systemctl stop reimburse-app reimburse-demo
cd /opt/reimburse-buddy && sudo git pull --ff-only
sudo ./deploy/setup.sh        # creates reimburse-app / reimburse-demo, re-owns /opt/reimburse-buddy to root,
                              # rebuilds the environments as root; it leaves the old reimburse user alone
```

If `setup.sh` stops because an env file is missing, that is fine on an existing VPS only if the files exist; if the
old layout kept state in `/var/lib/reimburse-buddy/{app,demo}`, hand it to the new owners and start:

```bash
sudo chown -R reimburse-app:reimburse-app   /var/lib/reimburse-buddy/app
sudo chown -R reimburse-demo:reimburse-demo /var/lib/reimburse-buddy/demo
sudo chown -R root:root /opt/reimburse-buddy      # setup.sh already did this; repeat only if you changed anything
sudo systemctl start reimburse-app reimburse-demo
curl -fsS http://127.0.0.1:8000/healthz && curl -fsS http://127.0.0.1:8001/healthz
```

The old `/var/lib/reimburse-buddy/home` (uv cache and managed Python of the old user) is no longer used. Once both
healthz checks pass and the checks in section 5 are good, remove the old user and its leftovers:

```bash
sudo rm -rf /var/lib/reimburse-buddy/home
sudo userdel reimburse
```

## Not included

Monitoring beyond `/healthz` and `journalctl`, automatic backups (Neon keeps history) and a scheduled Reset demo.
Docker images and a CI deploy exist only for Cloudflare Containers (next section).

# Deploying on Cloudflare Containers (ADR 0014, 0015)

The app only, as one singleton container behind one Worker
([ADR 0014](adr/0014-deploy-on-cloudflare-containers.md), [spec](specs/deploy-cloudflare-containers.md)). The demo
instance is not deployed on Cloudflare ([ADR 0015](adr/0015-remove-demo-instance.md)). Files: `Dockerfile`,
`.dockerignore`, `deploy/cloudflare/` (Worker and `wrangler.jsonc`) and `.github/workflows/deploy-cloudflare.yml`.
The VPS sections above stay valid until the VPS is retired.

## C1. Account and DNS (one time)

1. Cloudflare account on the **Workers Paid** plan (Containers are not available on Free).
2. Add the zone `reimbursebuddy.my.id` to Cloudflare and change the nameservers at the registrar to the two that
   Cloudflare gives. Before the switch, copy every existing DNS record (including those of other projects) into
   the Cloudflare zone, so nothing else breaks. Keep the A record to the VPS for now.
3. Create an API token with *Workers Scripts: Edit*, *Containers: Edit*, *Workers Routes: Edit* and
   *Zone: DNS: Edit* on this zone. Store it in GitHub as repository secret `CLOUDFLARE_API_TOKEN`, and the account
   id as `CLOUDFLARE_ACCOUNT_ID`.

## C2. Database

The production Neon branch already exists (section 3). Nothing else is needed.

## C3. Secrets (one time, and when a value changes)

Every value reaches the container from a Worker value named `APP_<NAME>`; the prefix is stripped. Plain values are
in `deploy/cloudflare/wrangler.jsonc` `vars`; the full list of names is at the top of
`deploy/cloudflare/src/index.ts`. Set the secrets from `deploy/cloudflare` (each command asks for the value; never
paste it into a file):

```bash
npm ci
for n in REIMBURSE_AUDIT_DATABASE_URL REIMBURSE_DEMO_SESSION_KEY REIMBURSE_AGENT_API_KEY          LLM_DAILY_BUDGET_USD LLM_PRICE_INPUT_MISS_PER_MTOK LLM_PRICE_INPUT_HIT_PER_MTOK LLM_PRICE_OUTPUT_PER_MTOK; do
  npx wrangler secret put "APP_${n}"
done
```

Use the same values as `/etc/reimburse-buddy/app.env` on the VPS. Pasting by hand is error-prone (a stray space or
line break makes the production startup check fail and the container exit, so the Worker answers 503). Piping each
value straight from the VPS avoids that; run it yourself, the values are never shown (PowerShell):

```powershell
foreach ($n in "REIMBURSE_AUDIT_DATABASE_URL","REIMBURSE_DEMO_SESSION_KEY","REIMBURSE_AGENT_API_KEY","LLM_DAILY_BUDGET_USD","LLM_PRICE_INPUT_MISS_PER_MTOK","LLM_PRICE_INPUT_HIT_PER_MTOK","LLM_PRICE_OUTPUT_PER_MTOK") { ssh -i $HOME\.ssh\reimbursebuddy ubuntu@43.173.51.19 "sudo grep -m1 '^$n=' /etc/reimburse-buddy/app.env | cut -d= -f2- | tr -d '\r\n'" | npx wrangler secret put "APP_$n" }
```

Optional: `APP_REIMBURSE_AUTH_DATABASE_URL`,
`APP_REIMBURSE_STATE_DATABASE_URL`, `APP_VISION_API_KEY`; optional plain values such as
`APP_REIMBURSE_AGENT_MAX_TOKENS` go in `vars`.

## C4. Deploy

GitHub → Actions → **Deploy to Cloudflare** → *Run workflow*. It first runs the root and agent test suites; only if both
pass does it build the image (Docker on the runner), push it and deploy the Worker with the container. The first
build takes longest.

After a deploy with a new image the container application shows **provisioning** in `npx wrangler containers list`
for a few minutes, and meanwhile the **old** container can still answer. The last step therefore checks the new
image, not just any answer:

1. it waits (up to 15 minutes) until the application's version is higher than before the deploy and its state is no
   longer `provisioning` (with no new image, after 3 minutes);
2. it then requests `https://reimbursebuddy.my.id/healthz` (with the cookie `rb_open=1`) every 15 seconds for up to 6 minutes and passes only when
   the answer is `ok` **and** the running instance `main` is on that latest version.

The JSON from `wrangler containers list|instances --json` is read by `deploy/cloudflare/deploy-json.js` (no `jq`
needed, so the step can also be run locally).

- A deploy restarts the container. **Agent runs in progress are lost**: deploy outside reviewing hours.
- If a migration comes with the release, apply it to the production branch before running the workflow.

### Client address and the login throttle (ADR 0016)

`wrangler.jsonc` sets `APP_REIMBURSE_TRUST_CF_CONNECTING_IP=1`. The Worker forwards the visitor's `CF-Connecting-IP`
and the app uses it as the key of the per-address login throttle, so one person's wrong passwords do not lock
everyone out. Set this flag **only** in this setup: it is safe because the container is reachable only through the
Worker. On the VPS or locally leave it unset (the header would be client-controlled).

### PDF receipts

The image includes `poppler-utils`, so PDF uploads are read with or without a text layer: a text layer goes
through `pdftotext`, a scanned PDF is rendered (pages 1-2) and read by RapidOCR.

### Opening page (ADR 0018)

The Worker answers visitors without a session itself, so bots do not start the container. They get a page with a
"Masuk" button; the button sets the cookie `rb_open` for 12 hours and leads to `/login`. To reach the app with `curl`,
send that cookie: `curl -b rb_open=1 ...`.

### Cold start page

The Worker waits up to 45 s for port 8080 (a cold start is about 20 s). If the container is still not ready, a
browser navigation (GET/HEAD accepting HTML) gets a small Indonesian page "Aplikasi sedang disiapkan..." (503,
`Retry-After: 5`, refreshes every 5 s); other requests get a plain-text 503.

## C5. Checks after deploy

Logs: `npx wrangler tail` in `deploy/cloudflare`. A local DNS cache may still point at the VPS for a while: check
which address answered (`curl -w "%{remote_ip}"`), or force a Cloudflare address with `--resolve`.

- `curl -fsS -b rb_open=1 https://reimbursebuddy.my.id/healthz` answers `ok`; without the cookie the Worker answers
  `worker up, app not checked` and the container stays asleep;
- a private browser window shows the opening page, and "Masuk" leads to the login card;
- the browser checks of section 5 for the app (login card, one upload, one agent investigation);
- **restart test**: run the workflow again (or wait 45 minutes idle), then: the uploaded file still opens, the
  claim and plan are still there, and today's spent LLM budget is unchanged;
- measure the **cold start** (first request after 45 minutes idle) and write the number here: about **20 s** for the first request after a restart (2026-12-07), then about 1 s.

A container that refuses to start (for example `APP_ENV=prod` without a budget) shows its reason in
`npx wrangler tail` or the Workers observability logs; the Worker answers 503 meanwhile.

## C6. Cutover and rollback

1. When C1–C3 are done, delete the A record of `reimbursebuddy.my.id` in the Cloudflare zone (a custom domain
   cannot be attached while a record for the same name exists), then run the workflow (C4). It attaches the
   hostname to the Worker. Expect a few minutes of downtime.
2. Run the checks in C5. If one fails, roll back (step 4) and fix it before trying again.
3. Stop (do not remove) the VPS services: `sudo systemctl stop reimburse-app reimburse-demo`. Keep the VPS for one
   week.
4. **Rollback**: remove the custom domain from the Worker in the dashboard, put the A record back to the VPS IP,
   and `sudo systemctl start reimburse-app`.

Cost note: Workers Paid is $5/month; the container (2 GiB, ADR 0019) costs roughly $14/month in memory and disk if it
never sleeps, much less if it sleeps most of the day.
