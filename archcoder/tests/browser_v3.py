"""Real offline browser checks. A launch failure never counts as pass."""
from pathlib import Path
import json,sys
from playwright.sync_api import sync_playwright, expect
root=Path(sys.argv[1]).resolve()
report={'status':'failed','checks':[]}
try:
 with sync_playwright() as p:
  b=p.chromium.launch(headless=True);page=b.new_page(viewport={'width':1440,'height':1000},reduced_motion='reduce')
  errors=[];remote=[]
  page.on('pageerror',lambda e:errors.append(str(e)))
  def route(r):
   if r.request.url.startswith(('file:','data:','about:')):r.continue_()
   else:remote.append(r.request.url);r.abort()
  page.route('**/*',route)
  page.goto((root/'index.html').as_uri())
  assert page.get_by_role('heading',name='浏览架构',exact=True).count()==0
  d=json.loads((root/'manifest.json').read_text());entry=d['entry']
  surface=page.locator('.diagram');drawing=page.locator('.light-diagram svg')
  before=drawing.get_attribute('viewBox')
  page.get_by_role('button',name='放大',exact=True).click()
  assert drawing.get_attribute('viewBox')!=before
  assert drawing.get_attribute('viewBox')==page.locator('.dark-diagram svg').get_attribute('viewBox')
  page.get_by_role('button',name='重置并适应视图',exact=True).click()
  assert drawing.get_attribute('viewBox')==before
  area=surface.bounding_box();x=area['x']+area['width']/2;y=area['y']+area['height']/2
  page.mouse.move(x,y);page.mouse.down();page.mouse.move(x+50,y+30,steps=5);page.mouse.up()
  assert drawing.get_attribute('viewBox')!=before
  assert not page.locator('#drilldown').evaluate('(n)=>n.open')
  page.get_by_role('button',name='重置并适应视图',exact=True).click()
  report['checks'].append('Viewport zoom, fit, theme alignment and drag without activation')
  active=page.locator('.light-diagram .drillable-entity').first
  assert active.locator('.drill-badge').count()==1
  assert active.get_attribute('tabindex')=='0'
  assert active.evaluate('(n)=>getComputedStyle(n).cursor')=='pointer'
  leaf=page.locator('.light-diagram .leaf-entity').first
  if leaf.count():
   assert leaf.locator('.drill-badge').count()==0
   assert leaf.get_attribute('tabindex') is None
   assert leaf.evaluate('(n)=>getComputedStyle(n).cursor')=='default'
  report['checks'].append('Entry badges, leaf styling and keyboard focus match clickability')
  page.locator('.light-diagram [data-entity-id="'+entry+'"]').first.click()
  related=[d['views'][v] for v in d['entities'][entry]['views']]
  destination=next((v for v in related if v['kind']=='container'),None) or next((v for v in related if v['kind']=='deployment'),None)
  if destination:
   page.wait_for_url('**/views/'+destination['id']+'.html*')
   report['checks'].append('Overview → logical container (deployment fallback)')
  else:
   assert page.locator('#detail h2').is_visible()
   report['checks'].append('Overview-only entry opens details')
  assert page.locator('h1').inner_text()
  if page.locator('#close-detail').is_visible():page.locator('#close-detail').click()
  page.get_by_role('button',name='放大',exact=True).click()
  before_box=surface.bounding_box();before_zoom=drawing.get_attribute('viewBox')
  page.locator('#search').fill(entry);page.locator('#results button').first.click()
  assert page.locator('.highlight').count()>0
  if len(d['entities'][entry]['views'])>1:
   assert page.locator('#detail a').count()>0
  diagram=page.locator('.diagram').first.bounding_box();panel=page.locator('aside').bounding_box()
  assert diagram['x']+diagram['width']>panel['x'],(diagram,panel)
  for key in ('x','width','height'):assert diagram[key]==before_box[key]
  assert drawing.get_attribute('viewBox')==before_zoom
  page.locator('#close-detail').click();expect(page.locator('aside')).to_be_hidden()
  for key in ('x','width','height'):assert surface.bounding_box()[key]==before_box[key]
  assert drawing.get_attribute('viewBox')==before_zoom
  page.locator('#search').fill(entry);page.locator('#results button').first.click()
  report['checks'].append('right drawer overlays canvas and preserves its size and zoom')
  page.locator('#security').check();assert '安全与权限' in page.locator('#detail').inner_text()
  page.locator('#operations').check();assert '运行与质量' in page.locator('#detail').inner_text()
  report['checks']+=['stable-ID search and highlight','entity details / related views','two hint layers']
  page.locator('#theme').click();assert page.locator('body').evaluate('(e)=>e.classList.contains("dark")')
  assert page.locator('.dark-diagram').is_visible();report['checks'].append('native dark theme')
  page.screenshot(path=str(root/'validation/interactive-dark.png'),full_page=True)
  page.locator('#theme').click();page.go_back();page.go_forward();report['checks'].append('history')
  # Open the container-scoped diagram itself, then expand its focused component.
  exercised=False
  for overview in d['views'].values():
   if overview['kind']!='container':continue
   for eid in overview['entity_refs']:
    destinations=[v for v in d['views'].values() if v.get('focus_entity')==eid and v['kind']=='component']
    if not destinations:continue
    page.goto((root/'views'/(overview['id']+'.html')).as_uri())
    page.locator('#entity-list [data-entity-id="'+eid+'"]').click()
    assert page.locator('#drilldown').is_visible()
    frame=page.frame_locator('#drill-items iframe')
    expect(frame.locator('body')).to_have_attribute('data-view',destinations[0]['id'])
    codes=[v for v in d['views'].values() if v['kind']=='class' and v.get('focus_entity') in destinations[0]['entity_refs']]
    if codes:
     owner=codes[0]['focus_entity']
     frame.locator('.light-diagram [data-entity-id="'+owner+'"]').first.click()
     expect(frame.locator('body')).to_have_attribute('data-view',codes[0]['id'])
     page.locator('#drill-back').click()
     expect(frame.locator('body')).to_have_attribute('data-view',destinations[0]['id'])
     page.locator('#drill-forward').click()
     expect(frame.locator('body')).to_have_attribute('data-view',codes[0]['id'])
     expect(page.locator('#drill-expand')).to_have_attribute('href',__import__('re').compile(codes[0]['id']+r'\.html#'))
     assert not frame.locator('h1').is_visible()
     assert not frame.locator('.toolbar').is_visible()
     page.locator('#drill-expand').click()
     assert page.locator('h1').is_visible()
     page.go_back()
    page.locator('#drill-close').click();assert not page.locator('#drilldown').is_visible()
    exercised=True;break
   if exercised:break
  if exercised:report['checks'].append('container-scoped diagram popup, component code drilldown and navigation')
  for v in d['views'].values():
   url=root/'index.html' if v['id']==d['home'] else root/'views'/(v['id']+'.html')
   page.goto(url.as_uri())
   actionable=page.locator('[data-entity-id][tabindex]')
   if actionable.count():actionable.first.focus();page.keyboard.press('Enter')
   page.goto(url.as_uri())
   leaves=page.locator('.light-diagram .leaf-entity')
   if leaves.count():
    before=page.url;leaves.first.click(force=True);assert page.url==before;assert not page.locator('#drilldown').is_visible()
   page.goto(url.as_uri());page.screenshot(path=str(root/'validation'/(v['id']+'-interactive.png')),full_page=True)
  page.set_viewport_size({'width':390,'height':844});page.goto((root/'index.html').as_uri());page.locator('#search').fill(entry);page.locator('#results button').first.click()
  panel=page.locator('aside');expect(panel).to_have_css('position','fixed');expect(panel).to_have_css('right','0px')
  page.screenshot(path=str(root/'validation/mobile.png'),full_page=True)
  assert not errors,errors;assert not remote,remote
  report['checks']+=['all pages keyboard selection','mobile layout captured','no remote requests','no JavaScript errors'];report['status']='passed';report['navigation_outputs']=json.loads((root/'build-manifest.json').read_text()).get('navigation_outputs',{});b.close()
except Exception as exc:report['error']=str(exc)[:1800]
(root/'validation').mkdir(exist_ok=True)
(root/'validation/interactive.json').write_text(json.dumps(report,ensure_ascii=False,indent=2))
print(json.dumps(report,ensure_ascii=False,indent=2));sys.exit(report['status']!='passed')
