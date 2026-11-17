# Executable analysis coverage contract

Use each mode's `coverage.yaml` as the editable source of coverage state. The schema is
`assets/schemas/coverage.schema.json`. `coverage.md` is generated on acceptance; existing
handwritten coverage is preserved once as `coverage-notes.md`.

1. Initialize the mode and set actual model source roots.
2. Run `analysis-start --mode MODE` before source inspection. It captures membership and
   content of scoped sources, including unignored new files, and creates an unassessed
   ledger only if none exists.
3. Inspect capability/registration families and fill the ledger below. Use the core
   coverage reasoning rules; a parser cannot determine whether the agent read enough.
4. Update facts, evidence ranges, views and gaps; run
   `analysis-accept --mode MODE --note 'What was inspected and what remains'`.
5. Render and perform separate visual/interactive acceptance. `coverage-check --mode MODE`
   reports coverage independently of rendering. Changed source membership/content blocks
   snapshot/package until reanalysis and acceptance.

Example capability fragment (the full ledger also contains the assessments and code review below):

```yaml
schema_version: 2
claim: partial
scope: Order submission and payment; other application capabilities not yet traced
areas:
  - id: orders
    source: repo
    paths: [src/orders/]
    obligation_refs: [submit]
discovery:
  - id: order_route
    source: repo
    path: src/orders/routes.py
    kind: entrypoint
    obligation_refs: [submit]
obligations:
  - id: submit
    capability: Order submission
    owner: orders
    core: true
    entrypoints: [POST /orders]
    outcomes: [Accepted order or error]
    state_owners: [Order repository]
    contracts: [PaymentGateway]
    failure_paths: [Payment failure; cancellation still unassessed]
    evidence_refs: [ev_submit]
    view_refs: [checkout]
    code_detail: order_logic class view shows the facade and payment contract
    diagram_needs: [class, sequence]
    status: partial
    gaps: [Cancellation and retry implementation not inspected]
```

Statuses are covered, partial, unassessed, unknown, excluded-with-reason. Covered rows need
nonempty entry/outcome/state/contract/failure descriptions, registered evidence, existing
views and a code-detail decision. State non-applicability explicitly with its reason.
Exclusions require a reason and cannot silently exclude a core obligation. Every discovery
item references obligations or explains a scope exclusion. Every candidate file needs an
area classification before a complete claim. Areas are path/prefix/glob mappings, not a
claim that every statement in a directory has been understood.

`complete` is rejected when obligations/discoveries/areas, diagram assessments or code
focus have gaps, or files remain unclassified. `partial` remains deliverable with named gaps. The page shows covered/total
capabilities, not a percentage inferred from file or diagram counts. Check output separates
analysis_status, render_status and interaction_status.

Source inventories use Git tracked/unignored files when available, otherwise filesystem
traversal. Generated docs/architecture, .cache, .agents, .codex, .git, __pycache__, .venv and
node_modules are omitted from the automatic scan. Include required generated/ignored source
as a separate declared source root and document the scope; do not hide unresolved submodules
or external symlinks as analyzed code. Missing sources block a complete claim. Git failure
other than a non-repository result is an error. No checkout/fetch/index changes are performed.

The receipt binds the inventory and coverage bytes; it is an inspection record, not proof
of semantic completeness. New files first become changed/unclassified; contract consumers
must be retraced according to the update workflow before acknowledging the new inventory.

## Diagram assessment schema (coverage v2)

`analysis-start` initializes all 12 keys under `diagram_assessments`. The full schema
is `assets/schemas/coverage.schema.json`; the normative decision procedure and evidence
sources are in [view selection](../diagram-selection.md). Never delete a type to hide a gap.

Each key (`context`, `container`, `component`, `class`, `sequence`, `landscape`, `deployment`,
`dynamic`, `activity`, `state`, `er`, `data-flow`) has:

- `decision`: required / covered-by-other / not-applicable / unassessed / insufficient-evidence.
- `question`, `rationale`: the scoped architectural question and inspected reason.
- `evidence_refs`: registered code/config/requirement evidence for assessed decisions.
- `obligation_refs`: capability IDs whose questions this decision addresses.
- `view_refs`: own-kind view IDs for required; concrete alternative view IDs for covered-by-other;
  empty for not-applicable. Unresolved rows may reference partial work but retain a gap.

The first five kinds are mandatory and must use `required` with actual views even in a
partial delivery. `required` for any other kind also demands its drawing. Every capability's
`diagram_needs` lists the kinds needed to answer its questions. A covered capability must
link matching assessed views; a diagram elsewhere in the system is not sufficient.
Optional `unassessed`/`insufficient-evidence` rows remain visible gaps and prevent complete.
`project.yaml.coverage` continues to track drawing/rendering state; it is not the new
assessment ledger and must not be used to convert missing analysis into non-applicability.

## Core logic and security-related code

`code_review` contains:

- `security_status`: identified / not-identified / unassessed.
- `rationale`, `evidence_refs`: inspected scope and why it contains or lacks code needing
  security-focused explanation. `not-identified` is scoped selection, not a security verdict.
- `security_obligation_refs`: capabilities with identified risk-related code.
- `targets`: each has `ref`, `symbol`, `role` (core-logic / security-risk), `rationale`,
  `evidence_refs`, `view_refs` (class diagrams), `obligation_refs`.

Example target fragment:

```yaml
ref: entity:submission
symbol: orders.py:submit
role: security-risk
rationale: Repeated requests cross the payment-integrity boundary; inspect enforcement.
evidence_refs: [ev_submit]
view_refs: [order_logic]
obligation_refs: [submit]
```

Use `entity:ID` or `local:VIEW:ID` that is actually drawn in each referenced class view.
One object can have both roles via separate target rows. At least one core-logic target
is mandatory. Each core capability needs code detail before being called covered; all
identified security-risk capabilities must have security-risk targets. Unassessed risk
scope is a gap. Inspect symbols and native diagram content: reference validation cannot
prove that a named class captures the behavior correctly.

## Upgrading existing coverage

Run `analysis-start` on a v1 ledger. It preserves existing obligations, decisions and scope,
upgrades to v2, adds all-kind assessments, code review and capability `diagram_needs` fields
where absent, and leaves the new assessments unaccepted. It does not infer applicability
from existing drawings or mark risks assessed. Fill the new records from inspection and
add missing required views before `analysis-accept`. Existing HTML can still be read;
old receipts do not pass the new publication gate until reanalysis. Do not blindly relabel
an old complete claim or silently regenerate all user projects during a skill update.
