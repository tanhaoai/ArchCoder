# Delegate evidence work, retain architectural decisions

Use bounded subagents for independent subsystem tracing and final scoped review when
available. The main agent owns scope, runtime boundaries, the coverage ledger,
shared IDs, cross-container contracts and acceptance. Do not send full conversation
history or large source dumps when a task brief and paths suffice.

## Partition by evidence question

First establish one Git/content baseline and discover entry points. Assign normally
2–3 workers to independent capability groups, such as training, serving and storage/UI.
A worker resolves a bounded architectural question, not an arbitrary number of diagrams.
For small one-file updates use one worker only when it saves context or review effort.
Keep LSP sessions per workspace/worker reusable rather than starting a server per symbol.

Each assignment contains:
- Baseline/root, scoped paths, questions and coverage obligation IDs.
- Relevant skill reference paths and applicable repository instructions.
- Explicit read-only or file ownership; shared model/project files have one writer.
- Existing entity/contract IDs; proposed new identities go back to the main agent.
- Expected artifact path, time budget and stopping condition; report gaps when time runs out.
- A reminder that other workers are active: preserve their edits and coordinate dependencies.

For discovery, workers write compact evidence notes under a temporary analysis folder,
not competing versions of the model. For established independent projects or disjoint
view sources, grant exclusive authoring ownership. Serialize shared registry edits.
Do not delegate global rendering while other workers are still changing its inputs.

## Return artifacts, not transcripts

Worker findings include capability/owner; entry → outcome; state owner; external
contracts; failure/resume behavior; source path, symbol/line and content hash; proposed
view/code-detail decision; confidence and gaps. Store detailed evidence locally.
Return a short summary with artifact paths, decisive findings, changed files and checks.
Do not return whole source files, search logs, or repeat the inventory. The main agent
reads detailed artifacts only to resolve conflicts or verify important boundaries.

Before integration, compare content hashes to the shared baseline, reconcile ownership
and cross-worker contracts, and retain disagreements as explicit questions until resolved.
Reuse workers for narrow follow-ups; do not independently repeat their full investigation.
A final read-only review can examine cross-view scope and a sampled critical scenario
without inheriting the author's conclusions. All acceptance claims still require evidence.

## Ten-minute target, measured honestly

For a prepared environment, use this planning budget (not a measured guarantee):

| Elapsed window | Work |
|---|---|
| 0–1 min | Inventory, baseline, entry points and initial coverage obligations |
| 1–4 min | Concurrent focused source/LSP tracing; main agent resolves boundaries |
| 4–6 min | Reconcile facts, coverage decisions, model and view authoring |
| 6–8 min | Batch validation and render; reuse unchanged view outputs |
| 8–10 min | Actual image/interaction review, bounded corrections and report |

At each handoff record monotonic/UTC timings and outcome. Parallel wall time is the
union of spans, not their sum. Include rework, tool startup and final checks in total;
report provisioning, known user waits and interruptions separately. Baseline creation
must not pre-create an unowned renderer output directory: use repository init/staging
first, or keep analysis in a temporary directory until the owned build exists.

Reduce repeated reads, use one file/hash inventory plus static AST index, query only
ambiguous definitions/references, batch model validation before rendering, and perform
one final render after all inputs settle. Do not drop core obligations or checks to
meet the target. If discovery exceeds the budget, deliver a clearly scoped partial
preview with the remaining obligations and actual time; full completion is unproven.
