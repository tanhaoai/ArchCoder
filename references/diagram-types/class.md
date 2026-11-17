# Code / class view

Scope for C4 code detail: one important or complicated component. Use actual language
constructs; UML Class works for object-oriented classes/interfaces. Distinguish public
contracts from internal implementation and show the relationships needed to explain a
pattern. Avoid expanding the entire application's classes or every field/method.

Select only members relevant to the question, including when reverse engineering from
an IDE. A delivered mode must include focused class/code views covering core logic and
identified security-risk classes; consult the code-target ledger in coverage.yaml. For
non-object-oriented code show real modules/functions with explicit stereotypes.
A domain-model class diagram is also valid, but label that different scope explicitly.

For As-Is Python/JS/TS declarations, use [source extraction](../analysis/source-extraction.md)
and bind `code_model` to the class and selected members. Author `C_alias()` rather than
duplicating signatures in PlantUML. Keep conceptual unbound classes in separate views.
Relation semantics remain independently reviewed.

Native UML supports class, abstract class, interface, inheritance, realization,
composition, association and multiplicity. Preserve these meanings rather than replacing
them with generic dependency arrows. Advanced generic/contract semantics require review.
[Template](../../assets/templates/plantuml/class.puml).

Apply the [core coverage decisions](../analysis/core-coverage.md) when selecting or
omitting this view; retain the owner, architectural question and evidence in coverage.md.
