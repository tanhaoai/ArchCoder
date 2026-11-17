"""Notation hints retain native semantics, references, and authored source."""
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

SKILL = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(SKILL/'scripts'), str(SKILL/'tests')]
from lib.notation import annotate_source
from lib.plantuml_renderer import render
from lib.styles import load_tokens
from lib.validation import validate_bundle
from make_fixtures import make


class NotationHints(unittest.TestCase):
    def test_sequence_keeps_arrows_and_guards(self):
        source = '''@startuml
actor A
participant B
A -> B : $L_sync
A ->> B : $L_async
B <<- A : reverse
B --> A : value
B -[#red,dashed]> A : notification
A ->x B : dropped
A <-> B : two-way
A <->> B : two-way-open
A <->x B : two-way-cross
B -->> A : open-reply
B -[#red,dashed]>> A : styled-open-reply
alt $L_guard
par branch 1
else branch 2
end
else fallback
return result
end
@enduml
'''
        out = annotate_source(source, 'sequence')
        for original in ['A -> B : $L_sync', 'A ->> B : $L_async', 'B <<- A : reverse']:
            self.assertIn(original, out)
        self.assertIn('$L_async 【异步】', out)
        self.assertIn('$L_sync 【同步】', out)
        self.assertIn('dropped 【丢失消息】', out)
        for original in source.splitlines():
            if original.startswith(('B -->', 'B -->>', 'B -[#', 'A <', 'alt ', 'par ', 'else ', 'return ')):
                self.assertIn(original+'\n', out)
        for label in ['虚线消息', '返回', '双向消息', '条件分支', '并行分支', '其他分支']:
            self.assertNotIn('【'+label+'】', out)
        self.assertEqual(out, annotate_source(out, 'sequence'))

    def test_non_executable_text_is_untouched(self):
        source = '''@startuml
/'
a ->> b : example
'/
note over a
alt is documentation
a -> b : not a message
end note
legend bottom
a ->> b : legend example
endlegend
' a -> b : comment
a -[hidden]> b
@enduml
'''
        out = annotate_source(source, 'sequence')
        self.assertNotIn('【', out)
        self.assertTrue(out.endswith(source))

    def test_structural_relations_multiplicity_and_fields(self):
        source = '''@startuml
class A {
 + id : str
 - secret : str
 {static} + find()
}
class B
A "1" *-- "0..*" B : children
A o-- B
A <|.. B
A ..> B
@enduml'''
        out = annotate_source(source, 'class')
        self.assertEqual(source, out)
        er = annotate_source('@startuml\nentity A {\n * id : int <<PK>>\n}\nA ||--o{ B : owns\n@enduml', 'er')
        for value in ['||--o{', '【非空】', '||：恰好一个', 'o{：零到多个']:
            self.assertIn(value, er)
        self.assertNotIn('【主键】', er)

    def test_lettered_markers_remain_native(self):
        cases = {
            'sequence': '@startuml\nopt optional\nloop retry\nbreak abort\ncritical lock\ngroup work\nend\nend\nend\nend\nend\nreturn result\n@enduml',
            'state': '@startuml\nA --> [H]\nA --> [H*]\n@enduml',
            'er': '@startuml\nentity A {\n id : int <<PK>>\n parent : int <<FK>>\n}\n@enduml',
            'activity': '@startuml\nwhile (retry)\nif (ok) then (yes)\nendif\nendwhile\n@enduml',
        }
        for kind, source in cases.items():
            with self.subTest(kind=kind):
                out = annotate_source(source, kind)
                self.assertTrue(out.endswith(source))
                self.assertNotIn('【', out)

    def test_controls_and_existing_legend(self):
        source = '@startuml\nstart\nif ($L_guard) then (yes)\nfork\n:work;\nend fork\nendif\nstop\nlegend bottom\nScope preserved\nendlegend\n@enduml'
        out = annotate_source(source, 'activity')
        self.assertEqual(out.count('legend bottom'), 1)
        self.assertIn('Scope preserved', out)
        self.assertIn('if ($L_guard) then (yes)\n', out)
        self.assertIn('分叉粗横条：并行执行各分支', out)
        self.assertEqual(out.count('\nfork\n'), 1)
        state = annotate_source('@startuml\n[*] --> A\nA --> [*]\n@enduml', 'state')
        self.assertIn('[*] --> A : 【初始转移】', state)
        self.assertIn('A --> [*] : 【进入终态】', state)
        reverse = annotate_source('@startuml\nA <-- [*]\n[*] <-- A\n@enduml', 'state')
        self.assertIn('A <-- [*] : 【初始转移】', reverse)
        self.assertIn('[*] <-- A : 【进入终态】', reverse)

    def test_real_renderer_all_supported_kinds_both_themes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make(Path(tmp)/'bundle', True)
            model, manifest, errors = validate_bundle(root)
            self.assertEqual(errors, [])
            expected = {'sequence': ['【同步】', '【异步】'],
                        'class': [],
                        'er': ['【非空】', '零到多个'],
                        'state': ['【初始转移】', '【进入终态】'],
                        'activity': ['并行分支']}
            for view in manifest['views']:
                if view['kind'] not in expected:
                    continue
                source = (root/view['source']).read_bytes()
                for theme in ('editorial-light', 'technical-dark'):
                    with self.subTest(kind=view['kind'], theme=theme):
                        tree = ET.fromstring(render(root, model, view, load_tokens(root, theme)))
                        text = ' '.join(e.text or '' for e in tree.iter() if e.tag.endswith('}text'))
                        for value in expected[view['kind']]:
                            self.assertIn(value, text)
                        if view['kind'] == 'class':
                            self.assertNotIn('【', text)
                        for removed in ['【返回】', '【双向消息】', '【条件分支】', '【并行】', '【主键】', '【条件】', '【循环条件】']:
                            self.assertNotIn(removed, text)
                        self.assertTrue(any(e.tag.endswith('}line') or e.tag.endswith('}path') for e in tree.iter()))
                        if view['kind'] == 'sequence':
                            messages = [e for e in tree.iter() if e.get('class') == 'message']
                            for hint, filled in [('【异步】', False), ('【同步】', True)]:
                                groups = [e for e in messages if hint in ''.join(e.itertext())]
                                self.assertTrue(groups, hint)
                                for group in groups:
                                    self.assertEqual(any(e.tag.endswith('}polygon') for e in group.iter()), filled)

                self.assertEqual(source, (root/view['source']).read_bytes())

if __name__ == '__main__':
    unittest.main()
