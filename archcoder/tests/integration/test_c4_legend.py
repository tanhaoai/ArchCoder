"""Native export must preserve authored meaning alongside automatic C4 notation."""
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
SKILL = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(SKILL / 'scripts'), str(SKILL / 'tests')]
from make_fixtures import make
from lib.validation import validate_bundle
from lib.styles import load_tokens
from lib.plantuml_renderer import render

class C4Legend(unittest.TestCase):
    def test_authored_scope_and_native_legend_survive_both_themes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make(Path(tmp) / 'bundle')
            model, manifest, errors = validate_bundle(root)
            self.assertEqual([], errors)
            view = next(v for v in manifest['views'] if v['kind'] == 'context')
            path = root / view['source']
            source = path.read_text().replace('@startuml',
                '@startuml\nBoundary(library_group, "Embedded library", "Code grouping") {')
            path.write_text(source.replace('@enduml',
                '}\nlegend bottom\nLocal example only; replica count unknown.\nendlegend\n@enduml'))
            for theme in ['editorial-light', 'technical-dark']:
                svg = ET.fromstring(render(root, model, view, load_tokens(root, theme)))
                labels = [''.join(e.itertext()) for e in svg.iter() if e.tag.endswith('}text')]
                self.assertIn('Local example only; replica count unknown.', labels)
                explanation = next(e for e in svg.iter() if e.tag.endswith('}text')
                    and e.text == 'Local example only; replica count unknown.')
                self.assertEqual(explanation.get('fill').upper(),
                    '#333333' if theme == 'editorial-light' else '#E5E7EB')
                boundary = next(e for e in svg.iter() if e.tag.endswith('}text')
                    and e.text == 'Embedded library')
                self.assertEqual(boundary.get('fill').upper(),
                    '#333333' if theme == 'editorial-light' else '#E5E7EB')
                self.assertTrue(any('legend' in s.lower() for s in labels), labels)
                self.assertTrue(any('system' in s.lower() for s in labels), labels)

if __name__ == '__main__':
    unittest.main()
