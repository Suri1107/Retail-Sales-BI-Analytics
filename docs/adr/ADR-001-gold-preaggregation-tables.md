# ADR-001: Indexed Gold Pre-Aggregation Tables (`gold_agg_*` + Migration `010b`)

- **Status:** Accepted
- **Milestone:** 17D
- **Related Artifacts:** `sql/migrations/010_*`, `sql/migrations/010b_*`, `v_gold_*`

## Context
Cold analytical queries against the 10 baseline `v_gold_*` views over `541,877` Silver records scanned and aggregated raw transactional rows at read time, resulting in **66–70 second** cold dashboard latencies and failing the `< 3s` SLA.

## Decision
Introduce indexed summary tables (`gold_agg_*`) scoped by `tenant_id`, `dataset_id`, `upload_id`, and `fencing_token`, refreshed atomically at dataset activation time, and switch the live `v_gold_*` views via Migration `010b` after backfill and financial reconciliation pass.

## Consequences
- **Positive:** Cold analytical query latency dropped from **66–70s** to **11.8–638.7 ms** with zero financial discrepancies across `541,877` Silver rows and preserved `v_gold_*` API contracts.
- **Trade-off:** Dataset activation incurs a bounded pre-aggregation step, mitigated by decoupling SKU co-purchase affinity (see ADR-004).
