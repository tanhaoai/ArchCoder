# Interactive contract

Authoring inputs: `project.yaml` + per-view `view.yaml`; generated portable navigation index:
`manifest.json`. `home` references one selected context or landscape view; `entry_entity` exists in
that overview. Additional context/landscape slices appear before container views. `parent_view` forms an acyclic tree.
Every `alias_map` value is a registered entity; repeated lifelines may share an ID.

The compiler maps native PlantUML SVG `data-entity` / IDs and generated internal
anchors into `data-entity-id`. DFD nodes map from their explicit YAML aliases.
Sequence/activity names receive trusted internal anchors from the registry. There
is no label matching. Local states may remain local; a view's entity buttons provide
access to registered subjects even if a native diagram lacks a clickable group.

All HTML pages embed model/navigation data, CSS, JavaScript and both theme SVGs.
No fetch, server, CDN or frontend framework is required. DOM text uses textContent;
Jinja escapes HTML and embedded JSON. SVG safety validation precedes publication.

The homepage entry chevron opens its related logical container view. In workspace
pages, a single element click opens details; double-clicking a drillable element or
clicking its chevron enters its internal view. The chevron also supports Enter/Space. Related views
are derived from entity_refs and include only generated targets. Breadcrumbs follow
parent_view; selection uses hash history and native browser Back/Forward. Search
matches entity IDs/names and highlights every mapped occurrence in the current view.
Hint toggles reveal security/operations details with explicit basis; absence means
unknown, not safety. Selection uses the existing glow and bold emphasis without
adding text underlines; preserve any native notation. Preserve notation under both pre-rendered themes.

Use `tests/test_v3.py` for mapping, link, safety and shared-state invariants, and
`tests/browser_v3.py BUNDLE` in a Chromium-capable environment for real offline UI
checks. Failed browser launch remains a failed acceptance condition.

Desktop details occupy a sticky right grid column; never a fixed overlay. Closing
selection restores the overview. Narrow screens place details below the main canvas.
The sidebar is the sole complete view catalog; omit duplicate homepage browse cards.
All titles use project abbreviation + kind label + description_name.

Each selected view has one canvas and one SVG per theme. Logical container and
per-environment deployment views have independent navigation targets with shared
entity identity. No special page composition or pairing fields are required.

Container activation opens the component diagram scoped to that container in a dialog,
not a list of components. Component activation drills into its registered internal code
view. Declare focus_entity on component/class views; mere entity presence is not ownership.
In legacy bundles leaf nodes without an internal view are inert; ArchCoder workspaces keep them selectable for reference and feedback. The popup embeds only the diagram canvas; page headings, breadcrumbs, sidebar,
details and toolbars are hidden. Its compact header provides Back/Forward, Close
and an expand link to the currently displayed full page, including after further
drilldown. Multiple scoped views appear as diagram tabs.

Sidebar order is container level → component level → code level, with diagram kinds
grouped within each level. Container/deployment views lead the container level; component
views lead the component level; class views lead the code level. ER/data-flow and scenario
views follow their actual scope, inheriting the parent level unless navigation_level
explicitly records a different scope. Do not group all sequence or ER views globally.

## Visible entry affordance

Derive clickability and its style from the same exact scoped destination lookup.
Use a small inset chevron on a quiet rounded tile (no circular badge or glow),
with stronger contrast on hover and a distinct keyboard focus. Show it only when a
real internal view exists (or the context entry has a container destination).
Leaf nodes have no drill badge; ArchCoder workspaces still allow selection and feedback. Preserve their architecture content.
Explain the badge on full and embedded canvases. Badges belong to the HTML UI,
not the exported C4/UML notation; preserve text without underlines.

## Diagram viewport

Full and embedded canvases support pointer-anchored wheel zoom, primary-pointer
panning, zoom buttons and fit/reset. Share one viewBox across light/dark SVGs.
Keep controls stationary and suppress node activation after a drag threshold;
ordinary clicks and entity keyboard activation retain their navigation behavior.
Canvas keyboard controls: arrows pan, +/- zoom, 0 fits. Viewport changes never
write canonical sources or alter standalone SVG exports.

## ArchCoder v4 reader

For workspace pages, read [element addresses](element-addresses.md) and
[review workflow](workflows/review.md). Clicking an element selects its evidence and reference;
clicking the separate chevron or double-clicking a drillable element drills down.
Comparison panes keep element selection local and disable drilldown. Display short view references in navigation.
Comparison is an optional layer in each To-Be/As-Is page, not a separate page. Pair identity
and reviewed differences are shared by both sides. Opposite-only elements remain accessible
in the summary; no geometry-based semantic matching is permitted. Snapshot version and
freshness observations accompany links, feedback and exported review graphics.

## Reader legend

Place the legend inside the upper-right corner of each diagram, expanded by default.
Its title toggles collapse. Reserve space so it never covers nodes or entry chevrons;
on narrow canvases reserve space above the drawing. Keep zoom/pan coordinates relative
to the remaining drawing area. Legend clicks, scrolling and text selection must not
trigger diagram selection, panning or zoom. Each comparison pane has its own legend.
Standalone SVG/PNG exports retain the native legend.
