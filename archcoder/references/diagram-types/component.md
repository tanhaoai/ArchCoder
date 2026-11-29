# Component view

Scope: one application container. Components are related functionality behind interfaces,
implemented by code within that container; they are not independently deployed services.
Draw a named container boundary corresponding to the parent container view. Optionally
show its system boundary and retain relevant sibling containers/external systems.

Give components names, technologies and responsibilities; reflect actual code groupings.
Show genuine layers, ports/adapters or module/library groupings around components rather
than replacing concrete components with generic “UI/business/data” boxes. Label dependency
intent; in-process calls normally need no protocol, external calls do.

Use this view when internal structure needs explanation. Simple applications may not need
it; use ER for a data store's internals. Slice a large application by feature or functional
area, state the slice and documented omissions, and retain a route to its parent view.

UML Component is the default local notation (`component`, `interface`, `package`, dependency,
`note`); `notation: C4 Component` also works with native C4 macros. Native UML names alone
are insufficient: include type/technology and short responsibility in labels or adjacent
notes. Preserve provided/required-interface semantics. Ports/interface-contract correctness
requires manual review; rendering does not prove it.
[Template](../../assets/templates/plantuml/component.puml).

Apply the [core coverage decisions](../analysis/core-coverage.md) when selecting or
omitting this view; retain the owner, architectural question and evidence in coverage.md.

For the component-level interface view of an external dependency or logical store,
bind `dependency_interfaces` to its identity in the container diagram. The
generated title is the registered container name followed by `-接口`. Draw the
consuming components inside their actual application boundaries and link each
operation to the consumer's implementation in its existing code view. Include the
dependency's technology and responsibility plus source evidence for each use.
