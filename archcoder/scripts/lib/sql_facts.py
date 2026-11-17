"""Optional, read-only SQLGlot adapter for explicit CREATE TABLE / INDEX DDL.

The adapter never connects to a database or executes SQL. Ranges are token-derived
statement ranges (field ranges where available); nullability is conservative when
DDL alone cannot determine dialect/runtime semantics.
"""
from __future__ import annotations

import importlib
import hashlib
import json


def extract(text: str, path: str, dialect: str) -> dict:
    facts, diagnostics = [], []
    result = {'facts': facts, 'diagnostics': diagnostics}

    def diagnostic(code, message, span=(1, 1)):
        diagnostics.append({'code': code, 'message': message, 'path': path,
                            'line': span[0], 'end_line': span[1], 'severity': 'warning'})

    if not isinstance(dialect, str) or not dialect.strip():
        diagnostic('unsupported-dialect', 'An explicit SQL dialect is required.')
        return result
    try:
        sqlglot = importlib.import_module('sqlglot')
    except ImportError:
        diagnostic('parser-unavailable', 'SQLGlot is optional; install requirements-extraction.txt to extract SQL facts.')
        return result
    exp = sqlglot.exp
    try:
        selected = sqlglot.Dialect.get_or_raise(dialect)
    except ValueError:
        diagnostic('unsupported-dialect', f'Unsupported SQL dialect: {dialect}')
        return result
    try:
        tokens = selected.tokenize(text)
    except sqlglot.errors.TokenError as exc:
        diagnostic('sql-token-error', str(exc), (1, max(1, len(text.splitlines()))))
        return result

    def line_at(offset):
        return text.count('\n', 0, offset) + 1

    def token_span(items):
        return (line_at(items[0].start), line_at(items[-1].end))

    # A semicolon inside a string (including PostgreSQL dollar quoting) is one
    # tokenizer token, so quoted dynamic SQL cannot become schema facts.
    chunks, pending = [], []
    for token in tokens:
        if token.token_type.name == 'SEMICOLON':
            if pending:
                chunks.append(pending)
                pending = []
        else:
            pending.append(token)
    if pending:
        chunks.append(pending)

    # Routine/trigger bodies may contain unquoted DDL and semicolons. Refuse the
    # entire file rather than accidentally promote conditional body SQL to facts.
    for chunk in chunks:
        words = [token.text.upper() for token in chunk]
        create_words = [word for word in words[1:5] if word not in {'OR', 'ALTER', 'REPLACE', 'TEMP', 'TEMPORARY'}]
        routine = words[0] == 'CREATE' and create_words and create_words[0] in {'FUNCTION', 'PROCEDURE', 'TRIGGER', 'PACKAGE'}
        block = any(token.token_type.name == 'BEGIN' for token in chunk) and words not in [['BEGIN'], ['BEGIN', 'TRANSACTION'], ['BEGIN', 'WORK']]
        if routine or block or words[0] in {'DECLARE', 'DO'}:
            diagnostic('unsupported-procedural-sql',
                       'Procedural/dynamic SQL is outside static DDL scope; this file was not extracted.',
                       (1, max(1, len(text.splitlines()))))
            return result

    def render(node):
        return node.sql(dialect=dialect) if node is not None else ''

    def fields(nodes):
        return [node.name if isinstance(node, (exp.Identifier, exp.Column)) else render(node)
                for node in nodes]

    def index_fields(nodes):
        # Model index fields are physical column names, never expression SQL.
        # Keep key order and avoid duplicates when an expression repeats a column.
        names = []
        for node in nodes:
            references = [node] if isinstance(node, exp.Identifier) else node.find_all(exp.Column, bfs=False)
            for reference in references:
                if reference.name not in names:
                    names.append(reference.name)
        return names

    def fact(kind, symbol, name, owner, span, properties):
        item = {'kind': kind, 'symbol': symbol, 'name': name, 'owner': owner,
                'line': span[0], 'end_line': span[1], 'properties': properties}
        facts.append(item)
        return item

    for chunk in chunks:
        span = token_span(chunk)
        source = text[chunk[0].start:chunk[-1].end + 1]
        try:
            statement = sqlglot.parse_one(source, read=dialect)
        except sqlglot.errors.SqlglotError as exc:
            diagnostic('sql-parse-error', str(exc), span)
            continue
        if dialect.lower() in {'postgres', 'postgresql'}:
            # PostgreSQL resolves unquoted names in lowercase. Normalize the AST
            # before deriving owners, column references and semantic identities;
            # quoted identifiers and source-token positions remain unchanged.
            for identifier in statement.find_all(exp.Identifier):
                selected.normalize_identifier(identifier)
        if not isinstance(statement, exp.Create) or statement.kind not in {'TABLE', 'INDEX'}:
            diagnostic('unsupported-statement',
                       f'Only explicit CREATE TABLE / CREATE INDEX are supported; found {type(statement).__name__}.', span)
            continue
        if statement.kind == 'INDEX':
            index = statement.this
            if not isinstance(index, exp.Index) or not isinstance(index.args.get('table'), exp.Table):
                diagnostic('unsupported-index', 'Index has no statically resolved table.', span)
                continue
            owner = render(index.args['table'])
            params = index.args.get('params')
            columns = params.args.get('columns') or [] if params is not None else []
            props = {'unique': bool(statement.args.get('unique') or index.args.get('unique')),
                     'fields': index_fields(columns),
                     'expressions': [render(node) for node in columns], 'sql': render(statement)}
            if params is not None and params.args.get('where') is not None:
                props['where'] = render(params.args['where'].this)
            fact('index', f'{owner}.{index.name}', index.name, owner, span, props)
            continue
        schema = statement.this
        if not isinstance(schema, exp.Schema) or not isinstance(schema.this, exp.Table):
            diagnostic('unsupported-table', 'CREATE TABLE requires an explicit column schema.', span)
            continue
        if statement.args.get('expression') is not None or statement.args.get('clone') is not None:
            diagnostic('unsupported-table-expression', 'CREATE TABLE AS / CLONE is outside explicit DDL scope.', span)
            continue
        owner = render(schema.this)
        fact('table', owner, schema.this.name, '', span, {'sql': render(statement)})

        # Match the schema's top-level comma-separated entries to parser entries.
        segments, segment, depth, opened = [], [], 0, False
        for token in chunk:
            name = token.token_type.name
            if not opened:
                if name == 'L_PAREN':
                    opened, depth = True, 1
                continue
            if name == 'L_PAREN':
                depth += 1
            if name == 'R_PAREN':
                depth -= 1
                if depth == 0:
                    if segment:
                        segments.append(segment)
                    break
            if name == 'COMMA' and depth == 1:
                segments.append(segment)
                segment = []
            else:
                segment.append(token)
        exact_ranges = len(segments) == len(schema.expressions) and all(segments)
        if not exact_ranges:
            diagnostic('statement-range-only', 'Field spans could not be matched; facts use the CREATE statement range.', span)
        column_facts, primary_fields, foreign_fields = {}, set(), set()

        def constraint(node, constraint_name, local_fields, constraint_span):
            kind = type(node).__name__
            props = {'constraint_kind': kind, 'fields': local_fields, 'sql': render(node)}
            fact_kind = 'constraint'
            if isinstance(node, (exp.PrimaryKey, exp.PrimaryKeyColumnConstraint)):
                primary_fields.update(local_fields or fields(node.expressions))
                props['fields'] = local_fields or fields(node.expressions)
                props['constraint_kind'] = 'primary-key'
            elif isinstance(node, (exp.ForeignKey, exp.Reference)):
                reference = node.args.get('reference') if isinstance(node, exp.ForeignKey) else node
                source_fields = local_fields or fields(node.expressions)
                target = reference.this if reference is not None else None
                target_table = target.this if isinstance(target, exp.Schema) else target
                if not isinstance(target_table, exp.Table):
                    diagnostic('unsupported-foreign-key', 'Foreign key target is not an explicit table.', constraint_span)
                    return
                foreign_fields.update(source_fields)
                props.update({'from_fields': source_fields, 'to_table': render(target_table),
                              'to_fields': fields(target.expressions) if isinstance(target, exp.Schema) else [],
                              'on_delete': None, 'on_update': None})
                for option in reference.args.get('options') or []:
                    value = str(option).upper()
                    if value.startswith('ON DELETE '):
                        props['on_delete'] = value[len('ON DELETE '):]
                    elif value.startswith('ON UPDATE '):
                        props['on_update'] = value[len('ON UPDATE '):]
                props['constraint_kind'] = 'foreign-key'
                fact_kind = 'foreign-key'
            elif isinstance(node, exp.UniqueColumnConstraint):
                props['constraint_kind'] = 'unique'
                if isinstance(node.this, exp.Schema):
                    props['fields'] = fields(node.this.expressions)
            elif isinstance(node, exp.CheckColumnConstraint):
                props.update({'constraint_kind': 'check', 'expression': render(node.this)})
            elif isinstance(node, exp.NotNullColumnConstraint):
                props.update({'constraint_kind': 'nullability', 'nullable': bool(node.args.get('allow_null'))})
            elif isinstance(node, exp.DefaultColumnConstraint):
                props.update({'constraint_kind': 'default', 'expression': render(node.this)})
            elif isinstance(node, exp.IndexColumnConstraint):
                fact_kind = 'index'
                props.update({'fields': index_fields(node.expressions),
                              'expressions': [render(expression) for expression in node.expressions], 'unique': False})
                constraint_name = constraint_name or node.name
            else:
                diagnostic('unsupported-constraint', f'Constraint semantics not extracted: {kind}. SQL retained as evidence.', constraint_span)
            identity = ({key: props[key] for key in ('from_fields', 'to_table', 'to_fields')}
                        if fact_kind == 'foreign-key' else props)
            digest = hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()[:12]
            name = constraint_name or f"{props['constraint_kind'].replace('-', '_')}_{digest}"
            fact(fact_kind, f'{owner}.{name}', name, owner, constraint_span, props)

        for position, entry in enumerate(schema.expressions):
            entry_span = token_span(segments[position]) if exact_ranges else span
            if isinstance(entry, exp.ColumnDef):
                dtype = entry.args.get('kind')
                properties = {'type': render(dtype) or 'unknown', 'nullable': 'unknown',
                              'primary_key': False, 'foreign_key': False}
                # SQL Server's omitted NULL/NOT NULL depends on session/database
                # settings. Other unreviewed dialects likewise remain unknown.
                if dialect.lower() in {'postgres', 'postgresql', 'mysql', 'sqlite', 'duckdb'}:
                    properties['nullable'] = True
                if dtype is not None and str(dtype.this).split('.')[-1] in {'SERIAL', 'SMALLSERIAL', 'BIGSERIAL', 'USERDEFINED'}:
                    properties['nullable'] = 'unknown'
                    diagnostic('unresolved-type-semantics', f'Implicit constraints/defaults for {owner}.{entry.name} type {render(dtype)} were not inferred.', entry_span)
                supported_constraints = (exp.NotNullColumnConstraint, exp.DefaultColumnConstraint,
                                         exp.PrimaryKeyColumnConstraint, exp.Reference,
                                         exp.UniqueColumnConstraint, exp.CheckColumnConstraint)
                if any(not isinstance(wrapper.args.get('kind'), supported_constraints)
                       for wrapper in entry.args.get('constraints') or []):
                    properties['nullable'] = 'unknown'
                if dtype is None:
                    diagnostic('unknown-column-type', f'No explicit type for {owner}.{entry.name}.', entry_span)
                for wrapper in entry.args.get('constraints') or []:
                    node = wrapper.args.get('kind')
                    if isinstance(node, exp.NotNullColumnConstraint):
                        properties['nullable'] = bool(node.args.get('allow_null'))
                    if isinstance(node, exp.DefaultColumnConstraint):
                        properties['default'] = render(node.this)
                column_facts[entry.name] = fact('column', f'{owner}.{render(entry.this)}', entry.name, owner, entry_span, properties)
                for wrapper in entry.args.get('constraints') or []:
                    constraint(wrapper.args.get('kind'), wrapper.name, [entry.name], entry_span)
            elif isinstance(entry, exp.Constraint):
                for node in entry.expressions:
                    constraint(node, entry.name, [], entry_span)
            else:
                constraint(entry, '', [], entry_span)
        for name, item in column_facts.items():
            properties = item['properties']
            properties['primary_key'] = name in primary_fields
            properties['foreign_key'] = name in foreign_fields
            if name in primary_fields:
                if dialect.lower() in {'postgres', 'postgresql', 'mysql', 'duckdb', 'tsql'}:
                    properties['nullable'] = False
                elif properties['nullable'] is not False:
                    # SQLite INTEGER PRIMARY KEY spelling, DESC, WITHOUT ROWID,
                    # STRICT and runtime semantics are not safely normalized by
                    # SQLGlot's canonical INT datatype. Do not infer NOT NULL.
                    properties['nullable'] = 'unknown'
        for name in sorted((primary_fields | foreign_fields) - column_facts.keys()):
            diagnostic('unresolved-constraint-column', f'Constraint references undeclared local column {owner}.{name}.', span)
    return result
