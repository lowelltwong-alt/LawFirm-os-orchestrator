# LawFirm OS Orchestrator

[![CI](https://github.com/lowelltwong-alt/LawFirm-os-orchestrator/actions/workflows/ci.yml/badge.svg)](https://github.com/lowelltwong-alt/LawFirm-os-orchestrator/actions/workflows/ci.yml)
![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue)
![Synthetic data only](https://img.shields.io/badge/data-synthetic%20only-success)

**An AI workflow engine for law firms where every model output is a proposal, every step is gated, and every run leaves a tamper-evident evidence packet a human can audit.**

Most agent demos show what a model can do. This project is about what a model is *allowed* to do, and how you prove afterwards what it actually did. In legal work an unexplained answer is a liability, so the orchestrator is built around three rules:

1. **The model proposes, it never decides.** Output must fit a strict schema and an allowlist of routes that the orchestrator does not own and cannot invent.
2. **The run fails closed.** If the pinned contract drifts, an agent identity or prompt hash does not check out, or the data is not marked synthetic, the run stops with a reason code.
3. **Every run produces evidence.** Inputs, the request, the response, each gate decision, and the contract pin are written to a local packet whose files are hashed into a manifest.

Everything here runs locally on synthetic data. There are no live model calls, no network calls, and no real client or matter data. The classifier is a deterministic mock on purpose: the subject of this repo is the control system around the model, which is the part that has to be right before a real model is plugged in.

## Quickstart

One clone, about a minute, Python 3.11 or newer:

```bash
git clone https://github.com/lowelltwong-alt/LawFirm-os-orchestrator.git
cd LawFirm-os-orchestrator
python -m pip install -e ".[dev]"
python scripts/quickstart_demo.py
```

The demo classifies one synthetic event, builds its evidence packet, re-verifies every file hash, then edits one file in a scratch copy to show that tampering is caught:

```text
1. Input: one synthetic exception event
   id:       syn-2026-0001
   summary:  Synthetic workflow escalation example
   facts:    deadline reminder failed; approval not present

2. Proposal from the deterministic mock classifier (a proposal, never a decision)
   route:        route.workflow_escalation.v1
   event class:  workflow_escalation
   severity:     medium
   confidence:   0.9
   human review required: yes

3. Gates the run had to pass
   [pass] AgentIdentityGate (agent_identity_ok)
   [pass] RevocationGate (revocation_ok)
   [pass] ToolAuthorityGate (tool_authority_ok)
   [pass] PromptIntegrityGate (prompt_integrity_ok)
   [pass] route_registry_check
   [pass] route_event_pair_check
   [pass] evidence_completeness

5. Evidence packet
   directory:    .lawfirm-os-orchestrator/quickstart/runs/run_.../evidence
   files:        15 hashed files plus manifest.json

6. Integrity
   Re-hashed every file against manifest.json: all match.
   Edited classification_result.json in a scratch copy and re-verified: tampering detected.
```

Open `packet.json` in the printed directory to read the full record. The demo uses the bundled fixture copy of the contract (`--agent-control-source local-fixture`), which is why it needs no other repository.

## How a run works

```mermaid
flowchart LR
    A[Synthetic event] --> C[Load pinned contract<br/>and verify its hash]
    C --> B{Synthetic-only<br/>policy gate}
    B --> D{Identity, revocation,<br/>tool authority,<br/>prompt integrity gates}
    D --> E[Mock classifier<br/>returns a proposal]
    E --> F{Strict schema and<br/>route allowlist checks}
    F --> G[Append-only<br/>JSONL ledger]
    G --> H[Evidence packet<br/>with hashed manifest]
    C -. fail .-> X[Stop with a reason code]
    B -. fail .-> X
    D -. fail .-> X
    F -. fail .-> X
```

The "contract" is the list of valid routes, event classes, prompts, and tool permissions. It lives in a separate repository, [LawFirm-os-semantic-substrate](https://github.com/lowelltwong-alt/LawFirm-os-semantic-substrate), and this repo pins one exact commit of it in `contracts.lock.json`. The orchestrator reads that contract and can never write to it, so the code that executes work cannot quietly redefine what the work means.

| Where | What it does |
| --- | --- |
| `src/lawfirm_os_orchestrator/commands/` | CLI commands, starting with `classify-exception` |
| `src/lawfirm_os_orchestrator/policy/` and `security/` | The gates: identity, revocation, tool authority, prompt integrity |
| `src/lawfirm_os_orchestrator/substrate/` | Read-only contract loading and hash-lock validation |
| `src/lawfirm_os_orchestrator/evidence/` and `ledger/` | Evidence packets and the append-only run ledger |
| `src/lawfirm_os_orchestrator/autonomy/` and `harness/` | Red/yellow/green authority decisions for proposed actions |
| `evals/` | Offline, deterministic evals with gold labels |
| `tests/` | 217 tests, including safety regressions that try to break the gates |

## Tests

CI runs on every push and pull request, on Python 3.11 and 3.13. It also runs the quickstart from a single clone and uploads the resulting evidence packet as a build artifact.

The full suite includes cross-repo contract tests, so it needs the contract repository checked out next to this one at the pinned commit:

```bash
# from the directory that contains LawFirm-os-orchestrator
git clone https://github.com/lowelltwong-alt/LawFirm-os-semantic-substrate.git
git -C LawFirm-os-semantic-substrate checkout "$(python -c "import json; print(json.load(open('LawFirm-os-orchestrator/contracts.lock.json'))['contract_sha'])")"

cd LawFirm-os-orchestrator
python scripts/run_full_pytest.py
python scripts/check_safety.py --stdout json
```

Use `python scripts/run_full_pytest.py` for full or focused pytest runs, for example `python scripts/run_full_pytest.py tests/test_quickstart_demo.py -q`. Direct pytest invocation is blocked by `config/validation-runtime-policy.yaml` so local and agent validation always gets the required 3600 second timeout ceiling.

The underlying command the demo wraps can also be run directly:

```bash
python -m lawfirm_os_orchestrator classify-exception \
  --input examples/synthetic_exception_event.json \
  --substrate tests/fixtures/substrate \
  --agent-control-source local-fixture \
  --lake-mode disabled \
  --stdout json
```

Without `--agent-control-source local-fixture` the command reads prompt, tool, and endpoint permissions from the sibling contract repository and fails closed if it is not there.

## What else is in here

Beyond the core classify-and-prove path, the repo contains later slices that follow the same rules:

- **Autonomy gate and harness selection.** A proposed action gets a red, yellow, or green authority decision, a hardness score, and a harness plan. Risk color controls authority, hardness controls how much checking is applied, and leverage controls priority.
- **Green-lane watcher.** Green (pre-approved) lanes are conditional. New signals can downgrade a lane to yellow or red, and only a human can restore green.
- **Inert task packets.** Build instructions are compiled for human review and are never executed by the tool.
- **Intake owner-review packets.** Synthetic intake, budget, and carrier-rejection workflows are packaged for attorney review with no write authority.

The rest of this README is the detailed reference for those surfaces and for the governance rules contributors and AI agents must follow. `AI_WORK_START_HERE.md` is the entry point for AI-assisted work.

---

# Reference

Canonical machine name: `LawFirm-os-orchestrator`. Human label: Law Firm OS Orchestrator. Plane: execution. Consumes the substrate `LawFirm-os-semantic-substrate` read-only via the canonical orchestrator manifest at `manifests/contract_manifest.v1.json`. For sibling-repo names and authority order across repos, see the substrate's `governance/CROSS_REPO_MAP.md` and this repo's `docs/CANONICAL_ROUTE_MAPPING.md`.

The MVP is a synthetic-only, local-first, contract-locked evidence-packet factory.

```text
synthetic input
-> pinned Semantic Substrate manifest
-> deterministic route/event-class allowlist validation
-> deterministic mock classifier
-> strict structured-output validation
-> append-only JSONL ledger
-> local evidence packet directory
-> Exception Lake disabled or dry-run by default
```

PR02 adds deterministic local autonomy classification and harness selection:

```text
local action descriptor
-> autonomy gate
-> red/yellow/green decision
-> hardness score
-> leverage scorecard
-> harness selector
-> local harness plan artifact
```

This is execution-plane support only. Risk color controls authority, hardness controls harness depth, and leverage controls priority. Stakes-sensitive escalation is roadmapped for PR07.

PR03 adds deterministic green-lane assumption watching:

```text
green-lane passport
+ local assumption records
+ local signal records
-> assumption mapper
-> red/yellow trigger detector
-> local reclassification recommendation
```

Green lanes are conditional. Signals may downgrade green to yellow or red, but agents may not restore green authority.

PR04 adds inert Codex task packet generation. Packets compress iteration context into local build instructions, but they do not execute Codex, Git, patches, tests, tools, models, network calls, Substrate writes, or Exception Lake writes.

## Where this fits

This is one of seven repositories that together sketch an operating system for a law firm that uses AI under supervision. Each one runs on its own with synthetic data.

| Repository | What it does |
| --- | --- |
| [LawFirm-os-semantic-substrate](https://github.com/lowelltwong-alt/LawFirm-os-semantic-substrate) | The shared contracts: schemas, vocabularies, and governance rules the others pin to |
| [LawFirm-os-intake](https://github.com/lowelltwong-alt/LawFirm-os-intake) | Reads a new case package and prepares a budget proposal for human review |
| [LawFirm-os-orchestrator](https://github.com/lowelltwong-alt/LawFirm-os-orchestrator) | Runs gated AI workflows and writes an evidence packet for every run |
| [LawFirm-os-legal-knowledge-runtime](https://github.com/lowelltwong-alt/LawFirm-os-legal-knowledge-runtime) | Checks documents before indexing and assembles context bundles with provenance |
| [LawFirm-os-exceptions-lake-runtime](https://github.com/lowelltwong-alt/LawFirm-os-exceptions-lake-runtime) | Stores the moments a workflow fails or escalates, as evidence that can be trusted |
| [LawFirm-os-skills-registry](https://github.com/lowelltwong-alt/LawFirm-os-skills-registry) | Screens agent skills for security problems before they can be installed |
| [law-firm-digital-twin](https://github.com/lowelltwong-alt/law-firm-digital-twin) | Simulates a traditional firm and an AI-first firm on the same lawsuit, blind |

## Safety boundaries

- no real client data;
- no real matter data;
- no production connectors;
- no Semantic Substrate writes;
- no route/event-class invention;
- no Exception Lake writes by default;
- no free-form model text parsing fallback;
- no live model calls in the MVP;
- no scheduled jobs;
- no live Research Radar collection, external APIs, or autonomous research execution;
- contract-lock validation is fail-closed on SHA drift or missing required manifest fields, including `policy_bundle_id`.
- autonomy and harness outputs are local orchestrator records only, not canonical substrate schemas.

## Governance Dependency-Map Mirror

This repo carries `.ai/control/governance-dependency-map-mirror.json` as a local mirror of the upstream governance dependency map in `LawFirm-os-semantic-substrate/registry/governance-dependency-map.json`.

If governance-facing Orchestrator files change, check the upstream governance dependency map and update the local mirror, AI work router, AI table of contents, README, validator, and tests when affected. The mirror is downstream enforcement only; it cannot override Semantic Substrate governance, create canonical route or event authority, authorize external writes, or turn workflow convenience into legal/compliance authority.

## Intake Orchestrator Adoption Review

`registry/intake-orchestrator-adoption-review-registry.json` is a candidate-only owner review docket for intake-to-budget workflow ownership and carrier rejection capture/appeal ownership. It is validated by `scripts/validate_intake_orchestrator_adoption_review.py`.

The docket keeps all carrier rejection capture future-facing and fail-closed: email and portal channels are disabled now, every future notice must land in a deterministic known bucket or `unknown_or_new_rejection_pattern`, appeals require human authorization, appeal results append outcome records, and Exception Lake handoff stays disabled or validate-only until owner contracts are promoted.

`lawfirm-os-orchestrator intake prepare-owner-packet` is the first candidate execution slice for that docket. It reads a synthetic local request, writes a local owner-review packet, classifies carrier rejection notices into known buckets or the unknown bucket, compares budget phases/tasks to actuals, records human-pause and budget-precondition blockers, and emits a Lake handoff preview with no write authority. See `docs/INTAKE_OWNER_REVIEW_PACKET.md`.

`lawfirm-os-orchestrator intake build-lake-admission-review-packet` is the next local slice. It reads the owner-review packet, verifies the packet hash and no-write Lake preview, then emits a candidate Exception Lake owner-review packet with proposed record-family summaries, idempotency keys, source-hash status, and admission blockers. It still performs no Lake write, SQLite write, raw-payload storage, budget submission, appeal submission, route creation, or event-class creation. See `docs/INTAKE_LAKE_ADMISSION_REVIEW_PACKET.md`.

`lawfirm-os-orchestrator intake run-vertical-slice-demo` is the no-write cross-repo proof path. It checks required sibling governance/readiness surfaces, builds the owner-review packet, builds the Lake admission-review packet, and writes a local attorney-review demo report. It is synthetic-only, non-authoritative, and blocked pending attorney/owner review; it performs no model call, connector call, external write, Semantic Substrate write, Exception Lake/SQLite write, budget submission, matter opening, conflict clearance, route creation, or event-class creation. See `docs/INTAKE_NO_WRITE_VERTICAL_SLICE_DEMO.md`.

## Litigation Simulation Adapter Planning

`docs/LITIGATION_SIMULATION_ADAPTER_EXECUTION_PLAN.md` records a future, no-write adapter plan for Albers/ALS-style litigation simulator tools. It consumes the Substrate simulator and real-work shadow-mode gates read-only. No connector, simulator call, model call, real-data path, trial-strategy reliance, settlement authority, external write, Lake/SQLite write, or production automation is authorized.

## Substrate consumption

The orchestrator loads contracts from a pinned substrate checkout in this order:

1. `manifests/contract_manifest.v1.json` — canonical orchestrator-facing manifest. Required keys: `manifest_id`, `manifest_version`, `policy_bundle_id`, `canonical_schema_keys`, `registry_refs`, `governance_refs`. Loading fail-closes if absent or missing required fields.
2. `registry/exception-route-registry.json` — canonical `route_id`/`event_class` authority.

`policy_bundle_id` is required from the manifest and must not be silently defaulted. See the substrate's `governance/ORCHESTRATOR_BOUNDARY.md` for the full contract.

The substrate is pinned in `contracts.lock.json`. Lock fields:

- `contract_repo: LawFirm-os-semantic-substrate`
- `contract_ref_type: git_sha`
- `contract_sha: <substrate commit>`
- `generated_at: <ISO8601>`
- `generated_by: LawFirm-os-orchestrator`

## Decision-model gates

The orchestrator consumes, but does not own, the Semantic Substrate AI strategy and decision-model doctrine:

- `../LawFirm-os-semantic-substrate/governance/AI_STRATEGY_DOCTRINE.md`
- `../LawFirm-os-semantic-substrate/governance/DECISION_BOTTLENECK_AND_DECISION_MODELS.md`
- `../LawFirm-os-semantic-substrate/registry/decision-model-registry.seed.json`
- `docs/ai-workflow/decision-model-gates.md`
- `docs/decisions/ADR-002-ai-strategy-and-decision-bottleneck.md`

## First throughput metric

Accepted, contract-locked proposed exception packets per reviewer hour.

## PR02 local autonomy and harness commands

```bash
python -m lawfirm_os_orchestrator classify-autonomy \
  --action path/to/action.json \
  --out .lawfirm-os-orchestrator/autonomy/latest.json \
  --stdout json

python -m lawfirm_os_orchestrator select-harness \
  --autonomy .lawfirm-os-orchestrator/autonomy/latest.json \
  --scorecard path/to/scorecard.json \
  --out .lawfirm-os-orchestrator/harness/latest.json \
  --stdout json
```

These commands do not run Git, patch files, call models, call networks, write to the Semantic Substrate, or write to the Exception Lake.

## PR03 local green-lane watcher command

```bash
python -m lawfirm_os_orchestrator watch-green-lanes \
  --signals path/to/signals.json \
  --lanes path/to/green_lanes.json \
  --out .lawfirm-os-orchestrator/autonomy/watch.json \
  --stdout json
```

This command reads local files, writes a local JSON artifact, and can only recommend unchanged, yellow, or red lane status. Human approval is required to restore green.

## PR04 inert Codex task packet command

```bash
python -m lawfirm_os_orchestrator generate-codex-task \
  --opportunity path/to/opportunity.json \
  --scorecard path/to/scorecard.json \
  --autonomy path/to/autonomy.json \
  --harness path/to/harness.json \
  --out .lawfirm-os-orchestrator/harness/codex_task_packet.json \
  --stdout json
```

The packet is a local artifact for human review. Risk color controls authority; hardness and leverage can change review detail, never authority.

## AI Strategy Doctrine Dependency

- Orchestrator consumes AI strategy doctrine from `../LawFirm-os-semantic-substrate/governance/AI_STRATEGY_DOCTRINE.md`.
- Orchestrator may use Legal Context Bundles as pre-model context artifacts.
- Orchestrator emits Evidence Packets as post-model runtime evidence.
- Orchestrator must not define canonical strategy doctrine, context-quality schemas, entropy metric IDs, institutional-knowledge authority, route IDs, or event classes.
- Orchestrator must fail closed or escalate when context quality, provenance, privilege, permission, contract pin, or prompt integrity is insufficient.
