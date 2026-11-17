"""Source-to-fact-to-diagram invariants, including adversarial mutations."""
import copy
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest

SKILL = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SKILL/'scripts'))
sys.path.insert(0, str(SKILL/'tests'))
from make_fixtures import make
from lib.common import read_yaml, write_yaml, write_json
from lib import source_facts as sf
from lib.validation import validate_bundle
from lib.registry import compile_registry
from lib.references import catalog
from lib.authoring import hashes

PYTHON = '''class Worker:
    state: str = 'ready'
    async def search(self, query: str, *, limit: int = 10) -> list[str]:
        return []

class Other:
    def wrong(self):
        pass
'''


class SourceFactTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = make(Path(self.tmp.name)/'bundle')
        (self.root/'worker.py').write_text(PYTHON)
        sf.refresh(self.root, source='source_main', paths=['worker.py'])
        self.bind_worker()

    def fact(self, symbol, kind=None):
        return next(f for f in sf.load(self.root)['facts'] if f['symbol'] == symbol and (kind is None or f['kind'] == kind))

    def bind_worker(self):
        sf.bind(self.root, 'worker', self.fact('Worker')['id'])
        manifest = read_yaml(self.root/'views/manifest.yaml')
        view = next(v for v in manifest['views'] if v['kind'] == 'class')
        view.update(entity_refs=['worker'], alias_map={'worker':'worker'}, local_aliases=[], relation_refs=[])
        (self.root/view['source']).write_text('@startuml\nC_worker()\n@enduml\n')
        write_yaml(self.root/'views/manifest.yaml', manifest)

    def model(self):
        return read_yaml(self.root/'model/architecture.yaml')

    def test_real_bundle_and_projection_use_actual_signature(self):
        model, manifest, errors = validate_bundle(self.root)
        self.assertEqual(errors, [])
        view = next(v for v in manifest['views'] if v['kind'] == 'class')
        text = compile_registry(self.root, model, view).read_text()
        self.assertIn('async search(self, query: str, *, limit: int=10)', text)
        self.assertIn('state : str', text)
        self.assertNotIn('wrong(', text)

    def test_repeat_extract_is_byte_identical(self):
        before = (self.root/sf.STORE).read_bytes()
        for _ in range(3):
            sf.refresh(self.root)
            self.assertEqual((self.root/sf.STORE).read_bytes(), before)

    def test_line_shifts_preserve_declaration_ids(self):
        before = {f['symbol']: f['id'] for f in sf.load(self.root)['facts'] if f['kind'] in {'class','method','field'}}
        (self.root/'worker.py').write_text('\n# inserted comment\n'+PYTHON)
        sf.refresh(self.root)
        after = {f['symbol']: f['id'] for f in sf.load(self.root)['facts'] if f['kind'] in {'class','method','field'}}
        self.assertEqual(before, after)

    def test_forged_cache_is_rejected_by_reextraction(self):
        store = sf.load(self.root)
        next(f for f in store['facts'] if f['kind']=='method')['properties']['signature'] = 'invented()'
        write_json(self.root/sf.STORE, store)
        self.assertTrue(any('stale' in e for e in validate_bundle(self.root)[2]))

    def test_missing_or_wrong_owner_member_is_rejected(self):
        model = self.model()
        worker = next(e for e in model['entities'] if e['id']=='worker')
        worker['code_model']['members'] = [self.fact('Other.wrong')['id']]
        write_yaml(self.root/'model/architecture.yaml', model)
        self.assertTrue(any('different class' in e for e in validate_bundle(self.root)[2]))
        worker['code_model']['members'] = ['fact_'+'0'*24]
        write_yaml(self.root/'model/architecture.yaml', model)
        self.assertTrue(any('unknown or incompatible' in e for e in validate_bundle(self.root)[2]))

    def test_native_member_injection_is_rejected(self):
        _, manifest, _ = validate_bundle(self.root)
        view = next(v for v in manifest['views'] if v['kind'] == 'class')
        for injection in ('worker : fake()', 'class "$N_worker" as worker {\n fake()\n}', 'entity "$N_worker" as worker {\n fake()\n}'):
            (self.root/view['source']).write_text('@startuml\nC_worker()\n'+injection+'\n@enduml\n')
            self.assertTrue(validate_bundle(self.root)[2])
        for content in ("/'\nC_worker()\n'/", 'note right\nC_worker()\nend note'):
            (self.root/view['source']).write_text('@startuml\n'+content+'\n@enduml\n')
            self.assertTrue(any('outside notes/comments' in e for e in validate_bundle(self.root)[2]))

    def test_signature_change_updates_comparison_and_render_hash(self):
        model, manifest, _ = validate_bundle(self.root)
        view = next(v for v in manifest['views'] if v['kind'] == 'class')
        before = catalog(self.root, model, manifest)['entity:worker']['semantic']['code_model']
        old_hash = hashes(self.root, model, view, {})['content']
        old_id = self.fact('Worker.search')['id']
        (self.root/'worker.py').write_text(PYTHON.replace('limit: int = 10', 'limit: int = 20'))
        sf.refresh(self.root)
        self.assertEqual(old_id, self.fact('Worker.search')['id'])
        sf.bind(self.root, 'worker', self.fact('Worker')['id'])
        model = self.model()
        after = catalog(self.root, model, manifest)['entity:worker']['semantic']['code_model']
        self.assertNotEqual(before, after)
        self.assertNotEqual(old_hash, hashes(self.root, model, view, {})['content'])

    def test_duplicate_class_cannot_be_bound(self):
        (self.root/'worker.py').write_text(PYTHON+'\nclass Worker:\n pass\n')
        sf.refresh(self.root)
        with self.assertRaisesRegex(ValueError, 'unambiguous'):
            sf.bind(self.root, 'worker', self.fact('Worker')['id'])

    def test_path_escape_and_missing_source_are_rejected(self):
        for source, path in [('source_main','../escape.py'), ('absent','worker.py')]:
            with self.assertRaises(ValueError):
                sf.refresh(self.root, source=source, paths=[path])

    @unittest.skipUnless(importlib.util.find_spec('sqlglot'), 'optional SQLGlot unavailable')
    def test_table_binding_rejects_forged_types_indexes_and_missing_columns(self):
        (self.root/'schema.sql').write_text('CREATE TABLE jobs (id INT PRIMARY KEY, title TEXT NOT NULL, note TEXT); CREATE INDEX jobs_title ON jobs(title);')
        sf.refresh(self.root, source='source_main', paths=['schema.sql'], dialect='postgres')
        sf.bind(self.root, 'job', self.fact('jobs', 'table')['id'])
        model = self.model()
        self.assertEqual(sf.check(self.root, model), [])
        original = copy.deepcopy(model)
        detail = next(e for e in model['entities'] if e['id']=='job')['data_model']
        detail['fields'][0]['type'] = 'INVENTED'
        self.assertTrue(any('differs from source type' in e for e in sf.check(self.root, model)))
        model = copy.deepcopy(original)
        detail = next(e for e in model['entities'] if e['id']=='job')['data_model']
        detail['indexes'][0]['unique'] = True
        self.assertTrue(any('indexes entry differs' in e for e in sf.check(self.root, model)))
        model = copy.deepcopy(original)
        next(e for e in model['entities'] if e['id']=='job')['data_model']['fields'].pop()
        self.assertTrue(any('every extracted column' in e for e in sf.check(self.root, model)))

    @unittest.skipUnless(importlib.util.find_spec('sqlglot'), 'optional SQLGlot unavailable')
    def test_separate_index_file_and_foreign_key_details_are_retained(self):
        (self.root/'schema.sql').write_text('CREATE TABLE jobs (id INT PRIMARY KEY, parent INT REFERENCES jobs(id) ON DELETE CASCADE, title TEXT);')
        (self.root/'indexes.sql').write_text('CREATE INDEX jobs_lower ON jobs (LOWER(title));')
        sf.refresh(self.root, source='source_main', paths=['schema.sql','indexes.sql'], dialect='postgres')
        sf.bind(self.root, 'job', self.fact('jobs','table')['id'])
        model = self.model()
        detail = next(e for e in model['entities'] if e['id']=='job')['data_model']
        self.assertEqual(detail['indexes'][0]['fields'], ['title'])
        self.assertTrue(any('REFERENCES' in c['definition'] for c in detail['constraints']))
        manifest = read_yaml(self.root/'views/manifest.yaml')
        view = next(v for v in manifest['views'] if v['kind'] == 'er')
        view.update(entity_refs=['job'], alias_map={'job':'job'}, local_aliases=[], relation_refs=[])
        (self.root/view['source']).write_text('@startuml\nD_job()\n@enduml\n')
        write_yaml(self.root/'views/manifest.yaml', manifest)
        self.assertFalse(validate_bundle(self.root)[2], validate_bundle(self.root)[2])
        (self.root/view['source']).write_text('@startuml\nD_job()\njob : invented_field : TEXT\n@enduml\n')
        self.assertTrue(any('Parser-backed data model' in e for e in validate_bundle(self.root)[2]))
        detail['indexes'] = []
        self.assertTrue(any('every extracted indexes' in e for e in sf.check(self.root, model)))

    def test_index_bindings_cannot_bypass_extraction_configuration(self):
        model = self.model()
        model.pop('extraction')
        for entity in model['entities']:
            entity.pop('code_model', None)
        model['entities'][0]['data_model'] = {'indexes': [{'source_fact':'fact_'+'0'*24}]}
        self.assertTrue(sf.check(self.root, model))

    @unittest.skipUnless(importlib.util.find_spec('sqlglot'), 'optional SQLGlot unavailable')
    def test_duplicate_index_declarations_across_files_are_ambiguous(self):
        (self.root/'schema.sql').write_text('CREATE TABLE jobs (id INT PRIMARY KEY, title TEXT);')
        (self.root/'a.sql').write_text('CREATE INDEX jobs_idx ON jobs(title);')
        (self.root/'b.sql').write_text('CREATE UNIQUE INDEX jobs_idx ON jobs(title);')
        sf.refresh(self.root, source='source_main', paths=['schema.sql','a.sql','b.sql'], dialect='postgres')
        self.assertTrue(any(d['code']=='duplicate-schema-declaration' for d in sf.load(self.root)['diagnostics']))
        with self.assertRaisesRegex(ValueError, 'Ambiguous'):
            sf.bind(self.root, 'job', self.fact('jobs','table')['id'])

    @unittest.skipUnless(importlib.util.find_spec('sqlglot'), 'optional SQLGlot unavailable')
    def test_postgres_identifier_case_does_not_drop_cross_file_indexes(self):
        (self.root/'schema.sql').write_text('CREATE TABLE Jobs (Id INT PRIMARY KEY, Title TEXT);')
        (self.root/'index.sql').write_text('CREATE INDEX Jobs_Title ON jobs(title);')
        sf.refresh(self.root, source='source_main', paths=['schema.sql','index.sql'], dialect='postgres')
        sf.bind(self.root, 'job', self.fact('jobs','table')['id'])
        model = self.model()
        detail = next(e for e in model['entities'] if e['id']=='job')['data_model']
        self.assertEqual(detail['indexes'][0]['name'], 'jobs_title')
        self.assertEqual(detail['indexes'][0]['fields'], ['title'])
        self.assertFalse(sf.check(self.root, model))

    def test_no_source_execution_and_parse_failures_remain_explicit(self):
        marker = Path(self.tmp.name)/'executed'
        (self.root/'danger.py').write_text('raise RuntimeError("never execute")\nclass Safe: pass\n')
        sf.refresh(self.root, source='source_main', paths=['danger.py'])
        self.assertEqual(self.fact('Safe')['kind'], 'class')
        self.assertFalse(marker.exists())
        (self.root/'danger.py').write_text('class Broken(\n')
        result = sf.refresh(self.root)
        self.assertEqual(result['status'], 'partial')
        self.assertTrue(result['diagnostics'])


if __name__ == '__main__':
    unittest.main()
