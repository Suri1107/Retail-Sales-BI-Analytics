# ADR-004: Decoupled Resumable Chunked SKU Co-Purchase Affinity

- **Status:** Accepted
- **Milestone:** 17D
- **Related Artifacts:** `sp_refresh_tenant_affinity_chunk`, `v_gold_product_affinity`

## Context
Computing full invoice-basket SKU self-joins synchronously during dataset activation or summary backfill caused long-running queries (`>600s` on `541,877` rows) and MySQL `Error 2013` read timeouts.

## Decision
Remove product affinity from synchronous dataset activation and backfill. Deploy the six core `gold_agg_*` summaries independently, and execute SKU co-purchase affinity as a separate, resumable background job via `sp_refresh_tenant_affinity_chunk` with progress tracking.

## Consequences
- **Positive:** Dataset activation completes reliably without HTTP or MySQL read timeouts, while preserving full product affinity coverage once background chunking finishes.
- **Trade-off:** Affinity views may briefly report pending status immediately after a large upload until background chunks complete.
