# Derive view count from core coverage

Use this gate for first analysis, expanded scope, and reanalysis under new drawing rules.
The five required kinds and all-kind assessment procedure are defined in
[view selection](../diagram-selection.md). Counts beyond that minimum follow coverage
obligations, not file count or a target number of diagrams. A rendered view proves neither discovery nor completeness.

## Discover obligations before choosing diagrams

Build `docs/architecture/<mode>/coverage.yaml` from the source inventory and inspected wiring.
Follow [the executable coverage contract](coverage-contract.md); acceptance generates coverage.md.
Inventory all scoped runnable applications (including browser clients), stores, entry
points, capability families, externally visible contracts and environment variants.
Enumerate candidate areas even when they have not yet been read; mark them unassessed.
Do not use the existing diagram list as the discovery inventory.

For each capability, identify its owning container, representative entry-to-outcome
path, responsible components, state owner/store, external dependencies and relevant
failure/recovery path. Read composition roots and registrations to connect them.
Inspect at least one implementation of each distinct contract/dispatch family; a
shared interface alone does not prove all adapters behave equivalently.

A capability is core when it is necessary for the scoped product's primary outcome,
owns authoritative state, coordinates its lifecycle, or crosses an important trust,
process, storage or external-service boundary. Optional features are still core to
an explicitly selected operating mode. High churn and large directories prioritize
inspection but do not independently establish architectural importance.

Record one coverage row per obligation:

| ID | Capability / owner | Entry and outcome | Core reason | Evidence | Structural view | Scenario / data views | Code-detail decision | Status / remaining work |
|---|---|---|---|---|---|---|---|---|

Use statuses: covered, partial, unassessed, unknown, excluded-with-reason. Covered
requires inspected evidence and views that actually answer the row's questions.
A named box or entity_refs membership alone is not coverage. Exclusions must match
agreed scope; inconvenient or unread code is a gap, not an exclusion. Link evidence
IDs and view IDs; track a gap even if the UI correctly disables drilling into it.

## Component selection and splitting

For a system-wide As-Is request, the ownership gate in
[the As-Is workflow](../workflows/as-is.md#system-scope-and-ownership) checks every internal
application and component, including those missing from a parent diagram. For a
limited slice, assess each applicable container and record one decision:
component overview/slice required, adequately covered by a named component view, outside
scope, or unknown. There must still be a component view for the mode.
A container requires component explanation when its core outcome depends on distinct
responsibility owners, contracts, state owners, dispatch/extension points or lifecycle
coordination that its container-level description cannot explain.

Start with one coherent component overview for each such container. It must account
for all core responsibilities, their interfaces and critical dependencies within the
selected scope. A slice cannot stand in for an overview while silently omitting other
core areas. A data store normally calls for schema/data views, not invented components.

Split only when there are independent questions/responsibility groups, differing
scenarios/lifecycles, or the actual rendering cannot keep boundaries and labels legible.
Record the split reason and mapping from every obligation to a view. Retain shared
IDs and external contracts across slices. Merge views that answer the same question
with the same scope; never remove critical dependencies merely to reduce density.

Thus the component count is the set of necessary container overviews plus justified
slices, minus genuinely redundant views. There is no fixed count per repository.

## Code detail is justified per component

Assess every core component for focused code detail. Class/code views are mandatory
and must map every core capability to its relevant implementation objects. Include
core algorithms, polymorphic contracts, consequential ownership/lifetime, state/concurrency
and invariants. Also trace identified security-sensitive classes/modules and the checks
or enforcement relationships they participate in. Register these in `code_review.targets`
with real symbols, evidence and references drawn in class views.

For non-object-oriented code, show real functions/modules/records with explicit notation;
do not manufacture classes. Data-only classes do not explain orchestration by themselves.
Use sequence/activity/state/data-model views for their separate questions; they cannot replace
the mandatory class/code view. For a system-wide As-Is view, bind each component to its scoped class/code
view or its evidenced LangGraph implementation, including simple adapters. Keep unmapped
or uninspected core responsibilities as gaps. Do not call unknown security scope safe.

## Stop criteria and count explanation

Before claiming core coverage complete:
- Every scoped application, capability family and entry-point family is classified.
- Each core obligation has inspected end-to-end evidence, state ownership, critical
  dependencies and relevant failure behavior, represented by the necessary views.
- All 12 kinds have explicit assessments; all five required kinds exist. Each application
  has a component-view decision; every core capability and identified security-risk area
  maps to code targets actually drawn in class views. Persistent stores require scoped data
  model views with registered full details; classify each store’s persistence with evidence
  ([data model contract](../diagram-types/er.md)). Other additional diagrams may be zero
  when their questions are covered by named existing views or evidenced as inapplicable.
- Splits/merges are justified; cross-view identities and scope agree; excluded and
  unknown behavior is visible. Dynamic dispatch and frontend gaps remain explicit.
- No core row remains partial, unassessed or unknown. Otherwise report scoped partial
  coverage and the next evidence needed; do not label the project fully analyzed.

Report counts beside this decision ledger: why these views, which questions each
answers, what was merged/omitted and why, and what remains. Coverage counts may be
reported only with the enumerated denominator; do not infer percentages from file
inventory, number of diagrams, successful renders or evidence-anchor counts.

## Record effort for future estimates

At task start record UTC start and scope/baseline. Log phase start/end and outcomes
for discovery, tracing, modeling, authoring, rendering, visual/interaction review and
rework. Separate first analysis, incremental analysis, cached rendering and full
rendering; record view counts, tool failures and cache use. Preserve these records in
analysis/timing.json under the build cache and summarize them in the delivery report.

Use elapsed wall time for end-to-end delivery; separately record known user waits and
parallel phases. Do not sum overlapping spans or invent active-work time. A blocked
browser check is incomplete acceptance, not a completed project time. Never infer
historical analysis time from file mtimes or shared-session duration. Measure missing
phases on the next run and label planning estimates separately from observations.
