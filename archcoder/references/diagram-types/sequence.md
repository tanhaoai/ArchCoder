# Sequence view

Every delivered ArchCoder mode requires a core-scenario sequence view; a numbered
collaboration diagram does not replace it. Assess other core interaction families and
relevant failure/security-boundary cases using the coverage ledger.

Apply [dynamic-view scope rules](dynamic.md). Model one scenario using instances of
relevant systems, containers, components or objects. Arrange participants horizontally
and ordered messages vertically. Use one chosen abstraction level plus the surrounding
participants needed to understand the scenario.

Native UML supports participant, actor, calls/returns, asynchronous messages,
activate/deactivate, alt, opt, loop and par. Show success/failure alternatives only as
needed by the question and evidence. Preserve return and asynchronous-arrow semantics;
a drawn asynchronous arrow does not prove a delivery guarantee. Guards, loops and
lifecycle events can add precision without expanding the whole system.

Messages stay in native source; do not register every occurrence as a shared relation.
Use stable entity IDs and occurrence aliases. Confirm the ordering against implementation
or explicit design assumptions, then inspect the rendered messages and fragment bounds.
[Template](../../assets/templates/plantuml/sequence.puml).
