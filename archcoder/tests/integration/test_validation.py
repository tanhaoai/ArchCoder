import copy
import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path

SKILL=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(SKILL/'scripts'));sys.path.insert(0,str(SKILL/'tests'))
from make_fixtures import make
from lib.common import KINDS, digest, inside, read_yaml, write_yaml
from lib.registry import check_source_mapping
from lib.validation import check_svg, check_typed, safe_puml, validate_bundle


class ValidationTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=make(Path(self.tmp.name)/'bundle')
        self.model,self.manifest,errors=validate_bundle(self.root)
        self.assertEqual(errors,[])

    def save_model(self):write_yaml(self.root/'model/architecture.yaml',self.model)

    def errors(self):return validate_bundle(self.root)[2]

    def test_two_workflows_have_ten_distinct_views(self):
        target=make(Path(self.tmp.name)/'target',True)
        for root in (self.root,target):
            model,manifest,errors=validate_bundle(root)
            self.assertFalse(errors);self.assertEqual(len({v['kind'] for v in manifest['views']}),10)
            self.assertEqual(set(manifest['coverage']),set(KINDS))

    def test_duplicate_identity_and_cycle_are_rejected(self):
        self.model['entities'][0]['parent']='worker';self.model['entities'][2]['parent']='caller';self.save_model()
        self.assertTrue(any('cycle' in e for e in self.errors()))
        self.model['entities'].append(copy.deepcopy(self.model['entities'][0]));self.save_model()
        self.assertTrue(any('Duplicate' in e for e in self.errors()))

    def test_stale_working_file_evidence_is_rejected(self):
        p=self.root/'materials/design.txt';p.write_text(p.read_text()+'Changed contract\n')
        self.assertTrue(any('content changed' in e for e in self.errors()))

    def test_proposals_never_become_current_facts(self):
        self.model['entities'][0]['evidence_status']='proposed';self.save_model()
        self.assertTrue(any('proposed entity' in e for e in self.errors()))

    def test_target_without_basis_is_rejected(self):
        root=make(Path(self.tmp.name)/'target',True);m=read_yaml(root/'model/architecture.yaml')
        m['entities'][0].pop('requirement_refs');m['entities'][0].pop('decision_refs');write_yaml(root/'model/architecture.yaml',m)
        self.assertTrue(any('needs a requirement' in e for e in validate_bundle(root)[2]))

    def test_sources_are_checked_not_just_manifest(self):
        v=self.manifest['views'][0];p=self.root/v['source'];text=p.read_text()
        p.write_text(text.replace('"$N_api" as api','"$N_worker" as api'))
        errors=self.errors();self.assertTrue(any('name belongs' in e for e in errors))
        p.write_text(text.replace('R_api_worker()','api --> worker : ad-hoc relationship'))
        self.assertTrue(any('Shared relation' in e for e in self.errors()))

    def test_multiple_lifelines_can_share_a_logical_identity(self):
        v={'alias_map':{'first':'worker','second':'worker'},'relation_refs':[]}
        text='@startuml\nparticipant "$N_first" as first\nparticipant "$N_second" as second\nfirst -> second : message\n@enduml'
        self.assertEqual(check_source_mapping(text,v),[])

    def test_dfd_rejects_direct_external_to_store_and_black_holes(self):
        v=next(v for v in self.manifest['views'] if v['kind']=='data-flow');data=read_yaml(self.root/v['source'])
        data['flows'][0]['to']='store'
        self.assertTrue(any('must involve a process' in e for e in check_typed(data,v,self.model)))
        data['flows']=[f for f in data['flows'] if f['from']!='worker']
        self.assertTrue(any('input and output' in e for e in check_typed(data,v,self.model)))

    def test_explicit_dfd_decomposition_balances_parent_data(self):
        parent=next(v for v in self.manifest['views'] if v['kind']=='data-flow')
        data=read_yaml(self.root/parent['source'])
        # A parent process with only externally visible query/result flows.
        parent_data=copy.deepcopy(data);parent_data['nodes']=[n for n in data['nodes'] if n['id']!='store'];parent_data['flows']=[f for f in data['flows'] if f['id'] in {'query','result'}]
        parent['entity_refs']=['caller','worker'];parent['alias_map']={'caller':'caller','worker':'worker'}
        write_yaml(self.root/parent['source'],parent_data)
        child=copy.deepcopy(parent);child['id']='child_dfd';child['source']='sources/child.view.yaml';child['entity_refs']=['caller','worker','store'];child['alias_map']={'caller':'caller','worker':'worker','store':'store'}
        data.update(decomposition_of=parent['id'],parent_process='worker',boundary_inputs=['query'],boundary_outputs=['ranked results'])
        write_yaml(self.root/child['source'],data);self.manifest['views'].append(child)
        self.manifest['view_plan']['data-flow']={'views':[parent['id'],child['id']],'questions':['What enters and leaves the parent process?','How does the child process transform those same boundary data?'],'rationale':'Separate context and decomposition detail without changing boundary flows.','split_axes':['abstraction']}
        write_yaml(self.root/'views/manifest.yaml',self.manifest)
        self.assertFalse(self.errors())
        data['boundary_outputs']=['invented output'];write_yaml(self.root/child['source'],data)
        self.assertTrue(any('unbalanced' in e for e in self.errors()))

    def test_hint_basis_is_checked(self):
        self.model['entities'][0]['hints']={'security':[{'text':'Tenant authorization','basis':'invented'}]}
        self.save_model()
        self.assertTrue(any('basis' in e for e in self.errors()))

    def test_path_escape_including_symlinks_is_rejected(self):
        for path in ('../outside.txt','/etc/passwd'):
            with self.assertRaises(ValueError):inside(self.root,path)
        (self.root/'escape').symlink_to(Path(self.tmp.name))
        with self.assertRaises(ValueError):inside(self.root,'escape/outside.txt')

    def test_native_resource_access_and_executable_svg_are_rejected(self):
        for attack in ('!include https://example.com/a.puml','!include /etc/passwd','%getenv("SECRET")','[[https://example.com]]','<img:file:/etc/passwd>'):
            self.assertTrue(safe_puml('@startuml\n'+attack+'\n@enduml'))
        base='<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100" role="img" aria-labelledby="t d"><title id="t">Title</title><desc id="d">Desc</desc>{}</svg>'
        self.assertEqual(check_svg(base.format('<text>Safe &amp; literal</text>')),[])
        for attack in ('<script>alert(1)</script>','<rect onclick="alert(1)"/>','<image href="https://example.com/x"/>','<rect style="fill:url(https://example.com/x)"/>','<text id="t">duplicate</text>'):
            self.assertTrue(check_svg(base.format(attack)))

    def test_unsupported_schema_extensions_are_not_silently_accepted(self):
        self.model['entities'][0]['made_up_auth_guarantee']=True;self.save_model()
        self.assertTrue(self.errors())

    def test_planned_quantity_and_visual_strategy_are_checked(self):
        self.manifest['view_plan']['sequence']['views']=[];write_yaml(self.root/'views/manifest.yaml',self.manifest)
        self.assertTrue(any('view plan' in e for e in self.errors()))
        self.manifest['view_plan']['sequence']['views']=['sequence_fixture']
        self.manifest['views'][0]['visual_strategy']='strict-semantic';write_yaml(self.root/'views/manifest.yaml',self.manifest)
        self.assertTrue(any('visual strategy' in e for e in self.errors()))


if __name__=='__main__':unittest.main()
