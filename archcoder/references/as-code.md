# Authoring and layout contract (3.1)

`project.yaml` owns the view list, homepage and decomposition plan. Its `views`
array contains package-relative paths to `sources/<mode>/<id>/view.yaml`.
Each view descriptor uses the manifest view schema, except `title` is generated
from model `short_name` (or `project`), the kind registry and `description_name`.
Keep `id` stable when renaming. `source` and `layout_source` are package-relative.
Do not maintain `views/manifest.yaml` alongside project.yaml; that format is read
only for legacy migration and tests.

Each view directory contains:

- `view.yaml`: scope, description_name, source, layout_source, exact alias_map,
  entity/relation/evidence references, notation and parent_view.
- `content.puml` (or DFD `content.yaml`): professional semantics. Shared facts use
  registry macros; local order, guards, cardinalities and containment stay here.
- `layout.yaml`: independent author intent; never add semantic edges or blocks.

```yaml
schema_version: '3.1'
view_id: deployment_core
engine: plantuml
strategy: automatic
constraints:
  direction: top-to-bottom
  nodesep: 60
  ranksep: 90
```

Supported capabilities: Context/landscape/container/component/deployment/dynamic/state/class/ER
accept direction (`top-to-bottom`, `left-to-right`) and nodesep/ranksep (PlantUML
units). DFD accepts the same keys, with Graphviz separations in inches.
Sequence/activity currently accept an empty constraints map only; their native
engine owns layout. Unsupported fields fail validation. Choose either supported orientation for readability; `reason` can document a non-obvious choice. No arbitrary coordinates or
drag-and-drop editor is advertised. `alias_map` keys are stable occurrence IDs,
including multiple occurrences referencing the same entity. DFD flows have IDs;
native behavioral relations remain ordered professional source statements. Use
view.elements and $L_id for addressable messages/guards/fields; see
[element addresses](element-addresses.md). This does not claim a full native semantic parser.

`blueprints.py migrate PATH` extracts supported legacy layout directives, preserves
IDs/evidence/professional content, writes the new author inputs, then removes the
old manifest and source copies. Inspect the diff and confirm preserved layout intent. `prepare` creates the new format directly. `lock-presentation`
records a deliberate template/toolchain upgrade; render refuses a mismatched lock.

Generated compiled sources and measured DFD layout live in generated/. Public HTML,
rendered SVG/PNG and manifest.json stay at the package root to preserve existing
URLs; generated/resolved-manifest.yaml is a diagnostic snapshot, never author input.
styles/tokens.yaml owns project theme overrides. presentation.lock.yaml pins shared
templates, bundled themes and toolchain. Build manifests separate content, layout,
presentation and navigation hashes; generated/reports/changes.json records impact.
No semantic claim should be inferred from hash equality beyond unchanged declared
source/facts. Native UML equivalence still requires review.

Commit model/, project.yaml, sources/, styles/, presentation.lock.yaml and relevant
evidence/requirements. Ignore generated/ caches; decide explicitly whether to commit
rendered/ and public pages. Rebuilding without edits reuses intact render outputs;
`render --force --only ID` explicitly recomputes a view. Layout does not alter the
content hash. A changed font/renderer may move boxes and needs visual review.


## Logical structure and deployment

Use `kind: container` for logical applications/stores in one system and `kind: deployment`
for their instances in one environment. Each has a separate descriptor, semantic source,
layout and SVG per theme. Instance aliases map to logical entity IDs or registered
`instance_of` entities. Counts, mounts and hosts require evidence or design assumptions;
unknown placement remains unknown. The two views are connected by identity/navigation,
not by overlaying environments or forcing every logical view inside deployment nodes.

`landscape` uses native C4 Context macros for an organizational system overview.
`dynamic` uses native PlantUML numbered collaboration edges; `sequence` provides the
alternative timeline form. Add coverage/view-plan entries when selecting these kinds;
older bundles may omit entries for unselected additional kinds.
