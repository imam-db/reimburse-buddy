# 0019. The container gets 2 GiB of memory

- Status: Superseded by [0020](0020-container-1-gib-shrunk-photos.md) (Cloudflare rejected the size)
- Date: 2026-12-25
- Changes: [0014](0014-deploy-on-cloudflare-containers.md) section 1, the instance type only. The rest of 0014 stays.

## Context

ADR 0014 chose `standard-1` (1/2 vCPU, 4 GiB) "until measured". Cloudflare bills provisioned memory for as long as the
container runs, and in December 2026 the app never used more than about 210 MiB of it, serving pages only.

The heavier work was measured on 2026-12-25 with the production image in local Docker, without swap: the web app, an
agent run (scripted model) waiting for an approval, and RapidOCR reading a sample receipt scaled up. The app runs at
most two extractions at once and refuses images above 40 megapixels.

| Case | Peak memory (anonymous) |
|---|---|
| Web app and agent, no OCR | 188 MiB |
| One 12 MP photo | 862 MiB |
| One 39 MP photo | 964 MiB |
| Two 12 MP photos at once | 1,391 MiB; killed at a 1 GiB limit |
| Two 39 MP photos at once | 1,699 MiB |

## Decision

**A custom instance type: 1/2 vCPU, 2 GiB (`memory_mib: 2048`), 8 GB disk.** CPU and disk stay as in `standard-1`.

## Options considered

- **Keep `standard-1`.** More headroom, twice the memory price.
- **`basic` (1/4 vCPU, 1 GiB).** Two ordinary phone photos at once kill the app, and with it any agent run in progress.
  At 1/4 vCPU the first receipt took 94 seconds and the agent needed 76 seconds to start.

## Consequences

- An awake hour costs half as much memory.
- About 350 MiB is left in the worst measured case. Measure again before raising the number of parallel extractions or
  the pixel limit, or before adding embeddings to the image.
- Not measured: a real model's longer conversations, scanned PDFs, and memory the Cloudflare VM itself needs.
- Rollback: set `instance_type` back to `"standard-1"` and deploy.
