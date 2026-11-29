"""Reproducible source facts and checked bindings; never execute application code."""
from __future__ import annotations

from collections import Counter, defaultdict
from importlib.metadata import PackageNotFoundError, version
import hashlib
import json
import os
from pathlib import Path
import re
import sys

from .common import inside, read_yaml, write_json, write_yaml
from .evidence import decode

STORE = 'model/source-facts.json'
LANGUAGES = {'.py': 'python', '.pyi': 'python', '.sql': 'sql', '.js': 'javascript',
             '.jsx': 'javascript', '.mjs': 'javascript', '.cjs': 'javascript',
             '.ts': 'typescript', '.tsx': 'tsx'}
DECLARATIONS = {'module', 'class', 'function', 'method', 'field', 'table', 'column', 'index', 'foreign-key', 'constraint'}
DISCOVERY_SKIP = {'.git', '.hg', '.svn', '.agents', '.codex', '.cache', '.tox', '.nox',
                  '.pytest_cache', '.mypy_cache', '.ruff_cache', '__pycache__', '.venv',
                  'venv', 'site-packages', 'node_modules', 'bower_components', 'vendor',
                  'vendored', 'third_party', 'third-party', 'external', 'externals', 'dist',
                  'build', 'out', 'coverage', '.next', '.nuxt', '.turbo', '.output'}


def _hash(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def _version(package):
    try:
        return version(package)
    except PackageNotFoundError:
        return 'unavailable'


def backend(language):
    if language == 'python':
        return {'name': 'python-ast', 'version': sys.version.split()[0], 'adapter': 1}
    if language == 'sql':
        return {'name': 'sqlglot', 'version': _version('sqlglot'), 'adapter': 1}
    if language not in {'javascript', 'typescript', 'tsx'}:
        return {'name': 'unavailable', 'version': 'unavailable', 'adapter': 1}
    return {'name': 'tree-sitter', 'version': _version('tree-sitter'), 'adapter': 1,
            'grammar': _version('tree-sitter-javascript' if language == 'javascript' else 'tree-sitter-typescript')}


def _selection(root, sources, config):
    """Discover supported files under owned roots, overlaying explicit per-file settings."""
    specs = {}
    for entry in config.get('files', []):
        source, relative = entry['source'], entry['path']
        if config.get('roots'):
            relative = Path(relative).as_posix()
        if (source, relative) in specs:
            raise ValueError('Extraction files must be unique by source/path')
        specs[source, relative] = {**entry, 'path': relative}

    def fail(exc):
        raise exc

    for entry in config.get('roots', []):
        source, relative = entry['source'], Path(entry['path'])
        if source not in sources:
            raise ValueError('Extraction refers to unknown source: '+source)
        base = (Path(root)/sources[source]['root']).resolve()
        directory = inside(base, relative)
        if directory != base/relative or not directory.is_dir():
            raise ValueError(f'Extraction root must be a real directory within {source}: {relative}')
        if any(part.lower() in DISCOVERY_SKIP for part in relative.parts) or (directory/'pyvenv.cfg').exists():
            raise ValueError(f'Extraction root is a dependency, cache or build directory: {relative}')
        for current, dirs, names in os.walk(directory, onerror=fail, followlinks=False):
            current = Path(current)
            dirs[:] = sorted(name for name in dirs if name.lower() not in DISCOVERY_SKIP
                             and not (current/name).is_symlink() and not (current/name/'.git').exists()
                             and not (current/name/'pyvenv.cfg').exists()
                             and (current/name).relative_to(base).as_posix() != 'docs/architecture')
            for name in names:
                path = current/name
                if path.suffix.lower() in LANGUAGES and not path.is_symlink() and path.is_file():
                    key = (source, path.relative_to(base).as_posix())
                    specs.setdefault(key, {'source': source, 'path': key[1]})
    return [specs[key] for key in sorted(specs)]


def collect(root, model):
    """Re-enumerate configured roots and parse the current selection."""
    config = model.get('extraction', {})
    sources = {s['id']: s for s in model['sources']}
    files, facts, diagnostics = [], [], []
    read_files = []
    specs = _selection(root, sources, config)
    for spec in specs:
        source, relative = spec['source'], spec['path']
        if source not in sources:
            raise ValueError('Extraction refers to unknown source: '+source)
        path = inside((Path(root)/sources[source]['root']).resolve(), relative)
        content = path.read_bytes()
        file_hash = hashlib.sha256(content).hexdigest()
        read_files.append((path, file_hash))
        language = spec.get('language') or LANGUAGES.get(path.suffix.lower(), 'unsupported')
        parser = backend(language)
        text, encoding = decode(content, path)
        if language == 'python':
            from .python_facts import extract
            result = extract(text, relative)
            if spec.get('embedded_sql'):
                from .embedded_sql import extract as extract_sql
                parser['embedded_sql'] = backend('sql')
                for embedded in spec['embedded_sql']:
                    sql_result = extract_sql(text, relative, embedded['symbol'], embedded['dialect'])
                    result['facts'].extend({**f, '_backend': 'sqlglot'} for f in sql_result['facts'])
                    result['diagnostics'].extend(sql_result['diagnostics'])
        elif language == 'sql':
            from .sql_facts import extract
            if not spec.get('dialect'):
                result = {'facts': [], 'diagnostics': [{'code': 'dialect-required', 'severity': 'error',
                    'message': 'Declare the SQL dialect before extracting this file.'}]}
            else:
                result = extract(text, relative, spec['dialect'])
        elif language in {'javascript', 'typescript', 'tsx'}:
            from .treesitter_facts import extract
            result = extract(text, relative, language)
        else:
            result = {'facts': [], 'diagnostics': [{'code': 'unsupported-language', 'severity': 'error',
                'message': 'No verified extraction adapter for '+language}]}
        file_diags = [{**d, 'source': source, 'path': relative} for d in result['diagnostics']]
        diagnostics.extend(file_diags)
        # A declaration key survives line shifts and signature/type edits. Ambiguous
        # duplicate declarations remain distinct candidates and cannot be bound.
        counts = Counter((f['kind'], f['symbol']) for f in result['facts'])
        occurrences = Counter()
        for fact in result['facts']:
            fact = dict(fact)
            fact_backend = fact.pop('_backend', parser['name'])
            key = (fact['kind'], fact['symbol'])
            occurrences[key] += 1
            identity = [source, relative, *key]
            overload = fact['properties'].get('overload', False)
            implementation = fact['properties'].get('overload_implementation', False)
            if overload:
                identity.extend(['overload', occurrences[key]])
            elif counts[key] > 1 and not implementation:
                identity.append(occurrences[key])
            record = {**fact, 'id': 'fact_'+_hash(identity)[:24], 'source': source, 'path': relative,
                      'sha256': file_hash, 'backend': fact_backend,
                      'ambiguous': overload or (counts[key] > 1 and fact['kind'] in DECLARATIONS and not implementation)}
            facts.append(record)
        files.append({**spec, 'language': language, 'sha256': file_hash, 'encoding': encoding,
                      'backend': parser, 'status': 'partial' if file_diags else 'parsed',
                      'fact_count': len(result['facts'])})
    schema_groups = defaultdict(list)
    for fact in facts:
        if fact['kind'] in {'table', 'index'}:
            schema_groups[(fact['source'], fact['kind'], fact['symbol'])].append(fact)
    for group in schema_groups.values():
        if len(group) > 1:
            for fact in group:
                fact['ambiguous'] = True
                diagnostics.append({'code': 'duplicate-schema-declaration', 'severity': 'warning',
                                    'source': fact['source'], 'path': fact['path'], 'line': fact['line'],
                                    'message': 'Multiple selected CREATE declarations for '+fact['symbol']+'; migration order is not resolved.'})
    tables = {(f['source'], f['symbol']) for f in facts if f['kind'] == 'table'}
    for fact in facts:
        if fact['kind'] == 'index' and (fact['source'], fact['owner']) not in tables:
            diagnostics.append({'code': 'unresolved-schema-owner', 'severity': 'warning',
                                'source': fact['source'], 'path': fact['path'], 'line': fact['line'],
                                'message': 'No unambiguous selected table spelling for index owner '+fact['owner']+'; inspect source scope and dialect naming rules.'})
    diagnostic_files = {(d['source'], d['path']) for d in diagnostics}
    for file in files:
        if (file['source'], file['path']) in diagnostic_files:
            file['status'] = 'partial'
    if any(hashlib.sha256(path.read_bytes()).hexdigest() != digest for path, digest in read_files):
        raise ValueError('Sources changed during extraction; retry against a stable snapshot')
    scope = {'scope': 'selected-files'}
    if config.get('roots'):
        if specs != _selection(root, sources, config):
            raise ValueError('Source membership changed during extraction; retry against a stable snapshot')
        scope = {'scope': 'declared-roots', 'roots': sorted(config['roots'], key=lambda f: (f['source'], f['path']))}
    return {'schema_version': 1, **scope, 'files': files,
            'facts': sorted(facts, key=lambda f: f['id']), 'diagnostics': diagnostics}


def load(root):
    path = inside(root, STORE)
    value = json.loads(path.read_text(encoding='utf-8'))
    if value.get('schema_version') != 1 or not isinstance(value.get('facts'), list):
        raise ValueError('Invalid source fact store; run extract')
    ids = [f['id'] for f in value['facts']]
    if len(ids) != len(set(ids)):
        raise ValueError('Duplicate source fact IDs')
    return value


def refresh(root, *, source=None, paths=None, language=None, dialect=None):
    root = Path(root)
    model_path = root/'model/architecture.yaml'
    model = read_yaml(model_path)
    if model['mode'] != 'as-is':
        raise ValueError('Source extraction belongs to As-Is; To-Be describes design intent')
    config = model.get('extraction', {})
    specs = config.get('files', [])
    if paths:
        if not source:
            raise ValueError('--path requires --source')
        by_key = {(f['source'], f['path']): f for f in specs}
        if len(by_key) != len(specs):
            raise ValueError('Extraction files must be unique by source/path')
        for path in paths:
            entry = {**by_key.get((source, path), {}), 'source': source, 'path': path}
            if language:
                entry['language'] = language
            if dialect:
                entry['dialect'] = dialect
            by_key[source, path] = entry
        specs = [by_key[key] for key in sorted(by_key)]
    elif not specs and not config.get('roots'):
        specs = [
            {'source': sid, 'path': path, **({'dialect': dialect} if Path(path).suffix.lower() == '.sql' and dialect else {})}
            for sid, path in sorted({(e['source'], e['path']) for e in model.get('evidence', [])
                                     if Path(e['path']).suffix.lower() in LANGUAGES})]
    if not specs and not config.get('roots'):
        raise ValueError('No supported evidence files; configure extraction.roots or select files using --source and --path')
    model['extraction'] = {**config, 'schema_version': 1}
    if specs:
        model['extraction']['files'] = specs
    store = collect(root, model)
    write_json(root/STORE, store)
    if model['extraction'] != config:
        write_yaml(model_path, model)
    return {'store': str(root/STORE), 'files': len(store['files']), 'facts': len(store['facts']),
            'status': 'partial' if store['diagnostics'] else 'parsed',
            'diagnostics': store['diagnostics'], 'scope': store['scope'],
            'unbound_entities': [e['id'] for e in model['entities'] if e['kind'] in {'class', 'interface'} and not e.get('code_model')]}


def check(root, model, *, verify_source=True):
    """Re-extract at validation; a modified cache cannot certify invented facts."""
    errors = []
    bound = any(e.get('code_model') or e.get('data_model', {}).get('source_fact') for e in model['entities'])
    all_items = [*model['entities'], *model.get('relations', [])]
    bound = bound or any(item.get('fact_refs') or item.get('data_model', {}).get('source_fact') or
                         any(f.get('source_fact') for group in ('fields', 'indexes', 'constraints')
                             for f in item.get('data_model', {}).get(group, [])) for item in all_items)
    if not model.get('extraction'):
        return ['Source fact bindings require extraction configuration'] if bound else []
    if model['mode'] != 'as-is':
        return ['Extraction configuration is only valid for As-Is']
    try:
        store = load(root)
        if verify_source and store != collect(root, model):
            errors.append('Source fact store changed or is stale; re-extract and review affected bindings')
        facts = {f['id']: f for f in store['facts']}
        evidence = {e['id']: e for e in model.get('evidence', [])}

        def resolve(ref, kinds, item):
            fact = facts.get(ref)
            if not fact or fact.get('kind') not in kinds:
                errors.append(item['id']+': unknown or incompatible source fact '+str(ref))
                return None
            if fact.get('ambiguous'):
                errors.append(item['id']+': ambiguous source declaration '+fact['symbol'])
            if not any(evidence[e].get('source') == fact['source'] and evidence[e].get('path') == fact['path']
                       and evidence[e].get('sha256') == fact['sha256'] for e in item.get('evidence_refs', []) if e in evidence):
                errors.append(item['id']+': source fact needs matching file evidence '+fact['symbol'])
            return fact

        for item in all_items:
            for ref in item.get('fact_refs', []):
                resolve(ref, {f['kind'] for f in facts.values()}, item)
            code = item.get('code_model')
            if code:
                declaration = resolve(code['declaration'], {'class', 'module', 'function'}, item)
                for ref in code['members']:
                    member = resolve(ref, {'method', 'field', 'function'}, item)
                    if declaration and member and not code_member_belongs(declaration, member):
                        errors.append(item['id']+': selected member belongs to a different class: '+member['symbol'])
            detail = item.get('data_model', {})
            if detail.get('kind') == 'table' and not detail.get('source_fact') and any(
                    entry.get('source_fact') for group in ('fields', 'indexes', 'constraints') for entry in detail.get(group, [])):
                errors.append(item['id']+': bound schema details require a table source_fact')
            table = resolve(detail['source_fact'], {'table'} if detail['kind'] == 'table' else {'foreign-key'}, item) if detail.get('source_fact') else None
            if table and detail['kind'] == 'table' and detail.get('storage') != 'table':
                errors.append(item['id']+': SQL declaration binding requires table storage')
            for field in detail.get('fields', []):
                if table and not field.get('source_fact'):
                    errors.append(item['id']+': every field of a bound table needs source_fact: '+field['name'])
                if field.get('source_fact'):
                    col = resolve(field['source_fact'], {'column'}, item)
                    if not col:
                        continue
                    if table and (col['owner'] != table['symbol'] or (col['source'], col['path']) != (table['source'], table['path'])):
                        errors.append(item['id']+': field belongs to a different table: '+field['name'])
                    expected = {'name': col['name'], **col['properties']}
                    for key in ('name', 'type', 'nullable', 'primary_key', 'foreign_key', 'default'):
                        if key in expected and field.get(key, False if key in {'primary_key', 'foreign_key'} else None) != expected[key]:
                            errors.append(item['id']+': field '+field['name']+' differs from source '+key)
                    if 'default' in field and 'default' not in expected:
                        errors.append(item['id']+': field '+field['name']+' has an unsupported default')
            for collection, kinds in (('indexes', {'index'}), ('constraints', {'constraint', 'foreign-key'})):
                for entry in detail.get(collection, []):
                    if table and not entry.get('source_fact'):
                        errors.append(item['id']+': bound table '+collection+' need source_fact')
                    if not entry.get('source_fact'):
                        continue
                    linked = resolve(entry['source_fact'], kinds, item)
                    if not linked:
                        continue
                    if table and (linked['owner'] != table['symbol'] or linked['source'] != table['source']):
                        errors.append(item['id']+': '+collection+' entry belongs to a different table')
                    expected = index_detail(linked) if collection == 'indexes' else constraint_detail(linked)
                    if entry != expected:
                        errors.append(item['id']+': '+collection+' entry differs from source '+entry['name'])
            if table and detail['kind'] == 'relationship':
                for key in ('from_fields', 'to_fields', 'on_delete', 'on_update'):
                    expected = table['properties'].get(key)
                    if key in table['properties'] and detail.get(key) != (expected if expected is not None else 'unspecified'):
                        errors.append(item['id']+': foreign key differs from source '+key)
                if detail.get('foreign_key') != table['properties'].get('sql'):
                    errors.append(item['id']+': foreign key definition differs from source')
                entity_table = {e['id']: e for e in model['entities']}
                for endpoint, expected in (('from', table['owner']), ('to', table['properties'].get('to_table'))):
                    endpoint_ref = entity_table.get(item.get(endpoint), {}).get('data_model', {}).get('source_fact')
                    endpoint_fact = facts.get(endpoint_ref, {})
                    if endpoint_fact.get('symbol') != expected or endpoint_fact.get('source') != table['source']:
                        errors.append(item['id']+': foreign key '+endpoint+' endpoint does not match source table')
            if table and detail['kind'] == 'table' and detail.get('completeness') == 'complete':
                actual = {f['id'] for f in facts.values() if f['kind'] == 'column' and f['owner'] == table['symbol'] and (f['source'], f['path']) == (table['source'], table['path'])}
                if {f.get('source_fact') for f in detail['fields']} != actual:
                    errors.append(item['id']+': complete table must include every extracted column')
                for collection, kinds in (('indexes', {'index'}), ('constraints', {'constraint', 'foreign-key'})):
                    expected = {f['id'] for f in facts.values() if f['kind'] in kinds and f['owner'] == table['symbol'] and f['source'] == table['source']}
                    if {f.get('source_fact') for f in detail[collection]} != expected:
                        errors.append(item['id']+': complete table must include every extracted '+collection)
                if any(d['source'] == table['source'] and any(f['source'] == d['source'] and f['path'] == d['path'] and (f['language'] == 'sql' or f.get('embedded_sql')) for f in store['files']) for d in store['diagnostics']):
                    errors.append(item['id']+': extraction gaps require partial table details')
        return errors
    except (OSError, ValueError, KeyError, TypeError, UnicodeError) as exc:
        return errors+['Source facts: '+str(exc)]


def code_member_belongs(declaration, member):
    if (member['source'], member['path']) != (declaration['source'], declaration['path']):
        return False
    if declaration['kind'] == 'module':
        return member['kind'] == 'function' or (member['kind'] == 'field' and member['owner'] == '')
    if declaration['kind'] == 'class':
        return member['kind'] in {'method', 'field'} and member['owner'] == declaration['symbol']
    return False


def code_semantic(root, code):
    """Only declaration facts enter comparisons; source locations are evidence."""
    facts = {f['id']: f for f in load(root)['facts']}
    def semantic(ref):
        f = facts[ref]
        return {'kind': f['kind'], 'symbol': f['symbol'], 'properties': f['properties']}
    return {'declaration': semantic(code['declaration']),
            'members': sorted((semantic(ref) for ref in code['members']), key=lambda f: (f['kind'], f['symbol'])),
            **({'stereotype': code['stereotype']} if code.get('stereotype') else {})}


def check_code_view(root, model, view):
    """Validate per-view member subsets and existing local review addresses."""
    errors = []
    if not view.get('code_members') and not view.get('code_elements'):
        return errors
    if view['kind'] != 'class':
        return [view['id']+': code_members/code_elements require a class view']
    try:
        facts = {f['id']: f for f in load(root)['facts']}
        entities = {e['id']: e for e in model['entities']}
        available = set()
        for alias, entity_id in view['alias_map'].items():
            code = entities.get(entity_id, {}).get('code_model')
            if not code:
                if alias in view.get('code_members', {}):
                    errors.append(view['id']+': code_members alias needs a source binding: '+alias)
                continue
            refs = view.get('code_members', {}).get(alias, code['members'])
            if not set(refs) <= set(code['members']):
                errors.append(view['id']+': code_members must be a subset of bound members: '+alias)
            declaration = facts.get(code['declaration'])
            for ref in refs:
                if ref not in facts or not declaration or not code_member_belongs(declaration, facts[ref]):
                    errors.append(view['id']+': selected source member has the wrong owner: '+ref)
                else:
                    available.add(ref)
            if declaration and declaration['kind'] == 'function':
                available.add(code['declaration'])
        for alias in set(view.get('code_members', {})) - view['alias_map'].keys():
            errors.append(view['id']+': unknown code_members alias: '+alias)
        elements = {e['id']: e for e in view.get('elements', [])}
        evidence = {e['id']: e for e in model.get('evidence', [])}
        for local, ref in view.get('code_elements', {}).items():
            if local not in elements:
                errors.append(view['id']+': code_elements needs an existing local element: '+local)
                continue
            fact = facts.get(ref)
            if not fact or ref not in available or fact.get('ambiguous'):
                errors.append(view['id']+': code_elements fact must be an unambiguous selected member: '+local)
                continue
            def aligned(ev):
                return (ev.get('source'), ev.get('path'), ev.get('sha256')) == (
                    fact['source'], fact['path'], fact['sha256']) and (
                    (ev.get('line') is not None and ev['line'] <= fact['end_line'] and
                     ev.get('end_line', ev['line']+15) >= fact['line']) or
                    ev.get('symbol') in {fact['symbol'], fact['owner']})
            if not any(aligned(evidence[e]) for e in elements[local].get('evidence_refs', []) if e in evidence):
                errors.append(view['id']+': code_elements needs matching source-range evidence: '+local)
        return errors
    except (OSError, ValueError, KeyError, TypeError) as exc:
        return errors+[view['id']+': source projection: '+str(exc)]


def class_lines(root, alias, code, escape, view=None):
    import textwrap
    facts = {f['id']: f for f in load(root)['facts']}
    declaration = facts[code['declaration']]
    declaration_kind = declaration['properties'].get('declaration_kind', declaration['kind'])
    kind = {'interface': 'interface', 'protocol': 'interface', 'abstract-class': 'abstract class'}.get(declaration_kind, 'class')
    tags = {'module': 'module', 'function': 'function', 'protocol': 'Protocol',
            'typed-dict': 'TypedDict', 'named-tuple': 'NamedTuple'}
    stereotypes = [tags[declaration_kind]] if declaration_kind in tags else []
    if code.get('stereotype') and code['stereotype'] not in stereotypes:
        stereotypes.append(code['stereotype'])
    suffix = ''.join(' <<'+escape(tag)+'>>' for tag in stereotypes)
    lines = [f'!procedure C_{alias}()', f'{kind} "$N_{alias}" as {alias}{suffix} {{']
    view = view or {}
    refs = view.get('code_members', {}).get(alias, code['members'])
    if declaration['kind'] == 'function':
        refs = [code['declaration']]
    for ref in refs:
        member = facts[ref]
        prop = member['properties']
        if member['kind'] in {'method', 'function'}:
            label = ('async ' if prop.get('async') else '')+prop['signature']
        else:
            label = member['name']+(' : '+prop['annotation'] if prop.get('annotation') else '')
        label = escape('\n'.join(textwrap.wrap(label, width=100, break_long_words=False, break_on_hyphens=False)))
        locals_ = [local for local, target in view.get('code_elements', {}).items() if target == ref]
        if locals_:
            label = '[[#ac_'+locals_[0]+' '+label+']]'
            # Keep every historical review address, while rendering the fact once.
            label += ''.join(' [[#ac_'+local+' ↗'+str(index)+']]' for index, local in enumerate(locals_[1:], 2))
        lines.append(' '+label)
    return [*lines, '}', '!endprocedure']


def check_projection_source(source, view, model):
    entities = {e['id']: e for e in model['entities']}
    bindings = {a: entities[e]['code_model'] for a, e in view.get('alias_map', {}).items() if entities.get(e, {}).get('code_model')}
    prefix, label = 'C_', 'class'
    if view['kind'] == 'er':
        if not any(entities.get(e, {}).get('data_model', {}).get('source_fact') for e in view.get('entity_refs', [])):
            return []
        bindings = {a: entities[e]['data_model'] for a, e in view.get('alias_map', {}).items() if entities.get(e, {}).get('data_model', {}).get('kind') == 'table'}
        prefix, label = 'D_', 'data model'
    elif view['kind'] != 'class':
        return []
    errors = []
    for alias in re.findall(r'\b'+prefix+r'([a-z][a-z0-9_]*)\(\)', source):
        if alias not in bindings:
            errors.append(label+' macro has no source binding: '+alias)
    if not bindings:
        return errors
    # Restrict executable statements, rather than trying to recognize every UML
    # spelling that can append members. Comment/note macros never count as output.
    active, block, packages = [], None, []
    body = re.sub(r"/\'.*?\'/", '', source, flags=re.S)
    for raw in body.splitlines():
        line = raw.strip()
        if block:
            if line == block:
                block = None
            continue
        if not line or line.startswith("'"):
            continue
        if re.match(r'^legend\b', line):
            block = 'endlegend'
            continue
        if re.match(r'^note\b', line):
            single = re.fullmatch(r'note\s+"(?:[^"\\]|\\.)*"\s+as\s+([a-z][a-z0-9_]*)', line)
            if single:
                alias = single[1]
                if alias in bindings or alias not in set(view['alias_map']) | set(view.get('local_aliases', [])):
                    errors.append('Standalone note needs an unbound mapped/local alias: '+alias)
                continue
            if ':' not in line:
                block = 'end note'
            continue
        active.append(line)
        if line in {'@startuml', '@enduml'}:
            continue
        if line in {prefix+a+'()' for a in bindings} or line in {'R_'+r+'()' for r in view.get('relation_refs', [])}:
            continue
        package = re.fullmatch(r'package\s+"\$N_([a-z][a-z0-9_]*)"\s+as\s+([a-z][a-z0-9_]*)\s*\{', line)
        if package and label == 'class':
            alias = package[2]
            if package[1] != alias or alias not in view['alias_map'] or alias in bindings:
                errors.append('Package scope must use its unbound mapped name: '+alias)
            packages.append(alias)
            continue
        if line == '}' and packages:
            packages.pop()
            continue
        caption = re.fullmatch(r'caption\s+(?:"\$N_([a-z][a-z0-9_]*)"|\$N_([a-z][a-z0-9_]*))', line)
        if caption and (caption[1] or caption[2]) in view['alias_map']:
            continue
        errors.append('Parser-backed '+label+' view allows generated '+prefix+'alias()/R_relation() statements and notes only: '+line)
    if block:
        errors.append('Unclosed '+block+' block in parser-backed class view')
    if packages:
        errors.append('Unclosed package scope in parser-backed class view')
    for alias in bindings:
        if active.count(prefix+alias+'()') != 1:
            errors.append('Parser-backed '+label+' must use '+prefix+alias+'() exactly once outside notes/comments')
    return errors


def index_detail(fact):
    prop = fact['properties']
    return {'name': fact['name'], 'fields': prop.get('fields', []), 'unique': prop.get('unique', False),
            'definition': prop.get('sql', ''), 'source_fact': fact['id']}


def constraint_detail(fact):
    return {'name': fact['name'], 'definition': fact['properties']['sql'], 'source_fact': fact['id']}


def bind(root, entity_id, fact_id, members=None):
    """Materialize declaration facts while preserving human labels and field notes."""
    root = Path(root)
    model_path = root/'model/architecture.yaml'
    model = read_yaml(model_path)
    if model['mode'] != 'as-is':
        raise ValueError('Source bindings belong to As-Is')
    store = load(root)
    if store != collect(root, model):
        raise ValueError('Source facts are stale; run extract first')
    facts = {f['id']: f for f in store['facts']}
    declaration = facts.get(fact_id)
    if not declaration or declaration['kind'] not in {'class', 'module', 'function', 'table'} or declaration['ambiguous']:
        raise ValueError('Select one unambiguous class/module/function/table declaration')
    entity = next((e for e in model['entities'] if e['id'] == entity_id), None)
    if not entity:
        raise ValueError('Register the entity before binding: '+entity_id)
    children = [f for f in facts.values() if f['owner'] == declaration['symbol'] and f['source'] == declaration['source'] and
                (f['path'] == declaration['path'] or (declaration['kind'] == 'table' and f['kind'] in {'index', 'constraint', 'foreign-key'}))]
    selected = [declaration]
    if declaration['kind'] in {'class', 'module', 'function'}:
        candidates = {f['id']: f for f in facts.values() if code_member_belongs(declaration, f)
                      and not f['properties'].get('overload')}
        refs = members if members is not None else sorted(candidates)
        if len(refs) != len(set(refs)) or any(ref not in candidates or candidates[ref]['ambiguous'] for ref in refs):
            raise ValueError('Select unique, unambiguous members of this declaration')
        selected += [candidates[ref] for ref in refs]
        old_code = entity.get('code_model', {})
        entity['code_model'] = {'declaration': fact_id, 'members': refs,
                                **({'stereotype': old_code['stereotype']} if old_code.get('stereotype') else {})}
    else:
        if members:
            raise ValueError('--member applies only to classes; table details include all extracted fields')
        selected += [f for f in children if f['kind'] in {'column', 'index', 'constraint', 'foreign-key'}]
        if any(f['ambiguous'] for f in selected):
            raise ValueError('Ambiguous table declarations cannot be bound')
        old = entity.get('data_model', {})
        old_fields = {f['name']: f for f in old.get('fields', [])}
        fields = []
        for f in sorted(children, key=lambda f: (f['line'], f['symbol'])):
            if f['kind'] != 'column':
                continue
            p = f['properties']
            note = old_fields.get(f['name'], {})
            fields.append({'name': f['name'], **{k: p[k] for k in ('type', 'nullable', 'primary_key', 'foreign_key', 'default') if k in p},
                           'description': note.get('description', ''), 'key': note.get('key', False), 'source_fact': f['id']})
        if not fields:
            raise ValueError('No columns extracted for selected table')
        if not any(f.get('primary_key') or f.get('foreign_key') or f.get('key') for f in fields):
            fields[0]['key'] = True  # Display selection only, never a database key claim.
        gaps = [d['message'] for d in store['diagnostics'] if d['source'] == declaration['source'] and
                any(f['source'] == d['source'] and f['path'] == d['path'] and (f['language'] == 'sql' or f.get('embedded_sql')) for f in store['files'])]
        if any(f['nullable'] == 'unknown' for f in fields):
            gaps.append('Some column nullability depends on dialect/runtime semantics.')
        entity['data_model'] = {'kind': 'table', 'storage': 'table', 'source_fact': fact_id,
                               'description': old.get('description', ''), 'fields': fields,
                               'indexes': [index_detail(f) for f in children if f['kind'] == 'index'],
                               'constraints': [constraint_detail(f) for f in children if f['kind'] in {'constraint', 'foreign-key'}],
                               'completeness': 'partial' if gaps else 'complete', 'gaps': sorted(set(gaps))}
    evidence = {e['id']: e for e in model.setdefault('evidence', [])}
    for fact in selected:
        ident = 'ev_'+fact['id']
        ev = {'id': ident, **{k: fact[k] for k in ('source', 'path', 'sha256', 'line', 'end_line')}}
        if ident in evidence:
            evidence[ident].update(ev)
        else:
            model['evidence'].append(ev)
            evidence[ident] = ev
        entity.setdefault('evidence_refs', [])
        if ident not in entity['evidence_refs']:
            entity['evidence_refs'].append(ident)
    write_yaml(model_path, model)
    return {'entity': entity_id, 'fact': fact_id, 'kind': declaration['kind'],
            'source': declaration['source'], 'path': declaration['path'], 'bound_facts': len(selected)}


def summary(root, model):
    if not model.get('extraction'):
        return {'status': 'not-run', 'scope': 'none', 'note': 'Evidence-only authoring; no parser-backed extraction claim'}
    store = load(root)
    counts = Counter(f['kind'] for f in store['facts'])
    return {'status': 'partial' if store['diagnostics'] else 'parsed', 'scope': store['scope'],
            'files': len(store['files']), 'fact_counts': dict(sorted(counts.items())),
            'bound_classes': [e['id'] for e in model['entities'] if e.get('code_model')],
            'bound_tables': [e['id'] for e in model['entities'] if e.get('data_model', {}).get('source_fact')],
            'diagnostics': store['diagnostics'],
            'note': 'Declaration checks do not certify architecture boundaries or runtime behavior'}
