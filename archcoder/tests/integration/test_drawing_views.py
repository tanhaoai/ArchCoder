"""Behavioral checks for scoped overviews, logical views and environment layouts."""
import copy
import sys
import tempfile
import unittest
from pathlib import Path
SKILL=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(SKILL/'scripts'),str(SKILL/'tests')]
from make_fixtures import make
from lib.common import read_yaml,write_yaml,STRATEGY_BY_KIND
from lib.validation import validate_bundle
from lib.authoring import migrate,load_layout,load_manifest
from lib.registry import compile_registry
from lib.interactive import publish
from lib.styles import load_tokens

class DrawingViews(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
  self.root=make(Path(self.tmp.name)/'bundle')
  self.model,self.mf,errors=validate_bundle(self.root);self.assertEqual(errors,[])

 def save(self):write_yaml(self.root/'views/manifest.yaml',self.mf)

 def select(self,views):
  self.mf['views']=views
  for kind,plan in self.mf['view_plan'].items():
   selected=[v for v in views if v['kind']==kind]
   plan.update(views=[v['id'] for v in selected],questions=[v['id']+' question' for v in selected],split_axes=['scenario'] if len(selected)>1 else [])
   self.mf['coverage'][kind]={'status':'failed' if selected else 'not-applicable','reason':'Selected by scope'}
  self.save()

 def test_context_only_and_multiple_audience_slices(self):
  context=next(v for v in self.mf['views'] if v['kind']=='context')
  self.select([context]);self.assertEqual(validate_bundle(self.root)[2],[])
  second=copy.deepcopy(context);second.update(id='context_operations',parent_view=context['id'])
  self.select([second,context]) # home lookup must not depend on list order
  self.assertEqual(validate_bundle(self.root)[2],[])
  self.mf['entry_entity']='store';self.save()
  self.assertTrue(any('Homepage must contain' in e for e in validate_bundle(self.root)[2]))

 def test_container_overview_is_linked_directly_from_sidebar(self):
  overview=next(v for v in self.mf['views'] if v['kind']=='container')
  svg='<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 400"><g/></svg>'
  output=self.root/'rendered';output.mkdir(exist_ok=True)
  for vid in [self.mf['home'],overview['id']]:
   (output/(vid+'.svg')).write_text(svg)
  publish(self.root,self.model,self.mf,{},load_tokens(self.root))
  for page,prefix in [(self.root/'index.html',''),(self.root/'views'/(overview['id']+'.html'),'../')]:
   nav=page.read_text().split('<nav ',1)[1].split('</nav>',1)[0]
   self.assertIn('>系统上下文</a>',nav)
   containers=nav.split('data-view-group="container"',1)[1].split('<h3',1)[0]
   self.assertIn(f'href="{prefix}views/{overview["id"]}.html"',containers)
   self.assertIn('>容器图</a>',containers)
   self.assertNotIn('>Derived index</span>',nav)
   self.assertNotIn('ref=entity:store',nav)

 def test_legacy_bundle_can_omit_unselected_new_kinds(self):
  for field in ['coverage','view_plan']:
   for kind in ['landscape','dynamic']:self.mf[field].pop(kind)
  self.save();self.assertEqual(validate_bundle(self.root)[2],[])

 def test_horizontal_deployment_survives_migration(self):
  deployment=next(v for v in self.mf['views'] if v['kind']=='deployment')
  source=self.root/deployment['source'];source.write_text(source.read_text().replace('@startuml','@startuml\nleft to right direction'))
  migrate(self.root)
  view=next(v for v in load_manifest(self.root)['views'] if v['kind']=='deployment')
  self.assertEqual(load_layout(self.root,view)['constraints']['direction'],'left-to-right')
  self.assertEqual(validate_bundle(self.root)[2],[])

 def test_landscape_home_and_dynamic_navigation(self):
  context=copy.deepcopy(next(v for v in self.mf['views'] if v['kind']=='context'))
  landscape=copy.deepcopy(context);landscape.update(id='landscape_overview',kind='landscape',notation='C4 Landscape',visual_strategy=STRATEGY_BY_KIND['landscape'])
  dynamic=copy.deepcopy(next(v for v in self.mf['views'] if v['kind']=='sequence'))
  dynamic.update(id='dynamic_search',kind='dynamic',notation='UML Communication',visual_strategy=STRATEGY_BY_KIND['dynamic'],parent_view=landscape['id'])
  self.mf.update(home=landscape['id']);self.select([landscape,context,dynamic])
  self.assertEqual(validate_bundle(self.root)[2],[])
  # Publication must expose non-home context slices and dynamic views in the catalog.
  for v in self.mf['views']:
   path=self.root/f"rendered/{v['id']}.svg";path.parent.mkdir(exist_ok=True)
   path.write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 400"><g><text x="20" y="150">Fixture</text></g></svg>')
  publish(self.root,self.model,self.mf,{},load_tokens(self.root))
  page=(self.root/'index.html').read_text()
  self.assertIn('views/context_fixture.html',page)
  self.assertIn('views/dynamic_search.html',page)
  self.assertNotIn('views/landscape_overview.html',page)
  self.mf['view_plan'].pop('dynamic');self.save()
  self.assertTrue(any('selected kind needs view_plan' in e for e in validate_bundle(self.root)[2]))

 def test_landscape_shared_relations_omit_protocol(self):
  view={'id':'landscape','kind':'landscape','alias_map':{'api':'api','worker':'worker'},'relation_refs':['api_worker']}
  self.model['relations'][0]['technology']='gRPC'
  content=compile_registry(self.root,self.model,view).read_text()
  self.assertIn('Rel(api, worker,',content);self.assertNotIn('gRPC',content)

if __name__=='__main__':unittest.main()
