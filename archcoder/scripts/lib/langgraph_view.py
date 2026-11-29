"""Static extraction of Python LangGraph builders for the As-Is reader."""
from __future__ import annotations

import ast
import re
from xml.etree import ElementTree as ET
import hashlib
import json
from pathlib import Path
import subprocess

from .common import inside


def argument(call, index, *keywords):
    for keyword in call.keywords:
        if keyword.arg in keywords:
            return keyword.value
    return call.args[index] if len(call.args) > index else None


def expression(node):
    return ast.unparse(node) if node is not None else '?'


class BuilderVisitor(ast.NodeVisitor):
    def __init__(self):
        self.imports = {}
        self.builders = {}
        self.calls = {}
        self.scope = []
        self.graphs = []

    def symbol(self, node):
        if isinstance(node, ast.Name):
            return self.imports.get(node.id)
        if isinstance(node, ast.Attribute):
            return f'{self.symbol(node.value)}.{node.attr}'
        return None

    def visit_ImportFrom(self, node):
        for alias in node.names:
            name = alias.asname or alias.name
            self.builders.pop(name, None)
            self.imports[name] = f'{node.module}.{alias.name}' if not node.level else None

    def visit_Import(self, node):
        for alias in node.names:
            name = alias.asname or alias.name.split('.')[0]
            self.builders.pop(name, None)
            self.imports[name] = alias.name if alias.asname else name

    def visit_FunctionDef(self, node):
        self.imports.pop(node.name, None)
        self.builders.pop(node.name, None)
        outer = self.imports, self.builders
        self.imports, self.builders = self.imports.copy(), {}
        for arg in ast.walk(node.args) if hasattr(node, 'args') else ():
            if isinstance(arg, ast.arg):
                self.imports.pop(arg.arg, None)
        self.scope.append(node.name)
        for statement in node.body:
            self.visit(statement)
        self.scope.pop()
        self.imports, self.builders = outer

    visit_AsyncFunctionDef = visit_FunctionDef
    visit_ClassDef = visit_FunctionDef

    def assignment(self, targets, value):
        if value is None:
            return
        self.visit(value)
        graph = self.calls.get(value)
        if graph is None and isinstance(value, (ast.Name, ast.Attribute)):
            graph = self.builders.get(expression(value))
        for target in targets:
            if not isinstance(target, (ast.Name, ast.Attribute)):
                continue
            name = expression(target)
            self.builders.pop(name, None)
            self.imports.pop(name, None)
            if graph is not None:
                self.builders[name] = graph
                if not graph['builder']:
                    graph['builder'] = name
                    if not self.scope:
                        graph['name'] = name

    def visit_Assign(self, node):
        self.assignment(node.targets, node.value)

    def visit_AnnAssign(self, node):
        self.assignment([node.target], node.value)

    def endpoint(self, node):
        symbol = self.symbol(node)
        if symbol in ('langgraph.graph.START', 'langgraph.constants.START'):
            return 'START'
        if symbol in ('langgraph.graph.END', 'langgraph.constants.END'):
            return 'END'
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            return node.value
        return '⟨' + expression(node) + '⟩'

    def targets(self, node):
        if isinstance(node, ast.Dict):
            return [(expression(k), self.endpoint(v)) if k is not None else ('运行时映射', '⟨**' + expression(v) + '⟩')
                    for k, v in zip(node.keys, node.values)]
        if isinstance(node, (ast.List, ast.Tuple, ast.Set)):
            return [('', self.endpoint(v)) for v in node.elts]
        if isinstance(node, ast.ListComp):
            return [('动态 · ' + expression(node), self.endpoint(node.elt))]
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
            return self.targets(node.left) + self.targets(node.right)
        return [('运行时决定', '⟨' + (expression(node) if node else '路由返回值') + '⟩')]

    def visit_Call(self, call):
        self.generic_visit(call)
        if self.symbol(call.func) in ('langgraph.graph.StateGraph', 'langgraph.graph.state.StateGraph'):
            graph = dict(name='.'.join(self.scope) or 'StateGraph', builder='', line=call.lineno,
                         state=expression(argument(call, 0, 'state_schema')), nodes={}, edges=[], notes=[])
            self.graphs.append(graph)
            self.calls[call] = graph
            return
        if not isinstance(call.func, ast.Attribute):
            return
        receiver = call.func.value
        graph = self.calls.get(receiver) if isinstance(receiver, ast.Call) else self.builders.get(expression(receiver))
        if graph is None:
            return
        method = call.func.attr
        if method in ('add_node', 'add_edge', 'add_conditional_edges', 'set_conditional_entry_point',
                      'set_entry_point', 'set_finish_point'):
            self.calls[call] = graph
        line = call.lineno

        def edge(source, target, label='', kind='edge'):
            graph['edges'].append(dict(source=source, target=target, label=label, kind=kind, line=line))

        if method == 'add_node':
            node = argument(call, 0, 'node')
            action = argument(call, 1, 'action')
            if action is None and isinstance(node, (ast.Name, ast.Attribute)):
                name = expression(node).split('.')[-1]
            else:
                name = self.endpoint(node)
            graph['nodes'][name] = {'line': line, 'action': expression(action if action is not None else node)}
        elif method == 'add_edge':
            start = argument(call, 0, 'start_key')
            end = self.endpoint(argument(call, 1, 'end_key'))
            if isinstance(start, (ast.List, ast.Tuple)):
                join = f'⟪汇合 L{line}⟫'
                for item in start.elts:
                    edge(self.endpoint(item), join)
                edge(join, end, '全部完成')
            else:
                edge(self.endpoint(start), end)
        elif method in ('add_conditional_edges', 'set_conditional_entry_point'):
            entry = method == 'set_conditional_entry_point'
            start = 'START' if entry else self.endpoint(argument(call, 0, 'source'))
            router = expression(argument(call, 0 if entry else 1, 'path'))
            paths = argument(call, 1 if entry else 2, 'path_map')
            for condition, target in self.targets(paths):
                edge(start, target, ' · '.join(filter(None, (router, condition))), 'conditional')
        elif method == 'set_entry_point':
            edge('START', self.endpoint(argument(call, 0, 'key')))
        elif method == 'set_finish_point':
            edge(self.endpoint(argument(call, 0, 'key')), 'END')
        elif method != 'compile':
            graph['notes'].append(f'L{line} · {method} · 请核对源码')


def capture(author, model, inventory):
    result = {'graphs': [], 'diagnostics': []}
    locations = {}
    evidence_paths = {f"{ev['source']}:{ev['path']}" for ev in model.get('evidence', [])}
    for source in model['sources']:
        root = (Path(author) / source['root']).resolve()
        files = inventory['sources'][source['id']]['files']
        for name, entry in sorted(files.items()):
            if name.endswith('.py') and entry['kind'] == 'file':
                path = inside(root, name)
                ref = f"{source['id']}:{name}"
                locations.setdefault(path, []).append((ref, len(root.parts), entry['sha256']))
    for path, aliases in sorted(locations.items()):
        data = path.read_bytes()
        checksum = hashlib.sha256(data).hexdigest()
        if any(saved != checksum for _, _, saved in aliases):
            raise ValueError(f'Source changed during LangGraph analysis: {path.name}')
        if b'langgraph' not in data:
            continue
        aliases.sort(key=lambda a: (a[0] not in evidence_paths, -a[1], a[0]))
        ref = aliases[0][0]
        try:
            tree = ast.parse(data, filename=ref)
        except (SyntaxError, ValueError) as exc:
            result['diagnostics'].append(f'{ref} · {exc}')
            continue
        visitor = BuilderVisitor()
        visitor.visit(tree)
        for graph in visitor.graphs:
            result['graphs'].append(dict(graph, file=ref, source_aliases=[a[0] for a in aliases],
                                         sha256=checksum))
    return result


def diagram(graph, tokens):
    names = dict.fromkeys(graph['nodes'])
    for edge in graph['edges']:
        names.update(dict.fromkeys((edge['source'], edge['target'])))
    ids = {name: f'n{i}' for i, name in enumerate(names)}
    def quote(value):
        return json.dumps(value, ensure_ascii=False)

    font = quote(tokens['font'])
    lines = ['digraph G {', 'graph [bgcolor="transparent",rankdir=TB,pad=0.25,nodesep=0.55,ranksep=0.7];',
             f'node [shape=box,style="rounded,filled",fontname={font},fontsize=16,margin="0.20,0.13",'
             f'fillcolor="{tokens["surface"]}",color="{tokens["border"]}",fontcolor="{tokens["text"]}"];',
             f'edge [fontname={font},fontsize=12,color="{tokens["edge"]}",fontcolor="{tokens["muted_text"]}"];']
    for name, ident in ids.items():
        shape = 'oval' if name in ('START', 'END') else 'box'
        fill = tokens['focus_surface'] if shape == 'oval' else tokens['surface']
        lines.append(f'{ident} [id="{node_id(name)}",label={quote(name)},shape={shape},fillcolor="{fill}"];')
    for edge in graph['edges']:
        style = 'dashed' if edge['kind'] == 'conditional' else 'solid'
        lines.append(f"{ids[edge['source']]} -> {ids[edge['target']]} [style={style},label={quote(edge['label'])}];")
    lines.append('}')
    proc = subprocess.run(['dot', '-Tsvg'], input='\n'.join(lines).encode(), capture_output=True, timeout=30)
    if proc.returncode:
        raise ValueError('LangGraph rendering failed: ' + proc.stderr.decode(errors='replace')[:500])
    svg = ET.fromstring(proc.stdout)
    ns = 'http://www.w3.org/2000/svg'
    ET.register_namespace('', ns)
    registered = {node_id(n) for n in graph['nodes']}
    for element in svg.iter(f'{{{ns}}}g'):
        ident = element.attrib.pop('id', '')
        if element.get('class') == 'node' and ident in registered:
            element.set('data-ref-key', f'local:{graph["view_id"]}:{ident}')
            element.set('tabindex', '0')
            element.set('role', 'button')
    return ET.tostring(svg, encoding='unicode')


def node_id(name):
    return 'node_' + hashlib.sha256(name.encode()).hexdigest()[:12]


def project_views(model, manifest, graphs):
    """Assign each builder to one owning view using symbol evidence or an authored binding."""
    from .authoring import title
    from .view_directory import allowed_names
    catalog = {e['id']: e for e in model['entities']}
    scopes = [(v, allowed_names(v, catalog)) for v in manifest['views'] if v['kind'] in {'component', 'class'}]
    assigned = []
    used = {v['id'] for v in manifest['views']}
    for graph in graphs:
        symbol = graph['name'].split('.')[-1]
        key = f"{graph['file']}#{graph['name']}"
        paths = {graph['file'], *graph.get('source_aliases', [])}
        builder_keys = {f"{path}#{graph['name']}" for path in paths}
        identity = key + ':' + graph['builder']
        stem = re.sub('[^a-z0-9_]', '_', symbol.lower())[:45]
        vid = 'langgraph_' + stem + '_' + hashlib.sha256(identity.encode()).hexdigest()[:10]
        # Repeated constructor statements in the same scope keep separate addresses.
        base_id = vid
        seq = 1
        while vid in used:
            seq += 1
            vid = f'{base_id}_{seq}'
        used.add(vid)
        refs = [ev['id'] for ev in model.get('evidence', [])
                if ev['source'] + ':' + ev['path'] in paths
                and (ev.get('symbol') in (symbol, graph['name'])
                     or ev.get('line', 0) <= graph['line'] <= ev.get('end_line', -1))]
        owners = {e['id']: e for e in model['entities'] if set(refs).intersection(e.get('evidence_refs', []))}
        forced = [v for v in manifest['views'] if builder_keys.intersection(v.get('langgraph_builders', []))]
        if len(forced) > 1:
            raise ValueError('Multiple parent views bind ' + key)
        candidates = []
        for v, names in scopes:
            if forced and v != forced[0]:
                continue
            for ref in names.keys() & owners.keys():
                exact = names[ref] == symbol
                direct = len(set(v.get('evidence_refs', [])).intersection(refs))
                candidates.append(((exact, v['kind'] == 'class', direct), v['id'], ref))
        best = max((rank for rank, _, _ in candidates), default=None)
        matches = [(pid, ref) for rank, pid, ref in candidates if rank == best]
        if forced and len(matches) != 1:
            raise ValueError(f'{key}: binding needs exactly one evidenced direct child in {forced[0]["id"]}')
        parent_id, focus = matches[0] if len(matches) == 1 else (manifest['home'], None)
        entities = [focus] if focus else []
        label = owners[focus]['name'] if focus else graph['name']
        view = dict(id=vid, kind='langgraph', mode='as-is', parent_view=parent_id, focus_entity=focus,
                    description_name=label, description=f"{graph['name']} · {graph['file']}",
                    scope=graph['name'], source=f'generated/langgraph/{vid}.json', notation='LangGraph',
                    visual_strategy='strict-semantic', entity_refs=entities, evidence_refs=refs, relation_refs=[],
                    requirement_refs=[], elements=[], alias_map={})
        view['navigation_level'] = 'langgraph'
        if focus:
            view['parent_entity'] = focus
        for name, node in graph['nodes'].items():
            view['elements'].append(dict(id=node_id(name), kind='activity', label=name,
                evidence_refs=refs, requirement_refs=[], semantic=dict(handler=node['action'], file=graph['file'], line=node['line'])))
        view['title'] = title(model, view)
        assigned.append((view, dict(graph, view_id=vid)))
    return assigned


def resolved(root, model, manifest, *, write_sources=False):
    """Enrich the authored plan with the derived views registered in this snapshot."""
    from .common import write_json, output
    path = inside(root, 'archcoder-context.json')
    if model.get('mode') != 'as-is' or not path.exists():
        return manifest
    base = json.loads(path.read_text())['current']
    pairs = project_views(model, manifest, base.get('langgraphs', {}).get('graphs', []))
    views = []
    for view, graph in pairs:
        if view['id'] not in base.get('views', {}):
            continue
        if write_sources:
            write_json(output(root, view['source']), graph)
        views.append(view)
    if not views:
        return manifest
    plan = {**manifest['view_plan'], 'langgraph': {'views': [v['id'] for v in views],
            'questions': ['图如何在节点间执行与路由？'], 'split_axes': ['responsibility'],
            'rationale': '按源码构建器与其所属架构范围展开。'}}
    return {**manifest, 'views': manifest['views'] + views, 'view_plan': plan}


def render(root, model, view, tokens):
    return diagram(json.loads(inside(root, view['source']).read_text()), tokens)


def source_manifest(author, model, manifest, inventory=None):
    from . import analysis
    if model['mode'] != 'as-is':
        return manifest, {}
    report = capture(author, model, inventory if inventory is not None else analysis.inventory(author, model))
    pairs = project_views(model, manifest, report['graphs'])
    return {**manifest, 'views': manifest['views'] + [v for v, _ in pairs]}, report
