# Evaluate every diagram kind before publishing

Run this procedure for each To-Be or As-Is mode, on first analysis and when scope,
requirements, code boundaries or architectural risks change. Read the source inventory
and [core coverage ledger](analysis/core-coverage.md) first. Existing drawings are not
an inventory of the system's capabilities.

## ArchCoder delivery policy

Every delivered mode requires all five kinds: **context, container, component, class,
sequence**. These implement the C4 four zoom levels plus runtime interaction. A landscape
cannot replace context, deployment cannot replace container, and a dynamic collaboration
cannot replace the mandatory sequence. Multiple views per kind follow actual scope.

C4 Code is represented by focused class/code views. Show real language constructs:
classes/interfaces where they exist, explicitly marked modules/functions/records for
procedural or functional code. Do not invent runtime services or classes. For libraries,
use an evidenced host/integration scope and disclose unknowns. If required facts cannot
be established, report the blocking evidence gap; do not waive a required view or invent it.

## Ordered assessment

1. **Discover scope and signals.** Inventory applications (including frontend), stores,
   composition roots, interfaces, core use cases, lifecycle owners and relevant deployment
   environments. Inspect core algorithms and security-sensitive paths: identity/access
   checks, tenant boundaries, untrusted input, file/query/command execution, secret/data
   handling and transaction integrity where present. This selects code to explain; it
   does not itself establish a vulnerability or security assurance.
   Completion: scoped capability obligations and candidate boundaries exist independently
   of the diagram list, including uninspected areas.
2. **Evaluate all 12 rows below.** Inspect relevant source/config in As-Is, or requirements,
   acceptance criteria and explicit design decisions in To-Be. Record the specific
   question, inspected evidence and decision in `coverage.yaml.diagram_assessments`.
   Do not skip a row because an older run omitted that kind.
   Completion: 12 explicit decisions, with unresolved work named as such.
3. **Bind questions to capabilities.** Put necessary diagram kinds in each obligation's
   `diagram_needs`; map actual views in its `view_refs`. The global assessment references
   those obligations and views. Record a substitution only when the named drawing answers
   the same question for the same capability; a box/name appearing in a view is insufficient.
   Completion: no covered capability relies on an unrelated view to satisfy its needs.
4. **Trace code focus.** Register real core-logic targets and identified security-risk
   targets in `code_review`, with symbols, evidence and stable entity/local references
   actually drawn in class views. Cover every core obligation; assess each core component,
   splitting views when ownership or readability requires. Risk-relevant classes may be
   different from the primary happy-path classes. Include decision/check/enforcement
   relationships and relevant members, not an indiscriminate class dump or DTO-only view.
   Completion: core and identified risk targets are traceable to class views; unassessed
   security scope remains an explicit gap.
5. **Reconcile and check.** Derive `project.yaml.view_plan` from the decisions: each selected
   view has a distinct question; multiple views explain their split axis. Run coverage
   acceptance, then render/visual/browser checks. Report missing work separately from
   rendering failures. Reassess newly discovered signals before claiming completion.
   Completion: five required kinds present; optional omissions justified; no gaps for a
   complete claim. See [schema and gates](analysis/coverage-contract.md).

After selecting a kind, follow [extraction reliability](analysis/extraction-reliability.md)
for its factual inputs and verification criteria. Selection and coverage-ledger closure
do not establish source-to-model correctness or independent extraction repeatability.

## Per-kind inspection matrix

| Kind | Requirement / what to inspect | Drawing or omission decision |
|---|---|---|
| Context | Required: users, system boundary, external owners and entry contracts | Show one system as a black box and meaningful external interactions. Multi-system scope still needs a focused context. |
| Container | Required: runnable applications, browser clients, APIs, workers and stores | Show logical responsibilities and communication; a single-process system may have a small view. No fictitious distribution. |
| Component | Required: composition, routing, registration, ownership and lifecycle within applications | Assess each application; depict all core responsibilities across coherent scoped views, including frontend when core. |
| Class / code | Required: core algorithms, contracts, state ownership, extension points and security-sensitive implementation | Cover core logic and identified risk-related classes/real code constructs. Per-component focused views; show relevant methods and relationships. |
| Sequence | Required: at least one representative core entry-to-outcome scenario | Evaluate each core interaction family and include relevant failure, timeout, asynchronous, retry/cancel and sensitive-boundary cases. Share a view when paths remain readable; no one-view-per-feature quota. |
| Landscape | Inspect multiple independently owned systems and cross-system audiences | Draw for cross-system scope; otherwise explain why the focused context suffices. |
| Deployment | Inspect actual IaC, process/host topology, replicas, networks and environment differences | Draw when these distinctions matter. Missing configuration is insufficient evidence, not proof of no deployment. Logical containers do not establish production topology. |
| Dynamic | Inspect a complicated collaboration or recurring pattern | Draw only if numbered collaboration adds an independent useful explanation; otherwise name the sequence that covers it. Never substitute it for the mandatory sequence. |
| Activity | Inspect consequential branches, loops, concurrent joins, business decisions and compensation | Draw when workflow choices cannot be read clearly in sequences; otherwise identify which guards/branches the substitute already shows. |
| State | Inspect statuses, events, transitions, guards, lifecycle persistence and recovery | Draw for a consequential lifecycle; a method call order alone does not explain legal transitions. Absence of a state-machine library is not evidence of no lifecycle. |
| 数据模型图 (`er`) | Required for persistent storage: inspect DDL/migrations, ORM, documents/files, keys and read/write paths | Show key fields, PK/FK, mandatory markers and Crow’s Foot relations. Click tables for complete fields/types/indexes/constraints/descriptions; click relations for FK, deletion policies and association rules. See [data model guidance](diagram-types/er.md). A class view is not a substitute; no SQL does not waive persistence coverage. |
| Data-flow | Inspect transformations, sources/sinks, storage and trust/sensitive-data boundaries | Draw when data movement or transformations need independent explanation. A sequence is a substitute only if it exposes the same payload, store and boundary questions. |

All five required kinds use `required`. For the other seven choose exactly one:

| Decision | Meaning / required support |
|---|---|
| `required` | Needs its own drawing; list all selected views of this kind and their capabilities. Missing views block acceptance. |
| `covered-by-other` | Another concrete view answers the question; list its IDs, linked capabilities and why the representation is sufficient. |
| `not-applicable` | Inspected scope has no relevant concern; cite inspected evidence and a specific scope reason. |
| `unassessed` | Relevant areas have not been inspected; state what remains. This is an analysis gap. |
| `insufficient-evidence` | Inspection found missing/conflicting evidence; state what would resolve it. This is an analysis gap. |

“Not selected”, “outside example scope”, “diagram would be complex” or “no time” alone
are not applicability arguments. Missing analysis is never `not-applicable`. A required
kind lacking evidence blocks delivery; optional unresolved assessments allow an explicitly
partial result but block a complete claim. Do not mark the existing files compliant merely
because this policy was installed.

## Practice sources and local choices

Reviewed 2026-11-15. These sources inform the procedure; the five-kind minimum is the
explicit **ArchCoder product policy**, not a claimed universal C4/UML rule.

- [C4 diagrams](https://c4model.com/diagrams): different zoom levels serve different questions;
  the general method allows using fewer levels. ArchCoder deliberately requires all four
  for its development-assistance use case.
- [C4 code diagrams](https://c4model.com/diagrams/code): code detail belongs to a component
  and should concentrate on important/complex constructs and relevant members.
- [C4 dynamic diagrams](https://c4model.com/diagrams/dynamic): numbered collaboration and
  sequence represent interactions differently. ArchCoder keeps sequence mandatory and
  evaluates whether the additional collaboration representation is worthwhile.
- [arc42 runtime view](https://docs.arc42.org/section-6/): select architecturally significant
  scenarios, including critical external interactions and failure/operation paths, rather
  than maximizing scenario count.
- [arc42 deployment view](https://docs.arc42.org/section-7/): distinguish infrastructure and
  the mapping of software onto it, including relevant environments.
- [OWASP threat modeling](https://cheatsheetseries.owasp.org/cheatsheets/Threat_Modeling_Cheat_Sheet.html):
  data flows, stores, processes, external actors and trust boundaries help identify where
  to inspect risk. Apply that focus to relevant code views; do not label every class risky.
