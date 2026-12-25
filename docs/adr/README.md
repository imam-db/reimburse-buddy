# Architecture decision records

One file per decision, numbered in order. A record is written before the work starts and stays in the
repo after it lands; a later decision that changes it adds a new record and marks the old one
`Superseded by NNNN`.

Status: `Proposed` (written, not yet agreed) → `Accepted` (agreed, work may start) → `Superseded` /
`Rejected`.

| # | Title | Status |
|---|---|---|
| [0001](0001-three-roles.md) | Three roles: employee, manager, finance | Accepted |
| [0002](0002-employee-identity-from-session.md) | Employee identity comes from the login session | Accepted |
| [0003](0003-manager-approval-requests.md) | Managers answer approval requests; finance decides | Accepted |
| [0004](0004-seeding-employee-accounts.md) | Seeding the employee accounts | Accepted |
| [0005](0005-employee-qa-improvements.md) | Employee Q&A: answer quality and usability | Accepted |
| [0006](0006-ui-ux-design-layer.md) | UI/UX: one design layer, mobile-first pages, Indonesian-first copy | Accepted |
| [0007](0007-new-claim-flow-ux.md) | New claim flow: clearer steps, calmer draft cards, file previews | Accepted |
| [0008](0008-employee-claim-pages.md) | Employee portal and claim page: honest item states, one next step | Accepted |
| [0009](0009-end-to-end-demo-fixes.md) | End-to-end demo: one claim state everywhere, evidence finance can see | Accepted |
| [0010](0010-claim-state-in-neon.md) | Claim state survives a restart: web writes go to Neon | Accepted |
| [0011](0011-agent-sees-web-claims.md) | The agent investigation sees the claim as the web app sees it | Accepted |
| [0012](0012-demo-profiles.md) | "Pilih profil demo": one-click sign-in in the demo environment only | Accepted |
| [0013](0013-deploy-app-and-demo.md) | Deploy: the app and the demo side by side, linked by "Coba demo" | Accepted |
| [0014](0014-deploy-on-cloudflare-containers.md) | Deploy: the app and the demo on Cloudflare Containers | Accepted (demo part changed by 0015) |
| [0015](0015-remove-demo-instance.md) | Remove the demo instance from the Cloudflare deploy | Accepted |
| [0016](0016-client-ip-from-cloudflare.md) | Client address from `CF-Connecting-IP` behind the Cloudflare Worker | Accepted |
| [0017](0017-security-headers.md) | Security headers on every response (CSP report-only) | Accepted |
| [0018](0018-opening-page-before-the-container.md) | An opening page in the Worker, before the container starts | Accepted |
| [0019](0019-container-memory-2-gib.md) | The container gets 2 GiB of memory | Superseded by 0020 |
| [0020](0020-container-1-gib-shrunk-photos.md) | The container gets 1 GiB, and photos are shrunk before OCR | Accepted |

## Template

```markdown
# NNNN. Title

- Status: Proposed
- Date: YYYY-MM-DD

## Context
What is true today and why it needs a decision.

## Decision
What we will do, stated so a reviewer can check the code against it.

## Consequences
What gets easier, what gets harder, what is left out.
```
