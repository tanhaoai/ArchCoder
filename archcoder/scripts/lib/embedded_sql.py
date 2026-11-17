"""Extract explicitly selected static Python SQL declarations without execution.

Only string literals, uniquely assigned string names, addition and simple static
f-strings are supported. This is source evidence, not a claim a method executes.
"""
from __future__ import annotations

import ast
import io
import re
import tokenize

from . import sql_facts


class _DynamicString(ValueError):
    pass


def _scope_nodes(body):
    """Walk one lexical scope, excluding nested callable/class bodies."""
    for node in body:
        yield node
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
            for child in ast.iter_child_nodes(node):
                yield from _scope_nodes([child])


def _bindings(body):
    bindings = {}
    for node in _scope_nodes(body):
        if isinstance(node, ast.Name) and isinstance(node.ctx, (ast.Store, ast.Del)):
            bindings.setdefault(node.id, []).append(None)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            bindings.setdefault(node.name, []).append(None)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            for alias in node.names:
                bindings.setdefault(alias.asname or alias.name.split('.')[0], []).append(None)
        elif isinstance(node, ast.ExceptHandler) and node.name:
            bindings.setdefault(node.name, []).append(None)
    # Only direct, unconditional assignments qualify as static constants.
    for statement in body:
        pairs = []
        if isinstance(statement, ast.Assign):
            pairs = [(target, statement.value) for target in statement.targets]
        elif isinstance(statement, ast.AnnAssign):
            pairs = [(statement.target, statement.value)]
        for target, value in pairs:
            if isinstance(target, ast.Name) and len(bindings.get(target.id, [])) == 1:
                bindings[target.id] = [value]
    return bindings


def extract(text: str, path: str, symbol: str, dialect: str) -> dict:
    """Return SQL fact/diagnostic records with original Python source ranges."""
    result = {'facts': [], 'diagnostics': []}

    def diagnostic(code, message, node=None):
        result['diagnostics'].append({
            'code': code, 'message': message, 'severity': 'warning', 'path': path,
            'line': getattr(node, 'lineno', 1), 'end_line': getattr(node, 'end_lineno', 1),
            'embedded_symbol': symbol})

    try:
        tree = ast.parse(text, filename=path)
    except (SyntaxError, ValueError) as exc:
        diagnostic('embedded-python-parse-error', str(exc))
        return result
    if not isinstance(symbol, str) or not symbol:
        diagnostic('embedded-symbol-required', 'Select an explicit Python variable, function or method.')
        return result

    scope, environment = tree.body, _bindings(tree.body)
    selected = None
    parts = symbol.split('.')
    for position, part in enumerate(parts):
        definitions = [node for node in scope
                       if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node.name == part]
        values = _bindings(scope).get(part, [])
        if definitions and values == [None]:
            values = []
        if len(definitions) + len(values) != 1:
            diagnostic('embedded-symbol-unresolved', f'Symbol {symbol!r} is missing, reassigned or ambiguous.')
            return result
        selected = definitions[0] if definitions else values[0]
        if selected is None:
            diagnostic('embedded-symbol-dynamic', f'Symbol {symbol!r} is not an unconditional static assignment.')
            return result
        if position < len(parts) - 1:
            if not isinstance(selected, ast.ClassDef):
                diagnostic('embedded-symbol-unresolved', 'Qualified symbols must traverse class scopes.', selected)
                return result
            scope = selected.body
            environment = {**environment, **_bindings(scope)}

    if isinstance(selected, ast.ClassDef):
        diagnostic('embedded-symbol-unresolved', 'Select a SQL variable or specific method, not an entire class.', selected)
        return result

    local_names = set()
    callable_selected = isinstance(selected, (ast.FunctionDef, ast.AsyncFunctionDef))

    def resolve(node, visiting=()):
        if len(visiting) > 40:
            raise _DynamicString('Static string nesting exceeds the supported limit.')
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            value = node.value
        elif isinstance(node, ast.Name):
            if node.id in visiting:
                raise _DynamicString(f'Cyclic string constant: {node.id}.')
            candidates = environment.get(node.id, [])
            if len(candidates) != 1 or candidates[0] is None:
                raise _DynamicString(f'Name {node.id!r} is not a unique static string assignment.')
            if (node.id in local_names or not callable_selected) and candidates[0].lineno > node.lineno:
                raise _DynamicString(f'Name {node.id!r} is used before its static assignment.')
            value = resolve(candidates[0], (*visiting, node.id))
        elif isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
            value = resolve(node.left, visiting) + resolve(node.right, visiting)
        elif isinstance(node, ast.JoinedStr):
            pieces = []
            for piece in node.values:
                if isinstance(piece, ast.FormattedValue):
                    if piece.conversion != -1 or piece.format_spec is not None:
                        raise _DynamicString('Formatted strings with conversions/format specifications are unsupported.')
                    pieces.append(resolve(piece.value, visiting))
                else:
                    pieces.append(resolve(piece, visiting))
            value = ''.join(pieces)
        else:
            raise _DynamicString(f'Dynamic SQL expression {type(node).__name__} is not evaluated.')
        if len(value) > 2_000_000:
            raise _DynamicString('Static SQL string exceeds the supported size limit.')
        return value

    def origin(node):
        seen = set()
        while isinstance(node, ast.Name) and node.id not in seen:
            seen.add(node.id)
            values = environment.get(node.id, [])
            if len(values) != 1 or values[0] is None:
                break
            node = values[0]
        return node

    def exact_mapping(node, value):
        if not isinstance(node, ast.Constant):
            return False
        segment = ast.get_source_segment(text, node) or ''
        try:
            strings = [token.string for token in tokenize.generate_tokens(io.StringIO(segment).readline)
                       if token.type == tokenize.STRING]
        except (tokenize.TokenError, IndentationError):
            return False
        if len(strings) != 1:
            return False
        match = re.match(r"(?i)^[ru]*(\"\"\"|'''|\"|')", strings[0])
        return bool(match and strings[0][match.end():-len(match.group(1))] == value)

    if callable_selected:
        # Bare names in a method resolve through locals/module globals, not its
        # class namespace. Attribute lookups such as self.SQL remain unsupported.
        local_bindings = _bindings(selected.body)
        local_names = set(local_bindings)
        environment = {**_bindings(tree.body), **local_bindings}
        arguments = [*selected.args.posonlyargs, *selected.args.args, *selected.args.kwonlyargs]
        arguments += [arg for arg in (selected.args.vararg, selected.args.kwarg) if arg]
        for argument in arguments:
            environment[argument.arg] = [None]
        candidates = []
        for node in _scope_nodes(selected.body):
            if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
                continue
            if node.func.attr not in {'execute', 'executescript'}:
                continue
            argument = node.args[0] if node.args else next(
                (keyword.value for keyword in node.keywords if keyword.arg in {'sql', 'sql_script'}), None)
            if argument is None:
                diagnostic('embedded-sql-argument-missing', 'SQL call has no explicit SQL string argument.', node)
            else:
                candidates.append((argument, node.func.attr == 'executescript'))
    else:
        candidates = [(selected, True)]

    extracted = 0
    for expression, script in candidates:
        try:
            value = resolve(expression)
        except _DynamicString as exc:
            diagnostic('embedded-sql-dynamic', str(exc), expression)
            continue
        # Ordinary execute calls for reads/writes/PRAGMA are outside DDL scope.
        # Schema mutations remain visible as unsupported SQL diagnostics.
        if not script and not re.search(r'\b(?:CREATE|ALTER|DROP|TRUNCATE)\b', value, re.I):
            continue
        extracted += 1
        source_node = origin(expression)
        exact = exact_mapping(source_node, value)
        if not exact:
            diagnostic('embedded-sql-enclosing-range',
                       'Static SQL is composed or escaped; all its facts use the enclosing Python expression range.', source_node)
        parsed = sql_facts.extract(value, path, dialect)
        for collection in ('facts', 'diagnostics'):
            for entry in parsed[collection]:
                entry = dict(entry)
                if exact:
                    entry['line'] = source_node.lineno + entry.get('line', 1) - 1
                    entry['end_line'] = source_node.lineno + entry.get('end_line', 1) - 1
                else:
                    entry['line'], entry['end_line'] = source_node.lineno, source_node.end_lineno
                entry.update({'embedded_symbol': symbol,
                              'range_scope': 'sql-token' if exact else 'python-expression'})
                if collection == 'facts':
                    entry['backend'] = 'sqlglot'
                result[collection].append(entry)
    if not extracted and not result['diagnostics']:
        diagnostic('embedded-sql-not-found', 'Selected symbol contains no supported static SQL declaration candidates.', selected)
    return result
