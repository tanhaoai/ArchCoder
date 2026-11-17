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


def check_source_mapping(source, view):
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
    return errors
