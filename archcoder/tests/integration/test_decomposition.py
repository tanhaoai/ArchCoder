import sys
import tempfile
import unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(SKILL / 'scripts'), str(SKILL / 'tests')]
from lib.common import read_yaml, write_yaml
from lib.registry import check_source_mapping
from lib.validation import validate_bundle
from lib.view_directory import compile_directory, manifest_directory
from lib.view_scope import scope_errors
from make_fixtures import make


class SystemDecomposition(unittest.TestCase):
    def setUp(self):
        self.entities = {key: dict(id=key, name=key, kind=kind, parent=owner,
                                   evidence_status='confirmed', evidence_refs=['source'])
                         for key, kind, owner in [
                             ('system', 'system', None), ('api', 'container', 'system'),
                             ('database', 'datastore', 'system'), ('files', 'store', 'system'),
                             ('worker', 'component', 'api'), ('execute', 'function', 'worker'),
                             ('row', 'table', 'database'), ('blob', 'record', 'files'),
                             ('operator', 'person', None), ('vendor', 'external', None),
                             ('vendor_db', 'datastore', 'vendor'), ('other', 'system', None),
                             ('other_api', 'container', 'other')]}
        def view(ident, kind, refs, parent=None, owner=None):
            return dict(id=ident, kind=kind, entity_refs=refs, parent_view=parent, parent_entity=owner,
                        description_name=owner or ident)
        self.views = [
            view('home', 'context', ['system', 'other', 'operator', 'vendor']),
            view('apps', 'container', ['system', 'api', 'database', 'files', 'vendor_db'], 'home', 'system'),
            view('parts', 'component', ['api', 'worker'], 'apps', 'api'),
            view('code', 'class', ['worker', 'execute'], 'parts', 'worker'),
            view('schema', 'er', ['row', 'blob'], 'apps')]

    def compile(self, systems=('system',)):
        return compile_directory(self.views, 'home', self.entities, systems=systems)

    def test_stores_data_path_explicit_and_inferred_and_repeat_projection(self):
        self.views.append(dict(self.views[2], id='more_parts'))
        directory = self.compile()
        self.assertEqual(directory['drill_targets']['apps'], {
            'api': ['parts', 'more_parts'], 'database': ['schema'], 'files': ['schema']})
        self.assertEqual(directory['drill_targets']['more_parts']['worker'], ['code'])
        components = next(g for g in directory['groups'] if g['id'] == 'component')
        self.assertEqual([row['entity'] for row in components['entries']], ['api', 'vendor_db'])
        self.assertEqual(components['entries'][1]['targets'], [])
        self.assertNotIn('vendor_db', directory['name_sets']['apps'])
        schema = self.views[4]
        schema['parent_entity'] = 'database'
        with self.assertRaisesRegex(ValueError, r'files: missing data model'):
            self.compile()
        schema['parent_entity'] = 'files'
        schema['entity_refs'] = ['row']
        self.assertTrue(scope_errors(schema, self.entities, {'apps': self.views[1]}))

    def test_missing_depiction_ownership_implementation_and_unscoped_system(self):
        self.views[3]['entity_refs'] = ['worker', 'row']  # dependency does not implement worker
        self.entities['hidden'] = dict(kind='component', name='Hidden', parent='api')
        self.entities['orphan'] = dict(kind='container', name='Orphan')
        self.entities['dangling'] = dict(kind='component', name='Dangling', parent='missing')
        with self.assertRaises(ValueError) as failed:
            self.compile()
        for message in ['worker: missing implementation','hidden: component absent','orphan: container needs',
                        'hidden: missing implementation','dangling: component needs']:
            self.assertIn(message, str(failed.exception))
        self.assertNotIn('vendor_db:', str(failed.exception))
        self.assertNotIn('other_api:', str(failed.exception))
        with self.assertRaisesRegex(ValueError, 'other_api: container absent'):
            self.compile(['system', 'other'])
        with self.assertRaisesRegex(ValueError, 'vendor must be a registered software system'):
            self.compile(['vendor'])

    def test_source_derived_graph_can_implement_component(self):
        self.views[3].update(kind='langgraph', entity_refs=['worker'], elements=[{'id':'handler'}],
                             evidence_refs=['source'])
        directory = self.compile()
        self.assertEqual(directory['drill_targets']['parts']['worker'], ['code'])
        self.views[3]['elements'] = []
        with self.assertRaisesRegex(ValueError, 'worker: missing implementation'):
            self.compile()

    def test_partial_scope_only_shows_openable_code_and_explicit_externally_owned_containers(self):
        self.views[1]['entity_refs'] += ['other_api', 'operator', 'vendor']
        self.views = self.views[:2]
        directory = self.compile(systems=[])
        groups = {g['id']:g['entries'] for g in directory['groups']}
        self.assertEqual(groups['code'], [])
        self.assertEqual([row['entity'] for row in groups['component']], ['vendor_db'])
        self.assertNotIn('vendor_db', directory['name_sets']['apps'])
        self.entities['vendor_db']['parent'] = 'missing'
        self.assertEqual(next(g['entries'] for g in self.compile([])['groups'] if g['id']=='component'), [])

    def test_external_container_must_be_depicted_as_a_container(self):
        view = dict(self.views[1], entity_refs=['vendor_db'], alias_map={'db': 'vendor_db'},
                    notation='C4 Container', parent_entity=None)
        for body in ["caption $N_db", "System_Ext(db, $N_db)"]:
            self.assertTrue(any('depicted nodes' in m for m in check_source_mapping(
                '@startuml\n'+body+'\n@enduml', view, self.entities)))
        source = '@startuml\nContainerDb_Ext(db, $N_db)\n@enduml'
        self.assertFalse(check_source_mapping(source, view, self.entities))

    def test_file_record_must_be_declared_in_drawing(self):
        view = dict(self.views[4], alias_map={'file':'blob'}, entity_refs=['blob'])
        for body in ["' D_file()", "caption $N_file", "note as only_note\nD_file()\nend note"]:
            source = '@startuml\n' + body + '\n@enduml'
            self.assertTrue(any('depicted nodes' in m for m in check_source_mapping(source, view, self.entities)))
        self.assertFalse(check_source_mapping('@startuml\nentity "$N_file" as file\n@enduml', view, self.entities))

    def test_default_as_is_validation_blocks_before_render_and_allows_explicit_slice(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make(Path(tmp) / 'example')
            path = root / 'views/manifest.yaml'
            manifest = read_yaml(path)
            partial = manifest.pop('decomposition_scope')
            write_yaml(path, manifest)
            self.assertIn('store: missing data model', '\n'.join(validate_bundle(root)[2]))
            manifest['decomposition_scope'] = partial
            write_yaml(path, manifest)
            model, checked, errors = validate_bundle(root)
            self.assertEqual(errors, [])
            directory = manifest_directory(model, checked)
            self.assertTrue(any('store: missing data model' in gap for gap in directory['decomposition_gaps']))


if __name__ == '__main__':
    unittest.main()
