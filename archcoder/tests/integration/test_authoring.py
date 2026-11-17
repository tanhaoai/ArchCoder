import sys,tempfile,unittest
from pathlib import Path
SKILL=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(SKILL/'scripts'));sys.path.insert(0,str(SKILL/'tests'))
from make_fixtures import make
from lib.authoring import migrate,load_manifest,load_layout,hashes,LAYOUT_LINE
from lib.common import read_yaml,write_yaml
from lib.validation import validate_bundle
from lib.styles import load_tokens

class AuthoringTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
  self.root=make(Path(self.tmp.name)/'bundle')
 def test_migration_keeps_semantics_and_ids(self):
  model,old,errors=validate_bundle(self.root);self.assertFalse(errors)
  originals={v['id']:(read_yaml(self.root/v['source']) if v['kind']=='data-flow' else (self.root/v['source']).read_text()) for v in old['views']}
  migrate(self.root);m,new,errors=validate_bundle(self.root);self.assertEqual(errors,[])
  self.assertEqual(model,m);self.assertEqual([v['id'] for v in old['views']],[v['id'] for v in new['views']])
  self.assertFalse((self.root/'views/manifest.yaml').exists())
  for v in new['views']:
   if v['kind']=='data-flow':
    old_data=originals[v['id']];old_data.pop('layout',None)
    self.assertEqual(old_data,read_yaml(self.root/v['source']))
   else:
    # Only extracted layout lines and blank space may change.
    normalize=lambda x:[line for line in LAYOUT_LINE.sub('',x).splitlines() if line.strip()]
    self.assertEqual(normalize(originals[v['id']]),normalize((self.root/v['source']).read_text()))
 def test_layout_change_is_separate_and_unsupported_rejected(self):
  migrate(self.root);model,mf,errors=validate_bundle(self.root);self.assertFalse(errors)
  v=next(v for v in mf['views'] if v['kind']=='deployment');tokens=load_tokens(self.root)
  before=hashes(self.root,model,v,tokens);p=self.root/v['layout_source'];layout=read_yaml(p)
  layout['constraints']['ranksep']=85;write_yaml(p,layout)
  after=hashes(self.root,model,v,tokens)
  self.assertEqual(before['content'],after['content']);self.assertNotEqual(before['layout'],after['layout'])
  layout['constraints']['x']=50;write_yaml(p,layout)
  with self.assertRaisesRegex(ValueError,'Unsupported'):load_layout(self.root,v)
 def test_rename_preserves_navigation_identity(self):
  migrate(self.root);model,mf,errors=validate_bundle(self.root);self.assertFalse(errors)
  v=mf['views'][0];path=self.root/Path(v['source']).parent/'view.yaml'
  d=read_yaml(path);d['description_name']='改名后的视图';write_yaml(path,d)
  _,new,errors=validate_bundle(self.root);self.assertFalse(errors)
  self.assertEqual(new['views'][0]['id'],v['id']);self.assertTrue(new['views'][0]['title'].endswith('改名后的视图'))

 def test_page_pairing_field_is_rejected(self):
  migrate(self.root);mf=load_manifest(self.root)
  view=next(v for v in mf['views'] if v['kind']=='container')
  view['deployment_views']=['deployment']
  write_yaml(self.root/Path(view['source']).parent/'view.yaml',view)
  self.assertTrue(any('deployment_views' in e for e in validate_bundle(self.root)[2]))

if __name__=='__main__':unittest.main()
