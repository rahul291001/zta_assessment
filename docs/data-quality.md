# Data-quality traps in ZTA exports and how the pipeline handles them

| # | Trap | Handling |
|---|------|----------|
| 1 | `TestId` is a string in some records and an int in others | Normalised to `original_id` (str); `original_id_type` kept; reconciliation checks both |
| 2 | `TestResultSummary` counts only Pass+Fail+Error+Investigate per pillar | Recomputed and compared per pillar (`reconcile.py`) |
| 3 | Tests present in logs but absent from the report JSON | `log_only_tests.json`; never counted in the report total; disjointness checked |
| 4 | Log `Status: Pass` is logged for skipped tests too | Log status is never read; only the `Skipping test:` reason is used |
| 5 | "Failed" results that are retrieval errors, placeholders or licence messages | Evidence-basis rules (WP2, in progress; currently hand annotations in catalogue v0.1) |
| 6 | Vacuous passes (no objects in scope) and not-applicable passes (not hybrid) | Same as 5; tenant facts from `raw_inventory.json` support the rules |
| 7 | Licence inference is indirect (no subscribedSkus in the export) | Applicability `Unknown (licence)`; never assumed |
| 8 | Conflicting results between tests | To be surfaced explicitly in the evidence-quality view |
| 9 | Junk files (`__MACOSX`, `.DS_Store`, `._*`) | Skipped during discovery and listed in `manifest.json` |
| - | Report file name not reliable | Report identified by content (`Tests` list of `TestId` records) |
| - | UTF-8 BOM in PowerShell-written JSON | Read with `utf-8-sig` |
