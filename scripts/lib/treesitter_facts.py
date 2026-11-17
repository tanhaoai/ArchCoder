"""Optional, syntax-only JavaScript/JSX/TypeScript/TSX facts.

No target project code is imported or run. Only named class/interface declarations,
class members, named function declarations, static imports and lexical calls are
indexed. Arrow functions, function/class expressions and object literal methods
are explicitly reported as unsupported; their bodies are not assigned to an
incorrect enclosing owner. Types, decorators and calls are source text, never
resolved framework semantics. Install requirements-treesitter.txt to opt in.
"""
from __future__ import annotations

import importlib
from typing import Any


GRAMMARS = {
    "javascript": ("tree_sitter_javascript", "language"),
    "typescript": ("tree_sitter_typescript", "language_typescript"),
    "tsx": ("tree_sitter_typescript", "language_tsx"),
}


def _parser(language: str) -> Any:
    """Lazy loading keeps the core extractor independent of native wheels."""
    core = importlib.import_module("tree_sitter")
    package, entrypoint = GRAMMARS[language]
    grammar = importlib.import_module(package)
    return core.Parser(core.Language(getattr(grammar, entrypoint)()))


def extract(text: str, path: str, language: str) -> dict:
    """Return facts and diagnostics with inclusive, one-based source line ranges.

    Definition symbols are qualified lexical names. Imports/calls use lexical
    labels with no source position; the enclosing pipeline assigns occurrence
    identities. Duplicate definitions are retained with error diagnostics. Any
    malformed declaration is omitted as a whole, including its descendants.
    """
    facts: list[dict] = []
    diagnostics: list[dict] = []

    def diagnostic(code: str, message: str, node=None, severity="warning"):
        item = {"code": code, "severity": severity, "message": message, "path": path}
        if node is not None:
            item.update(line=node.start_point.row + 1, end_line=_end_line(node))
        diagnostics.append(item)

    if language not in GRAMMARS:
        diagnostic("unsupported_language", f"No Tree-sitter adapter for {language!r}.", severity="error")
        return {"facts": facts, "diagnostics": diagnostics}
    try:
        parser = _parser(language)
    except (ImportError, AttributeError, TypeError, ValueError, OSError, RuntimeError) as exc:
        diagnostic("backend_unavailable", f"Optional Tree-sitter backend unavailable: {exc}. "
                   "Install archcoder/requirements-treesitter.txt.", severity="error")
        return {"facts": facts, "diagnostics": diagnostics}
    source = text.encode("utf-8")
    try:
        root = parser.parse(source).root_node
    except (TypeError, ValueError, RuntimeError) as exc:
        diagnostic("parse_failed", f"Tree-sitter parsing failed: {exc}", severity="error")
        return {"facts": facts, "diagnostics": diagnostics}

    def value(node):
        return source[node.start_byte:node.end_byte].decode("utf-8") if node is not None else ""

    def field(node, name):
        return node.child_by_field_name(name)

    def qualify(owner, name):
        return f"{owner}.{name}" if owner else name

    definitions: dict[tuple[str, str], dict] = {}

    def emit(node, kind, name, owner, properties, *, label=None, range_node=None):
        span = range_node if range_node is not None else node
        if span.has_error or span.is_missing or span.is_error:
            return
        symbol = qualify(owner, label if label is not None else name)
        fact = {"kind": kind, "symbol": symbol, "name": name, "owner": owner,
                "line": span.start_point.row + 1, "end_line": _end_line(span),
                "properties": properties}
        if kind in {"class", "function", "method", "field"}:
            key = (kind, symbol)
            if key in definitions:
                diagnostic("duplicate_symbol", f"Multiple {kind} declarations for {symbol!r}; "
                           "overloads, accessors and lexical shadowing require disambiguation.",
                           node, "error")
            definitions.setdefault(key, fact)
        facts.append(fact)

    # MISSING nodes can be anonymous punctuation; inspect all children, not only
    # named ones. Report each actual recovery node, not every error ancestor.
    stack = [root]
    while stack:
        node = stack.pop()
        if node.is_error or node.is_missing:
            diagnostic("syntax_error" if node.is_error else "missing_syntax",
                       f"Parser recovery node: {node.type}.", node, "error")
        stack.extend(reversed(node.children))

    classes = {"class_declaration", "abstract_class_declaration", "interface_declaration"}
    functions = {"function_declaration", "generator_function_declaration", "function_signature"}
    methods = {"method_definition", "method_signature", "abstract_method_signature"}
    fields = {"public_field_definition", "field_definition", "property_signature"}
    unsupported = {"arrow_function", "function_expression", "generator_function", "class",
                   "class_expression", "type_alias_declaration", "enum_declaration",
                   "ambient_declaration", "call_signature", "construct_signature",
                   "index_signature", "class_static_block"}

    def decorators(node):
        nodes = list(node.named_children)
        if node.parent is not None and node.parent.type == "export_statement":
            nodes += list(node.parent.named_children)
        return [value(child) for child in nodes if child.type == "decorator"]

    def bases(node):
        result = []
        for child in node.named_children:
            if child.type == "extends_type_clause":
                result.extend(value(base) for base in child.named_children)
            elif child.type == "class_heritage":
                for clause in child.named_children:
                    if clause.type == "extends_clause":
                        # A base may carry type arguments in a separate node.
                        result.append(value(clause).removeprefix("extends").strip())
                    elif clause.type != "implements_clause":
                        result.append(value(clause))
        return result

    def visit(node, owner="", member_owner=False):
        kind = node.type
        if node.is_error or node.is_missing:
            return
        if kind in classes | functions | methods | fields and node.has_error:
            diagnostic("invalid_declaration", "Skipped declaration containing parser recovery nodes.", node)
            return
        if kind in unsupported:
            diagnostic("unsupported_syntax", f"Syntax facts do not cover {kind}; subtree omitted.", node)
            return
        if kind in {"internal_module", "module"}:
            name = value(field(node, "name"))
            body = field(node, "body")
            if not name or body is None or node.has_error:
                diagnostic("unsupported_syntax", "Cannot establish a valid namespace scope.", node)
                return
            visit(body, qualify(owner, name))
            return
        if kind in classes:
            name = value(field(node, "name"))
            if not name:
                diagnostic("unsupported_syntax", "Anonymous class declaration omitted.", node)
                return
            props = {"bases": bases(node), "decorators": decorators(node),
                     "declaration_kind": "interface" if kind == "interface_declaration" else
                     "abstract-class" if kind == "abstract_class_declaration" else "class"}
            implements = []
            for child in node.named_children:
                if child.type == "class_heritage":
                    for clause in child.named_children:
                        if clause.type == "implements_clause":
                            implements.extend(value(base) for base in clause.named_children)
            props["implements"] = implements
            span = node
            if node.parent is not None and node.parent.type == "export_statement" and any(
                    c.type == "decorator" for c in node.parent.named_children):
                span = node.parent
            emit(node, "class", name, owner, props, range_node=span)
            body = field(node, "body")
            if body is not None:
                for child in body.named_children:
                    visit(child, qualify(owner, name), True)
            return
        if kind in functions | methods:
            if kind in methods and not member_owner:
                diagnostic("unsupported_syntax", "Object literal method scope is not indexed.", node)
                return
            name_node = field(node, "name")
            name = value(name_node)
            if not name or name_node.type == "computed_property_name":
                diagnostic("unsupported_syntax", "Anonymous or computed callable name omitted.", node)
                return
            body = field(node, "body")
            signature_end = body.start_byte if body is not None else node.end_byte
            signature = source[name_node.start_byte:signature_end].decode("utf-8").strip().rstrip(";")
            returns = value(field(node, "return_type")).removeprefix(":").strip()
            props = {"signature": signature, "async": any(c.type == "async" for c in node.children),
                     "returns": returns, "decorators": decorators(node)}
            emit(node, "method" if kind in methods else "function", name, owner, props)
            parameters = field(node, "parameters")
            if parameters is not None:
                visit(parameters, qualify(owner, name))
            if body is not None:
                visit(body, qualify(owner, name))
            return
        if kind in fields:
            name_node = field(node, "name")
            if not member_owner or name_node is None or name_node.type == "computed_property_name":
                diagnostic("unsupported_syntax", "Cannot establish a named class/interface field.", node)
                return
            name = value(name_node)
            initializer = field(node, "value")
            emit(node, "field", name, owner,
                 {"annotation": value(field(node, "type")).removeprefix(":").strip(),
                  "value": value(initializer), "decorators": decorators(node)})
            if initializer is not None:
                visit(initializer, qualify(owner, name))
            return
        if kind == 'variable_declarator' and not owner:
            name_node = field(node, 'name')
            if name_node is not None and name_node.type == 'identifier' and not node.has_error:
                annotation = value(field(node, 'type')).removeprefix(':').strip()
                initializer = field(node, 'value')
                emit(node, 'field', value(name_node), '', {
                    'annotation': annotation, 'value': value(initializer), 'scope': 'module',
                    'declared': bool(annotation), 'assignment': initializer is not None,
                    'representative_assignment': not bool(annotation), 'lexical_only': True})
        if kind == "import_statement":
            if node.has_error:
                return
            module = value(field(node, "source")).strip("\"'")
            clause = next((value(c) for c in node.named_children if c.type == "import_clause"), "")
            if not module:
                diagnostic("unsupported_syntax", "Only static imports with a module string are indexed.", node)
                return
            emit(node, "import", module, owner, {"module": module, "clause": clause},
                 label=f"<import:{module}:{clause}>")
            return
        if kind in {"call_expression", "new_expression"} and not node.has_error:
            callee = value(field(node, "function") if kind == "call_expression" else field(node, "constructor"))
            if callee:
                emit(node, "call", callee, owner,
                     {"callee": callee, "arguments": value(field(node, "arguments")),
                      "lexical_only": True, "resolution": "unresolved", "constructor": kind == "new_expression"},
                     label=f"<call:{callee}>")
        for child in node.named_children:
            visit(child, owner)

    if not root.has_error:
        emit(root, 'module', '<module>', '', {'declaration_kind': 'module', 'language': language})
    visit(root)
    return {"facts": facts, "diagnostics": diagnostics}


def _end_line(node) -> int:
    """Tree-sitter ends are exclusive; report the last covered source line."""
    return max(node.start_point.row + 1, node.end_point.row + (1 if node.end_point.column else 0))
