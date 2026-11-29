"""Browser acceptance for data-model details, transparent flows and source gutters."""
import os
from pathlib import Path
import sys
import tempfile
import unittest

SKILL=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(SKILL/'scripts'),str(SKILL/'tests')]

@unittest.skipUnless(os.environ.get('ARCHCODER_BROWSER_TESTS')=='1','Requires permitted Chromium')
class DataModelReader(unittest.TestCase):
    def test_details_sources_and_transparent_flow_labels(self):
        from data_model_fixture import create_data_demo, DDL
        from lib import workspace as ws
        from playwright.sync_api import expect, sync_playwright
        with tempfile.TemporaryDirectory() as temp:
            configured=os.environ.get('ARCHCODER_DATA_DEMO')
            repo=Path(configured).resolve() if configured else create_data_demo(Path(temp)/'repo')
            if not configured:
                for mode in ws.MODES:ws.render(repo,mode,no_browser=True)
            else:ws.refresh(repo)
            build=repo/'.cache/archcoder/as-is'
            (SKILL.parents[0]/'output/playwright').mkdir(parents=True,exist_ok=True)
            with sync_playwright() as p:
                browser=p.chromium.launch();page=browser.new_page(viewport={'width':1600,'height':1000})
                errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
                page.add_init_script("Object.defineProperty(navigator,'clipboard',{value:{writeText:async text=>{window.__copied=text}}})")
                page.goto((build/'views/storage.html').as_uri())
                self.assertEqual('数据模型图 · 订单与客户',page.title())
                self.assertEqual('订单与客户',page.locator('nav a[aria-current="page"]').inner_text())
                page.screenshot(path=str(SKILL.parents[0]/'output/playwright/data-model-diagram.png'))
                page.locator('.light-diagram [data-entity-id="stored_orders"]').first.click()
                self.assertIn('可选备注',page.locator('#detail .ac-data-model').inner_text())
                self.assertIn('orders_customer',page.locator('#detail .ac-data-model').inner_text())
                self.assertIn("CHECK (status",page.locator('#detail .ac-data-model').inner_text())
                page.get_by_role('button',name='复制定位信息',exact=True).click()
                self.assertIn('entity:stored_orders',page.evaluate('window.__copied'))
                page.locator('#detail').screenshot(path=str(SKILL.parents[0]/'output/playwright/data-model-table.png'))
                relation=page.locator('.light-diagram g.link[data-ref-key="relation:order_customer"]')
                point=relation.locator('path').first.evaluate('e=>{const p=e.getPointAtLength(e.getTotalLength()/2),s=new DOMPoint(p.x,p.y).matrixTransform(e.getScreenCTM());return {x:s.x,y:s.y}}')
                page.mouse.click(point['x'],point['y'])
                text=page.locator('#detail .ac-data-model').inner_text()
                for expected in ['RESTRICT','CASCADE','FOREIGN KEY','关联规则']:self.assertIn(expected,text)
                page.get_by_text('源码证据',exact=True).click()
                page.locator('#detail summary:visible').filter(has_text='schema.sql:').click()
                source=page.locator('#detail .ac-source:visible')
                self.assertEqual(source.locator('.ac-source-number').first.inner_text(),'1')
                self.assertEqual(source.locator('.ac-source-text').first.inner_text(),'PRAGMA foreign_keys = ON;')
                self.assertEqual(source.locator('.ac-source-text').last.text_content(),'\t-- preserved tab')
                self.assertTrue(source.evaluate('e=>e.scrollWidth>e.clientWidth'))
                before=source.locator('.ac-source-number').first.bounding_box()['x']
                source.evaluate('e=>e.scrollLeft=180')
                self.assertAlmostEqual(before,source.locator('.ac-source-number').first.bounding_box()['x'],delta=1)
                page.get_by_role('button',name='复制代码',exact=True).click()
                self.assertEqual(page.evaluate('window.__copied'),DDL.rstrip('\n'))
                copied=source.evaluate('''view=>{const codes=view.querySelectorAll('.ac-source-text'),r=document.createRange();r.setStart(codes[0].firstChild,0);r.setEnd(codes[1].firstChild,6);const s=getSelection();s.removeAllRanges();s.addRange(r);const data=new DataTransfer();view.dispatchEvent(new ClipboardEvent('copy',{bubbles:true,cancelable:true,clipboardData:data}));s.removeAllRanges();return data.getData('text/plain');}''')
                self.assertEqual(copied,DDL.splitlines()[0]+'\nCREATE')
                page.get_by_role('button',name='自动换行',exact=True).click()
                self.assertLessEqual(source.evaluate('e=>e.scrollWidth-e.clientWidth'),1)
                page.locator('#detail').screenshot(path=str(SKILL.parents[0]/'output/playwright/source-evidence.png'))
                page.get_by_role('button',name='查看完整代码',exact=True).click()
                frame=page.frame_locator('#ac-code-dialog iframe')
                # The full-file reader retains actual line anchors and escaped content.
                frame.locator('#L13').wait_for();self.assertEqual(frame.locator('#L13 code').text_content(),'\t-- preserved tab')
                self.assertIsNone(frame.locator('body').evaluate('()=>window.bad'))
                frame.locator('#copy').click();self.assertEqual(frame.locator('body').evaluate('()=>window.__copied'),DDL)
                frame.locator('#line').fill('8');frame.locator('#jump button').click()
                self.assertEqual(frame.locator(':target').get_attribute('id'),'L8')
                frame.locator('#wrap').click();self.assertLessEqual(frame.locator('.code').evaluate('e=>e.scrollWidth-e.clientWidth'),1)
                page.screenshot(path=str(SKILL.parents[0]/'output/playwright/source-full-file.png'))
                # Keep the full-source pane shorter than the 14-line fixture.
                def check_scroll(tab, document):
                    pane = document.locator('.code')
                    self.assertTrue(pane.evaluate('e=>e.scrollHeight>e.clientHeight'))
                    pane.hover()
                    tab.mouse.wheel(0, -2000)
                    expect(document.locator('#L1')).to_be_in_viewport()
                    tab.mouse.wheel(0, 2000)
                    expect(document.locator('.line').last).to_be_in_viewport()
                    self.assertGreater(pane.evaluate('e=>e.scrollTop'), 0)
                    tab.mouse.wheel(0, -2000)
                    expect(document.locator('#L1')).to_be_in_viewport()
                page.set_viewport_size({'width':1000,'height':300})
                check_scroll(page, frame)
                with page.expect_popup() as popup:
                    page.locator('#ac-code-dialog a[target="_blank"]').click()
                standalone = popup.value
                standalone.set_viewport_size({'width':480,'height':300})
                check_scroll(standalone, standalone)
                standalone.close()
                page.set_viewport_size({'width':1600,'height':1000})
                page.locator('#ac-code-dialog').get_by_role('button',name='关闭',exact=True).click()
                page.locator('#ac-compare').check()
                actual=page.frame_locator('.ac-pair-cell[data-mode="as-is"] iframe')
                actual.locator('.light-diagram [data-entity-id="stored_orders"]').first.click()
                page.locator('#ac-comparison-analysis .ac-data-model').first.wait_for()
                self.assertEqual(page.locator('#ac-comparison-analysis .ac-data-model').count(),2)
                self.assertNotIn('data_model',page.locator('#ac-comparison-analysis .ac-field-table').first.inner_text())
                # Old snapshots remain readable without their prefixed line numbers entering code.
                self.assertEqual(page.evaluate("ArchCoderSource.lines({excerpt_start:10,excerpt:'10: 123: value\\n11: \\tindent'})"),[{'number':10,'text':'123: value'},{'number':11,'text':'\tindent'}])
                page.goto((build/'views/payloads.html').as_uri())
                for theme in ['light','dark']:
                    if theme=='dark':page.locator('#theme').click()
                    layer=page.locator('.'+theme+'-diagram')
                    rect=layer.locator('[data-flow-label="request"] rect')
                    self.assertEqual(rect.evaluate('e=>getComputedStyle(e).fill'),'none')
                    self.assertEqual(rect.evaluate('e=>getComputedStyle(e).pointerEvents'),'all')
                    layer.locator('[data-flow-label="request"] text').first.click()
                    self.assertIn('订单标识与金额',page.locator('#detail h2').inner_text())
                page.screenshot(path=str(SKILL.parents[0]/'output/playwright/transparent-flow.png'))
                page.set_viewport_size({'width':390,'height':844})
                page.goto((build/'views/storage.html').as_uri())
                # On narrow screens use the same accessible element index.
                page.locator('.ac-element-index > summary').click()
                page.locator('[data-reference="entity:stored_orders"]').click()
                self.assertTrue(page.locator('#detail .ac-data-model').is_visible())
                self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth-innerWidth'),1)
                self.assertFalse(errors,errors)
                browser.close()

if __name__=='__main__':unittest.main()
