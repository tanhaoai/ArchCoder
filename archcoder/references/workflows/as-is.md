# Existing repository → current architecture

Use Git for scope and baseline, semantic tools for symbol resolution, configuration
for runtime wiring, and the agent for architectural abstraction. The renderer
consumes authored facts; it does not discover architecture.

## 1. Establish the analysis boundary

Identify the requested system, source roots, languages and workspace/package
boundaries. Read local instructions. Record inclusions and exclusions with reasons.
Use [Git baseline](../analysis/git-baseline.md) for first analysis, dirty worktrees,
submodules and non-Git directories. A first analysis covers the relevant system;
recent changes only prioritize reading.

Record tool availability and actual use in evidence.md. Read
[semantic queries](../analysis/semantic-queries.md) when resolving code relationships.
An installed server alone is not a usable LSP connection. Continue with the documented
fallback when semantic queries are unavailable.

Completion: source inventory, snapshot identity, coverage scope and query capabilities
are explicit; missing sources remain named gaps.

Use [delegated analysis](../analysis/delegated-analysis.md) to partition independent
capability tracing after the baseline. Assign file ownership before parallel writing.

Run `analysis-start --mode as-is` after declaring source roots and before inspection.
Use [the executable coverage contract](../analysis/coverage-contract.md) for the source receipt
and structured ledger; accept only after inspection and source stability checks.

## 2. Discover boundaries before tracing symbols

Read manifests, entry points, composition roots, routes, dependency injection,
message registrations, persistence schemas and deployment configuration. Separate
independently deployed applications, data stores and external systems from internal
components. Select a representative end-to-end scenario for each scoped capability.

Use rg to locate candidates, then definitions/references/implementations to resolve
ambiguous symbols. Read returned code and its configuration. Follow success and
relevant error, timeout, cancellation or resume branches where evidenced. Avoid
exhaustive call graphs when they do not answer a selected architectural question.

Completion: each scoped entry point is accounted for; runtime boundaries, stores,
external integrations and scenario gaps have evidence or explicit unknown status.

## 3. Turn observations into architectural facts

Run [source extraction](../analysis/source-extraction.md) for selected Python/JS/TS
declaration and explicit SQL schema files. Bind classes and tables before authoring their
projection. Inspect parser diagnostics and use IDE/LSP for unresolved cross-file references.

Apply the selected kind’s [extraction and verification contract](../analysis/extraction-reliability.md).
Bind behavioral and data assertions to inspected ranges covering the assertion, not merely
to a class/file header. Record source-to-fact review separately from rendering acceptance.

Register stable entity and relation IDs. Every confirmed/inferred entity and current
static relation needs evidence: source ID, repository-relative path, symbol or line,
and SHA256 of the actual bytes read. Source revision identifies the baseline;
per-file hashes identify working content. Use kind: files for non-Git sources.

A symbol reference is a candidate dependency, not proof of a runtime call. Confirm
caller/callee meaning, dispatch and registration before promoting it. Distinguish
confirmed, inferred and unknown. Keep proposals in separate decisions or a target
model. Example deployment proves supported configuration, not production topology.
Process-local Futures, dictionaries and locks do not prove cross-process sharing.
Persistence, notification and client response are separate events.

Maintain the evidence-to-fact-to-view links defined in
[source ownership](../source-of-truth.md). Record coverage dependencies, tool limits
and unresolved dynamic dispatch in evidence.md; keep assumptions in assumptions.md.
Prefer implemented contracts over broad README claims and retain conflicts.
When evidence.md is linked by evidence ID, add matching anchors for newly registered
evidence and verify fragment targets as well as file existence.

## 4. Check completeness and publish

Apply the [core coverage gate](../analysis/core-coverage.md): build coverage.md from
capabilities and runtime boundaries before selecting view counts. Assess every
application container and each core component, including reasons not to draw details.
Select views by questions, using the shared and per-type drawing guidance. Before
rendering, verify that every selected fact is traceable, every scoped capability
is covered or explicitly omitted, and every uncertainty remains visible. Recheck
source hashes and inventory after reading; re-analyze files changed during the run.
Render and inspect through the repository workflow. Report analysis coverage and
render/browser acceptance separately.

For subsequent runs use [incremental updates](update.md); a previous diagram alone
is insufficient evidence for a reusable analysis baseline.

Before selecting or reusing diagrams, execute the complete per-kind procedure in
[view selection](../diagram-selection.md). Deliver all five mandatory kinds; record the
remaining seven decisions, capability diagram needs and core/security code targets in
coverage.yaml. Missing evidence remains a named gap, never an invented implementation.
