import ast
import sys
import tempfile
import unittest
from pathlib import Path
from xml.etree import ElementTree

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts'))
from lib import analysis, langgraph_view
from lib.styles import load_tokens


def extract(source):
    visitor = langgraph_view.BuilderVisitor()
    visitor.visit(ast.parse(source))
    return visitor.graphs


class LangGraphViewTests(unittest.TestCase):
    def test_aliases_fluent_builders_dynamic_routes_and_join(self):
        graph, = extract('''
from langgraph.graph import StateGraph as G, START as S, END
def build(order):
    graph = G(State).add_node(worker).add_edge(S, "worker")
    for task in order:
        graph.add_node(task.name, task.run).add_edge(task.name, "worker")
    graph.add_conditional_edges("worker", select, [task.name for task in order] + [END])
    graph.add_edge(["left", "right"], END)
    return graph.compile()
''')
        self.assertEqual(graph['name'], 'build')
        self.assertEqual(list(graph['nodes']), ['worker', '⟨task.name⟩'])
        self.assertEqual(graph['nodes']['worker']['line'], 4)
        routes = [(e['source'], e['target']) for e in graph['edges']]
        self.assertEqual(routes[:4], [('START', 'worker'), ('⟨task.name⟩', 'worker'),
                                      ('worker', '⟨task.name⟩'), ('worker', 'END')])
        self.assertEqual(routes[-1], ('⟪汇合 L8⟫', 'END'))
        graph['view_id'] = 'test'
        svg = ElementTree.fromstring(langgraph_view.diagram(graph, load_tokens(Path('.'))))
        self.assertTrue(svg.tag.endswith('svg'))

    def test_builders_are_separate_and_unrelated_names_are_ignored(self):
        graphs = extract('''
import langgraph.graph as lg
g = lg.StateGraph(State)
g.add_conditional_edges(lg.START, route, {"ok": "work", "stop": lg.END})
g = Other()
g.add_node("wrong", wrong)
def second():
    from langgraph.graph.state import StateGraph as SG
    return SG(State).set_entry_point("another").compile()
def unrelated(lg):
    g = lg.StateGraph(State)
from example import StateGraph
unrelated_graph = StateGraph(State)
''')
        self.assertEqual([g['name'] for g in graphs], ['g', 'second'])
        self.assertEqual([(e['target'], e['label']) for e in graphs[0]['edges']],
                         [('work', "route · 'ok'"), ('END', "route · 'stop'")])
        self.assertFalse(graphs[0]['nodes'])
        self.assertEqual(graphs[1]['edges'][0]['target'], 'another')

    def test_inventory_hashes_parse_errors_and_no_execution(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / 'builder.py'
            source.write_text("raise AssertionError()\nfrom langgraph.graph import StateGraph\ng=StateGraph(State)")
            (root / 'invalid.py').write_text('from langgraph.graph import !')
            model = {'sources': [{'id': 'src', 'kind': 'files', 'root': '.'}]}
            inventory = analysis.inventory(root, model)
            report = langgraph_view.capture(root, model, inventory)
            graph, = report['graphs']
            self.assertEqual(graph['file'], 'src:builder.py')
            self.assertIn('src:invalid.py', report['diagnostics'][0])
            source.write_text('')
            with self.assertRaisesRegex(ValueError, 'Source changed'):
                langgraph_view.capture(root, model, inventory)

    def test_overlapping_source_roots_share_one_graph(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root/'lib').mkdir()
            (root/'lib/g.py').write_text('from langgraph.graph import StateGraph\ng=StateGraph(State)')
            sources = [dict(id='project',kind='files',root='.'),dict(id='lib',kind='files',root='lib')]
            for order in (sources,sources[::-1]):
                model = dict(sources=order)
                graph, = langgraph_view.capture(root,model,analysis.inventory(root,model))['graphs']
                self.assertEqual(graph['file'],'lib:g.py')
                self.assertEqual(graph['source_aliases'],['lib:g.py','project:lib/g.py'])

    def test_parent_scope_and_author_binding(self):
        graph, = extract("from langgraph.graph import StateGraph\ndef build():\n g=StateGraph(State)")
        graph['file'] = 'src:g.py'
        model = dict(project='测试', mode='as-is', entities=[dict(id='owner',kind='component',
                     name='执行器',evidence_refs=['src1'])], evidence=[dict(source='src',path='g.py',
                     symbol='build',id='src1')])
        model['entities'][0]['parent'] = 'api'
        home = dict(id='home',kind='context',entity_refs=[])
        parts = dict(id='parts',kind='component',entity_refs=['owner'],parent_entity='api')
        manifest = dict(home='home',views=[home,parts])
        (v,_), = langgraph_view.project_views(model,manifest,[graph])
        self.assertEqual((v['parent_view'],v['parent_entity'],v['description_name']),('parts','owner','执行器'))
        parts['langgraph_builders'] = ['src:g.py#build']
        (forced,_), = langgraph_view.project_views(model,manifest,[graph])
        self.assertEqual(forced['id'],v['id'])
        model['entities'][0]['parent'] = 'another_app'
        with self.assertRaisesRegex(ValueError,'evidenced direct child'):
            langgraph_view.project_views(model,manifest,[graph])
        del parts['langgraph_builders']
        (unbound,_), = langgraph_view.project_views(model,manifest,[graph])
        self.assertNotIn('parent_entity',unbound)
        self.assertEqual(unbound['parent_view'],'home')

    def test_logo_uses_project_initial_on_every_template(self):
        from html.parser import HTMLParser
        from urllib.parse import unquote
        from jinja2 import Environment, FileSystemLoader
        from lib.common import SKILL
        folder = SKILL / 'assets/templates/html'
        env = Environment(loader=FileSystemLoader(folder), autoescape=True)
        class Links(HTMLParser):
            def handle_starttag(self, tag, attrs):
                props = dict(attrs)
                if props.get('rel')=='icon' or props.get('class')=='project-mark':
                    uri = props.get('href') or props.get('src')
                    self.initials.append(ElementTree.fromstring(unquote(uri.split(',',1)[1]))[1].text)
        for name in ['KnowRelay',' 知与','&研究','<test>']:
            parser = Links()
            parser.initials = []
            macros = env.get_template('project-mark.html.j2').module
            parser.feed(str(macros.favicon(name)) + str(macros.mark(name)))
            self.assertEqual(parser.initials, [name.strip()[0]] * 2)
        for template in ('interactive','code','diagram','retired'):
            content = (folder / (template + '.html.j2')).read_text()
            self.assertIn('favicon(',content)
            self.assertIn('mark(',content)
