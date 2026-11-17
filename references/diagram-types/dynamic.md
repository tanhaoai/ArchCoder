# Dynamic view

This is an optional supplement in ArchCoder. It cannot replace the mandatory
sequence view; record its own question or name the sequence that already covers it.

Scope: one feature, use case or representative runtime collaboration. Select instances
of static elements that participate; use the abstraction level appropriate to the audience.
Limit scope and avoid exposing components inside multiple external systems unnecessarily.
Prioritize complex or recurring interaction patterns rather than one view for every feature.

Two representations are supported:
- `kind: sequence`: [timeline](sequence.md), participants across the top, time downward.
- `kind: dynamic`: native UML communication-style boxes and numbered interactions in a
  free layout. Number each message to establish order; distinguish different interactions
  between the same pair rather than collapsing them into one generic relationship.

Show responses when they explain the scenario. Conditions, loops and lifecycle events
may use sequence notation when precision requires them. Keep messages as local source
statements: a scenario message is not automatically a new shared static dependency.
Re-use registered element IDs but distinguish repeated runtime occurrences with aliases.
The diagram should state its scenario and important excluded alternatives.

The `dynamic` renderer uses native PlantUML boxes/arrows, not C4 dynamic macros. Label
participant types/technologies and supply a legend for local conventions. Use
[communication template](../../assets/templates/plantuml/dynamic.puml); switch to sequence
when numbering alone makes branching/concurrency ambiguous.
