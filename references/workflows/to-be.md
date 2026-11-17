# Requirements → target architecture

Assign stable requirement IDs to functions, nonfunctional goals and hard
constraints. Record their original source location. Separate explicit requirements,
design decisions, assumptions and unresolved conflicts. Choose one coherent default
design; alternatives belong in decisions, not overlaid on one diagram.

Every target entity references requirements, decisions or assumptions. Each view
references the requirements it addresses. A proposed control is valid in to-be,
but label it proposed. Ordinary gaps can use explicit assumptions; fundamental
conflicts remain unresolved until a feasible tradeoff is selected.

Design logical containers/components and interfaces, then interactions, state,
activities and data. Map logical services to deployment instances and trust
domains without changing their identity. Define failure, cancel and recovery
paths where the requirements demand them; do not equate request cancellation
with cancellation of an external task.

Write requirements-map.md with requirement → entity/view/constraint and remaining
gap. Write decisions.md with rationale, assumptions.md and scope README. Coverage
can be `assumption-based` only after the view's actual rendering and review checks
pass; unmet checks remain failed.

Record observable acceptance criteria in requirements[].acceptance with stable id, text and
verification (static/test/runtime/manual). Link local messages, conditions and fields to their
requirements using view.elements. A diagram reference proves design coverage, not implemented
acceptance. Preserve unresolved conflicts and checks that need runtime evidence. See
[review](review.md) before accepting implementation findings.

For file-backed requirements register their original file in model.evidence and link each
requirement via evidence_refs. This pins requirement text to inspected bytes and lets refresh
flag an edited requirement document. A free-text source description alone is not a content hash.

Before selecting or reusing diagrams, execute the complete per-kind procedure in
[view selection](../diagram-selection.md). Deliver all five mandatory kinds; record the
remaining seven decisions, capability diagram needs and core/security code targets in
coverage.yaml. Missing evidence remains a named gap, never an invented implementation.
