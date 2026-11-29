# Repository workspace

Invoke the installed `run.py` with a detected Python 3.11+ interpreter from the target repository,
or put `--project-root PATH` before its subcommand. The agent authors the model from
requirements/code; initialization does not infer architecture.

```text
docs/architecture/
  workspace.yaml                 # project identity and latest revisions
  references.json                # persistent short-reference ledger; retain tombstones
  comparisons.yaml               # schema 2: mappings plus independent findings
  review-decisions.yaml          # optional shared reminder handling
  feedback/*.json                # imported requests and explicit resolutions
  to-be/                         # editable target bundle
  as-is/                         # editable current bundle
    model/architecture.yaml
    project.yaml
    coverage.yaml, coverage.md     # canonical obligations and generated summary
    analysis-pending.json, analysis-receipt.json # discovery/final inventory
    identity-map.yaml              # optional retired-key migrations
    presentation.lock.yaml
    sources/as-is/<view>/{view.yaml,content.puml,layout.yaml}
    styles/tokens.yaml
    README.md, evidence.md, assumptions.md
  baselines/<mode>/<fingerprint>/ # one current validated snapshot per mode
.cache/archcoder/<mode>/
  index.html, views/*.html        # both modes embed the comparison layer
  rendered/, generated/, validation/
  archcoder-context.json         # derived frozen facts and pair data
```

Each editable mode is a normal standalone bundle. Source roots are relative to that
bundle, normally `../../..` for the target repository. DFD uses `content.yaml`. Commit
only requested scope, facts, evidence, diagrams and baselines; disposable query inventories
and timing logs belong in cache. Never edit a cached copy or a frozen baseline to revise design.

`PYTHON` below denotes the discovered interpreter, and `SKILL` the installed directory.
See [platform setup](platforms.md) for environment selection and host checks. These are Agent tool invocations.

```text
PYTHON "SKILL/run.py" init --mode to-be --project Example
PYTHON "SKILL/run.py" init --mode as-is
# Set source roots, then capture the inventory before reading.
# A later incremental update starts with a read-only plan; Git is optional.
PYTHON "SKILL/run.py" update-plan --mode as-is --strategy incremental
PYTHON "SKILL/run.py" analysis-start --mode as-is --strategy auto
# Author facts and coverage.yaml from inspected source.
PYTHON "SKILL/run.py" analysis-accept --mode as-is --note 'Inspected scope and remaining gaps'
# Repeat start/accept for to-be before rendering that mode.
PYTHON "SKILL/run.py" render --mode to-be
PYTHON "SKILL/run.py" render --mode as-is
# Inspect actual rendered PNGs before recording review.
PYTHON "SKILL/run.py" review --mode to-be --view overview --verdict pass --note 'Observed findings'
PYTHON "SKILL/run.py" browser-check --mode to-be
PYTHON "SKILL/run.py" check --mode to-be
PYTHON "SKILL/run.py" status
```

For an explicit full regeneration, use `analysis-start --mode MODE --strategy full`,
inspect the entire scope, accept it, then `render --mode MODE --clean` without `--only`.
For an explicit incremental request, use `--strategy incremental` for plan and start.
Both modes retain source provenance; neither bypasses coverage or evidence acceptance.

Render validates evidence before snapshotting, assigns persistent references, and saves
one current content-addressed snapshot per mode, replacing older generated snapshots. It rebases source roots when copying inputs.
It overwrites the stable mode entry point and publishes only the current pair. `--only ID`
limits redraw but also draws views absent from the new baseline; it does not compute
architectural impact. Rendering caches live in the stable mode directory; deleted views are removed. Git owns history.

Presentation/toolchain upgrades require `lock-presentation --mode MODE` after checking
the changed templates/runtime. A new host runs `doctor --lock`; install packages do not
contain a previous machine's toolchain lock. Changing the lock creates a new source baseline.

`refresh` republishes pair reviews, imported feedback and current staleness observations.
`compare --target T… --actual A…` prints a machine-readable pair without creating another
page. `package --mode MODE` requires accepted, fresh latest baselines and includes both
current modes only, without historical pages or version selectors.

## Legacy migration

For v3 `docs/architecture/project.yaml` bundles use `migrate`. It validates the original,
creates `legacy-v3-backup/`, copies the editable model into its mode directory and rebases
evidence roots. Both source copies survive as active mode and backup; the old top-level
model/source/style entries are removed only after the backup and target exist. The backup
is archival, not a second editing location. Add the other mode with `init` afterward.

The `repository.py` command entrypoint is retired and reports the migration route.
`blueprints.py` remains a low-level compiler for fixtures/standalone bundles. All skill links point directly to `archcoder`;
use `archcoder.py` for new workspaces.

For a clean regeneration, `render --mode MODE --clean` validates the inputs and removes the owned build for that mode before drawing. For an update, review `architecture_changes` and source `changes` in `update-plan` against the last full set of published diagrams. Commit history supplements file hashes, including uncommitted documents. Render without `--clean` or `--force` to reuse verified, matching artifacts.
