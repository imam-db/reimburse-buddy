# 0020. The container gets 1 GiB, and photos are shrunk before OCR

- Status: Accepted
- Date: 2026-12-25
- Replaces: [0019](0019-container-memory-2-gib.md), which never reached production.

## Context

ADR 0019 chose 1/2 vCPU and 2 GiB. Cloudflare rejected the deploy: custom instance types need at least 1 vCPU, and its
[changelog](https://developers.cloudflare.com/changelog/product/containers/) asks for at least 3 GiB per vCPU.
Production stayed on `standard-1` (4 GiB). The app is hardly used, so the owner prefers the smallest bill over speed.

`basic` (1/4 vCPU, 1 GiB) failed in ADR 0019 because two phone photos were read at once, each kept in memory in full.

## Decision

**Instance type `basic`, made to fit by three changes to the RapidOCR path:**

- A photo or rendered PDF page is shrunk to at most 2000 px on its longest side and 2 megapixels before OCR. A JPEG is
  decoded at the reduced size.
- One extraction at a time instead of two; the next upload waits.
- One OCR thread. On 1/4 vCPU, more threads spend the CPU waiting for each other.

Measured with the production image at 1 GiB and 1/4 CPU, no swap, an agent run (scripted model) waiting for approval:

| Case | Peak memory | Time |
|---|---|---|
| First receipt after a start (small sample) | 372 MiB | 83 s |
| 12 MP photo | 562 MiB | 84 s |
| Small sample again | 425 MiB | 15 s |
| Agent start | 188 MiB | 134 s |

With only the 2000 px limit, a 39 MP JPEG, a 39 MP PNG and a two-page scanned PDF all peaked below 850 MiB. Before the
change, a 12 MP photo did not finish within the 400-second test. The fields read from the sample receipts, also scaled
up to 12 and 39 MP, were as often right as before: 36/38, 33/33, 33/33.

## Options considered

- **1 vCPU and 3 GiB**, the smallest custom type: faster, three times the memory price.
- **`standard-1`**: proven, four times the memory price.
- **Shrinking in the browser.** Saves upload time, but the server cannot rely on it.

## Consequences

- An awake hour costs a quarter of the memory it did.
- Reading a receipt and starting the agent take one to two minutes. If people start using the app, move back up.
- Very small print on a large photo may be harder to read; the samples do not cover it.
- Not measured: long conversations with a real model, and memory the Cloudflare VM itself needs.
- Rollback: set `instance_type` back to `"standard-1"` and deploy. The photo changes can stay.
