# System context

Scope: one software system, its users and directly related external software systems.
Explain what the system provides, who uses it, for what purpose and how it fits into
its environment. Represent the target as one box; internal applications/stores belong
in [container](container.md) views. Omit protocols and implementation technologies.

Model people as roles/personas when useful, with name and short description. Include
administrators when their interaction matters, such as a dedicated management UI;
separate functional and operational audience slices when necessary. External systems
remain black boxes. Add specific, directed business-interaction labels.

Use native C4 `Person`, `System`, `System_Ext`, `Rel`. Keep the system ID stable when
it becomes a `System_Boundary` in a container view. One chosen context may be `home`;
additional slices require distinct questions and an explicit split axis. ArchCoder delivery
also requires container, component, class/code and sequence views; unresolved internal
evidence is a delivery gap, not permission to claim a context-only package complete.

For a library, identify the real host system before drawing its context. Do not turn
an embedded library into a fictitious independently deployed service.
[Template](../../assets/templates/plantuml/context.puml).

If only a library integration example identifies the host, label that host inferred
and the context illustrative. Keep unspecified users/external systems unknown;
never invent them to fill the canvas. Explain the library inside the host application
in the child views. The homepage title must identify this limited integration scope.
