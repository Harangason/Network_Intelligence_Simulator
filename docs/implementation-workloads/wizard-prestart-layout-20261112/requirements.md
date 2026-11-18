# Wizard pre-start layout restoration

Request: restore complete layout before START and deliver tested change to canonical production.
Root cause: pre-start branch renders only description and blockers, while full summary and nine cards exist only for submittedContext. Existing 40-line local addition is preserved as the starting point and completed here.
Owner: PROJECT_PRODUCT; first failing layer: agent-chat-core.tsx pre-start JSX. Screenshot supplied by user and git blame 47177540 identify this branch.

| Requirement | Implementation / planned evidence |
|---|---|
| Complete pre-start summary, equipment, context and nine cards | Reuse existing wizard CSS and canonical draft state; isolated browser assertions and screenshot |
| No fictitious execution | Explicit pre-start 0% / not started; existing workflow remains authoritative after START |
| Blockers, navigation and start authority preserved | Existing handlers/disabled conditions; ready and blocked isolated intake tests |
| Identity, scope, permission and revision boundaries | Existing project state, backend commands and persistence unchanged; no added writes or parallel store |
| Sources and unknowns | Existing parsed preview and source review notice; no invented device identities, fallback industry or results |
| Retry, audit, conflict and persistence | Existing implementation unchanged; full mandatory gate covers these paths |
| Recovery and operation | Exact image via release-and-deploy.py, PASS receipt, readiness, image/source identity; rollback retained |
| AI retrieval, embeddings, model roles | Not applicable: deterministic presentation only; no model or index changes |

Production tests that mutate project data remain forbidden. Production functionality is checked read-only in the existing project, with UI navigation only if needed. No simulation/results direct-delivery exception applies to this wizard.
