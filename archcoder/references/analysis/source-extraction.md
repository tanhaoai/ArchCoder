# Parser-backed source facts

Use before authoring or re-analyzing As-Is class declarations and explicit SQL schemas.
It also supplies lexical candidates for other diagram kinds. To-Be stays requirement-driven.
Architecture boundaries, ownership, dispatch and runtime behavior still require the
[per-kind review](extraction-reliability.md).

## Extract, inspect, bind

1. Establish the source inventory with `analysis-start`. For whole-system As-Is analysis,
   configure `extraction.roots` in `model/architecture.yaml` for every owned implementation
   directory, including each independently shipped application. Use source IDs from
   `sources` and paths relative to their registered directories. Select narrow roots
   wherever a repository also contains external services, fixtures or generated assets.

   ```yaml
   extraction:
     schema_version: 1
     roots:
       - {source: web, path: '.'}
       - {source: backend, path: knowrelay}
     files:
       - {source: backend, path: knowrelay/schema.sql, dialect: postgres}
   ```

   The optional `files` list supplies per-file parser settings and can select files
   outside the discovery directories within a registered source. Overlapping roots
   and a file override yield one record per source ID and relative path.
2. Invoke `run.py extract --mode as-is` in the target project. Each extraction and
   `extract-check` enumerates the current files on disk, including new untracked files.
   Discovery includes Python, SQL, JS/JSX and TS/TSX extensions, skips symlinks,
   nested Git worktrees, virtual environments, conventional dependency, build and
   cache directories, and excludes the project's `docs/architecture` tree when
   encountered under the repository source root. Inspect the generated file list
   against the source inventory and record unsupported languages separately.

   For a selected-file analysis, use `run.py extract --source SOURCE_ID --path PATH`.
   Repeat `--path` for a batch. SQL needs a declared dialect such as `postgres` or
   `sqlite`. Pass `--dialect` on an explicit selection or edit the file entry.
   Without configured roots the selection stays fixed. On the first run without
   roots or explicit selections, supported evidence files seed the selection.
3. Inspect `model/source-facts.json`: files/backend versions, facts, exact ranges and
   diagnostics. The store is generated; change source/config and re-extract to change it.
   `parsed` describes selected syntax, never full architecture coverage. `partial` retains
   unsupported syntax, missing dependencies and ambiguous declarations as explicit gaps.
4. Register the architectural entity, then invoke
   `run.py bind-source --entity ENTITY_ID --fact FACT_ID [--member MEMBER_FACT_ID ...]`.
   Classes default to all unambiguous methods/fields; modules use the `<module>` fact
   with same-file functions/fields, and standalone function bindings use an empty member
   list. Select only members needed for the
   view's question. Tables populate all extracted fields, indexes and constraints.
   Binding preserves entity identity, field descriptions and display key selection,
   and registers exact evidence. Inspect the result before publishing.
5. Class view sources use `C_alias()` for each bound class; table views use `D_alias()`.
   Use `view.code_members` to select bound members per alias, and `view.code_elements`
   to map existing local IDs to member fact IDs. This preserves copied member locations
   when replacing hand-written `$L_` rows. Multiple old addresses may share one actual
   member; no duplicate implementation is inferred.
   Parser-backed class views accept generated class/relation macros, scoped packages,
   captions and notes/legends,
   with layout in its sidecar. Keep unbound conceptual abstractions in a separate view.
   Use existing `R_relation()` macros with relation `code_relation.kind` to retain
   inheritance, realization, dependency, association, composition or aggregation, with
   optional endpoint multiplicities. These relation meanings remain reviewed facts.
   Member signatures are
   projected from facts, rather than copied into `.puml`.
6. Run `extract-check`, then normal analysis/render/review/browser/check gates. Validation
   independently re-extracts files and rejects edited/stale stores, nonexistent members,
   wrong ownership and bound schema mismatches. After code changes, review affected
   bindings/evidence. `extract` never silently updates old evidence hashes to certify
   review. Remove superseded unused evidence only after checking its references.

## Implemented capabilities

| Backend | Scope | Boundary |
|---|---|---|
| Python standard-library AST | Classes, signatures, annotated/observed fields, imports, lexical calls, branches and state writes | No target execution/import. Annotations do not prove runtime types. Decorators/metaclasses/registration need review. Interpreter must support source syntax. |
| Optional Tree-sitter JS/JSX/TS/TSX | Named classes/interfaces/functions, members, imports and lexical calls | ERROR/MISSING nodes and unsupported expressions are reported. Arrow functions and omitted subtrees remain gaps. No symbol/type resolution. |
| Optional SQLGlot | Explicit CREATE TABLE/INDEX, columns, composite keys, constraints and reference actions | Dialect required. ALTER/migration replay, procedural SQL and ORM mapping are not implemented. DDL does not establish deployed schema. |
| Existing IDE/LSP adapter | Available definition/reference/implementation/call queries | Separate evidence backend; results are not automatically promoted into the declaration store. Verify actual capabilities and wiring. |

For SQL embedded in Python, add `embedded_sql: [{symbol: SqliteSaver.setup, dialect: sqlite}]`
to that file's extraction entry, then re-extract. The selected symbol may be a constant
or method containing explicit SQL execution calls. Only static string construction is
resolved, without importing or executing the application. Literal SQL keeps exact source
ranges; composed strings explicitly retain their enclosing Python expression range.
Dynamic expressions, PRAGMA/ALTER and migration replay remain diagnostics. Generated SQL
types/definitions use the selected database dialect rather than generic translated types.

Install SQL and Tree-sitter dependencies in the skill environment using
`requirements-extraction.txt` and `requirements-treesitter.txt`, respectively. AST needs
no additional package. Installation ships adapter source and pinned requirements, not
another host's native binaries/environment. Backend absence is a capability gap, never
an empty successful analysis.

## Identity, comparisons and limits

Identity uses source ID, relative path, kind and qualified symbol, not line numbers.
Comments and signature changes preserve declaration IDs. Explicit Python overload groups
with one implementation bind that implementation and retain its canonical ID; overload-only
signatures and multiple implementations remain ambiguous. Other duplicate declarations remain
ambiguous candidates. Repeated calls are occurrence candidates, not durable runtime IDs.
Renames/moves change source identity; preserve the architectural entity ID and rebind
deliberately. Copied diagram locations continue to use the existing identity ledger.

`code_model` stores declaration/member references. Comparison and render invalidation
include resolved properties, so signature changes are detected even with unchanged IDs.
Data model `source_fact` binds a table, field, index, constraint or FK relationship;
registered structural properties are checked. For bound FKs, use the extracted SQL
definition and action strings, with `unspecified` for absent clauses, and bind both endpoint
tables. Multiplicities and business rules require separate review.

SQL defaults remain expressions, not evaluated values. Unknown nullability or parser gaps
require partial table details. Generic entity/relation `fact_refs` are evidence candidates;
they do not verify natural-language responsibilities or arrow semantics. Multiple field
writes remain lexical observations; the displayed field prefers an explicit annotation
or otherwise a representative assignment, never an inferred runtime default.

Legacy bundles remain readable without extraction configuration and report `not-run`.
Rendering acceptance does not become parser verification. Re-analysis migrates supported
declarations using this workflow. To-Be/As-Is conformance still requires evidence-based
review; the parser does not decide business requirement satisfaction.
