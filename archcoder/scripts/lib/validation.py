from __future__ import annotations

import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path

from jsonschema import Draft202012Validator

from .common import KINDS, SKILL, TYPED, STRATEGY_BY_KIND, digest, inside, read_yaml
from .registry import check_source_mapping
from .evidence import locate
from .authoring import load_manifest, load_layout, title, topic, TYPE_NAMES, LAYOUT_LINE


def schema_errors(value, name):
    schema = json.loads((SKILL / f"assets/schemas/{name}.schema.json").read_text())
    return [f"{name}:{'/'.join(map(str, e.absolute_path))}: {e.message}" for e in Draft202012Validator(schema).iter_errors(value)]


def unique(records, label, errors):
    ids = [r["id"] for r in records]
    if len(ids) != len(set(ids)):
        errors.append(f"Duplicate {label} IDs")
    return {r["id"]: r for r in records}


def check_refs(record, tables, errors, context):
    for key, table in tables.items():
        for ref in record.get(key, []):
            if ref not in table:
                errors.append(f"{context}: unknown {key} {ref}")


def validate_bundle(root, *, verify_evidence=True):
    root = Path(root).resolve()
    model = read_yaml(inside(root, "model/architecture.yaml"))
    manifest = load_manifest(root)
    from .view_scope import bind_nested_name, scope_errors, STRUCTURAL_OWNERS
    names = {e["id"]: e for e in model["entities"] if "id" in e and "name" in e}
    for v in manifest["views"]:
        if v.get("kind") in STRUCTURAL_OWNERS:
            bind_nested_name(v,names)
        if v.get("kind") in TYPE_NAMES and (v.get("description_name") or isinstance(v.get("title"), str)):
            v["description_name"] = topic(model,v)
            v["title"] = title(model,v)
    errors = schema_errors(model, "architecture") + schema_errors(manifest, "manifest")
    if errors:
        return model, manifest, errors
    from .data_model import check as check_data_model
    errors.extend(check_data_model(model))
    from .source_facts import check as check_source_facts, check_projection_source
    errors.extend(check_source_facts(root, model, verify_source=verify_evidence))
    tables = {}
    for name in ("sources", "entities", "relations", "evidence", "requirements", "decisions", "assumptions"):
        tables[name] = unique(model.get(name, []), name, errors)
    entities = tables["entities"]
    references = {f"{key[:-1] if key != 'entities' else 'entity'}_refs": value for key, value in tables.items() if key not in {"sources"}}
    references.update(evidence_refs=tables["evidence"], requirement_refs=tables["requirements"], decision_refs=tables["decisions"], assumption_refs=tables["assumptions"], relation_refs=tables["relations"])
    for req in model.get("requirements", []):
        check_refs(req, references, errors, req["id"])
        ids=[c["id"] for c in req.get("acceptance",[])]
        if len(ids)!=len(set(ids)):errors.append(req["id"]+": duplicate acceptance criterion IDs")
    for e in model["entities"]:
        check_refs(e, references, errors, e["id"])
        for key in ("parent", "instance_of"):
            if key in e and e[key] not in entities:
                errors.append(f"{e['id']}: unknown {key}")
        cursor, seen = e, set()
        while cursor.get("parent") in entities:
            if cursor["id"] in seen:
                errors.append(f"Ownership cycle at {e['id']}")
                break
            seen.add(cursor["id"])
            cursor = entities[cursor["parent"]]
        if model["mode"] == "as-is" and e["evidence_status"] == "proposed":
            errors.append(f"{e['id']}: proposed entity in as-is model")
        if model["mode"] == "as-is" and e["evidence_status"] in {"confirmed", "inferred"} and not e.get("evidence_refs"):
            errors.append(f"{e['id']}: current fact needs evidence")
        if model["mode"] == "to-be" and not any(e.get(k) for k in ("requirement_refs", "decision_refs", "assumption_refs")):
            errors.append(f"{e['id']}: target element needs a requirement, decision or assumption")
    for r in model["relations"]:
        if r["from"] not in entities or r["to"] not in entities:
            errors.append(f"{r['id']}: unknown relation endpoint")
        check_refs(r, references, errors, r["id"])
        if model["mode"] == "as-is" and not r.get("evidence_refs"):
            errors.append(f"{r['id']}: current relation needs evidence")
    for ev in model.get("evidence", []):
        if ev["source"] not in tables["sources"]:
            errors.append(f"{ev['id']}: unknown source")
            continue
        if not ev.get("symbol") and not ev.get("line"):
            errors.append(f"{ev['id']}: evidence requires a symbol or line locator")
        if verify_evidence:
            try:
                source_root = Path(tables["sources"][ev["source"]]["root"])
                if not source_root.is_absolute():
                    source_root = inside(root, "model/architecture.yaml").parent.parent / source_root
                path = inside(source_root, ev["path"])
                if digest(path) != ev["sha256"]:
                    errors.append(f"{ev['id']}: evidence content changed; re-analyze")
                else:locate(path, ev)
            except (OSError, ValueError, LookupError, SyntaxError) as exc:
                errors.append(f"{ev['id']}: {exc}")
    unique(manifest["views"], "view", errors)
    vt={v['id']:v for v in manifest['views']}
    home=vt.get(manifest['home'])
    if not home or home['kind'] not in {'context','landscape'}:
        errors.append('Homepage must be a C4 context or landscape view')
    if manifest['entry_entity'] not in entities:
        errors.append('Unknown entry entity')
    elif home and manifest['entry_entity'] not in home['entity_refs']:
        errors.append('Homepage must contain entry entity')
    for v in manifest['views']:
        errors.extend(scope_errors(v,entities,vt))
        seen={v['id']}; parent=v.get('parent_view')
        while parent:
            if parent not in vt or parent in seen:
                errors.append(v['id']+': invalid or cyclic parent_view');break
            seen.add(parent);parent=vt[parent].get('parent_view')
    for e in model['entities']:
        if e.get('state_scope')=='process-local' and e.get('cross_process_claim'):
            errors.append(e['id']+': process-local state cannot provide cross-process sharing')

    for kind,plan in manifest['view_plan'].items():
        actual={v['id'] for v in manifest['views'] if v['kind']==kind}
        if set(plan['views'])!=actual or len(plan['questions'])!=len(plan['views']):
            errors.append(f'{kind}: view plan must map every selected view to one distinct question')
        if len(plan['views'])>1 and not plan['split_axes']:
            errors.append(f'{kind}: multiple views need an explicit decomposition axis')
    for view in manifest["views"]:
        focus = view.get('focus_entity')
        if focus:
            expected = STRUCTURAL_OWNERS.get(view['kind'], set())
            if focus not in entities or focus not in view['entity_refs'] or entities[focus]['kind'] not in expected:
                errors.append(f"{view['id']}: focus_entity must identify the entity expanded by this view")
        for field in ('view_plan','coverage'):
            if view['kind'] not in manifest[field]:
                errors.append(f"{view['id']}: selected kind needs {field}")
        check_refs(view, references, errors, view["id"])
        for operation in view.get('dependency_interfaces', []):
            context = f"{view['id']}/{operation['consumer']}"
            check_refs(operation, references, errors, context)
            sources = (tables['evidence'].get(ref, {}).get('source') for ref in operation['evidence_refs'])
            if not any(tables['sources'].get(src, {}).get('kind') in {'files', 'repository'} for src in sources):
                errors.append(context + ': dependency operation needs inspected implementation source evidence')
        if view.get("notation", "").startswith("C4") and view["kind"] not in {"context", "landscape", "container", "component", "deployment"}:
            errors.append(f"{view['id']}: C4 notation is only supported for context/landscape/container/component/deployment")
        if view["mode"] != model["mode"]:
            errors.append(f"{view['id']}: mode differs from model")
        if view['visual_strategy']!=STRATEGY_BY_KIND[view['kind']]:
            errors.append(f"{view['id']}: visual strategy conflicts with diagram semantics")
        mapped = set(view["alias_map"].values())
        if mapped != set(view["entity_refs"]):
            errors.append(f"{view['id']}: alias_map must cover exactly entity_refs")
        if model["mode"] == "as-is" and not view["evidence_refs"]:
            errors.append(f"{view['id']}: view needs evidence_refs")
        if model["mode"] == "to-be" and not view["requirement_refs"]:
            errors.append(f"{view['id']}: view needs requirement_refs")
        for ref in view["relation_refs"]:
            r = tables["relations"].get(ref)
            if r and not {r["from"], r["to"]} <= mapped:
                errors.append(f"{view['id']}: shared relation endpoints absent")
        try:
            load_layout(root, view)
            path = inside(root, view["source"])
            source = path.read_text(encoding="utf-8")
            if view["kind"] in TYPED:
                typed = read_yaml(path)
                if view.get("layout_source") and "layout" in typed:
                    errors.append(view["id"]+": move layout into layout.yaml")
                errors.extend(check_typed(typed, view, model))
            else:
                if view.get("layout_source") and (LAYOUT_LINE.search(source) or re.search(r"^\s*(?:skinparam|title|!theme|LAYOUT_|.*\[hidden\])",source,re.M)):
                    errors.append(view["id"]+": presentation/layout directives belong in sidecar or templates")
                errors.extend(f"{view['id']}: {e}" for e in check_source_mapping(source, view, entities, tables['relations']))
                errors.extend(f"{view['id']}: {e}" for e in check_projection_source(source, view, model))
                errors.extend(f"{view['id']}: {e}" for e in safe_puml(source))
        except (OSError, ValueError) as exc:
            errors.append(f"{view['id']}: {exc}")
    # Balance the named boundary flows of explicitly linked DFD decompositions.
    view_table={v['id']:v for v in manifest['views']}
    for view in manifest['views']:
        if view['kind']!='data-flow':continue
        child=read_yaml(inside(root,view['source']))
        if 'decomposition_of' not in child:continue
        parent_view=view_table.get(child['decomposition_of'])
        if not parent_view or parent_view['kind']!='data-flow' or 'parent_process' not in child:
            errors.append(f"{view['id']}: decomposition needs a parent DFD and parent_process")
            continue
        parent=read_yaml(inside(root,parent_view['source']));subject=child['parent_process']
        if not any(n['id']==subject and n['type']=='process' for n in parent['nodes']):
            errors.append(f"{view['id']}: parent_process is not a parent process")
        expected_in={f['data'] for f in parent['flows'] if f['to']==subject}
        expected_out={f['data'] for f in parent['flows'] if f['from']==subject}
        external={n['id'] for n in child['nodes'] if n['type']=='external'}
        actual_in={f['data'] for f in child['flows'] if f['from'] in external}
        actual_out={f['data'] for f in child['flows'] if f['to'] in external}
        if expected_in!=set(child.get('boundary_inputs',[])) or expected_out!=set(child.get('boundary_outputs',[])) or expected_in!=actual_in or expected_out!=actual_out:
            errors.append(f"{view['id']}: unbalanced DFD decomposition boundary I/O")
    for kind in KINDS:
        if manifest["coverage"].get(kind,{}).get("status") in {"generated", "assumption-based"} and not any(v["kind"] == kind for v in manifest["views"]):
            errors.append(f"{kind}: claimed generated without a view")
    from .references import validate_elements
    errors.extend(validate_elements(root, model, manifest))
    if not errors:
        from .view_directory import DecompositionError, manifest_directory
        try:
            try:
                manifest_directory(model, manifest)
            except DecompositionError as exc:
                if not exc.missing_implementations or model['mode'] != 'as-is':
                    raise
                # A graph built from the source inventory can be the implementation
                # of a component with no separately authored class diagram.
                from . import langgraph_view
                if (root / 'archcoder-context.json').is_file():
                    enriched = langgraph_view.resolved(root, model, manifest)
                else:
                    enriched, _ = langgraph_view.source_manifest(root, model, manifest)
                manifest_directory(model, enriched)
        except ValueError as exc:
            errors.append(str(exc))
    return model, manifest, errors


def safe_puml(source):
    errors = []
    # Intentional restricted dialect: generated trusted includes are injected later.
    if re.search(r"(?m)^\s*!|%[A-Za-z_]|\[\[|<img\b|<image\b|https?://|file:/", source, re.I):
        errors.append("Unsafe/preprocessor/include/resource construct; authored sources cannot access resources")
    if re.search(r"@(?:start|end)(?!uml\b)\w+", source, re.I):
        errors.append("Only PlantUML documents are supported")
    return errors


def check_typed(data, view, model):
    errors = schema_errors(data, view["kind"])
    if errors:
        return errors
    if data["kind"] != view["kind"]:
        errors.append("Typed view kind does not match manifest")
    nodes = unique(data["nodes"], "node", errors)
    flows = unique(data["flows"], "flow", errors)
    if {n["entity"] for n in nodes.values()} != set(view["entity_refs"]):
        errors.append("Typed nodes must match manifest entity_refs")
    for n in nodes.values():
        if view["alias_map"].get(n["id"]) != n["entity"]:
            errors.append(f"Typed alias {n['id']} does not match manifest")
    relations = {r["id"]: r for r in model["relations"]}
    for f in flows.values():
        if f["from"] not in nodes or f["to"] not in nodes:
            errors.append(f"{f['id']}: unknown endpoint")
            continue
        a, b = nodes[f["from"]], nodes[f["to"]]
        if "relation" in f:
            r = relations.get(f["relation"])
            if not r or r["from"] != a["entity"] or r["to"] != b["entity"] or r["label"] != f["data"]:
                errors.append(f"{f['id']}: flow differs from shared relation")
        if view["kind"] == "data-flow" and "process" not in {a["type"], b["type"]}:
            errors.append(f"{f['id']}: DFD flow must involve a process")
    if view["kind"] == "data-flow":
        for n in nodes.values():
            if n["type"] != "process":
                continue
            if not any(f["to"] == n["id"] for f in flows.values()) or not any(f["from"] == n["id"] for f in flows.values()):
                errors.append(f"{n['id']}: process must have input and output")
    return errors


def check_svg(svg):
    errors = []
    try:
        root = ET.fromstring(svg)
    except ET.ParseError as exc:
        return [f"Invalid SVG XML: {exc}"]
    seen = set()
    for element in root.iter():
        tag = element.tag.split("}")[-1]
        if tag.lower() in {"script", "foreignobject", "image", "use", "iframe", "animate", "set"}:
            errors.append(f"Unsafe SVG element: {tag}")
        if tag.lower()=='style' and (re.search(r'@import',element.text or '',re.I) or any(not u.strip(' \t\r\n\"\'').startswith('#') for u in re.findall(r'url\(([^)]+)\)',element.text or '',re.I))):
            errors.append('External SVG stylesheet resource')
        for key, value in element.attrib.items():
            attr = key.split("}")[-1]
            if attr.lower().startswith("on") or (attr in {"href", "src"} and not value.startswith("#")):
                errors.append("External or executable SVG attribute")
            if any(not u.strip(' \t\r\n\"\'').startswith('#') for u in re.findall(r'url\(([^)]+)\)',value,re.I)):
                errors.append("External SVG resource")
        eid = element.get("id")
        if eid:
            if eid in seen:
                errors.append(f"Duplicate SVG ID: {eid}")
            seen.add(eid)
    if not root.get("viewBox"):
        errors.append("Missing SVG viewBox")
    if root.get("role") != "img" or not root.get("aria-labelledby"):
        errors.append("Missing accessible SVG metadata")
    return errors
