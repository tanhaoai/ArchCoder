import copy
from pathlib import Path
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET

SKILL=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(SKILL/'scripts'),str(SKILL/'tests')]
from data_model_fixture import create_data_demo
from lib import workspace as ws, data_model, diagram_policy, plantuml_renderer
from lib.common import read_yaml
from lib.validation import validate_bundle, schema_errors
from lib.references import catalog
from lib.styles import load_tokens
from lib.interactive import annotate

class DataModelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory();cls.addClassCleanup(cls.tmp.cleanup)
        cls.repo=create_data_demo(Path(cls.tmp.name)/'repo');cls.author=ws.workspace(cls.repo)/'as-is'
        cls.model,cls.manifest,errors=validate_bundle(cls.author);assert not errors,errors
        cls.ledger=read_yaml(cls.author/'coverage.yaml')

    def test_persistent_storage_cannot_be_waived_or_covered_by_a_class(self):
        for choice in ['not-applicable','covered-by-other','unassessed']:
            ledger=copy.deepcopy(self.ledger);ledger['diagram_assessments']['er']['decision']=choice
            errors,_,_=diagram_policy.check(ledger,self.model,self.manifest)
            self.assertTrue(any('persistent storage requires' in e for e in errors),errors)
        ledger=copy.deepcopy(self.ledger);ledger['obligations'][1]['diagram_needs'].remove('er')
        errors,_,_=diagram_policy.check(ledger,self.model,self.manifest)
        self.assertTrue(any('requires er in diagram_needs' in e for e in errors))

    def test_unknown_or_transient_storage_requires_inspection(self):
        ledger=copy.deepcopy(self.ledger);store=ledger['discovery'][-1];store.pop('persistence')
        _,gaps,_=diagram_policy.check(ledger,self.model,self.manifest)
        self.assertTrue(any(g['id']=='store sqlite' for g in gaps))
        store['persistence']='transient';store['evidence_refs']=[]
        errors,_,_=diagram_policy.check(ledger,self.model,self.manifest)
        self.assertTrue(any('transient storage needs' in e for e in errors))
        self.assertTrue(any('classification requires' in e for e in errors))

    def test_details_validated_and_carried_into_comparison_semantics(self):
        records=catalog(self.author,self.model,self.manifest)
        self.assertEqual(len(records['entity:stored_orders']['semantic']['data_model']['fields']),4)
        self.assertEqual(records['relation:order_customer']['semantic']['data_model']['on_delete'],'RESTRICT')
        changed=copy.deepcopy(self.model);changed['relations'][-1]['data_model']['from_fields']=['missing']
        self.assertTrue(any('registered table fields' in e for e in data_model.check(changed)))
        changed=copy.deepcopy(self.model);changed['relations'][-1]['data_model']['relationship_type']='logical'
        self.assertTrue(any('cannot assert' in e for e in data_model.check(changed)))
        changed=copy.deepcopy(self.model);changed['entities'][-1]['data_model']['fields'][0]['nullable']='unknown'
        self.assertTrue(any('unknown nullability' in e for e in data_model.check(changed)))
        changed['entities'][-1]['data_model']['fields'][0]['nullable']='maybe'
        self.assertTrue(schema_errors(changed,'architecture'))

    def test_partial_details_keep_a_coverage_gap(self):
        model=copy.deepcopy(self.model);model['entities'][-1]['data_model'].update(completeness='partial',gaps=['Expression index not inspected'])
        errors,gaps,rows=diagram_policy.check(self.ledger,model,self.manifest)
        self.assertFalse(errors,errors);self.assertTrue(any('Expression index' in str(g) for g in gaps))
        self.assertTrue(next(r for r in rows if r['kind']=='er')['mandatory'])

    def test_native_projection_preserves_keys_cardinality_and_click_targets(self):
        view=next(v for v in self.manifest['views'] if v['kind']=='er')
        svg=ET.fromstring(annotate(plantuml_renderer.render(self.author,self.model,view,load_tokens(self.author)),view))
        text=' '.join(n.text or '' for n in svg.iter() if n.tag.endswith('text'))
        self.assertIn('PK',text);self.assertIn('FK',text);self.assertIn('customer_id',text)
        self.assertNotIn('note :',text);self.assertNotIn('name :',text)
        keys={n.get('data-ref-key') for n in svg.iter()}
        self.assertIn('entity:stored_orders',keys);self.assertIn('relation:order_customer',keys)
        registry=(self.author/'generated/storage-registry.puml').read_text()
        self.assertIn('stored_orders }o--|| customers',registry)
        self.assertIn('* customer_id : INTEGER <<FK>>',registry)

if __name__=='__main__':unittest.main()
