import copy,json,sys,unittest,tempfile,shutil,re
from pathlib import Path
from html.parser import HTMLParser
from urllib.parse import urlsplit
import xml.etree.ElementTree as ET
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'archcoder/scripts'))
sys.path.insert(0,str(Path(__file__).resolve().parent))
from make_fixtures import make
from lib.authoring import migrate
from lib.validation import validate_bundle,check_svg
from lib.common import read_yaml,write_yaml
from lib.interactive import annotate
from lib.presentation import enhance
from lib.authoring import load_manifest

class Links(HTMLParser):
 def __init__(self):super().__init__();self.links=[];self.ids=[]
 def handle_starttag(self,tag,attrs):
  d=dict(attrs)
  if 'href' in d:self.links.append(d['href'])
  if 'id' in d:self.ids.append(d['id'])

def example_bundle(name):
 workspace=ROOT/'examples'/name/'docs/architecture/workspace.yaml'
 if workspace.exists():
  revision=read_yaml(workspace).get('latest',{}).get('as-is')
  if revision:return ROOT/'examples'/name/'.cache/archcoder/as-is'
  return ROOT/'examples'/name/'.cache/archcoder/as-is/unrendered'
 return ROOT/'examples'/name/'.cache/architecture-blueprints'

class V3(unittest.TestCase):
 def test_examples_and_links(self):
  for name in [p['name'] for p in read_yaml(ROOT/'examples/projects.yaml')['projects']]:
   root=example_bundle(name)
   if not (root/'manifest.json').exists():self.skipTest('Run examples/manage.py render first')
   m,mf,errors=validate_bundle(root);self.assertEqual(errors,[])
   data=json.loads((root/'manifest.json').read_text());self.assertEqual([g['id'] for g in data['navigation_groups']],['container','component','code'])
   self.assertEqual(sum(v['kind']=='context' for v in mf['views']),1)
   for page in [root/'index.html',*root.glob('views/*.html')]:
    p=Links();p.feed(page.read_text());self.assertEqual(len(p.ids),len(set(p.ids)),str(page))
    for link in p.links:
     if not link or link.startswith('#'):continue
     self.assertNotIn('://',link);self.assertTrue((page.parent/urlsplit(link).path).exists(),(page,link))
   for v in mf['views']:
    for suffix in ['.svg','.dark.svg']:
     svg=(root/'rendered'/(v['id']+suffix)).read_text();self.assertEqual(check_svg(svg),[])
     ids={n.get('data-entity-id') for n in ET.fromstring(svg).iter() if n.get('data-entity-id')}
     self.assertTrue(ids<=set(v['entity_refs']))
     if v['kind'] in ['container','context','component','sequence','er','class','data-flow']:
      # A parent referenced only by the diagram caption is context, not a node.
      source=(root/v['source']).read_text()
      captions={v['alias_map'][a] for a in re.findall(r'^caption \$N_([a-z][a-z0-9_]*)\s*$',source,re.M)}
      self.assertTrue(set(v['entity_refs'])-captions<=ids,(name,v['id'],suffix,ids))
 def test_deployment_views_have_independent_canvases(self):
  count=0
  for name in [p['name'] for p in read_yaml(ROOT/'examples/projects.yaml')['projects']]:
   root=example_bundle(name)
   if not (root/'manifest.json').exists():self.skipTest('Run examples/manage.py render first')
   mf=load_manifest(root)
   for v in mf['views']:
    self.assertNotIn('deployment_views',v)
    if v['kind']!='deployment':continue
    count+=1;page=(root/f"views/{v['id']}.html").read_text()
    self.assertEqual(page.count('class="diagram"'),1)
    self.assertNotIn('deployment-section',page.split('<body',1)[1].split('<script',1)[0])
    source=(root/v['source']).read_text()
    self.assertEqual(v['notation'],'C4 Deployment');self.assertIn('Deployment_Node(',source);self.assertIn('Container(',source)
    self.assertTrue(v['evidence_refs'] or v['requirement_refs'])
    for suffix in ['.svg','.dark.svg']:
     svg=ET.fromstring((root/'rendered'/(v['id']+suffix)).read_text())
     ids={n.get('data-entity-id') for n in svg.iter() if n.get('data-entity-id')}
     self.assertEqual(ids,set(v['entity_refs']))
  self.assertGreater(count,0)
 def test_c4_native_notation_and_clean_canvas(self):
  for name in [p['name'] for p in read_yaml(ROOT/'examples/projects.yaml')['projects']]:
   root=example_bundle(name)
   if not (root/'manifest.json').exists():self.skipTest('Run examples/manage.py render first')
   for view in load_manifest(root)['views']:
    if view['kind'] not in {'context','deployment'}:continue
    for suffix in ['.svg','.dark.svg']:
     source=(root/'rendered'/(view['id']+suffix)).read_text()
     svg=ET.fromstring(source)
     self.assertFalse(any(e.tag.split('}')[-1] in {'image','pattern'} for e in svg.iter()))
     labels=' '.join(' '.join(e.text or '' for e in svg.iter() if e.tag.split('}')[-1]=='text').split())
     self.assertIn('[Software System]' if view['kind']=='context' else '[Container:',labels)
     self.assertIn('Legend',labels)
     authored=(root/view['source']).read_text()
     if re.search(r'\bPerson\(',authored):self.assertIn('[Person]',labels)
     if re.search(r'\bPerson_Ext\(',authored):self.assertIn('[External Person]',labels)
 def test_alias_mapping_not_label_matching(self):
  svg='<svg xmlns="http://www.w3.org/2000/svg"><g data-entity="a"><text>same name</text></g><g data-entity="b"><text>same name</text></g></svg>'
  result=ET.fromstring(annotate(svg,{'id':'v','alias_map':{'a':'one','b':'two'}}))
  self.assertEqual([e.get('data-entity-id') for e in result if e.get('data-entity-id')],['one','two'])
 def test_typed_alias_is_not_entity_id(self):
  svg='<svg xmlns="http://www.w3.org/2000/svg"><g data-node="alias" data-entity="stable_id"/></svg>'
  result=ET.fromstring(annotate(svg,{'id':'v','alias_map':{'alias':'stable_id'}}))
  self.assertEqual(result[0].get('data-entity-id'),'stable_id')
 def test_presentation_retains_native_geometry(self):
  svg='<svg xmlns="http://www.w3.org/2000/svg"><g class="entity" data-entity="a"><rect x="10" y="20" width="120" height="70" fill="#FFFFFF" style="stroke:#000000;stroke-width:1"/></g><g class="link"><path d="M 130 50 L 180 50"/></g></svg>'
  tokens=read_yaml(ROOT/'archcoder/assets/themes/editorial-light.yaml')
  view={'kind':'component','visual_strategy':'presentation','alias_map':{'a':'service'}}
  result=ET.fromstring(enhance(svg,view,{'entities':[{'id':'service','kind':'container'}]},tokens))
  box=result[0][0]
  self.assertEqual([box.get(k) for k in ['x','y','width','height']],['10','20','120','70'])
  self.assertEqual(result[1][0].get('d'),'M 130 50 L 180 50')
  view['notation']='C4 Component'
  self.assertEqual(enhance(svg,view,{},tokens),svg)
  view['visual_strategy']='strict-semantic'
  self.assertEqual(enhance(svg,view,{},tokens),svg)
 def mutation(self,change):
  with tempfile.TemporaryDirectory() as tmp:
   dst=make(Path(tmp)/'fixture',complex=True)
   m=read_yaml(dst/'model/architecture.yaml');mf=load_manifest(dst);change(m,mf)
   write_yaml(dst/'model/architecture.yaml',m);write_yaml(dst/'views/manifest.yaml',mf)
   return validate_bundle(dst)[2]
 def test_process_local_cannot_claim_shared(self):
  def change(m,mf):next(e for e in m['entities'] if e['id']=='worker').update(state_scope='process-local',cross_process_claim=True)
  self.assertTrue(any('cross-process' in e for e in self.mutation(change)))
 def test_bad_navigation_rejected(self):
  self.assertTrue(self.mutation(lambda m,mf:mf.update(entry_entity='missing')))
  self.assertTrue(self.mutation(lambda m,mf:mf['views'][0].update(parent_view=mf['views'][0]['id'])))
 def test_script_in_svg_rejected(self):
  self.assertTrue(check_svg('<svg viewBox="0 0 1 1"><script>alert(1)</script></svg>'))

if __name__=='__main__':unittest.main(verbosity=2)
