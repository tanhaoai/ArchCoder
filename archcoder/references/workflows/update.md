# Incremental and mixed updates

## Find affected facts

Read the previous model, view manifest and analysis baseline. Follow
[Git baseline](../analysis/git-baseline.md) to compare current content with the saved
inventory, including committed, staged, unstaged, untracked, renamed and deleted
files. Preserve IDs for unchanged concepts; replicas use instance_of.

Start from changed paths/symbols → evidence IDs → entities and relations → views.
Derive these links from the canonical model and per-view references; also include
views using either endpoint of an affected relation, scenario sources and parent
navigation. Retain a reason for every affected view.

Expand beyond direct evidence links:

- Contract/type/interface changes require checking implementations and consumers,
  including unchanged callers, using available semantic queries.
- Route, event, dependency injection and plugin registration changes require checking
  wiring and relevant entry points with configuration/text searches.
- Package/dependency, workspace, build or deployment configuration changes require
  revisiting the corresponding module/runtime boundaries.
- New files without prior evidence links require classification against the coverage
  inventory. Deleted symbols require rechecking incoming relations and scenarios.

Continue propagation until each affected boundary's contract is verified unchanged
or its consumers have been rechecked. If the previous baseline, source scope or
semantic coverage is insufficient, broaden to the affected subsystem or perform a
new full scoped analysis. Same HEAD and an empty Git diff do not prove reuse is safe.

## Recheck modeling conventions

When drawing rules change, recheck reused views even if evidence hashes match.
Inspect library-versus-service identity, browser-versus-server execution, logical
containers versus deployment, component containment and configured defaults versus
optional paths. Reuse of source evidence does not validate an old abstraction.

## Update and verify

Re-read evidence and affected scenarios before accepting new hashes. Record whether
facts changed, remained valid after inspection, were removed or became unresolved.
A changed hash alone never supplies the new architectural conclusion. Recheck current
inventory/hashes at completion and save the validated baseline.

Write changes.md with added, removed, modified, unchanged-after-review and invalidated
facts, affected view IDs, reasons and unresolved gaps. Distinguish source-analysis
reuse from rendering reuse; --only selects rendering and does not compute impact.

Render uses content hashes for view source, selected entities/relations/evidence,
theme, templates, compiler and toolchain. It verifies artifact hashes; mtime alone
neither invalidates nor validates a build. Changed global presentation/compiler
inputs invalidate all dependent views. Package checks still report stale unselected
views. Perform required visual/browser acceptance for changed output.

For mixed work, maintain both editable modes independently. Preserve shared concept IDs where
identity is known; record one-to-many/many-to-one correspondence in pair reviews. Either mode
may be created first. Render the changed mode into a new baseline and recheck its comparisons;
never overwrite the saved target with observed implementation. See [review](review.md).
