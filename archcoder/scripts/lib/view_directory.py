"""Compile the parent name sets and reader directory before rendering."""
import re

from .view_scope import CODE, CONTAINERS, GROUPS, STORES, depicted_stores, external_containers, system_boundary

CHILD_KINDS = {'context': {'system'}, 'landscape': {'system'}, 'container': CONTAINERS,
               'component': {'component'}, 'class': CODE}
PARENT_KINDS = {'container': {'context', 'landscape'}, 'component': {'container'},
                'class': {'component'}, 'langgraph': {'component', 'class'}}
LEVEL = {'container': 'container', 'component': 'component', 'class': 'code', 'langgraph': 'langgraph'}


def subject_name(value, context, *, structural=False):
    """Catch explicit questions and generic titles; authors assess domain vocabulary."""
    name = (value or '').strip()
    generic = {'数据模型', '部署视图', '部署图', '架构图', '概览', 'data model', 'deployment diagram', 'overview'}
    if (not name or name.casefold() in generic or '\n' in name or re.search(r'[？?。！!]$', name)
            or re.match(r'^(如何|怎样|为什么|how (?:do|does|to)\b)', name, re.I)
            or structural and name.endswith(('的流转', '的流程'))):
        raise ValueError(f'{context}: expected a specific subject noun phrase, got {value!r}')
    return name


def allowed_names(view, entities):
    """Only depicted entities owned directly by this scope may name its children."""
    kind = view['kind']
    if 'dependency_interfaces' in view:
        # Consumers belong to their own applications. An interface view owns no children.
        return {}
    owner = view.get('parent_entity') or view.get('focus_entity')
    result = {}
    for ref in view.get('entity_refs', []):
        if ref not in entities:
            raise ValueError(f"{view['id']}: unknown entity {ref}")
        entity = entities[ref]
        if entity['kind'] not in CHILD_KINDS.get(kind, ()):
            continue
        if kind not in {'context', 'landscape'} and (not owner or entity.get('parent') != owner):
            continue
        name = subject_name(entity['name'], f"{view['id']}/{ref}", structural=True)
        if name in result.values() and ref not in result:
            raise ValueError(f"{view['id']}: duplicate structural name {name!r}")
        result[ref] = name
    return result


def interface_names(parent, entities):
    """Eligible dependencies in this container drawing, separate from its child owners."""
    if parent['kind'] != 'container':
        return {}
    refs = [ref for ref in allowed_names(parent, entities) if entities[ref]['kind'] in STORES]
    refs.extend(external_containers(parent, entities))
    return {ref: entities[ref]['name'] + '-接口' for ref in refs}


def interface_targets(view, by_id, entities):
    """Resolve operations to real code owners without creating structural children."""
    vid = view['id']
    parent = by_id.get(view.get('parent_view'))
    target = view.get('parent_entity')
    if (view['kind'] != 'component' or not parent
            or target not in interface_names(parent, entities)
            or view.get('focus_entity') != target or target not in view.get('entity_refs', [])):
        raise ValueError(f'{vid}: dependency interface must focus a depicted container in its parent container view')
    if view.get('description_name') != entities[target]['name'] + '-接口':
        raise ValueError(f'{vid}: dependency interface must use the registered container name with -接口')
    system = parent.get('parent_entity') or parent.get('focus_entity')
    targets = {}
    for row in view['dependency_interfaces']:
        consumer, code_id, impl = row['consumer'], row['code_view'], row['code_entity']
        entity = entities.get(consumer, {})
        if (entity.get('kind') != 'component' or consumer not in view['entity_refs']
                or entities.get(entity.get('parent'), {}).get('kind') not in CONTAINERS
                or entity.get('parent') == target or not system or system_boundary(consumer, entities) != system):
            raise ValueError(f'{vid}: consumer {consumer} must be a depicted component owned by a consuming application of {system}')
        code = by_id.get(code_id)
        if (not code or code['kind'] != 'class' or code.get('parent_entity') != consumer
                or impl not in allowed_names(code, entities) or entities[impl].get('evidence_status') == 'unknown'):
            raise ValueError(f'{vid}: {code_id}/{impl} must depict a registered implementation owned by {consumer}')
        if not set(row['evidence_refs']) <= set(view.get('evidence_refs', [])):
            raise ValueError(f'{vid}/{consumer}: operation evidence must be registered in view.evidence_refs')
        selected = targets.setdefault(consumer, [])
        if code_id not in selected:
            selected.append(code_id)
    unmapped = {ref for ref in view['entity_refs'] if entities.get(ref, {}).get('kind') == 'component'} - targets.keys()
    if unmapped:
        raise ValueError(f'{vid}: depicted components lack interface operations: {sorted(unmapped)}')
    return targets


def store_targets(views, entities):
    """Map storage identities to data views through the records actually depicted."""
    targets = {}
    for view in views:
        if view['kind'] != 'er':
            continue
        stores = depicted_stores(view, entities)
        entry = view.get('parent_entity')
        if entry:
            stores &= {entry}
        for store in sorted(stores):
            targets.setdefault(store, []).append(view['id'])
    return targets


class DecompositionError(ValueError):
    def __init__(self, errors, missing_implementations):
        super().__init__('\n'.join(errors))
        self.errors = errors
        self.missing_implementations = missing_implementations


def check_decomposition(views, entities, names, stores, systems):
    """An owned structural entity needs both a parent depiction and a real next view."""
    errors = []
    missing_implementations = []
    for system in systems:
        if entities.get(system, {}).get('kind') != 'system':
            errors.append(f'decomposition_scope: {system} must be a registered software system')

    required = set(systems)
    for ref, entity in entities.items():
        if entity['kind'] not in CONTAINERS | {'component'}:
            continue
        boundary = system_boundary(ref, entities)
        if boundary in systems:
            required.add(ref)
        elif boundary is None:
            errors.append(f'{ref}: {entity["kind"]} needs a parent chain to a scoped system or external owner')

    # Merge sibling projections of the same owner. A subject can have several
    # questions and its implementation may be registered from any such projection.
    depicted = {ref for view in views if view['kind'] in {'context', 'landscape', 'container', 'component'}
                for ref in names[view['id']]}
    expansions = {}
    for view in views:
        owner = view.get('parent_entity')
        if view['kind'] == 'class' and any(entities[ref].get('evidence_status') != 'unknown'
                                           and (entities[ref].get('evidence_refs') or entities[ref].get('requirement_refs'))
                                           for ref in names[view['id']]):
            expansions.setdefault(owner, set()).add('class')
        elif view['kind'] in {'container', 'component'} and names[view['id']]:
            expansions.setdefault(owner, set()).add(view['kind'])
        elif view['kind'] == 'langgraph' and view.get('evidence_refs') and view.get('elements'):
            expansions.setdefault(owner, set()).add('langgraph')

    for ref in sorted(required & entities.keys()):
        kind = entities[ref]['kind']
        if ref not in depicted:
            errors.append(f'{ref}: {kind} absent from parent structural diagram (owner {entities[ref].get("parent") or ref})')
        found = expansions.get(ref, set())
        if kind == 'system' and 'container' not in found:
            errors.append(f'{ref}: missing container view depicting its owned applications or stores')
        elif kind in STORES and not stores.get(ref):
            errors.append(f'{ref}: missing data model view depicting an owned table or record')
        elif kind in CONTAINERS - STORES and 'component' not in found:
            errors.append(f'{ref}: missing component view depicting its owned components')
        elif kind == 'component' and not found.intersection({'class', 'langgraph'}):
            missing_implementations.append(ref)
            errors.append(f'{ref}: missing implementation view with an owned code element or evidenced LangGraph nodes')
    if errors:
        raise DecompositionError(errors, missing_implementations)


def manifest_directory(model, manifest):
    entities = {e['id']: e for e in model['entities']}
    scope = manifest.get('decomposition_scope', {})
    systems = scope.get('systems', [manifest['entry_entity']] if model['mode'] == 'as-is' and 'partial' not in scope else [])
    directory = compile_directory(manifest['views'], manifest['home'], entities, systems=systems)
    directory['decomposition_scope'] = scope or {'systems': systems}
    directory['decomposition_gaps'] = []
    entry = manifest['entry_entity']
    if 'partial' in scope and entities.get(entry, {}).get('kind') == 'system':
        try:
            check_decomposition(manifest['views'], entities, directory['name_sets'],
                                store_targets(manifest['views'], entities), [entry])
        except DecompositionError as exc:
            directory['decomposition_gaps'] = exc.errors
    return directory


def compile_directory(views, home, entities, *, systems=()):
    by_id = {v['id']: v for v in views}
    names = {v['id']: allowed_names(v, entities) for v in views}
    stores = store_targets(views, entities)
    groups = {k: dict(id=k, title=label, views=[], entries=[]) for k, label in GROUPS.items()}
    # Reserve each potential subject before resolving its registered child views.
    component_rows = {}
    code_rows = {}
    external_rows = {}
    for parent in views:
        if parent['kind'] == 'container':
            for ref, label in names[parent['id']].items():
                component_rows.setdefault(ref, dict(entity=ref, label=label, targets=[]))
            for ref in external_containers(parent, entities):
                label = subject_name(entities[ref]['name'], f"{parent['id']}/{ref}", structural=True)
                external_rows.setdefault(ref, dict(entity=ref, label=label + '-接口', targets=[]))
        elif parent['kind'] == 'component':
            for ref, label in names[parent['id']].items():
                code_rows.setdefault(ref, dict(entity=ref, label=label, targets=[]))
    graph_targets = {}
    interface_rows = {}
    interface_drills = {}
    overview_labels = {'context': '系统上下文', 'landscape': '系统全景', 'container': '容器图'}
    for v in sorted(views, key=lambda item: item['id'] != home):
        kind, vid = v['kind'], v['id']
        parent, ref = v.get('parent_view'), v.get('parent_entity')
        label = v.get('description_name') or v.get('title')
        if 'dependency_interfaces' in v:
            interface_drills[vid] = interface_targets(v, by_id, entities)
            group = 'component'
        elif kind in LEVEL and (kind != 'langgraph' or ref):
            if (by_id.get(parent, {}).get('kind') not in PARENT_KINDS[kind] or
                    ref not in names.get(parent, {}) or names[parent][ref] != label):
                raise ValueError(f'{vid}: {ref!r} / {label!r} outside direct {kind} parent name set {parent!r}')
            group = LEVEL[kind]
        else:
            group = {'context':'system', 'landscape':'system', 'er':'data', 'deployment':'deployment',
                     'langgraph':'langgraph'}.get(kind, 'behavior')
        if kind == 'langgraph' and ref:
            graph_targets.setdefault(ref, []).append(vid)
        groups[group]['views'].append(vid)
        if vid in interface_drills:
            row = interface_rows.setdefault(ref, dict(entity=ref, label=label, targets=[]))
        elif kind == 'component':
            row = component_rows[ref]
        elif group == 'code' and ref in code_rows:
            row = code_rows[ref]
        else:
            if group in {'data', 'deployment'}:
                subject_name(label, vid)
            row = dict(label=overview_labels.get(kind, label), targets=[])
            groups[group]['entries'].append(row)
        row.setdefault('view', vid)
        row['targets'].append(vid)
    groups['code']['entries'].extend(row for row in code_rows.values() if row['targets'])
    groups['component']['entries'].extend(row for row in component_rows.values() if row['targets'])
    groups['component']['entries'].extend(interface_rows.values())
    groups['component']['entries'].extend(row for ref, row in external_rows.items() if ref not in interface_rows)
    if systems:
        check_decomposition(views, entities, names, stores, systems)
    # A repeated container or component in sibling projections exposes the same
    # validated target. Dependency references outside its owner do not gain a drill.
    drills = {}
    for view in views:
        kind, vid = view['kind'], view['id']
        if kind not in {'container', 'component'}:
            continue
        if vid in interface_drills:
            drills[vid] = interface_drills[vid]
            continue
        rows = component_rows if kind == 'container' else code_rows
        refs = list(names[vid])
        if kind == 'container':
            refs.extend(external_containers(view, entities))
        drills[vid] = {}
        for ref in refs:
            targets = list(rows.get(ref, {}).get('targets', []))
            if kind == 'container':
                targets = [*interface_rows.get(ref, {}).get('targets', []), *targets, *stores.get(ref, [])]
            else:
                targets.extend(graph_targets.get(ref, []))
            if targets:
                drills[vid][ref] = targets
    return dict(name_sets=names, groups=list(groups.values()), drill_targets=drills)
