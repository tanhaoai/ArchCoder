"""Opt-in real-browser regression checks: ARCHCODER_BROWSER_TESTS=1."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from PIL import Image

SKILL=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(SKILL/'scripts'))
from lib.common import read_yaml
from lib.preview import browser_capture,write_page


@unittest.skipUnless(os.environ.get('ARCHCODER_BROWSER_TESTS')=='1','Requires a permitted Playwright Chromium launch')
class BrowserCaptureTests(unittest.TestCase):
    def test_wide_svg_export_preserves_pixels_beyond_scroll_card(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            view={'id':'wide','title':'Wide export','mode':'as-is','kind':'context','visual_strategy':'strict-semantic','evidence_refs':[],'source':'fixture','notation':'C4','scope':'Export regression'}
            tokens=read_yaml(SKILL/'assets/themes/editorial-light.yaml')
            svg='<svg xmlns="http://www.w3.org/2000/svg" width="2200" height="300" viewBox="0 0 2200 300"><rect width="2200" height="300" fill="#ff0000"/><rect x="2100" width="100" height="300" fill="#00ff00"/><text x="20" y="30" font-size="16">Full-width marker</text></svg>'
            page=write_page(root,{'project':'Regression'},view,svg,tokens)
            browser_capture(root,view,page,tokens)
            with Image.open(root/'rendered/wide.png') as picture:
                self.assertEqual(picture.size,(4400,600))
                self.assertEqual(picture.convert('RGB').getpixel((4350,300)),(0,255,0),'Right edge was clipped by a scrollable ancestor')
