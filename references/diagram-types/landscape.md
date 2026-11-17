# System landscape

In ArchCoder this overview may be the homepage, but it does not replace the mandatory
focused context, container, component, class/code and sequence views.

Scope: a named organization, department, product domain, business capability or bounded
context. Show people, software systems and their relationships without focusing on a
single central system. Keep container/component internals in each system's own views.

Use named groups to show organizational ownership; include person-to-person relationships
when they explain the business interaction. A feature team spanning services is not a new
system identity. For large scopes, split by related system sets and retain overview links.
Use optional details/perspectives for ownership rather than deeply nested boxes.

Use `kind: landscape`, native C4 Context macros (`Person`, `System`, `System_Ext`,
`Enterprise_Boundary`, `Rel`). Include names, types, short responsibilities and business
relationship labels, usually without protocols. Link systems to their own context and
container views using shared entity identity and related-view navigation. This view may
be the homepage for a multi-system package; keep one selected `home`.
[Template](../../assets/templates/plantuml/landscape.puml).
