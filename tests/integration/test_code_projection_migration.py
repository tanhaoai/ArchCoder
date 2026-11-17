"""Migration preserves source truth and every existing local review address."""
import copy
from pathlib import Path
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET

SKILL = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(SKILL/'scripts'), str(SKILL/'tests')]
from make_fixtures import make
from lib import source_facts as sf, python_facts, treesitter_facts
from lib.common import read_yaml, write_yaml
from lib.validation import validate_bundle, schema_errors
from lib.registry import compile_registry
from lib.references import catalog
from lib.authoring import hashes


SOURCE = '''from abc import ABC, abstractmethod
from typing import Protocol, TypedDict, NamedTuple
VERSION: str = "v1"
def run(value: int = 1) -> str:
    def nested(flag: bool):
        return flag
    return str(value)
class Worker:
    state: str
    def work(self, query: str) -> str:
        return query
    def reset(self):
        pass
class Abstract(ABC):
    @abstractmethod
    def execute(self): ...
class Contract(Protocol):
    def execute(self): ...
class Record(TypedDict):
    name: str
class Pair(NamedTuple):
    key: str
'''


class CodeProjectionMigration(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = make(Path(self.temp.name)/'bundle')
        (self.root/'worker.py').write_text(SOURCE)
        sf.refresh(self.root, source='source_main', paths=['worker.py'])

    def fact(self, symbol, kind=None):
        return next(f for f in sf.load(self.root)['facts'] if f['symbol'] == symbol and
                    (kind is None or f['kind'] == kind))

    def bind_view(self, symbol='Worker'):
        sf.bind(self.root, 'worker', self.fact(symbol)['id'])
        model = read_yaml(self.root/'model/architecture.yaml')
        manifest = read_yaml(self.root/'views/manifest.yaml')
        view = next(v for v in manifest['views'] if v['kind'] == 'class')
        view.update(entity_refs=['worker'], alias_map={'worker': 'worker'}, relation_refs=[], local_aliases=[])
        (self.root/view['source']).write_text('@startuml\nC_worker()\n@enduml\n')
        return model, manifest, view

    def persist(self, model, manifest):
        write_yaml(self.root/'model/architecture.yaml', model)
        write_yaml(self.root/'views/manifest.yaml', manifest)

    def test_module_and_function_bindings_project_actual_source(self):
        model, manifest, view = self.bind_view('<module>')
        worker = next(e for e in model['entities'] if e['id'] == 'worker')
        self.assertEqual({f['symbol'] for f in sf.load(self.root)['facts'] if f['id'] in worker['code_model']['members']},
                         {'VERSION', 'run', 'run.nested'})
        self.persist(model, manifest)
        self.assertEqual(validate_bundle(self.root)[2], [])
        generated = compile_registry(self.root, model, view).read_text()
        self.assertIn('<<module>>', generated)
        self.assertIn('VERSION : str', generated)
        self.assertIn('run(value: int=1)', generated)
        self.assertNotIn('work(self', generated)
        model, manifest, view = self.bind_view('run')
        worker = next(e for e in model['entities'] if e['id'] == 'worker')
        self.assertEqual(worker['code_model']['members'], [])
        self.persist(model, manifest)
        self.assertEqual(validate_bundle(self.root)[2], [])
        self.assertIn('run(value: int=1)', compile_registry(self.root, model, view).read_text())
        with self.assertRaisesRegex(ValueError, 'members'):
            sf.bind(self.root, 'worker', self.fact('run')['id'], [self.fact('run.nested')['id']])

    def test_empty_python_and_typescript_have_real_module_facts(self):
        for parser in (lambda: python_facts.extract('', 'empty.py'),
                       lambda: treesitter_facts.extract('', 'empty.ts', 'typescript')):
            result = parser()
            self.assertEqual([(f['kind'], f['symbol'], f['line'], f['end_line']) for f in result['facts']],
                             [('module', '<module>', 1, 1)])
            self.assertEqual(result['diagnostics'], [])

    def test_class_semantics_survive_projection(self):
        for symbol, native, tag in [('Abstract', 'abstract class', ''), ('Contract', 'interface', 'Protocol'),
                                    ('Record', 'class', 'TypedDict'), ('Pair', 'class', 'NamedTuple')]:
            model, manifest, view = self.bind_view(symbol)
            worker = next(e for e in model['entities'] if e['id'] == 'worker')
            worker['code_model']['stereotype'] = '_app.py'
            generated = compile_registry(self.root, model, view).read_text()
            self.assertIn(native+' "$N_worker" as worker', generated)
            self.assertIn('<<_app.py>>', generated)
            if tag:
                self.assertIn('<<'+tag+'>>', generated)
            self.assertEqual(schema_errors(model, 'architecture'), [])

    def mapped_view(self):
        model, manifest, view = self.bind_view()
        method = self.fact('Worker.work')
        view['code_members'] = {'worker': [method['id']]}
        view['elements'] = [{'id': local, 'kind': 'field', 'label': 'Historical '+local,
                             'evidence_refs': ['ev_'+method['id']]} for local in ('old_work', 'old_execute')]
        view['code_elements'] = {e['id']: method['id'] for e in view['elements']}
        self.persist(model, manifest)
        return model, manifest, view

    def test_view_subset_and_duplicate_legacy_addresses_render_one_fact(self):
        model, manifest, view = self.mapped_view()
        self.assertEqual(validate_bundle(self.root)[2], [])
        generated = compile_registry(self.root, model, view).read_text()
        self.assertEqual(generated.count('work(self, query: str)'), 1)
        self.assertIn('#ac_old_work', generated)
        self.assertIn('#ac_old_execute', generated)
        self.assertNotIn('reset(self)', generated)
        for local in view['code_elements']:
            record = catalog(self.root, model, manifest)['local:'+view['id']+':'+local]
            self.assertEqual(record['semantic']['source_fact']['properties']['signature'],
                             'work(self, query: str) -> str')

    def test_actual_native_svg_retains_both_legacy_click_targets(self):
        from lib import plantuml_renderer
        from lib.styles import load_tokens
        from lib.interactive import annotate
        model, manifest, view = self.mapped_view()
        svg = ET.fromstring(annotate(plantuml_renderer.render(self.root, model, view, load_tokens(self.root)), view))
        keys = {node.get('data-ref-key') for node in svg.iter()}
        for local in view['code_elements']:
            self.assertIn('local:'+view['id']+':'+local, keys)

    def test_long_signature_wraps_without_truncating_source_semantics(self):
        from lib import plantuml_renderer
        from lib.styles import load_tokens
        from lib.interactive import annotate
        args = ', '.join('parameter_'+str(i)+': str = "default"' for i in range(8))
        (self.root/'worker.py').write_text('class Worker:\n    def work(self, '+args+') -> str:\n        return ""\n')
        sf.refresh(self.root)
        model, manifest, view = self.mapped_view()
        generated = compile_registry(self.root, model, view).read_text()
        self.assertIn('\\n', generated)
        self.assertIn('parameter_7', generated)
        record = catalog(self.root, model, manifest)['local:'+view['id']+':old_work']
        signature = record['semantic']['source_fact']['properties']['signature']
        self.assertIn('parameter_7', signature)
        self.assertNotIn('\n', signature)
        svg = ET.fromstring(annotate(plantuml_renderer.render(self.root, model, view, load_tokens(self.root)), view))
        keys = {node.get('data-ref-key') for node in svg.iter()}
        self.assertIn('local:'+view['id']+':old_work', keys)
        self.assertIn('local:'+view['id']+':old_execute', keys)

    def test_invalid_local_fact_owner_subset_and_evidence_are_rejected(self):
        model, manifest, view = self.mapped_view()
        baseline = copy.deepcopy(view)
        for modify in (lambda: view['code_members'].update(worker=[self.fact('run')['id']]),
                       lambda: view['code_elements'].update(old_work=self.fact('Worker.reset')['id']),
                       lambda: view['elements'][0].update(evidence_refs=['ev_spec']),
                       lambda: view['code_elements'].update(invented=self.fact('Worker.work')['id'])):
            view.clear(); view.update(copy.deepcopy(baseline)); modify()
            self.persist(model, manifest)
            self.assertTrue(validate_bundle(self.root)[2])

    def test_signature_changes_update_local_catalog_and_render_hash(self):
        model, manifest, view = self.mapped_view()
        before = catalog(self.root, model, manifest)['local:'+view['id']+':old_work']['semantic']
        before_hash = hashes(self.root, model, view, {})['content']
        (self.root/'worker.py').write_text(SOURCE.replace('query: str', 'query: bytes'))
        sf.refresh(self.root)
        sf.bind(self.root, 'worker', self.fact('Worker')['id'])
        model = read_yaml(self.root/'model/architecture.yaml')
        after = catalog(self.root, model, manifest)['local:'+view['id']+':old_work']['semantic']
        self.assertNotEqual(before, after)
        self.assertNotEqual(before_hash, hashes(self.root, model, view, {})['content'])

    def test_packages_captions_notes_and_member_injection_boundary(self):
        model, manifest, view = self.bind_view()
        scope = next(e for e in model['entities'] if e['id'] != 'worker')
        view['entity_refs'].append(scope['id'])
        view['alias_map']['scope'] = scope['id']
        view['local_aliases'] = ['memo']
        source = '@startuml\ncaption $N_scope\npackage "$N_scope" as scope {\nC_worker()\n}\nnote "Source note" as memo\n@enduml\n'
        self.assertEqual(sf.check_projection_source(source, view, model), [])
        for injection in ('worker : invented()', 'entity "$N_worker" as worker {\n invented()\n}',
                          'package "$N_worker" as worker {\n}', 'object "$N_worker" as worker'):
            self.assertTrue(sf.check_projection_source(source.replace('@enduml', injection+'\n@enduml'), view, model))

    def test_relation_metadata_projects_and_compares_native_uml_kinds(self):
        model, manifest, view = self.bind_view()
        target = next(e for e in model['entities'] if e['id'] != 'worker')
        view['alias_map']['target'] = target['id']; view['entity_refs'].append(target['id'])
        relation = {'id': 'code_link', 'kind': 'dependency', 'from': 'worker', 'to': target['id'],
                    'label': 'Source relationship', 'evidence_refs': ['ev_spec']}
        model['relations'].append(relation); view['relation_refs'] = ['code_link']
        for kind, arrow in [('inheritance', '--|>'), ('realization', '..|>'), ('dependency', '..>'),
                            ('association', '-->'), ('composition', '*--'), ('aggregation', 'o--')]:
            relation['code_relation'] = {'kind': kind, 'from_cardinality': '1', 'to_cardinality': '0..*'}
            text = compile_registry(self.root, model, view).read_text()
            self.assertIn('worker "1" '+arrow+' "0..*" target', text)
            self.assertEqual(catalog(self.root, model, manifest)['relation:code_link']['semantic']['code_relation']['kind'], kind)

    def test_embedded_sql_facts_keep_sql_backend_and_python_module(self):
        source = '_SCHEMA_SQL = "CREATE TABLE jobs (id INTEGER PRIMARY KEY, name TEXT);"\n'
        (self.root/'embedded.py').write_text(source)
        model = read_yaml(self.root/'model/architecture.yaml')
        model['extraction']['files'].append({'source': 'source_main', 'path': 'embedded.py',
                                             'embedded_sql': [{'symbol': '_SCHEMA_SQL', 'dialect': 'sqlite'}]})
        self.assertEqual(schema_errors(model, 'architecture'), [])
        write_yaml(self.root/'model/architecture.yaml', model)
        sf.refresh(self.root)
        store = sf.load(self.root)
        facts = [f for f in store['facts'] if f['path'] == 'embedded.py']
        self.assertEqual(next(f for f in facts if f['kind'] == 'module')['backend'], 'python-ast')
        self.assertEqual(next(f for f in facts if f['kind'] == 'table')['backend'], 'sqlglot')
        self.assertIn('embedded_sql', next(f for f in store['files'] if f['path'] == 'embedded.py')['backend'])

    def test_overload_implementation_has_canonical_id_and_is_the_only_bound_member(self):
        implementation = 'class Worker:\n    def work(self, value: object) -> object:\n        return value\n'
        (self.root/'worker.py').write_text(implementation)
        sf.refresh(self.root)
        original_id = self.fact('Worker.work')['id']
        for count in (1, 2, 3):
            signatures = ''.join('    @typing.overload\n    def work(self, value: '+kind+') -> '+kind+': ...\n'
                                 for kind in ('str', 'int', 'bytes')[:count])
            (self.root/'worker.py').write_text(implementation.replace('    def work', signatures+'    def work', 1))
            sf.refresh(self.root)
            candidates = [f for f in sf.load(self.root)['facts'] if f['symbol'] == 'Worker.work']
            actual = [f for f in candidates if not f['properties'].get('overload')]
            self.assertEqual(len(actual), 1)
            self.assertEqual(actual[0]['id'], original_id)
            self.assertTrue(actual[0]['properties']['overload_implementation'])
            self.assertFalse(actual[0]['ambiguous'])
            self.assertTrue(all(f['ambiguous'] for f in candidates if f['properties'].get('overload')))
            sf.bind(self.root, 'worker', self.fact('Worker')['id'])
            model = read_yaml(self.root/'model/architecture.yaml')
            code = next(e['code_model'] for e in model['entities'] if e['id'] == 'worker')
            self.assertEqual(code['members'], [original_id])
            self.assertEqual(sf.check(self.root, model), [])

    def test_overload_only_or_multiple_implementations_never_choose_arbitrary_signature(self):
        cases = [
            'class Worker:\n    @overload\n    def work(self, value: str) -> str: ...\n',
            'class Worker:\n    @overload\n    def work(self, value: str) -> str: ...\n'
            '    if FLAG:\n        def work(self, value): return value\n'
            '    else:\n        def work(self, value): return str(value)\n',
        ]
        for source in cases:
            (self.root/'worker.py').write_text(source)
            sf.refresh(self.root)
            candidates = [f for f in sf.load(self.root)['facts'] if f['symbol'] == 'Worker.work']
            self.assertTrue(all(f['ambiguous'] for f in candidates))
            self.assertTrue(all(not f['properties'].get('overload_implementation') for f in candidates))
            for fact in candidates:
                with self.assertRaisesRegex(ValueError, 'unambiguous'):
                    sf.bind(self.root, 'worker', self.fact('Worker')['id'], [fact['id']])


if __name__ == '__main__':
    unittest.main()
