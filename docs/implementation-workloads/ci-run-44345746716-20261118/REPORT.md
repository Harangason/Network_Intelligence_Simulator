# CI run 44345746716

Cause: frontend test 215 expected Windows CRLF character length 11578; GitHub Linux checkout contains LF length 10791. Exactly 787 CR characters explain the difference. The LF-normalized fixture content hash is identical to the Git blob: 3ad240e0beb2634a09e802163bba27378fec03a55f01a3c2c6b1b27cd627ac4d.

Original CI: 39 storage tests PASS; TypeScript PASS; frontend 744 PASS / 1 FAIL; later release stages not reached. Original uploaded ZIP verified against SHA256 fc18fca645b5ad689cf1603b57766ed7bf9a3d0b727e0770d8b785de403205fc and preserved.

Repair: test-only canonical LF content assertion plus SHA256; exercise both LF and CRLF, raw and attachment-prefixed text. All original semantic assertions retained. Original fixture, neu9 source, runtime code and workflow unchanged.

Validation: targeted test PASS; same recursive discovery as release gate (86 files): 745 PASS, zero failures/skips. Local Windows validation, not a GitHub/Linux rerun or full release PASS.

Node20 action-runtime deprecation and ubuntu-latest migration are separate maintenance warnings. The failed runner already used Ubuntu26.04.1 and app Node22.23.5. No warning-driven version changes were needed to repair this assertion.

Delivery: local test correction only. Not committed/pushed; GitHub run remains FAIL. No application deployment, Docker action or LLM invocation performed. Future CI must run the corrected revision; rerunning the old commit does not contain this fix.
