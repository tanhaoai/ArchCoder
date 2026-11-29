from __future__ import annotations

import re

from .common import output, is_c4
from .data_model import table_lines, connector


def puml_text(value):
    # PlantUML hyperlink labels decode numeric references, but preserve named
    # HTML entities such as &gt; literally. Escape once so guards stay readable.
    text=str(value).replace("\\", "/").replace("\n", "\\n")
    return ''.join(f'&#{ord(char)};' if char in '&<>\"\'%$[]' else char for char in text)


def compile_registry(root, model, view):
    """Identity and selected static relations are generated, behavior stays in .puml."""
    entities = {e["id"]: e for e in model["entities"]}
    reverse = {}
    lines = ["' Generated from model/architecture.yaml; edit the model."]
    for element in view.get('elements', []):
        label = puml_text(element['label'])
        lines.append(f'!$L_{element["id"]} = "[[#ac_{element["id"]} {label}]]"')
    for alias, entity_id in view.get("alias_map", {}).items():
        entity = entities[entity_id]
        reverse.setdefault(entity_id, alias)
        for key, prefix in (("name", "N"), ("technology", "T"), ("responsibility", "D")):
            value=puml_text(entity.get(key, ""))
            if key=='name' and view['kind'] in {'sequence','activity'}:
                value=f'[[#entity_{alias} {value}]]'
            lines.append(f'!${prefix}_{alias} = "{value}"')
        if view['kind'] == 'er' and entity.get('data_model', {}).get('kind') == 'table':
            lines.extend(table_lines(alias, entity['data_model'], puml_text))
        if view['kind'] == 'class' and entity.get('code_model'):
            from .source_facts import class_lines
            lines.extend(class_lines(root, alias, entity['code_model'], puml_text, view))
    relations = {r["id"]: r for r in model.get("relations", [])}
    for rid in view.get("relation_refs", []):
        relation = relations[rid]
        a, b = reverse[relation["from"]], reverse[relation["to"]]
        label = f'[[#relation_{rid} {puml_text(relation["label"])}]]'
        lines.append(f"!procedure R_{rid}()")
        if is_c4(view):
            technology = puml_text(relation.get('technology', '')) if view['kind'] not in {'context','landscape'} else ''
            lines.append(f'Rel({a}, {b}, "{label}", "{technology}")')
        elif view['kind'] == 'er' and relation.get('data_model', {}).get('kind') == 'relationship':
            lines.append(f"{a} {connector(relation['data_model'])} {b} : {label}")
        elif view['kind'] == 'class' and relation.get('code_relation'):
            detail = relation['code_relation']
            arrow = {'inheritance': '--|>', 'realization': '..|>', 'dependency': '..>',
                     'association': '-->', 'composition': '*--', 'aggregation': 'o--'}[detail['kind']]
            left = ' "'+puml_text(detail['from_cardinality'])+'"' if detail.get('from_cardinality') else ''
            right = '"'+puml_text(detail['to_cardinality'])+'" ' if detail.get('to_cardinality') else ''
            lines.append(f'{a}{left} {arrow} {right}{b} : {label}')
        else:
            lines.append(f"{a} --> {b} : {label}")
        lines.append("!endprocedure")
    dest = output(root, f'generated/{view["id"]}-registry.puml')
    dest.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return dest


def check_source_mapping(source, view, entities=None, relations=None):
    """Check the declared subset; do not claim to parse arbitrary UML."""
    errors = []
    if source.count("@startuml") != 1 or source.count("@enduml") != 1:
        errors.append("Exactly one @startuml/@enduml pair is required")
    for alias in view.get("alias_map", {}):
        # Each shared object must use its generated name, including repeated instances.
        if not re.search(r"\$N_" + re.escape(alias) + r"\b", source) and not (view['kind'] == 'er' and f'D_{alias}()' in source) and not (view.get('kind') == 'class' and f'C_{alias}()' in source):
            errors.append(f"Alias {alias}: use $N_{alias} from the generated registry")
    for rid in view.get("relation_refs", []):
        if f"R_{rid}()" not in source:
            errors.append(f"Shared relation {rid}: use R_{rid}()")
    declared = re.findall(r"\bas\s+([a-z][a-z0-9_]*)\b", source)
    extras = set(declared) - set(view.get("alias_map", {})) - set(view.get("local_aliases", []))
    if extras:
        errors.append(f"Unmapped aliases (register or mark local): {sorted(extras)}")
    names = set(re.findall(r"\$N_([a-z][a-z0-9_]*)\b", source))
    if names - set(view.get("alias_map", {})):
        errors.append("Source uses names absent from alias_map")
    for generated, alias in re.findall(r'"\$N_([a-z][a-z0-9_]*)"\s+as\s+([a-z][a-z0-9_]*)', source):
        if generated != alias:
            errors.append(f"Declaration {alias}: generated name belongs to {generated}")
    for alias, generated in re.findall(r'\b(?:(?:Container|Component|System)(?:Db|Queue)?(?:_Ext)?|Person(?:_Ext)?|(?:System|Container|Enterprise)_Boundary|Deployment_Node(?:_[LR])?)\(\s*([a-z][a-z0-9_]*)\s*,\s*\$N_([a-z][a-z0-9_]*)', source):
        if generated != alias:
            errors.append(f"C4 declaration {alias}: generated name belongs to {generated}")
    for alias in re.findall(r'\b(?:(?:Container|Component|System)(?:Db|Queue)?(?:_Ext)?|Person(?:_Ext)?|(?:System|Container|Enterprise)_Boundary|Deployment_Node(?:_[LR])?)\(\s*([a-z][a-z0-9_]*)',source):
        if alias not in view.get('alias_map',{}) and alias not in view.get('local_aliases',[]):
            errors.append(f'C4 declaration {alias}: no shared or local mapping')
    if view.get('kind') in {'landscape', 'context', 'container', 'component', 'class', 'er'}:
        errors.extend(check_nested_source(source, view, entities or {}, relations or {}))
    return errors



def check_nested_source(source, view, entities, relations):
    """Inspect explicit boundaries and declarations in the supported PlantUML dialect."""
    aliases = view.get('alias_map', {})
    owner = view.get('parent_entity')
    errors = []
    boundary = re.compile(r'^\s*(?:(?:System_|Container_|Enterprise_)?Boundary)\(\s*(\w+)\s*,\s*([^,)]+)')
    package = re.compile(r'^\s*package\s+"([^"]+)"\s+as\s+(\w+)')
    c4_node = re.compile(r'^\s*(?:Container|Component|System)(?:Db|Queue)?(?:_Ext)?\(\s*(\w+)\s*,\s*([^,)]+)')
    found = False
    declared_entities = set()
    container_declarations = set()
    component_declarations = set()
    interface = view.get('dependency_interfaces', [])
    edges = set()
    depth = 0
    scopes = []
    native_node = re.compile(r'^\s*(?:abstract\s+class|class|component|interface|enum|entity|database|rectangle|package|node)\s+"([^"]+)"\s+as\s+(\w+)')
    macro = 'D' if view['kind'] == 'er' else 'C'
    generated_node = re.compile(r'^\s*' + macro + r'_(\w+)\(\)\s*$')
    end_block = None
    for line in re.sub(r"/'.*?'/", '', source, flags=re.S).splitlines():
        text = line.strip()
        if end_block:
            if text == end_block:
                end_block = None
            continue
        if re.match(r'^legend\b', text):
            end_block = 'endlegend'
            continue
        if re.match(r'^note\b', text):
            if ':' not in text and not re.match(r'^note\s+"(?:[^"\\]|\\.)*"\s+as\s+\w+$', text):
                end_block = 'end note'
            continue
        if not text or text.startswith("'"):
            continue
        if interface:
            registered = re.fullmatch(r'R_(\w+)\(\)', text)
            if registered and registered[1] in view.get('relation_refs', []):
                relation = relations.get(registered[1])
                if relation:
                    edges.add(frozenset((relation['from'], relation['to'])))
            explicit = re.match(r'(?:Bi)?Rel(?:_\w+)?\(\s*(\w+)\s*,\s*(\w+)\s*,', text)
            if not explicit:
                explicit = re.match(r'^(\w+)\s+(?:[.-]+>|<[.-]+)\s+(\w+)\s*(?::|$)', text)
            if explicit:
                edges.add(frozenset((aliases.get(explicit[1]), aliases.get(explicit[2]))))
        bound = boundary.match(line)
        pkg = package.match(line)
        node = c4_node.match(line)
        if interface and not node:
            node = re.match(r'^\s*Person(?:_Ext)?\(\s*(\w+)\s*,\s*([^,)]+)', line)
        native = native_node.match(line)
        generated = generated_node.match(line)
        alias = label = None
        if bound or node:
            alias, label = (bound or node).groups()
        elif native:
            label, alias = native.groups()
        elif generated:
            alias = generated.group(1)
            label = '$N_' + alias
        if alias:
            shared = aliases.get(alias)
            if shared:
                declared_entities.add(shared)
                if (node and text.startswith('Container')) or (native and not is_c4(view)):
                    container_declarations.add(shared)
                if text.startswith('Component(') or (native and text.startswith('component ')):
                    component_declarations.add(shared)
                if (generated and view['kind'] == 'er' and entities and
                        entities.get(shared, {}).get('data_model', {}).get('kind') != 'table'):
                    errors.append(f'{alias}: D_{alias}() requires a registered data model')
            if shared and label.strip() != '$N_' + alias:
                errors.append(f'{alias}: use the registered name $N_{alias} on the declaration')
            if (bound or pkg) and shared == owner:
                found = True
            if node and not shared and '_Ext(' not in text:
                errors.append(f'{alias}: internal C4 element requires a shared entity ID')
            if entities and (node or native or generated) and shared and scopes and scopes[-1][1] and '_Ext(' not in text:
                enclosing = scopes[-1][1]
                if entities.get(shared, {}).get('parent') != enclosing:
                    errors.append(f'{alias}: model parent must match enclosing entity {enclosing}')
            if (bound or pkg) and '{' in line:
                scopes.append((depth, shared))
        # Ignore braces inside quoted labels. Only grouping braces affect the scope.
        braces = re.sub(r'"[^"]*"', '', line)
        depth += braces.count('{') - braces.count('}')
        while scopes and depth <= scopes[-1][0]:
            scopes.pop()
    if entities:
        from .view_directory import allowed_names
        from .view_scope import external_containers
        try:
            expected = set(allowed_names(view, entities))
            if interface:
                expected.update(view['entity_refs'])
                consumers = {row['consumer'] for row in interface}
                if owner not in container_declarations:
                    errors.append(f'{owner}: draw the interface dependency as a container')
                for consumer in sorted(consumers):
                    if consumer not in component_declarations:
                        errors.append(f'{consumer}: draw the consuming component')
                    if frozenset((consumer, owner)) not in edges:
                        errors.append(f'{consumer}: draw its interaction with dependency {owner}')
            if view['kind'] == 'er':
                expected.update(ref for ref in view.get('entity_refs', [])
                                if entities.get(ref, {}).get('kind') in {'table', 'record'})
            missing = (expected - declared_entities) | (set(external_containers(view, entities)) - container_declarations)
            if missing:
                errors.append(f"{view['id']}: structural entries require depicted nodes: {sorted(missing)}")
        except ValueError as exc:
            errors.append(str(exc))
    if owner and not interface and is_c4(view) and view['kind'] in {'container','component'} and not found:
        errors.append(f"{view['id']}: draw the expanded parent entity {owner} as a named boundary")
    return errors
