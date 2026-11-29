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
The sidebar lists diagrams by destination level. 系统级 opens 系统上下文 (系统全景 for a landscape);
容器级 opens 容器图. Use the full scoped title and question as the link tooltip. Under 组件级,
list each depicted container by its registered name and open its component block diagram.
Under 代码级, list components by name and open their class/code view.
Under LangGraph 图, link directly to every detected graph using its subject alone. Group alternate projections
of one subject and expose them on its page. Keep the page heading “diagram kind · topic”.
All code entries open a real implementation diagram. A gray component-level row is reserved
for a container actually drawn in a container view with ownership traced to a registered
external system. The compiler omits internal gaps in a partial directory and lists them under
范围、限制与待确认事项. External subjects do not enter the parent's structural name set. Carry the current sidebar offset
across navigation, including offline pages and collapsed mobile directories.
Open entity and source details in a right-edge overlay drawer. Selecting or closing details must preserve the canvas dimensions, pan and zoom. Respect reduced-motion preferences.

Each selected view has one canvas and one SVG per theme. Logical container and
per-environment deployment views have independent navigation targets with shared
entity identity. No special page composition or pairing fields are required.

Container activation opens the component diagram scoped to that container in a dialog,
not a list of components. Component activation drills into its registered internal code
view. Declare focus_entity on component/class views; mere entity presence is not ownership.
Leaf nodes remain available through search and the reference index. The popup embeds only the diagram canvas; page headings, breadcrumbs, sidebar,
details and toolbars are hidden. Its compact header provides Back/Forward, Close
and an expand link to the currently displayed full page, including after further
drilldown. Multiple scoped views appear as diagram tabs.

### Classification and entry

Keep a consistent heading color for each sidebar group in light and dark themes. Bind
colors to group IDs so the palette stays stable when a project omits a group.

Run `name-sets --mode as-is|to-be` before authoring a drill-down. It reads model
IDs, ownership and the elements depicted in each parent view. The same selection
runs before drawing or publishing. A C4 parent/child pair follows context → container
→ component → code. Choose the child by ID. Both ends display the registered name.
A database or file store remains a container in the diagram. Its chevron opens the
registered interface view when available, as well as the 数据模型 showing records owned by that store. The 数据模型 group links to the
same pages by data domain. Keep the 组件级 links for actual component block diagrams. Showing a subject in the directory never
changes the entity type. An element reference in a parent drawing is not a child view.

Behavior diagrams have a separate directory group. Their reported participant
level can still describe the contents. A LangGraph with a uniquely evidenced
component or code owner uses that parent's name set. Both bound graphs and unresolved builders appear in the independent LangGraph 图 group.

For a data model, name the represented domain or relationship (访问控制与外部来源,
资料与记忆映射). For a deployment, combine environment or site with its topology
(本地开发拓扑, 生产集群拓扑). A subject can span several entities. Put questions,
procedures, examples and lists of individual tables or hosts in the description.
The compiler catches empty, generic and question-form titles. Review the remaining
word choices for accuracy against the actual records, nodes and deployment scope.

## Visible entry affordance

Derive clickability and its style from the same exact scoped destination lookup.
Use a small inset chevron on a quiet rounded tile (no circular badge or glow),
with stronger contrast on hover and a distinct keyboard focus. Show it only when a
real internal view exists (or the context entry has a container destination).
On the diagram canvas, subjects without an expansion are gray and inert for mouse and keyboard in both themes. An ER table with registered full field details has a real expansion and stays interactive. Keep their facts accessible from the reference index.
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
[review workflow](workflows/review.md). Clicking an enabled element selects its evidence and reference;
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


### Dependency interface views

Use a component view for the project's use of a depicted dependency container.
The compiler appends the literal suffix `-接口` to the registered container name.
Set `parent_view` to the container diagram and both `parent_entity` and `focus_entity`
to the dependency. This also applies to a system-owned logical database or file
store implemented on external technology. Preserve its existing parent and data models.

Populate `dependency_interfaces` with source-backed operations. Each item has
`consumer` (a first-party component), `operation` (the API or protocol call and its
purpose), `code_view` (that consumer's class/code diagram), `code_entity` (the
implementation drawn there), and `evidence_refs` included in the view. Draw the
dependency and its consumers as peers, with the evidenced usage relationships.
The page shows the dependency's registered technology and responsibility, links
each operation to the selected code entity and cites the call site. For a dependency
with no evidenced consumer code, retain the existing availability rules.
