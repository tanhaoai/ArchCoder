# Shared drawing rules

Read before authoring any architecture view; then read only its diagram-type guide.

## Scope and abstraction

Choose the audience, question and scope before selecting symbols. Start with context
and logical containers; add lower levels only when they explain something useful.
A system contains applications/data stores (containers); an application contains
functional code groupings (components); code elements implement a component.
Components are not independent deployment units. C4 containers are not Docker containers.
Separate logical ownership from physical placement; one process/host can contain
multiple isolated applications. Specify whether “database” means schema, data or server.

Represent layers, libraries, modules, departments and service groupings as named groups
around existing elements. Add an abstraction only when its definition is explicit.
A hardware-system abstraction may describe an integration endpoint without exposing
hardware internals. Keep the model connected to actual code through names, packages
or module boundaries. Feature teams spanning services update those services' views;
they do not create duplicate system identities for each business capability.

A container diagram has one system in scope and shows its applications and logical
data stores. A component diagram has one container in scope and shows its internal
components. A code diagram has one component in scope and shows its implementation.
An entity keeps its level when it appears as a collaborator in another diagram. A database
or storage bucket owned by the system is a container; database servers/replicas are
deployment details. A table may be a code element in a component implementation or a
record in a separate data model. Sources: [C4 containers](https://c4model.com/abstractions/container),
[component diagrams](https://c4model.com/diagrams/component), [code diagrams](https://c4model.com/diagrams/code).

### Names across drill-downs

Use the same model entity at both ends of a structural drill-down. For example, a
container named 应用服务 is the subject of 组件图 · 应用服务. Its components can each
be expanded in the same way. Rename the entity in the shared model once. A local
diagram alias may differ from the model ID, but its label must use its own registry
macro. Bind `parent_entity` by model ID. Declare the same `focus_entity` when needed.
Inside a C4 boundary, an internal node's model parent is the enclosing entity.
A component view expands exactly one container. Another aspect of the same container
may use a second component view bound to that same container ID. A component opens
a code view. Its collaborators cannot become drill-down targets by being drawn nearby.
Choose model names for architectural roles (文件存储, 数据库, 本地推理服务). Put contents,
technology and interactions in the fields that describe them. The pre-render name
sets restrict each child title to its actual parent. Data and deployment subject
titles follow their own naming rules in the interactive reader guide.

## Element content and notation

Every element needs a name, explicit type and short responsibility. Containers and
components also need concrete implementation technologies that explain their role: runtime,
framework, protocol, persistence or important implementation mechanism as relevant.
Do not impose a keyword quota or repeat a generic stack on unlike components.
Keep each responsibility within 80 Unicode characters, counting spaces and punctuation.
Describe the input/object, action and result or boundary; distinguish sibling adapters
by actual behavior. Keep technology separate and within 80 characters as well.
Persons and external systems need no invented implementation stack. State what a store holds.
Use model responsibility/technology macros in C4 sources so previews cannot retain stale
hardcoded wording. Native code views retain real members and inheritance; add concise
role text when names alone do not explain the types. For unresolved designs use a technology category or alternatives;
for existing systems use the evidenced choice. Version precision is optional; major
versions can expose meaningful differences without copying every dependency version.
Explain unfamiliar abbreviations and internal code names inline or in a nearby glossary.

C4 is notation-independent. Use simple rectangles while drafting. The local blue/gray
palette and native C4 shapes are defaults, not semantic requirements. Identify what
“internal/external” is relative to. Person, cylinder, bucket, folder, queue/topic and
component shapes may improve recognition; type text remains authoritative. Use actual
native symbols supported by the renderer rather than decorative substitutes.
Keep element sizes similar unless size intentionally encodes a documented property.
Explain icons, including vendor icons. Check monochrome and color-vision readability.

A diagram's legend explains every meaningful variation in shape, color, icon, border,
line style and arrowhead. Generated C4 legends cover native styles; supplement them
with one authored legend or notes for local conventions and omission rules. The
compiler merges the native style table into that legend; inspect exports for both. A side panel may
hold long evidence, but exported diagrams retain essential type/role/legend context.

## Relationships

Prefer labeled unidirectional arrows. Read “source + action + target” to verify direction.
Use specific actions rather than “uses”; add protocol/data format to interprocess
relationships where relevant. Context/landscape omit implementation detail; ordinary
in-process method calls do not need a protocol label.

Choose dependency, request, data or event-flow semantics deliberately. A static request
arrow can imply its response; distinct interactions such as synchronous lookup and
asynchronous publication deserve separate arrows. Dynamic views may show responses.
Use one clear arrowhead by default. If line style encodes synchronous/asynchronous,
explain it and apply it consistently: a default dashed C4 relationship does not imply
asynchronous execution. Native UML arrow semantics remain intact in UML views.

## Layout, slicing and omissions

No orientation is universally correct. Preserve relative element placement across
zoom levels where practical; select direction and spacing for readability.
Split dense views by scope, feature, scenario or environment while retaining an overview
and navigation. Model relationships remain intact even when a view selects a subset.
Crosscutting logging/auditing can be omitted or replaced by a documented symbol: state
which elements/relations were omitted and why. Do not silently hide a required interaction.

Use optional perspectives/details for ownership or security rather than loading every
fact onto the canvas. Alternative graph/tree views may show the same model if their
semantics are explained; do not claim the current renderer implements unprovided layouts.

Review actual light/dark exports at readable size for labels, line direction, containment,
clipping and legend coverage. Ask whether the image can be understood without narration.
See [acceptance](consistency.md) for the package checks and review record.
