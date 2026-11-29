"""Reader groups describe the subject and detail in a diagram, independent of its entry."""
GROUPS = {
    'system': '系统级', 'container': '容器级', 'component': '组件级', 'code': '代码级',
    'langgraph': 'LangGraph 图', 'behavior': '行为视图', 'data': '数据模型', 'deployment': '部署视图', 'unclassified': '层级待判定',
}
FIXED = {
    'context': 'system', 'landscape': 'system', 'container': 'container', 'component': 'component',
    'class': 'code', 'langgraph': 'langgraph', 'er': 'data', 'deployment': 'deployment',
}
SYSTEM = {'person', 'actor', 'external', 'system'}
STORES = {'datastore', 'store', 'database'}
CONTAINERS = STORES | {'application', 'container', 'queue'}
CODE = {'class', 'module', 'function', 'method', 'interface', 'record', 'table', 'field'}
DEPLOYMENT = {'host', 'node', 'instance', 'replica', 'cluster'}


STRUCTURAL_OWNERS = {
    'container': {'system'},
    'component': CONTAINERS,
    'class': {'component'},
}


def bind_nested_name(view, entities):
    """Use one identity for the parent node, child scope and reader title."""
    if view['kind'] not in STRUCTURAL_OWNERS or not view.get('parent_view'):
        return
    entry = view.get('parent_entity') or view.get('focus_entity')
    if entry in entities:
        view['parent_entity'] = entry
        view.setdefault('focus_entity', entry)
        suffix = '-接口' if 'dependency_interfaces' in view else ''
        view['description_name'] = entities[entry]['name'] + suffix


def reader_group(view, entities):
    if view['kind'] in FIXED:
        return FIXED[view['kind']]
    participants = [entities.get(ref, {}) for ref in view.get('entity_refs', [])]
    kinds = {entity.get('kind') for entity in participants}
    if not kinds or not kinds <= SYSTEM | CONTAINERS | CODE | {'component'}:
        return 'unclassified'
    if kinds & CODE:
        return 'code'
    if 'component' in kinds:
        return 'component'
    if kinds & CONTAINERS:
        return 'container'
    return 'system' if kinds & {'system', 'external'} else 'unclassified'


def system_boundary(ref, entities):
    """Find the model identity that owns an implementation, including external systems."""
    seen = set()
    while ref in entities and ref not in seen:
        seen.add(ref)
        if entities[ref]['kind'] in {'external', 'system'}:
            return ref
        ref = entities[ref].get('parent')
    return None


def external_containers(view, entities):
    if view['kind'] != 'container':
        return []
    result = []
    for ref in view.get('entity_refs', []):
        entity = entities.get(ref, {})
        if entity.get('kind') in CONTAINERS:
            boundary = system_boundary(ref, entities)
            if entities.get(boundary, {}).get('kind') == 'external' and entity.get('evidence_status') != 'unknown':
                result.append(ref)
    return result


def depicted_stores(view, entities):
    owners = {entities[ref].get('parent') for ref in view.get('entity_refs', [])
              if entities.get(ref, {}).get('kind') in {'table', 'record'}
              and entities[ref].get('evidence_status') != 'unknown'}
    return {ref for ref in owners if entities.get(ref, {}).get('kind') in STORES}


def scope_errors(view, entities, views):
    errors = []
    group = reader_group(view, entities)
    declared = view.get('navigation_level')
    if view['kind'] == 'langgraph' and declared == 'code':
        declared = 'langgraph'  # Previously generated bundles recorded their owning C4 level.
    if declared and declared != group:
        errors.append(f"{view['id']}: navigation_level {declared} conflicts with diagram content ({group})")
    entry = view.get('parent_entity')
    parent = views.get(view.get('parent_view'), {})
    if view.get('parent_view') and view['kind'] in STRUCTURAL_OWNERS:
        if not entry or entry not in entities:
            errors.append(f"{view['id']}: bind parent_entity to the expanded entity in the parent view")
        elif (view.get('focus_entity') != entry or entry not in view.get('entity_refs', [])
              or entities[entry]['kind'] not in STRUCTURAL_OWNERS[view['kind']]):
            errors.append(f"{view['id']}: nested {view['kind']} scope must expand the same parent entity {entry}")
    if entry and entry not in parent.get('entity_refs', []):
        errors.append(f"{view['id']}: parent_entity {entry} is absent from parent view")
    if entry and entry in entities:
        subjects = set(view.get('entity_refs', []))
        pending = list(subjects)
        while pending:
            owner = entities.get(pending.pop(), {}).get('parent')
            if owner and owner not in subjects:
                subjects.add(owner)
                pending.append(owner)
        if entry not in subjects:
            errors.append(f"{view['id']}: no depicted entity belongs to parent_entity {entry}")
    kinds = {entities.get(ref, {}).get('kind') for ref in view.get('entity_refs', [])}
    if view['kind'] in {'context', 'landscape'} and kinds - SYSTEM:
        errors.append(f"{view['id']}: system-level views depict people and software systems; inspect {kinds - SYSTEM}")
    if view['kind'] == 'container':
        if not kinds & CONTAINERS or kinds - SYSTEM - CONTAINERS:
            errors.append(f"{view['id']}: container view must show applications or stores with system-level context; inspect {sorted(str(k) for k in kinds - SYSTEM - CONTAINERS)}")
    if view['kind'] == 'component' and kinds & (CODE | DEPLOYMENT):
        errors.append(f"{view['id']}: component view mixes implementation or deployment details")
    if view['kind'] == 'er' and entry and entities.get(entry, {}).get('kind') in STORES:
        if entry not in depicted_stores(view, entities):
            errors.append(f"{view['id']}: parent store {entry} does not own the diagram's records")
    return errors
