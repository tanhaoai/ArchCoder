import json
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
SKILL=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(SKILL/'scripts'),str(SKILL/'tests')]
from make_fixtures import make
from lib.validation import validate_bundle
from lib.styles import load_tokens
from lib.plantuml_renderer import render
from lib.reader_legend import entries

class ReaderLegend(unittest.TestCase):
    def test_legend_moves_out_of_canvas_without_losing_export_content(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=make(Path(tmp)/'fixture');model,manifest,errors=validate_bundle(root)
            self.assertFalse(errors)
            view=next(v for v in manifest['views'] if v['kind']=='context')
            path=root/view['source'];path.write_text(path.read_text().replace('@enduml','legend bottom\nScope < 10 nodes; no runtime guarantee\nendlegend\n@enduml'))
            for theme in ('editorial-light','technical-dark'):
                full=render(root,model,view,load_tokens(root,theme))
                reader=(root/f"generated/reader/{view['id']}.{theme}.svg").read_text()
                texts=lambda s:' '.join(n.text or '' for n in ET.fromstring(s).iter() if n.tag.endswith('}text'))
                self.assertIn('Scope < 10 nodes',texts(full))
                self.assertNotIn('Scope < 10 nodes',texts(reader))
                self.assertIn('Scope < 10 nodes',' '.join(e['text'] for e in entries(reader)))
                self.assertIn('Software System',' '.join(e['text'] for e in entries(reader)))
                self.assertIn('Search system',' '.join(texts(reader).split()))

if __name__=='__main__':unittest.main()
