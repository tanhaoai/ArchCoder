# Semantic queries and fallback

## Capability check

Prefer an available IDE semantic API or LSP client connected to the correct workspace.
Record the backend, workspace roots, language/server version, configuration and actual
query capabilities. Typical servers include Pyright for Python and TypeScript Language
Server for JavaScript/TypeScript; neither is a required rendering dependency.

For an LSP connection, initialize with the scoped workspace folders, inspect advertised
capabilities, synchronize documents to the disk snapshot and wait for indexing/readiness
as supported by the client. Issue a definition query at a known local symbol and inspect
the result before relying on the connection. Use the client's negotiated position
encoding, document versions and URI conversion. An executable on PATH, hover result or
successful process launch alone does not prove reference/call-hierarchy support.

Use installed, trusted tooling without executing application code or project startup
hooks. If no usable client/server is available, report that fact and proceed with
static fallback. Installation or a new LSP transport is a separate implementation
choice; do not report semantic queries that were never executed.

## Query only what resolves an architectural question

| Question | Preferred query | Required interpretation |
|---|---|---|
| Where is this imported/called symbol defined? | definition, typeDefinition | Read the target and package boundary |
| What implements this interface? | implementation | Check registration and runtime selection |
| Who depends on this contract? | references | Separate imports, tests, types and executable uses |
| Which calls cross this component boundary? | prepareCallHierarchy, incomingCalls/outgoingCalls | Check support and dynamic dispatch limits |
| What does this module expose? | documentSymbol, workspaceSymbol | Select public responsibilities, not every member |

Save useful observations with source path, symbol/range, query kind, snapshot hash,
and the architectural conclusion they support. A query returning no matches may
mean incomplete indexing or unsupported behavior; it does not prove absence.

Use configuration and text searches alongside semantic queries for routes, event
names, dependency injection, reflection, plugins, SQL, external endpoints and deployment
wiring. Tests illustrate contracts; fixtures and example configurations are not proof
of production use. Record unresolved dispatch and unavailable dependencies as gaps.

## Fallback and reuse

Use rg for candidate discovery and read exact declarations/call sites. A language's
static AST parser, or an already available Tree-sitter parser, can extract imports,
classes and syntax structure without importing target modules. Syntax alone cannot
resolve overloads, aliases or runtime receivers; retain inferred/unknown status where
those affect the conclusion. Never equate regex matches with confirmed call edges.

Cache queries only against matching content, workspace configuration and backend
version. Interface changes can invalidate queries in unchanged callers. Rebuild the
relevant semantic index when resolution configuration/dependencies change; when index
coverage is uncertain, broaden analysis instead of trusting a negative cached result.

## Bounded multi-language query session

Use [language support and adapter options](language-support.md) for the actual query
contract and verification matrix. The probe now accepts explicit language IDs, batches of
files and symbols, references, implementations and call-hierarchy queries where advertised.
Empty/unsupported results remain inconclusive; no application code is executed.
