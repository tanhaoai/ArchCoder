# Language capabilities and evidence

The renderer consumes architecture models with optional parser-backed declarations. Report the actual
analysis backend and queries used for each language. Source readability, supported LSP
transport and verified semantic behavior are separate capabilities.

| Language | Current verification | Boundaries |
|---|---|---|
| Python | Deterministic AST declarations/lexical candidates and binding tests; real pylsp definition/reference queries | Dynamic effects and dispatch require review; tested pylsp has no implementation/call hierarchy |
| TypeScript / TSX | Optional Tree-sitter declarations/error detection; existing TypeScript server alias/interface/outgoing-call tests | Unsupported subtrees remain gaps; no complete frontend or dynamic registration claim |
| JavaScript / JSX | Optional Tree-sitter declarations; existing real CommonJS server definition/type-definition/reference fixture | Syntax extraction does not resolve runtime targets |
| Java, Kotlin, C#, Go, Rust, C/C++, Swift, PHP, Ruby | Language IDs can be selected for an externally installed trusted LSP | No bundled language server or verified framework coverage; disclose unavailable/untested queries |
| SQL/DDL | Optional SQLGlot CREATE TABLE/INDEX facts and schema bindings | Dialect required; ALTER/migration replay and live database inspection are not implemented |
| ORM, YAML/JSON/TOML/Shell | Source evidence and agent-authored schema/configuration models | No automatic ORM mapping or deployment topology verifier |

`ms-swift` is a Python repository, not evidence of Swift language support.

Use [source extraction](source-extraction.md) for adapter setup, scope, identity,
bindings and validation. An installed backend does not imply complete syntax support.

## Query adapter

`scripts/lsp_probe.py` supports `symbols`, `definition`, `type-definition`, `references`,
`implementation`, `incoming`, and `outgoing`. Select `--language` or use the file-extension
mapping. Capabilities are checked before each operation; unsupported and empty results
remain explicit. It never invokes application commands or accepts workspace edits.

```bash
python scripts/lsp_probe.py --root /repo --file src/main.ts \
  --server /trusted/bin/typescript-language-server --server-arg=--stdio \
  --query definition --query references --line 10 --character 8 \
  --timeout 30 --output /writable/typescript-query.json
```

Coordinates are zero-based UTF-16. `--queries FILE.json` accepts a list of
`{kind, file, line, character, language?}` queries in one server session; each opened
document has its hash recorded and checked again at completion. Save the result with
the analysis evidence. A returned result still requires inspection of the code and wiring.

`--initialization-options FILE.json` supplies a trusted server's initialization settings.
For an isolated TypeScript installation, specify
`{"tsserver":{"path":"/trusted/typescript/lib/tsserver.js"}}`.
The verified toolchain is typescript-language-server 5.3.0 with TypeScript 5.9.3;
servers/versions with different capabilities must be verified separately.
Python can use the existing `--pylsp-python` and `--cache-dir` launcher.

A session returns 0 only when all requested queries returned results, 2 when a requested
query is unsupported/empty, and 1 for transport/protocol/source-change failures. None of
these is a whole-project semantic acceptance verdict. The adapter is bounded and exits
after the batch; it is not a long-running index service.

## Extending verified support

For each new backend, record workspace/package discovery, server version/configuration,
known local definition resolution, cross-file aliases/references, interface dispatch and
framework registration limits. Exercise representative source fixtures and the user's
actual project before widening the support claim. Optional live tests are in
`tests/integration/test_semantic_live.py`; unavailable servers are explicit skips.
