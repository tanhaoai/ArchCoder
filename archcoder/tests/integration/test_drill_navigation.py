"""Opt-in browser regressions against both modes of the published order demo."""
import json
import os
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
DEMO_BUILDS = ROOT/'examples/archcoder-demo/.cache/archcoder'


@unittest.skipUnless(os.environ.get('ARCHCODER_BROWSER_TESTS') == '1', 'Requires generated examples and permitted Chromium')
class DrillNavigation(unittest.TestCase):
    def test_sidebar_scroll_survives_offline_navigation(self):
        from playwright.sync_api import sync_playwright, expect
        with sync_playwright() as p:
            browser = p.chromium.launch()
            page = browser.new_page(viewport={'width': 1440, 'height': 460})
            page.goto((DEMO_BUILDS/'as-is'/'index.html').as_uri())
            nav = page.locator('nav')
            target = nav.locator('a').last
            target.scroll_into_view_if_needed()
            offset = nav.evaluate('(element) => element.scrollTop')
            self.assertGreater(offset, 0)
            target.click()
            expect(nav).to_have_js_property('scrollTop', offset)
            browser.close()

    def test_context_entry_and_corner_legend(self):
        from playwright.sync_api import sync_playwright, expect
        with sync_playwright() as p:
            browser = p.chromium.launch()
            page = browser.new_page(viewport={'width': 1440, 'height': 1000})
            errors = []
            page.on('pageerror', lambda e: errors.append(str(e)))
            for mode in ('as-is', 'to-be'):
                build = DEMO_BUILDS/mode
                data = json.loads((build/'manifest.json').read_text())
                target = next(v['id'] for v in data['views'].values() if v['kind'] == 'container' and data['entry'] in v['entity_refs'])
                url = (build/'index.html').as_uri()
                for dark in (False, True):
                    for action in ('arrow', 'double', 'keyboard'):
                        with self.subTest(mode=mode, dark=dark, action=action):
                            page.goto(url)
                            page.evaluate('(dark)=>{if(document.body.classList.contains("dark")!==dark)document.getElementById("theme").click()}', dark)
                            theme = '.dark-diagram' if dark else '.light-diagram'
                            node = page.locator(theme+' .drillable-entity').first
                            if action == 'arrow':
                                node.locator('.drill-badge').click()
                            elif action == 'double':
                                node.dblclick(delay=70)
                            else:
                                node.locator('.drill-badge').focus()
                                page.keyboard.press('Enter')
                            page.wait_for_url('**/views/'+target+'.html*')
                            self.assertEqual(page.locator('body').get_attribute('data-view'), target)
                for width in (1440, 390):
                    page.set_viewport_size({'width': width, 'height': 1000})
                    page.goto(url)
                    legend = page.locator('.diagram > .ac-legend')
                    expect(legend).to_be_visible()
                    self.assertIsNotNone(legend.get_attribute('open'))
                    r, c = legend.bounding_box(), page.locator('.diagram').bounding_box()
                    self.assertLess(abs(r['x']+r['width']-c['x']-c['width']), 16)
                    self.assertLess(abs(r['y']-c['y']), 16)
                    self.assertTrue(page.evaluate('document.documentElement.scrollWidth<=innerWidth'))
                    before = page.locator('.light-diagram svg').get_attribute('viewBox')
                    legend.hover()
                    page.mouse.wheel(0, 80)
                    page.wait_for_timeout(60)
                    self.assertEqual(before, page.locator('.light-diagram svg').get_attribute('viewBox'))
                    legend.locator('summary').click()
                    self.assertIsNone(legend.get_attribute('open'))
                page.set_viewport_size({'width': 1440, 'height': 1000})
                page.goto(url)
                page.locator('.dark-diagram .drillable-entity').first.click()
                expect(page.locator('aside')).to_be_visible()
                self.assertEqual(page.url.split('#')[0], url)
            self.assertFalse(errors, errors)
            browser.close()


if __name__ == '__main__':
    unittest.main()
