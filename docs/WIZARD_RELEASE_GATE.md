# Wizard verification and release

The product stack on ports 13500/15050 is never a test target. Run SQL tests with
`backend/.venv/Scripts/python.exe scripts/run-isolated-tests.py -- backend/tests -q`
(use the corresponding virtual-environment Python on Linux). The launcher owns a
random PostgreSQL container, database and loopback port and removes that container
after pytest, including on failure. Test collection rejects product DSNs before
test imports. Each test also receives an independent project context and runtime.
Cutover scenarios additionally use a child process and a separate canonical
disposable database: the suite's regular background readers may remain active.
The production guard still rejects external client sessions without terminating
them; a real connected-client negative case verifies that boundary.

## Production candidate

Install frontend dependencies with `npm ci --prefix frontend`, install Chromium
with `npx playwright install --with-deps chromium` from `frontend`, then run:

```text
python scripts/run-release-gate.py
```

The gate runs TypeScript, frontend tests and the full isolated backend suite. It
builds a production image once, records its immutable image ID and source
manifest, and starts that image with a disposable database and runtime. It runs:

- A new small request entered into the real six-page browser wizard, with real
  proposal approval, nine workflow stages, reload and application restart.
- Two non-automotive Raspberry Pi temperature/valve requests using I2C and
  Modbus RTU: real model/routing/topology review and preservation, followed by
  an actionable native parameter-evidence block. This is not nine-stage
  simulation proof for unqualified devices. The unqualified request must first require
  explicit device connections; selecting one device must not silently assign
  that connection to the rest. Local controller outputs remain explicit
  non-routed FUNCTION_OUTPUT messages. ALL-scope evidence may exclude only those
  exact signal IDs; measurements, feedback and actuator commands remain covered.
- The captured 50-controller / 250-sensor / 250-actuator request with separately
  labelled virtual device-connection review, submitted through the normal START
  API and continued through the real wizard review UI. Its recorded
  specification and original project/run provenance live in `frontend/e2e/fixtures`.
  A semantic manifest compares all 1404 original signal definitions and encodings,
  both in an early isolated model regression and in the browser workflow.
  A real running simulation is killed through an isolated application restart;
  the same persisted job must resume and complete with full scope evidence.
- AMEND transport failures, an accepted operation whose response is lost, and
  a competing client's real revision conflict. Input survives rejection and the
  retry uses the correct operation/revision identity. These fault tests never
  fabricate a successful write response.
- An amendment after real model approval adds an explicitly owned sensor through
  a new review and apply, preserves the existing network identities and completes
  the remaining workflow with actual ALL-scope simulation evidence.
- Independent HTTP acceptance for small and large requests, including physical
  topology/scene identity, real persisted simulation jobs, trace events and
  complete ALL-scope route/network/signal evidence.

Nine-stage browser and HTTP acceptance insert no generated model rows directly,
and no successful write response is mocked in those acceptance cases. Separate
UI contract tests use explicitly labelled controlled analysis/planning responses;
these do not count as native inference, persistence or nine-stage acceptance.
The raw sample-file preview additionally uploads the byte-preserved historical
`neu 9.txt` source as `document-preview-example.txt`, traverses equipment and final
status, and verifies that declared scope is not presented as concrete generated
devices. Both the neutral filename and `neu 9.txt` retain the complete equipment UI,
including counts, communication systems and an empty cluster state. Function host review appears once actual source facts exist; empty placeholder cards are absent.
Document analysis starts only after explicit source acceptance; controlled
transport failure verifies one attempt, retained source, explicit retry and a new
attempt for a changed source. Review/adoption remain explicit in the equipment
step; typed handoff coverage verifies function-host assignment there. START is
never automatic. The raw parser cases isolate model transport failures so they
continue to verify literal unresolved scope independently of inference.
This case is source-preview coverage, not native model or Original acceptance.
The large and amendment positive fixtures separately supply explicitly reviewed
virtual LIN and IPv4/UDP Ethernet serializer profiles through the normal parameter API.
Ethernet declares the actual upper-layer payload and 28 header bytes (IPv4 20 + UDP 8);
a conflicting MAC-client/zero-header declaration remains rejected. The large fixture
retains its captured source and graph, supplemented by two explicitly labelled
test-operator review fields for virtual device connections. Unqualified sensor
ports and generic actuator coverage ports are selected explicitly; the original
1404-signal encoding manifest remains unchanged. This qualifies the reviewed
virtual scenario, not autonomous completion of the unreviewed original request.
The fixture is recorded
in `frontend/e2e/fixtures/virtual-lin-profile.json` and
`frontend/e2e/fixtures/virtual-ethernet-profile.json`; their software channel assumptions
are not evidence of real transceivers, wiring, LDF deployment, physical conformance
or a SOME/IP application codec. Clock-only and unqualified device inputs are tested as blocked paths.
Warnings are not automatically functional success: simulation acceptance requires
PASS conformance, zero failed routes and no missing scope evidence. Failure
preserves logs, Playwright trace/screenshot/video and a FAIL receipt. A source
change during the run invalidates release. The source identity is captured before
unit tests and must match both the immutable image and the final working tree.
CI runs the same command.

Local acceptance and CI use the Chromium revision pinned by Playwright. Browser
profiles are created inside the gate's disposable output directory; a system
Chrome override is ignored by the release gate. This keeps browser behavior and
failure-artifact cleanup reproducible across diagnostic and acceptance runs.
The image build also compares every installed Python package with the exact
runtime lock; adding an unpinned transitive dependency fails the build.

Browser continuation permits 240 seconds without a new contiguous completed
workflow stage for the same project, run and request revision. Advancing that
completion frontier starts the next section; a heartbeat, retry, restart, label
change or repeated completion cannot extend it. A distinct successful manual
approval starts a new continuation section, with its separate 180-second write
limit. The whole browser case remains limited to 20 minutes. Clock regressions
verify these boundaries. A workflow HTTP 413 or the underlying engineering API
error page fails acceptance even when the wizard overlay remains functional.

## Coverage levels

The wizard-persistence browser case creates a project through the real gallery,
saves original input and a later questionnaire step, closes/reopens it through
the gallery, restarts only the labelled disposable application, and restores it
from a fresh browser context through a plain project link. It verifies retained
source/notes/name, no implicit analysis/START and an unchanged empty canonical
model. This is draft-persistence coverage, not native inference or simulation
completion. Existing nine-stage acceptance remains mandatory.

These are test definitions, not a claim that a particular candidate has passed.
The candidate's receipt and reports supply execution evidence.

| Failure or contract | Verification level |
| --- | --- |
| Real new small request, all nine stages, finish | Browser, real backend/MCP/PostgreSQL |
| Non-automotive I2C and Modbus RTU control projects | Browser, real review/apply and canonical model preservation; native parameter-evidence gate identifies missing fields and their editor while actual device evidence is absent; no simulation claim |
| Exact confirmed large specification and all original signal encodings | API start, browser review/apply, canonical semantic manifest |
| Reload after model commit, restart after routing commit | Browser with persistent isolated runtime |
| Crash during a running simulation, same job identity and full traces | Browser plus real isolated container kill/restart |
| Generation worker restart/lease recovery | Service/SQL regression with old process identity; not a real browser-time kill |
| Approval/apply failure and lost response | SQL transaction rollback and client reconciliation regressions; not a kill inside a commit |
| Duplicate START/CONTINUE and repeated apply | Durable command/SQL idempotency tests and HTTP acceptance |
| Project isolation and stale responses | API/SQL authority and frontend client tests; no full browser project-switch scenario |
| Amendment after apply, existing identities retained | Browser with real canonical delta and continued simulation |
| HMI output/local I/O ownership, original encoding and complete scope | Domain/service tests plus large semantic golden and browser/HTTP ALL evidence |

The gate deliberately does not describe service-level fault injection as browser
E2E. Tests for exact process-kill timing during generation and apply remain a
separate coverage limitation from the real simulation-crash scenario.

The gate emits `backend/test-output/release-gates/<id>/receipt.json`. Only PASS
receipts containing every required check can be deployed:

```text
python scripts/deploy-verified-release.py <receipt.json>
```

For local production delivery, use `python scripts/release-and-deploy.py`.
It reuses a complete PASS receipt only when source, Git revision and verification
inputs match the current checkout. If only verification inputs changed, it reruns
the full gate against an existing immutable image with the same application source
and Git revision. Otherwise it builds a new candidate once. After
deployment it checks the running immutable image, readiness and live source ID.
Use `--receipt <receipt.json>` to select an existing matching PASS explicitly,
or `--no-reuse` when a fresh gate is required (the exact-source image is still
reused; this flag invalidates test reuse, not image reuse). Failed candidates and historical
images remain subject to the audited retention policy in `scripts/release_storage.py`;
the delivery command never prunes Docker images.

On Windows, `start-networkis.ps1 -ReleaseReceipt <receipt.json>` preserves the
configured GPU/AI/runtime settings while deploying the verified image. A plain
`start-networkis.ps1` restarts the currently installed immutable image; it does
not rebuild edited source. Initial installation needs a verified receipt.
Direct deployment with a PASS receipt also compares the current checkout's
application source, release-test inputs and Git revision with that receipt.
When a candidate was tested in an isolated worktree, synchronize those inputs
with the canonical checkout before deployment. A PASS from an older worktree
cannot replace newer canonical corrections.

## Isolated development

`python scripts/run-release-gate.py --prepare` retains a disposable stack for
interactive diagnosis and returns its isolated URL in a PREPARED receipt.
Repeated preparation reuses the same healthy stack only when application source,
Git revision, image, isolated storage/network and AI endpoint agree. The existing
receipt remains PREPARED; reuse never constitutes a new test or release PASS.
An existing non-development PREPARED image can also be reused for a full gate;
the full gate still executes every required check. Direct gate calls select
existing exact-source images before considering a new build.

All gate calls hold one OS lock for the canonical checkout, independent of
`--output`. A concurrent call fails before building. At most one retained
diagnostic stack is allowed: `--prepare` and `--keep` refuse to create another
when old, stopped, unknown or orphaned test resources exist. Resume the existing
stack or archive and retire its exact receipt resources first; a new output
directory or an explicit `--image` does not bypass this bound. Normal full gates
use transient stacks and record cleanup failures as FAIL, preserving evidence
for reconciliation. No script automatically deletes historical images.

Bundle application repairs and run the relevant host/unit checks before building
the next candidate. Test-only and host release-tool changes require verification,
not a new application image. For retirement, record the explicit authorization,
fresh running/stopped-container inventory, production and rollback identities,
original receipts, logs and recoverable data/image archive hashes. Verify the
archive index, configuration and every referenced layer before exact image
removal with `docker image rm --no-prune`. Preserve active, PASS and unknown
images unless a separate applicable retention audit authorizes removal. Retiring
a PREPARED stack does not change its original receipt to FAIL or claim feature
delivery. The authorized 2026-10-21 cleanup is recorded in
`docs/implementation-workloads/test-stack-retention-20261021`; it does not grant
blanket permission to delete future PREPARED candidates.

`--development-base <existing-image>` can reuse installed dependencies only with
`--prepare`; the image is labeled as development and cannot pass a release gate.
Production images must be built using the Dockerfile and locked dependency files.
Never pass a development receipt to deployment and never point browser/HTTP tests
at the product URL. To inspect a failed gate's stack, use `--keep`; remove only
the exact container/network names recorded in that receipt afterward.

The workflow file is a repository check. Hosting-side required-check/branch
protection must also require `Wizard release gate / full-stack` before merging;
the repository cannot configure that remote policy by itself.


Source-bound wizard regressions also verify that reference options occur only in
project notes, retain their values while collapsed, and keep checkbox/text geometry
within the card. Catalog coverage compares all registered technology IDs with the
visible choices, preserves selection through Boolean/fuzzy filtering and navigation,
reports malformed queries, and keeps PLANNED/NOT_SUPPORTED entries disabled. Original
source wording is never evidence of permission to enable example device templates.
