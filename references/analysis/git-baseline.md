# Git baseline and source inventory

## First analysis

Run read-only commands from the source root. Check each result before using dependent
commands. Use argument arrays in automation and NUL-delimited paths rather than
splitting on whitespace.

```bash
git rev-parse --show-toplevel
git rev-parse --verify HEAD
git symbolic-ref --quiet --short HEAD
git status --porcelain=v1 -z --untracked-files=all
git ls-files -z --cached --others --exclude-standard
git diff --no-ext-diff --no-textconv --name-status -z
git diff --cached --no-ext-diff --no-textconv --name-status -z
git submodule status --recursive
```

Treat detached HEAD as a valid baseline. An unborn repository has no HEAD: retain
its index/worktree inventory without revision comparisons. Deduplicate the file list;
tracked deletions have no readable working file. List unresolved conflicts explicitly
and keep affected facts uncertain until resolved. Inspect ignored paths only when
configuration or the user identifies relevant source there; document that exception.
Filter generated, vendor and output trees by scope, not simply by file extension.
Git's index can contain tracked files now matched by ignore patterns.

Analyze current disk content, including staged, unstaged and unignored untracked
files. Record HEAD, branch if present, status, scope/exclusion rules and hashes for
all scoped candidate source/config files, not just files cited in the final model.
Also record missing/deleted paths. This inventory allows later discovery of new
routes, registrations or deployments that have no previous evidence link.

Submodules and nested repositories have separate baselines. Record each included
root's actual revision and dirty content; a parent gitlink alone is insufficient.
Mark unavailable submodules and LFS pointer-only sources as coverage gaps. Read
symlink targets only within the declared source scope; record external targets as
unresolved unless explicitly included. Do not initialize Git, fetch, checkout,
stash or alter the index to perform analysis.

When the root is not a Git repository, use rg --files --hidden with explicit scope
exclusions plus required ignored files. Retain the same relative-path/hash inventory
and use a file snapshot identity. Git errors caused by access or tool failure are
reported as unavailable, not silently described as a non-Git directory.

## Retained baseline

Write analysis notes in `docs/architecture/<mode>/evidence.md` and coverage in
`coverage.yaml`. `analysis-start` captures `analysis-pending.json`; after inspection,
`analysis-accept` retains the inventory and coverage hash in `analysis-receipt.json`.
Commit the accepted receipt with the authored mode. Additional query/index caches
can live under `.cache/archcoder/analysis/`. Exclude generated analysis output from
the inventory. Record inventory format/version, source root identity, analysis scope,
HEAD if available, file hashes, tool/server versions and configuration digests.
A missing inventory forces reconstruction or broader analysis, not assumed reuse.
Keep canonical facts in the existing model schema; do not invent model fields.

Capture status and hashes before and after analysis. If relevant files or inventory
membership changed, refresh the affected analysis before declaring the baseline
valid. Hash equality proves matching content, not a correct architectural conclusion.

## Later analysis

Compare the previous inventory with current disk hashes and membership. For a valid
saved commit, git diff --no-ext-diff --no-textconv --name-status -z BASE HEAD adds
committed-change and rename context. Combine it with staged/unstaged status and
untracked files; the saved/current content comparison remains authoritative when
the earlier baseline was dirty. Detect deletions and scope/configuration changes.
A rename is a candidate identity mapping requiring review, not a new entity by default.

Use git log -- PATH, git log -S TEXT -- PATH or git blame only to resolve a specific
ambiguity, then inspect the relevant revision/diff. History is context, not current
runtime truth; commit authorship does not establish service ownership. Local history
may be shallow and does not establish upstream freshness.
