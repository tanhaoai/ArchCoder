# One editing location per fact

| Fact | Authoritative location |
|---|---|
| Shared ID, name, responsibility, technology, parent, instance_of | model/architecture.yaml |
| Selected static relation and contract | model/architecture.yaml |
| Parsed declarations, signatures and SQL schema facts | Target source files → generated model/source-facts.json; regenerate with extract |
| Selected parsed class members | model/architecture.yaml → entity code_model references; C_ macros project declarations |
| Data fields/indexes/constraints and business association rules | model/architecture.yaml → data_model; source_fact bindings verify parsed properties; D_/R_ macros project the summary |
| Scenario order, endpoints, guards, state transitions and unbound class semantics | sources/<mode>/<id>/content.puml |
| Addressable local label, kind and requirement/evidence links | per-view view.yaml → elements |
| Persistent short-reference allocation | workspace references.json |
| Pair-specific semantic findings and correspondence | workspace comparisons.yaml |
| Capability scope, discovery classification and coverage gaps | mode coverage.yaml |
| Accepted source inventory and coverage fingerprint | mode analysis-receipt.json |
| Retired semantic identities and explicit replacements | mode identity-map.yaml |
| Shared reminder handling (does not change conformance) | workspace review-decisions.yaml |
| DFD nodes and named data flows | sources/<mode>/<id>/content.yaml |
| Global palette and fonts | styles/tokens.yaml |
| Alias mapping, local aliases, basis, constructs, description_name | per-view view.yaml |
| Per-kind questions, planned counts, decomposition axes and rationale | project.yaml → view_plan |
| Kind-specific visual policy | view.yaml visual_strategy + visual-system.md |
| Layout preferences | per-view layout.yaml |

Generated files are never the only editable sources. `generated/*-registry.puml`
defines `$N_alias`, `$T_alias`, `$D_alias` and `R_relation_id()` from each view's
mapping. Native declarations use `component "$N_api" as api`, for example.
Parser-backed class/table declarations use `C_alias()` / `D_alias()`; edit selected
bindings or the actual source, not the generated fact store or registry.
Container macros take `$N_api` as their label argument. Repeated sequence objects
may map multiple aliases to the same entity; they remain distinct runtime objects.

Use shared relation macros for topology views. A message is a scenario occurrence,
not automatically a static dependency: do not register every message globally.
Record diagram-local helpers in `local_aliases`. Alias checks cover this restricted
convention, not a complete PlantUML parser. Native constructs outside it need
explicit review and a disclosed automated-check limit.

See `assets/schemas/architecture.schema.json` and `manifest.schema.json` for field
definitions. IDs use lowercase letters/digits/underscores and start with a letter.

See [as-code contract](as-code.md) for capabilities, version locks and migration.

## Analysis provenance and impact

Canonical links already form the impact chain: evidence carries source/path/symbol
and hash; entities/relations carry evidence_refs; views carry entity_refs,
relation_refs and evidence_refs. Derive the reverse index from these fields rather
than maintaining a second editable relationship graph.

Keep analysis scope, tool capability results, coverage dependencies and unknowns in
evidence.md. A coverage dependency records an inspected module/registration/config
path, its architectural question, affected fact/view IDs where known, and remaining
gaps. It captures discovery inputs even when they supply no final entity evidence.
The accepted source inventory is retained in each mode's `analysis-receipt.json`;
`analysis-start` writes the working inventory to `analysis-pending.json`. Commit the
accepted receipt with `coverage.yaml`. Additional query caches are disposable under
the [analysis cache](analysis/git-baseline.md). A missing receipt requires renewed
analysis acceptance; a missing query cache does not erase the accepted inventory.
