# Stable diagram references

Every discussion address consists of project, mode, baseline, a semantic view key and
subject key. The reader displays names, never sequential labels. Use “复制定位信息”
to obtain a complete address; do not ask users to transcribe identifiers from a diagram.

| Stable key | Scope |
|---|---|
| `entity:orders` | Shared concept across views and modes, including the same logical table |
| `relation:submit` | Shared static relation |
| `view:checkout` | View identified by meaning; the mode disambiguates target/current |
| `local:checkout:send` | A particular message within that view |

Keep semantic IDs when code moves, line numbers change, names change, or elements are
reordered. Never derive them from diagram order, line numbers or a whole-file content
hash. A different concept gets a new ID; splits/merges need explicit old/new mappings.
`references.json` retains legacy short aliases for compatibility; these are not shown
or offered as a display option. Repeated aliases retain their occurrence in copied
addresses. Preserve the ledger and authored IDs in Git.

## Author addressable native elements

Add only real diagram elements. Their label is owned by `view.yaml.elements`; their
position, ordering, endpoints and control semantics stay in the native source:

```yaml
elements:
  - id: send
    kind: message
    label: 发布扣款事件
    requirement_refs: [req_async]
    evidence_refs: [ev_submit]   # mandatory in As-Is; optional design evidence in To-Be
```

```plantuml
orders ->> payment : $L_send
```

Use each `$L_id` exactly once. The compiler generates a trusted `#ac_id` anchor; direct
URLs and PlantUML includes remain rejected. Similar supported placements include:

```plantuml
alt $L_duplicate
:$L_validate;
state "$L_pending" as pending
pending --> running : $L_start
+ $L_total
```

Choose the appropriate statement for the selected diagram kind. Optional `alias` maps a
local state/activity to its declared native alias when available. The compiler must not
infer identity from visible label text or screen coordinates. Unmapped native constructs
remain available through the indexed source reference; disclose missing canvas anchors.

DFD local `flow` IDs match `content.yaml` flow IDs and their `label` matches the source
`data` field. Both checks are enforced; native DFD geometry keeps its source identity.
Shared `R_relation_id()` macros supply clickable relation labels automatically.

## Reader behavior

A click on an expandable entity selects details; its chevron opens the internal view.
Leaf entities are gray and inert. Their records remain accessible in the reference index.
The index searches names and canonical keys; copy actions include
mode/revision. If file-URL clipboard access fails, a selected text area provides the same text.

The full-source action opens the evidence-bound file snapshot in a dialog, with line
anchors and a separate-page option. It never fetches live code when reading the report.
Native SVG exports keep complete legends; the HTML reader uses a separate compact
legend area. Review exports retain legend information in their accessible description.
A feedback export is inert JSON and explicitly imported by the agent. Local HTML does
not write source files, run source code, or automatically send messages.

## Explicit identity migration

Preserve existing keys by default. After an authorized move/split/merge has changed the
canonical model, register retired addresses with
`identity-map --mode MODE --from OLD_KEY --to CURRENT_KEY --reason 'Meaning and mapping'`.
Repeat --to for splits; multiple old keys may map to the same current key for a merge.
Active old keys, missing destinations and cycles are rejected. `resolve-reference --mode
MODE --key OLD_KEY` returns current choices. The reader resolves retired element links and
retains a choice page for retired view URLs; a split never silently selects one successor.

Evidence supports checked one-based `line`/`end_line` ranges. Python symbol-only evidence
resolves a unique AST declaration; other languages or ambiguous symbols require an explicit
range obtained from the semantic backend. Optional `encoding` handles non-UTF-8 text; BOM
and Python encoding declarations are recognized. Invalid ranges and binary text are rejected.
