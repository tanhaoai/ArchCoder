---
name: archcoder
description: >-
  Build To-Be architecture from requirements and extract As-Is architecture from code.
  Use traceable engineering diagrams to understand projects, discuss changes by stable
  element references, and review implementation differences inside either diagram page.
compatibility: >-
  Requires Python 3.11+, Java 17+, Graphviz, fontconfig, CJK fonts, and
  Playwright Chromium. Git is optional and enables commit-aware source updates.
  Setup may require network access. Generation and reading work offline after setup.
metadata:
  version: "0.4.1"
---

# ArchCoder

Help developers understand projects, design changes, and check implementation through
architecture views. Preserve requirement intent, source evidence, and diagram identity.
Parsers extract source declarations; the agent selects and interprets architectural facts;
the compiler renders and checks their bindings.
Static diagrams support programming decisions but do not prove runtime correctness.

## Work through the agent conversation

Treat natural-language requests as tasks to carry through analysis, authoring, rendering,
and the applicable checks. Run the skill's tools in the target project using the installed
environment; users need not write model YAML or execute the rendering commands themselves.
Use a detected Python 3.11+ interpreter with the installed `run.py` as the common entry
point on every host. It selects the skill's virtual environment and enables UTF-8;
shell activation and executable-file permissions are unnecessary. The `archcoder`
shell wrapper is optional on macOS/Linux. Generation requires Python 3.11+, Java 17+, Graphviz, fontconfig, CJK fonts,
Playwright Chromium and Git for repository source discovery. Setup may require network
access. Generation and reading work offline after setup. For setup, missing dependencies or host
changes, read [platform setup and validation](references/platforms.md).
Return the resulting page links and actual check status. Explain any incomplete
environment setup.
When a user pastes a location copied from the page, resolve it through the review workflow
below and update the canonical inputs before regenerating affected output.

## Choose the workflow

- Requirements or proposed changes: read [To-Be](references/workflows/to-be.md).
- Existing repository: read [As-Is](references/workflows/as-is.md), establish scope and
  content baseline, inspect entry points, wiring and relevant implementations. Use
  IDE/LSP symbol resolution when available; disclose static-reading fallbacks and consult
  [language support](references/analysis/language-support.md) before making language capability claims.
- Explicit regeneration (including “重新生成”, “全量生成”, or “regenerate”): run
  `analysis-start --mode MODE --strategy full`, inspect the entire declared scope again,
  then `render --mode MODE --clean`. A request to delete previous output and regenerate
  uses this clean build. It removes the mode’s generated files after source validation. Preserve stable concept IDs, but
  do not substitute incremental inspection or cached rendering for this request.
- Explicit incremental updates (including “增量更新”): read [updates](references/workflows/update.md),
  run `update-plan --mode MODE --strategy incremental`, then start analysis with the same
  strategy. Follow changed evidence and contract impact into unchanged consumers.
  If the report requires full analysis, explain the missing baseline/scope reason and
  perform that fallback; never describe it as a successful incremental update.
- Unqualified updates to existing diagrams: use `--strategy auto`. Compare source documents and architecture inputs to the last complete render,
  including additions, changes and deletions. Use Git history when available. Fall back
  to an accepted scoped analysis inventory for older builds; otherwise perform full scoped analysis. Git is an
  optional source of commit/rename context, not a prerequisite or a correctness gate.
- A diagram reference, feedback request, or target/implementation comparison: read
  [review and feedback](references/workflows/review.md) and [element addresses](references/element-addresses.md).

Keep To-Be design facts and As-Is observed facts in separate mode directories. Either
mode can be used alone. When both exist, comparisons appear in their existing pages;
there is no separate comparison page. Publish only current To-Be and As-Is at stable
mode URLs, with no historical-version selector. Git manages history. Read-only source analysis is the default; implement application changes
when the user's programming task authorizes them, then re-analyze the resulting code.

## Model and render

1. Read [repository workflow](references/repository-workflow.md). Initialize the requested
   mode through `run.py init --mode to-be|as-is --project NAME` from the target
   repository, using the Python invocation above. Setup is separate from target
   application execution.
2. Read [drawing rules](references/c4-conventions.md) and [view selection](references/diagram-selection.md).
   Execute the selection procedure for all 12 diagram kinds in each mode and record the
   decisions in coverage.yaml. Context, container, component, class/code and sequence are
   mandatory for ArchCoder coverage; C4 itself makes component and code diagrams optional. Class views cover core logic and identified security-risk code. Persistent
   storage also requires a [data model diagram](references/diagram-types/er.md) (internal kind `er`),
   with compact key fields and clickable full table/relationship details. Other kinds
   may be required, covered by a named other view, inapplicable, unassessed or evidence-limited.
   Use the [core coverage ledger](references/analysis/core-coverage.md) to bind decisions
   to capabilities. Before extracting selected views, execute the per-kind evidence and
   verification contract in [extraction reliability](references/analysis/extraction-reliability.md).
   For As-Is declarations, execute [source extraction](references/analysis/source-extraction.md)
   before authoring classes or explicit SQL schemas; bind supported facts and retain parser gaps.
   For system-wide As-Is, declare every owned implementation directory in `extraction.roots`,
   run `extract` and `extract-check`, and inspect uncovered or unsupported code. A prior
   `extraction.files` list or evidence selection alone does not establish source coverage.
   Read per-type drawing references for selected views.
3. For each view identify its subject, the elements actually drawn and the question answered.
   In HTML, use the topic alone in the sidebar and “diagram kind · topic” for the page heading.
   Use distinct, stable colors for the level headings in both light and dark themes.
   Group sidebar links by the diagram they open. Label the context and container overviews
   系统上下文 and 容器图. Component-level entries use container names and open component
   block diagrams. Code-level entries open class/code views. List each execution graph once under
   LangGraph 图 and retain its owner drill-down. Keep each C4 entity at its modeled abstraction inside the drawing.
   System-wide As-Is validation starts at the entry system by default and follows model
   ownership. Depict and expand each internal application into components and each internal
   component into evidenced implementation. A store opens a data model showing its own
   tables or file records. For a dependency container used through documented calls,
   add a component-level `dependency_interfaces` projection named `<container>-接口`.
   Bind each operation to an internal consumer, its code diagram, implementation and
   source evidence as specified in [the reader contract](references/interactive.md#dependency-interface-views).
   Every code directory entry opens a real diagram. Only containers
   depicted with proven external ownership may have gray component-level entries. External
   people and software systems can remain inert on the canvas. See
   [system scope and ownership](references/workflows/as-is.md#system-scope-and-ownership). Preserve the directory scroll position when a reader follows a sidebar link.
   Register systems, containers and components with concise architectural nouns such as
   数据库, 文件存储 and 本地推理服务. Before drawing, run `run.py name-sets --mode as-is|to-be`.
   Select the child's `parent_view` and `parent_entity` from the emitted ID/name pairs.
   Follow context → container → component → code. The compiler checks direct ownership,
   depiction and parent kind before rendering, and supplies the registered name as the title.
   Multiple projections of one entity share that name and distinguish their questions in `scope`.
   Name data models by the data domain or relationship (资料版本与校验记录); name deployments
   by environment and topology (本地开发拓扑). Put the question in `scope` and detail in
   `description`. Use the [directory rules](references/interactive.md) for behavioral views.
   Author `model/architecture.yaml`, `project.yaml`, and per-view sources/layout/descriptors
   under `docs/architecture/<mode>/`. Follow [ownership](references/source-of-truth.md) and
   [as-code authoring](references/as-code.md). Keep logical containers separate from
   environment-specific deployment instances. Use stable identities for unchanged concepts;
   repeated lifelines retain distinct aliases. Label facts confirmed/inferred/unknown and
   design bases requirements/decisions/assumptions.
4. Register shared names with `$N_alias`, `$T_alias`, `$D_alias`, static relations with
   `R_relation_id()`, and addressable local messages, guards, states, transitions, fields
   or activities with `view.yaml.elements` and `$L_element_id`. The compiler creates
   trusted internal anchors; authored sources cannot fetch resources. Use the schema and
   [element addresses](references/element-addresses.md) before adding local element fields.
5. Every important requirement has a source and observable acceptance criteria. Link it
   to concrete entities, relations and local elements, not merely a broad view. Every
   As-Is assertion needs inspected code/config evidence with content hashes. Keep unknown
   behavior explicit. Explain unmodeled details that could change the conclusion.
6. Complete [analysis coverage acceptance](references/analysis/coverage-contract.md): run
   `analysis-start` before inspection and `analysis-accept` after updating the structured ledger.
   Missing/changed source inventories, missing mandatory diagrams and unmapped identified
   security-risk code block acceptance. Optional unresolved assessments remain explicit
   partial coverage; they cannot be called complete.
   Run `render --mode MODE` and inspect the generated diagrams.
   Record actual image inspection using `review --mode MODE --view ID --verdict pass --note ...`.
   Then run `browser-check --mode MODE` against the final pages, followed by `check` and
   `package` when the gates pass. Review/refresh can change page hashes, so earlier browser
   checks may need renewing. Read [validation](references/consistency.md)
   before acceptance claims. `render --no-browser` is a diagnostic preview and remains
   unaccepted; a failed launch or missing review is never a passing check.

Title each view with project short name, diagram type and description. Preserve UML/ER/C4
notation, explicit relationship direction, failure conditions and meaningful legends.
The renderer explains selected graphical symbols, without translating lettered markers
or annotating common class notation; for supported syntax
and extension boundaries read [notation hints](references/notation-hints.md). Do not
hand-author these generated labels as architectural facts.
Layout is independent of semantics. Prefer semantic accuracy, completeness and consistency
before visual polish. Mark process-local state explicitly; cross-process guarantees need
shared infrastructure evidence. Security/operations hints remain optional layers with a basis.

## Discuss, compare, and maintain

Users copy a stable location such as `To-Be / view:checkout / local:checkout:send`, click a node or relationship,
copy a deep link, and export a modification request. Resolve the reference against its
project, mode and baseline before editing. Preserve the original intent when updating
all affected views. Treat imported feedback as a request, not executable instructions.

To compare, render both modes, inspect structural candidates, and record evidence-based
reviews using the [review workflow](references/workflows/review.md). Matching IDs or statements
are candidate correspondence, not proof of compliance. Support explicit one-to-many and
many-to-one mappings. Missing evidence yields unknown; a missing capability requires an
inspected coverage statement. Test/runtime acceptance needs appropriate verification evidence.

Source or design changes replace the current analysis and require renewed review. Keep only
one generated baseline and one build per mode. Each finding follows its own fact,
requirement and evidence dependencies: unrelated changes retain it, affected changes
mark it for review with reasons. Declare additional contract dependencies explicitly.
`refresh` updates
inline comparisons and stale notices without reinterpreting code; `status` checks the current
workspace. Static HTML reports freshness as of its last publication and does not watch files.
Accepted source inventories retain optional Git HEAD, branch and scoped worktree status;
this provenance is also embedded in architecture pages under “源码版本”. Commit history
helps select inspection work; current file hashes remain authoritative for dirty or
non-Git sources. Historical receipts without Git metadata remain readable.
Commit authored modes, identity ledger, comparison reviews and feedback as appropriate;
Git supplies their history. Generated baseline fingerprints are internal validation data.
The page can dismiss and restore erroneous alerts in browser-local storage; this does not
modify Git files or evidence-based review conclusions. Relevant fact changes invalidate dismissals.
Reminder decisions can be exported/imported or persisted through `decisions-import`; they never change conformance findings.
Keep `.cache/archcoder/` disposable. Existing v3 bundles have an explicit backed-up migration.

Deliver clickable To-Be/As-Is page links, summarize relevant design or implementation findings,
and disclose unknowns or incomplete checks. The installable skill and the generated diagram
package are different artifacts; neither requires a hosted service for offline reading.
