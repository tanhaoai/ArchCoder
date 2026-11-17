"""Browser checks for independent findings and portable handling decisions."""
import copy,json,os,re,shutil,tempfile,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]

@unittest.skipUnless(os.environ.get('ARCHCODER_BROWSER_TESTS')=='1','Requires generated demo and permitted Chromium')
class FindingInteraction(unittest.TestCase):
    def test_independent_findings_and_cross_browser_decisions(self):
        from playwright.sync_api import sync_playwright
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/'reader'
            for mode in ('to-be','as-is'):
                shutil.copytree(ROOT/'examples/archcoder-demo/.cache/archcoder'/mode,root/mode)
            for path in root.rglob('*.html'):
                html=path.read_text();match=re.search(r'(<script[^>]*id="architecture-data"[^>]*>)(.*?)(</script>)',html,re.S)
                if not match:continue
                data=json.loads(match[2])
                for pair in data.get('workflow',{}).get('pairs',[]):
                    original=next(d for d in pair['differences'] if d.get('review_id')=='async_delivery' or d.get('id')=='async_delivery' or d['target']==['local:checkout:send'])
                    item=copy.deepcopy(original);item.update(difference_id='browser_second_property',decision_key='finding:browser_second_property',attribute='幂等处理',status='unknown',summary='缺少并发验证',criterion_refs=['req_unique/ac_unique'])
                    pair['differences'].append(item)
                path.write_text(html[:match.start(2)]+json.dumps(data,ensure_ascii=False).replace('<','\\u003c')+html[match.end(2):])
            with sync_playwright() as p:
                browser=p.chromium.launch();context=browser.new_context();page=context.new_page()
                page.goto((root/'as-is/views/checkout.html').as_uri());page.locator('#ac-compare').check();page.locator('[data-filter=all]').click()
                frame=page.frame_locator('.ac-pair-cell[data-mode="as-is"] iframe')
                frame.locator('.light-diagram [data-ref-key="local:checkout:send"]').first.click()
                self.assertEqual(page.locator('#detail h2').inner_text(),'选择要核查的属性')
                self.assertEqual(page.locator('#detail .ac-difference').count(),2)
                page.locator('#detail .ac-difference').filter(has_text='幂等处理').click()
                self.assertIn('幂等处理',page.locator('#detail h2').inner_text())
                page.get_by_role('button',name='消除此提醒',exact=True).click()
                self.assertTrue(page.locator('#ac-differences .ac-difference').filter(has_text='同步/异步差异').count())
                with page.expect_download() as event:page.get_by_role('button',name='导出提醒处理',exact=True).click()
                packet=json.loads(Path(event.value.path()).read_text());self.assertEqual(len(packet['decisions']),1)
                self.assertEqual(packet['decisions'][0]['signature'],'finding:browser_second_property')
                fresh=browser.new_context();other=fresh.new_page();other.goto((root/'as-is/views/checkout.html').as_uri())
                other.locator('#ac-compare').check();other.locator('[data-filter=all]').click()
                self.assertTrue(other.locator('#ac-differences .ac-difference').filter(has_text='幂等处理').count())
                other.locator('input[type=file]').set_input_files({'name':'decisions.json','mimeType':'application/json','buffer':json.dumps(packet).encode()})
                other.get_by_text('已导入 1 项提醒处理；审查结论未改变。').wait_for()
                self.assertEqual(other.locator('#ac-differences .ac-difference').filter(has_text='幂等处理').count(),0)
                other.locator('#ac-handled > summary').click();other.get_by_role('button',name='恢复提醒',exact=True).click()
                self.assertTrue(other.locator('#ac-differences .ac-difference').filter(has_text='幂等处理').count())
                packet['decisions'][0]['signature']='finding:obsolete'
                other.locator('input[type=file]').set_input_files({'name':'stale.json','mimeType':'application/json','buffer':json.dumps(packet).encode()})
                other.get_by_text('未导入：处理记录的依据已变化或格式无效，请重新核查').wait_for()
                browser.close()
