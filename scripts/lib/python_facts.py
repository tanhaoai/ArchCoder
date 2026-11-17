"""Deterministic lexical Python facts; source is parsed, never imported or executed."""
from __future__ import annotations

import ast
import json
from collections import Counter


def _expr(node):
    return ast.unparse(node) if node is not None else ''


def _parameters(args):
    result = []
    positional = args.posonlyargs + args.args
    defaults = [None] * (len(positional) - len(args.defaults)) + args.defaults
    for index, (arg, default) in enumerate(zip(positional, defaults)):
        result.append({'name': arg.arg, 'kind': 'positional-only' if index < len(args.posonlyargs)
                       else 'positional-or-keyword', 'annotation': _expr(arg.annotation),
                       'default': _expr(default)})
    if args.vararg:
        result.append({'name': args.vararg.arg, 'kind': 'var-positional',
                       'annotation': _expr(args.vararg.annotation), 'default': ''})
    for arg, default in zip(args.kwonlyargs, args.kw_defaults):
        result.append({'name': arg.arg, 'kind': 'keyword-only',
                       'annotation': _expr(arg.annotation), 'default': _expr(default)})
    if args.kwarg:
        result.append({'name': args.kwarg.arg, 'kind': 'var-keyword',
                       'annotation': _expr(args.kwarg.annotation), 'default': ''})
    return result


class _Extractor(ast.NodeVisitor):
    def __init__(self, path):
        self.path = path
        self.facts = []
        self.diagnostics = []
        self.scopes = []
        self.declarations = {}
        self.occurrences = Counter()

    @property
    def owner(self):
        return self.scopes[-1][1] if self.scopes else ''

    def qualify(self, name):
        return self.owner + '.' + name if self.owner else name

    def diagnostic(self, node, code, message, **extra):
        self.diagnostics.append({'code': code, 'severity': 'warning', 'message': message,
                                 'path': self.path, 'line': node.lineno,
                                 'end_line': node.end_lineno or node.lineno, **extra})

    def fact(self, node, kind, name, properties, *, symbol=None, owner=None):
        symbol = self.qualify(name) if symbol is None else symbol
        # Distinct occurrences remain visible even when their syntax is identical.
        # Neither source positions nor formatting are part of this identity input.
        key = (kind, symbol, json.dumps(properties, sort_keys=True))
        self.occurrences[key] += 1
        if self.occurrences[key] > 1:
            properties = {**properties, 'occurrence': self.occurrences[key]}
        self.facts.append({'kind': kind, 'symbol': symbol, 'name': name,
                           'owner': self.owner if owner is None else owner,
                           'line': node.lineno, 'end_line': node.end_lineno or node.lineno,
                           'properties': properties})

    def declaration(self, node, kind, properties):
        symbol = self.qualify(node.name)
        if symbol in self.declarations:
            self.diagnostic(node, 'duplicate-declaration',
                            'Multiple lexical declarations of '+symbol+
                            '; conditional, overload, or replacement semantics are not resolved.',
                            symbol=symbol, related_lines=list(self.declarations[symbol]))
        self.declarations.setdefault(symbol, []).append(node.lineno)
        self.fact(node, kind, node.name, properties)
        return symbol

    def canonicalize_fields(self):
        """Keep source declarations, or one representative assignment per field.

        Values and ranges come from that single observation; an assignment value
        is never a claim about a default or the runtime value of the attribute.
        Incompatible explicit annotations remain distinct ambiguous candidates.
        """
        observations = {}
        for index, fact in enumerate(self.facts):
            if fact['kind'] == 'field':
                observations.setdefault(fact['symbol'], []).append((index, fact))
        selected = set()
        for symbol, group in observations.items():
            annotations = {}
            for index, fact in group:
                if fact['properties']['declared']:
                    annotations.setdefault(fact['properties']['annotation'], (index, fact))
            representatives = list(annotations.values()) if annotations else group[:1]
            for index, fact in representatives:
                selected.add(index)
                fact['properties']['representative_assignment'] = not fact['properties']['declared']
            for _, fact in representatives[1:]:
                self.diagnostics.append({
                    'code': 'conflicting-field-annotation', 'severity': 'warning',
                    'message': 'Incompatible explicit annotations for '+symbol+
                               '; field declarations remain ambiguous.',
                    'path': self.path, 'symbol': symbol,
                    'line': fact['line'], 'end_line': fact['end_line'],
                    'related_lines': [other['line'] for _, other in representatives
                                      if other is not fact],
                })
        self.facts = [fact for index, fact in enumerate(self.facts)
                      if fact['kind'] != 'field' or index in selected]

    def identify_overload_implementations(self):
        """Recognize explicit overload groups without choosing among implementations."""
        groups = {}
        for fact in self.facts:
            if fact['kind'] in {'function', 'method'}:
                groups.setdefault((fact['kind'], fact['symbol'], fact['owner']), []).append(fact)
        resolved = set()
        for (_, symbol, _), group in groups.items():
            signatures = [f for f in group if f['properties'].get('overload')]
            implementations = [f for f in group if not f['properties'].get('overload')]
            # A competing class declaration is also a lexical rebinding, not an overload.
            if signatures and len(implementations) == 1 and not any(
                    f['kind'] == 'class' and f['symbol'] == symbol for f in self.facts):
                implementations[0]['properties']['overload_implementation'] = True
                resolved.update((symbol, f['line']) for f in group)
        self.diagnostics = [d for d in self.diagnostics if not (
            d['code'] == 'duplicate-declaration' and (d.get('symbol'), d['line']) in resolved)]

    def visit_ClassDef(self, node):
        base_names = [_expr(base.value if isinstance(base, ast.Subscript) else base).split('.')[-1]
                      for base in node.bases]
        declaration_kind = next((label for name, label in (
            ('Protocol', 'protocol'), ('TypedDict', 'typed-dict'), ('NamedTuple', 'named-tuple'),
            ('ABC', 'abstract-class')) if name in base_names), 'class')
        if declaration_kind == 'class' and (any(kw.arg == 'metaclass' and _expr(kw.value).split('.')[-1] == 'ABCMeta'
                                                for kw in node.keywords) or any(
                isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)) and any(
                    _expr(dec).split('.')[-1] == 'abstractmethod' for dec in item.decorator_list)
                for item in node.body)):
            declaration_kind = 'abstract-class'
        symbol = self.declaration(node, 'class', {
            'declaration_kind': declaration_kind,
            'bases': [_expr(base) for base in node.bases],
            'decorators': [_expr(dec) for dec in node.decorator_list],
            'keywords': [{'name': kw.arg or '**', 'value': _expr(kw.value)} for kw in node.keywords],
        })
        # Bases/decorators execute in the enclosing lexical scope.
        for item in node.decorator_list + node.bases + node.keywords:
            self.visit(item)
        self.scopes.append(('class', symbol))
        for item in node.body:
            self.visit(item)
        self.scopes.pop()

    def visit_FunctionDef(self, node):
        kind = 'method' if self.scopes and self.scopes[-1][0] == 'class' else 'function'
        returns = _expr(node.returns)
        symbol = self.declaration(node, kind, {
            'signature': node.name+'('+_expr(node.args)+')'+(' -> '+returns if returns else ''),
            'async': isinstance(node, ast.AsyncFunctionDef), 'returns': returns,
            'parameters': _parameters(node.args),
            'decorators': [_expr(dec) for dec in node.decorator_list],
            **({'overload': True} if any(_expr(dec).split('.')[-1] == 'overload'
                                         for dec in node.decorator_list) else {}),
        })
        for item in node.decorator_list:
            self.visit(item)
        self.visit(node.args)
        if node.returns is not None:
            self.visit(node.returns)
        self.scopes.append((kind, symbol))
        for item in node.body:
            self.visit(item)
        self.scopes.pop()

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_Import(self, node):
        for alias in node.names:
            name = alias.asname or alias.name.split('.')[0]
            self.fact(node, 'import', name, {'module': alias.name, 'imported': '',
                                          'alias': alias.asname or '', 'level': 0})

    def visit_ImportFrom(self, node):
        for alias in node.names:
            name = alias.asname or alias.name
            self.fact(node, 'import', name, {'module': node.module or '', 'imported': alias.name,
                                          'alias': alias.asname or '', 'level': node.level})
            if alias.name == '*':
                self.diagnostic(node, 'wildcard-import', 'Wildcard import bindings cannot be resolved lexically.')

    def visit_Call(self, node):
        callee = _expr(node.func)
        self.fact(node, 'call', callee, {
            'callee': callee, 'expression': _expr(node), 'lexical_only': True,
        }, symbol=self.qualify('<call:'+callee+'>'))
        terminal = node.func.id if isinstance(node.func, ast.Name) else (
            node.func.attr if isinstance(node.func, ast.Attribute) else '')
        if terminal in {'exec', 'eval', 'setattr', 'delattr', '__import__',
                        'globals', 'locals', 'vars', 'import_module'}:
            self.diagnostic(node, 'dynamic-construct',
                            'Call to '+callee+' may have dynamic effects not resolved by lexical AST extraction.',
                            expression=_expr(node))
        self.generic_visit(node)

    def _branch(self, node, branch, condition=''):
        self.fact(node, 'branch', branch, {'branch_kind': branch, 'condition': condition,
                                         'lexical_only': True},
                  symbol=self.qualify('<branch:'+branch+'>'))
        self.generic_visit(node)

    def visit_If(self, node):
        self._branch(node, 'if', _expr(node.test))

    def visit_IfExp(self, node):
        self._branch(node, 'conditional-expression', _expr(node.test))

    def visit_While(self, node):
        self._branch(node, 'while', _expr(node.test))

    def visit_For(self, node):
        self._branch(node, 'for', _expr(node.target)+' in '+_expr(node.iter))

    def visit_AsyncFor(self, node):
        self._branch(node, 'async-for', _expr(node.target)+' in '+_expr(node.iter))

    def visit_Try(self, node):
        self._branch(node, 'try')

    def visit_TryStar(self, node):
        self._branch(node, 'try-star')

    def visit_ExceptHandler(self, node):
        self._branch(node, 'except', _expr(node.type))

    def visit_Match(self, node):
        self._branch(node, 'match', _expr(node.subject))

    def visit_match_case(self, node):
        # match_case has no source location; the pattern is its exact AST anchor.
        self.fact(node.pattern, 'branch', 'case', {
            'branch_kind': 'case', 'condition': _expr(node.pattern),
            'guard': _expr(node.guard), 'lexical_only': True,
        }, symbol=self.qualify('<branch:case>'))
        self.generic_visit(node)

    def _write(self, node, target, value=None, annotation=None, operation='assign', operator=''):
        if isinstance(target, (ast.Tuple, ast.List)):
            for item in target.elts:
                self._write(node, item, value, annotation, operation)
            return
        if isinstance(target, ast.Starred):
            self._write(node, target.value, value, annotation, operation)
            return
        name = _expr(target)
        properties = {'target': name, 'value': _expr(value), 'annotation': _expr(annotation),
                      'operation': operation, 'lexical_only': True}
        if operator:
            properties['operator'] = operator
        # An annotation without a value declares a field but performs no write.
        if operation != 'annotation':
            self.fact(node, 'state-write', name, properties,
                      symbol=self.qualify('<write:'+name+'>'))
        field_owner = None
        field_scope = ''
        if isinstance(target, ast.Name) and not self.scopes:
            field_owner, field_scope = '', 'module'
        elif isinstance(target, ast.Name) and self.scopes and self.scopes[-1][0] == 'class':
            field_owner, field_scope = self.owner, 'class'
        elif (isinstance(target, ast.Attribute) and isinstance(target.value, ast.Name)
              and target.value.id == 'self' and len(self.scopes) >= 2
              and self.scopes[-1][0] == 'method' and self.scopes[-2][0] == 'class'):
            field_owner, field_scope = self.scopes[-2][1], 'instance'
        if field_owner is not None and operation not in {'delete', 'augment'}:
            field_name = target.id if isinstance(target, ast.Name) else target.attr
            self.fact(node, 'field', field_name, {
                'annotation': _expr(annotation), 'value': _expr(value),
                'declared': annotation is not None, 'assignment': value is not None,
                'scope': field_scope, 'lexical_only': True,
            }, symbol=(field_owner+'.' if field_owner else '')+field_name, owner=field_owner)

    def visit_Assign(self, node):
        for target in node.targets:
            self._write(node, target, node.value)
        self.generic_visit(node)

    def visit_AnnAssign(self, node):
        self._write(node, node.target, node.value, node.annotation,
                    'assign' if node.value is not None else 'annotation')
        self.generic_visit(node)

    def visit_AugAssign(self, node):
        self._write(node, node.target, node.value, operation='augment', operator=type(node.op).__name__)
        self.generic_visit(node)

    def visit_NamedExpr(self, node):
        self._write(node, node.target, node.value, operation='named-expression')
        self.generic_visit(node)

    def visit_Delete(self, node):
        for target in node.targets:
            self._write(node, target, operation='delete')
        self.generic_visit(node)


def extract(text: str, path: str) -> dict:
    """Extract source facts with inclusive AST line ranges and explicit limitations.

    Symbols identify lexical scopes, not resolved Python objects. Repeated
    class/function declarations are retained and diagnosed. Fields prefer the
    first explicit annotation; unannotated fields use the first lexical
    assignment only as a representative source observation. Conflicting
    annotations remain ambiguous. Candidate calls, branches and writes do not
    imply reachable control flow, dispatch, or runtime types.
    """
    try:
        tree = ast.parse(text, filename=path)
    except (SyntaxError, ValueError, RecursionError) as error:
        line = getattr(error, 'lineno', None) or 1
        return {'facts': [], 'diagnostics': [{
            'code': 'syntax-error' if isinstance(error, SyntaxError) else 'parse-error',
            'severity': 'error', 'message': str(error), 'path': path,
            'line': line, 'end_line': getattr(error, 'end_lineno', None) or line,
            'column': getattr(error, 'offset', None),
        }]}
    visitor = _Extractor(path)
    try:
        visitor.visit(tree)
        visitor.canonicalize_fields()
        visitor.identify_overload_implementations()
    except RecursionError:
        return {'facts': [], 'diagnostics': [{
            'code': 'parse-limit', 'severity': 'error', 'path': path,
            'line': 1, 'end_line': max(1, len(text.splitlines())),
            'message': 'Source exceeds AST extraction recursion limits; no partial facts were retained.',
        }]}
    module = {'kind': 'module', 'symbol': '<module>', 'name': '<module>', 'owner': '',
              'line': 1, 'end_line': max(1, len(text.splitlines())),
              'properties': {'declaration_kind': 'module', 'language': 'python'}}
    return {'facts': [module, *visitor.facts], 'diagnostics': visitor.diagnostics}
