import copy
import sys
import tempfile
import unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(SKILL / 'scripts'), str(SKILL / 'tests')]
from lib.common import read_yaml, write_yaml
from lib.registry import check_source_mapping
from lib.validation import validate_bundle
from lib.view_directory import compile_directory, interface_names, manifest_directory
from lib.view_scope import bind_nested_name
from make_fixtures import make


class DependencyInterfaces(unittest.TestCase):
    def setUp(self):
        self.entities = {ref: dict(id=ref, name=ref.upper(), kind=kind, parent=owner,
                                   evidence_status='confirmed', evidence_refs=['source'])
                         for ref, kind, owner in [
            ('system','system',None), ('api','application','system'), ('db','datastore','system'),
            ('worker','component','api'), ('fn','function','worker'), ('row','table','db'),
            ('other','external',None), ('s3','store','other'), ('person','person',None)]}
        def view(ref, kind, entity_refs, parent=None, subject=None):
            return dict(id=ref, kind=kind, entity_refs=entity_refs, parent_view=parent, parent_entity=subject,
                        focus_entity=subject, description_name=subject.upper() if subject else ref)
        self.views = [view('home','context',['system','other','person']),
                      view('apps','container',['system','api','db','s3','other','person'],'home','system'),
                      view('parts','component',['api','worker'],'apps','api'),
                      view('impl','class',['worker','fn'],'parts','worker'),
                      view('tables','er',['row'],'apps')]
        self.operation = dict(consumer='worker', operation='Write record', code_view='impl',
                              code_entity='fn', evidence_refs=['source'])
        self.interface = view('interface','component',['db','worker'],'apps','db')
        self.interface.update(dependency_interfaces=[dict(self.operation),dict(self.operation,operation='Read record')],
                              evidence_refs=['source'])
        bind_nested_name(self.interface, self.entities)
        self.views.append(self.interface)

    def compile(self):
        return compile_directory(self.views, 'home', self.entities, systems=['system'])

    def test_actual_targets_suffixed_names_and_independent_data(self):
        directory = self.compile()
        self.assertEqual(interface_names(self.views[1], self.entities), {'db':'DB-接口','s3':'S3-接口'})
        self.assertEqual(directory['name_sets']['interface'], {})
        self.assertNotIn('s3', directory['name_sets']['apps'])
        groups = {g['id']:g['entries'] for g in directory['groups']}
        self.assertEqual([(r['label'],r['targets']) for r in groups['component']],
                         [('API',['parts']),('DB-接口',['interface']),('S3-接口',[])])
        self.assertEqual(directory['drill_targets']['apps']['db'], ['interface','tables'])
        self.assertEqual(directory['drill_targets']['interface'], {'worker':['impl']})
        self.assertEqual(groups['data'][0]['targets'], ['tables'])
        self.assertEqual(groups['code'][0]['targets'], ['impl'])
        self.interface.update(parent_entity='s3', focus_entity='s3', entity_refs=['s3','worker'])
        bind_nested_name(self.interface,self.entities)
        directory = self.compile()
        external = [row for row in next(g['entries'] for g in directory['groups'] if g['id']=='component')
                    if row['entity'] == 's3']
        self.assertEqual([(r['label'],r['targets']) for r in external],[('S3-接口',['interface'])])
        self.assertEqual(directory['drill_targets']['apps']['s3'], ['interface'])

    def test_wrong_levels_ownership_code_and_evidence_block_compilation(self):
        for attr, value in [('consumer','person'),('consumer','api'),('consumer','unknown'),('code_view','tables'),
                            ('code_view','missing'),('code_entity','row'),('evidence_refs',['unlisted'])]:
            with self.subTest(attr=attr):
                self.interface['dependency_interfaces']=[dict(self.operation, **{attr:value})]
                with self.assertRaises(ValueError):
                    self.compile()
        self.interface['dependency_interfaces']=[self.operation]
        for owner in ('other','person','worker','api'):
            with self.subTest(owner=owner):
                view = dict(self.interface, entity_refs=[owner,'worker'], parent_entity=owner, focus_entity=owner)
                bind_nested_name(view,self.entities)
                self.views[-1]=view
                with self.assertRaisesRegex(ValueError, 'depicted container'):
                    self.compile()
        self.views[-1]=self.interface
        self.entities['worker']['parent']='s3'
        with self.assertRaisesRegex(ValueError, 'owned by a consuming application|outside direct'):
            self.compile()

    def test_interface_requires_visible_consumers_and_relation(self):
        view = dict(self.interface, notation='C4 Component', alias_map={'w':'worker','d':'db'},
                    relation_refs=['access'])
        relations = {'access': dict(id='access', **{'from':'worker','to':'db'})}
        def check(body, rows=relations):
            return check_source_mapping('@startuml\n'+body+'\n@enduml',view,self.entities,rows)
        nodes = 'ContainerDb(d, $N_d)\nComponent(w, $N_w)'
        self.assertFalse(check(nodes+'\nR_access()'))
        self.assertTrue(any('interaction' in e for e in check(nodes+"\n' R_access()")))
        self.assertTrue(any('interaction' in e for e in check(nodes+'\nR_access()',{'access':{'from':'worker','to':'api'}})))
        self.assertTrue(any('consuming component' in e for e in check(nodes.replace('Component(w','Container(w')+'\nR_access()')))
        self.assertTrue(any('as a container' in e for e in check(nodes.replace('ContainerDb(d','System_Ext(d')+'\nR_access()')))
        view['relation_refs']=[]
        self.assertFalse(check(nodes+'\nRel(w, d, "read")'))

    def test_bundle_validation_checks_registered_evidence_and_returns_compilable_view(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make(Path(tmp)/'bundle')
            path = root/'views/manifest.yaml'
            manifest = read_yaml(path)
            model_path = root/'model/architecture.yaml'
            model = read_yaml(model_path)
            next(e for e in model['entities'] if e['id']=='job')['parent'] = 'worker'
            write_yaml(model_path, model)
            parts = next(v for v in manifest['views'] if v['kind']=='component')
            interface = dict(copy.deepcopy(parts), id='interface', parent_entity='store', parent_view='container_fixture',
                             focus_entity='store', source='sources/interface.puml', notation='C4 Component',
                             entity_refs=['worker','store'], alias_map={'w':'worker','d':'store'}, relation_refs=[],
                             local_aliases=[], dependency_interfaces=[
                                 dict(self.operation,code_view='class_fixture',code_entity='job',evidence_refs=['ev_spec'])])
            (root/interface['source']).write_text('@startuml\nContainerDb(d, $N_d)\nComponent(w, $N_w)\nRel(w, d, "read")\n@enduml')
            manifest['views'].append(interface)
            plan = manifest['view_plan']['component']
            plan['views'].append('interface'); plan['questions'].append('How is the store accessed?')
            plan['split_axes']=['responsibility']
            write_yaml(path, manifest)
            model, loaded, errors = validate_bundle(root)
            self.assertFalse(errors,errors)
            directory = manifest_directory(model,loaded)
            self.assertEqual(directory['drill_targets']['container_fixture']['store'],['interface'])
            self.assertEqual(directory['drill_targets']['interface']['worker'],['class_fixture'])
            interface['dependency_interfaces'][0]['evidence_refs']=['unknown']
            write_yaml(path,manifest)
            self.assertIn('unknown evidence_refs unknown','\n'.join(validate_bundle(root)[2]))


if __name__ == '__main__':
    unittest.main()
