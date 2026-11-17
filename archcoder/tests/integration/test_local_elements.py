"""Real native-renderer coverage for addressable messages, branches, states and fields."""
import sys,tempfile,unittest
from pathlib import Path
import xml.etree.ElementTree as ET
SKILL=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(SKILL/'scripts'));sys.path.insert(0,str(SKILL/'tests'))
from make_fixtures import make
from lib.authoring import migrate,load_manifest
from lib.common import read_yaml,write_yaml
from lib.validation import validate_bundle,check_svg
from lib.styles import load_tokens
from lib import plantuml_renderer,typed_svg_renderer
from lib.interactive import annotate
from lib.preview import decorate

class NativeElementTests(unittest.TestCase):
 def test_c4_hyperlink_text_uses_theme_contrast_color(self):
  tokens=read_yaml(SKILL/'assets/themes/technical-dark.yaml')
  view={'id':'contrast','kind':'context','mode':'as-is','visual_strategy':'strict-semantic','title':'Contrast','notation':'C4 Context','scope':'Regression'}
  native='<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 50"><a href="#relation_call"><text fill="#0000FF">Call</text></a></svg>'
  result=ET.fromstring(decorate(native,view,tokens))
  label=next(n for n in result.iter() if n.text=='Call')
  self.assertEqual(label.get('fill'),tokens['accent'])
 def test_typed_flow_labels_share_clickable_identity_with_the_edge(self):
  with tempfile.TemporaryDirectory() as temp:
   root=make(Path(temp)/'bundle');migrate(root);model=read_yaml(root/'model/architecture.yaml')
   view=next(v for v in load_manifest(root)['views'] if v['kind']=='data-flow')
   source=read_yaml(root/view['source']);view['elements']=[{'id':f['id'],'kind':'flow','label':f['data'],'evidence_refs':['ev_spec']} for f in source['flows']]
   svg=ET.fromstring(annotate(typed_svg_renderer.render(root,model,view,load_tokens(root)),view))
   for flow in source['flows']:
    labels=[n for n in svg.iter() if n.get('data-flow-label')==flow['id']]
    self.assertEqual(len(labels),1)
    self.assertEqual(labels[0].get('data-ref-key'),'local:'+view['id']+':'+flow['id'])
    self.assertTrue(any(n.tag.endswith('text') for n in labels[0]))
    rect=next(n for n in labels[0] if n.tag.endswith('rect'))
    self.assertEqual(rect.get('fill'),'none')
    self.assertEqual(rect.get('pointer-events'),'all')
 def test_each_local_construct_is_addressable_after_native_rendering(self):
  with tempfile.TemporaryDirectory() as temp:
   root=make(Path(temp)/'bundle');migrate(root);model=read_yaml(root/'model/architecture.yaml');mf=load_manifest(root)
   replacements={
    'sequence':[('search(query)','request','message'),('result available','available','branch')],
    'state':[('"Pending"','pending_name','state'),('execute [enabled]','execute','transition')],
    'activity':[('Validate query','validate','activity'),('valid?','valid','branch')],
    'class':[('search(query)','search_method','field')],
    'er':[('status : TEXT','status_field','field')],
   }
   for kind,items in replacements.items():
    view=next(v for v in mf['views'] if v['kind']==kind);source=(root/view['source']).read_text();elements=[]
    for original,eid,ekind in items:
     replacement='"$L_'+eid+'"' if original.startswith('"') else '$L_'+eid
     self.assertIn(original,source)
     source=source.replace(original,replacement,1)
     label='step > stop & count < 2' if eid=='valid' else original.strip('"')
     elements.append({'id':eid,'kind':ekind,'label':label,'evidence_refs':['ev_spec']})
    view['title']=kind;view['elements']=elements;(root/view['source']).write_text(source)
    tokens=load_tokens(root)
    svg=annotate(decorate(plantuml_renderer.render(root,model,view,tokens),view,tokens),view)
    self.assertEqual(check_svg(svg),[],kind)
    keys={n.get('data-ref-key') for n in ET.fromstring(svg).iter()}
    for e in elements:self.assertIn('local:'+view['id']+':'+e['id'],keys,(kind,e['id']))
    if kind=='activity':
     text=' '.join(n.text or '' for n in ET.fromstring(svg).iter() if n.tag.split('}')[-1]=='text')
     self.assertIn('step > stop & count < 2',text)
     self.assertNotIn('&gt;',text)
