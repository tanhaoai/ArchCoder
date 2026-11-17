import ast
import sys
import tempfile
import unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(SKILL/'scripts')]
from lib.python_facts import extract


class PythonFacts(unittest.TestCase):
    def test_nested_classes_decorators_async_and_complete_signatures(self):
        source = '''@decorate("outer")
class Outer(Base[T]):
    class Inner:
        count: int = 0
        @classmethod
        @logged(enabled=True)
        async def load(cls, key: str, /, retries=2, *items: int, strict: bool = True, **options) -> Result:
            async def nested(value):
                return value
            return await fetch(key)
'''
        facts = extract(source, 'fixture.py')['facts']
        outer = next(f for f in facts if f['symbol'] == 'Outer')
        self.assertEqual(outer['properties']['bases'], ['Base[T]'])
        self.assertEqual(outer['properties']['decorators'], ["decorate('outer')"])
        method = next(f for f in facts if f['symbol'] == 'Outer.Inner.load')
        self.assertEqual(method['kind'], 'method')
        self.assertEqual(method['owner'], 'Outer.Inner')
        self.assertTrue(method['properties']['async'])
        self.assertEqual(method['properties']['signature'],
                         'load(cls, key: str, /, retries=2, *items: int, strict: bool=True, **options) -> Result')
        self.assertEqual(method['properties']['decorators'], ['classmethod', 'logged(enabled=True)'])
        self.assertEqual([p['kind'] for p in method['properties']['parameters']],
                         ['positional-only', 'positional-only', 'positional-or-keyword',
                          'var-positional', 'keyword-only', 'var-keyword'])
        nested = next(f for f in facts if f['symbol'] == 'Outer.Inner.load.nested')
        self.assertEqual(nested['kind'], 'function')
        self.assertEqual(nested['owner'], 'Outer.Inner.load')

    def test_fields_preserve_declarations_and_assignments_without_type_inference(self):
        source = '''class Store:
    name: str
    count = 0
    def __init__(self):
        self.items: list[str] = []
        self.ready = True
        self.items = make_items()
        def inner(self):
            self.hidden = 1
'''
        facts = extract(source, 'store.py')['facts']
        fields = [f for f in facts if f['kind'] == 'field']
        self.assertEqual([f['symbol'] for f in fields],
                         ['Store.name', 'Store.count', 'Store.items', 'Store.ready'])
        name, count, items, ready = [f['properties'] for f in fields]
        self.assertEqual((name['declared'], name['assignment'], name['annotation']), (True, False, 'str'))
        self.assertEqual((count['declared'], count['annotation']), (False, ''))
        self.assertEqual((items['scope'], items['annotation']), ('instance', 'list[str]'))
        self.assertEqual((ready['declared'], ready['annotation']), (False, ''))
        assigned = next(f for f in facts if f['kind'] == 'state-write' and f['properties']['value'] == 'make_items()')
        self.assertEqual(assigned['properties']['target'], 'self.items')
        self.assertFalse(any(f['kind'] == 'state-write' and f['name'] == 'name' for f in facts))

    def test_annotated_field_unifies_repeated_observations_and_retains_all_writes(self):
        source = '''class A:
    x: int
    def __init__(self):
        self.x = 1
    def update(self):
        self.x: int = 2
        self.x = 3
'''
        result = extract(source, 'a.py')
        fields = [f for f in result['facts'] if f['kind'] == 'field']
        self.assertEqual(len(fields), 1)
        self.assertEqual((fields[0]['symbol'], fields[0]['line'], fields[0]['end_line']), ('A.x', 2, 2))
        self.assertEqual(fields[0]['properties']['value'], '')
        self.assertFalse(fields[0]['properties']['assignment'])
        self.assertFalse(fields[0]['properties']['representative_assignment'])
        self.assertEqual(len([f for f in result['facts'] if f['kind'] == 'state-write']), 3)
        self.assertEqual(result['diagnostics'], [])
        appended = extract(source+'    def reset(self):\n        self.x = 4\n', 'a.py')
        self.assertEqual(fields, [f for f in appended['facts'] if f['kind'] == 'field'])

    def test_untyped_field_uses_first_assignment_until_an_annotation_is_available(self):
        source = '''class A:
    def __init__(self):
        self.x = initial()
    def update(self):
        self.x = later()
'''
        result = extract(source, 'a.py')
        fields = [f for f in result['facts'] if f['kind'] == 'field']
        self.assertEqual(len(fields), 1)
        self.assertEqual((fields[0]['line'], fields[0]['properties']['value']), (3, 'initial()'))
        self.assertTrue(fields[0]['properties']['representative_assignment'])
        self.assertEqual(fields[0]['properties']['annotation'], '')
        appended = extract(source+'    def reset(self):\n        self.x = 4\n', 'a.py')
        self.assertEqual(fields, [f for f in appended['facts'] if f['kind'] == 'field'])
        annotated = extract(source+'    x: int\n', 'a.py')
        chosen = [f for f in annotated['facts'] if f['kind'] == 'field']
        self.assertEqual(len(chosen), 1)
        self.assertEqual((chosen[0]['line'], chosen[0]['properties']['value']), (6, ''))
        self.assertEqual(chosen[0]['properties']['annotation'], 'int')

    def test_conflicting_annotations_remain_distinct_and_diagnosed(self):
        source = '''class A:
    x: int
    def update(self):
        self.x: str = "changed"
        self.x: str = "again"
        self.x = None
'''
        result = extract(source, 'a.py')
        fields = [f for f in result['facts'] if f['kind'] == 'field']
        self.assertEqual([f['properties']['annotation'] for f in fields], ['int', 'str'])
        self.assertEqual([f['line'] for f in fields], [2, 4])
        self.assertEqual(fields[1]['properties']['value'], "'changed'")
        self.assertEqual(len([f for f in result['facts'] if f['kind'] == 'state-write']), 3)
        self.assertEqual(result['diagnostics'][0]['code'], 'conflicting-field-annotation')
        self.assertEqual(result['diagnostics'][0]['related_lines'], [2])

    def test_duplicate_overloads_and_conditionals_are_retained_and_diagnosed(self):
        source = '''from typing import overload
@overload
def load(x: int) -> int: ...
@overload
def load(x: str) -> str: ...
if FLAG:
    class Service: pass
else:
    class Service: pass
'''
        result = extract(source, 'conditional.py')
        self.assertEqual(len([f for f in result['facts'] if f['symbol'] == 'load']), 2)
        services = [f for f in result['facts'] if f['symbol'] == 'Service']
        self.assertEqual(len(services), 2)
        self.assertEqual(services[1]['properties']['occurrence'], 2)
        diagnostics = result['diagnostics']
        self.assertEqual([d['code'] for d in diagnostics], ['duplicate-declaration'] * 2)
        self.assertEqual(diagnostics[0]['related_lines'], [3])
        self.assertEqual(diagnostics[1]['related_lines'], [7])

    def test_source_is_never_executed_or_imported(self):
        with tempfile.TemporaryDirectory() as temporary:
            sentinel = Path(temporary)/'executed'
            source = f'''from unavailable_application_package import service
from pathlib import Path
Path({str(sentinel)!r}).write_text("executed")
raise RuntimeError("do not execute")
'''
            result = extract(source, 'dangerous.py')
            self.assertTrue(result['facts'])
            self.assertFalse(sentinel.exists())
            self.assertEqual(result['diagnostics'], [])

    def test_exact_ast_ranges_including_multiline_declarations(self):
        source = '''# leading comment
@decorate
class Service:
    @logged
    def run(
        self,
        value: str,
    ) -> str:
        result = fetch(
            value,
        )
        return result
'''
        facts = extract(source, 'ranges.py')['facts']
        tree = ast.parse(source)
        klass = tree.body[0]
        method = klass.body[0]
        call = method.body[0].value
        for kind, node in [('class', klass), ('method', method), ('call', call)]:
            fact = next(f for f in facts if f['kind'] == kind)
            self.assertEqual((fact['line'], fact['end_line']), (node.lineno, node.end_lineno))
        klass_fact = next(f for f in facts if f['kind'] == 'class')
        self.assertEqual((klass_fact['line'], klass_fact['end_line']), (3, 12))

    def test_syntax_error_is_an_explicit_error_with_no_partial_facts(self):
        result = extract('class Good: pass\n\ndef broken(:\n', 'broken.py')
        self.assertEqual(result['facts'], [])
        diagnostic = result['diagnostics'][0]
        self.assertEqual((diagnostic['code'], diagnostic['severity'], diagnostic['path'], diagnostic['line']),
                         ('syntax-error', 'error', 'broken.py', 3))

    def test_dynamic_constructs_and_wildcard_imports_are_diagnosed(self):
        result = extract('from plugin import *\nexec(source)\nsetattr(obj, name, value)\n', 'dynamic.py')
        self.assertEqual([d['code'] for d in result['diagnostics']],
                         ['wildcard-import', 'dynamic-construct', 'dynamic-construct'])
        self.assertEqual(len([f for f in result['facts'] if f['kind'] == 'call']), 2)

    def test_imports_and_lexical_control_flow_and_writes(self):
        source = '''import package.module as mod
from ..api import Request as Req
def run(value):
    if value:
        self.state = call(value)
    else:
        cache["key"] += 1
    for item in value:
        consume(item)
    match value:
        case {"x": x} if x:
            consume(x)
'''
        result = extract(source, 'control.py')
        facts = result['facts']
        imports = [f for f in facts if f['kind'] == 'import']
        self.assertEqual(imports[0]['properties']['module'], 'package.module')
        self.assertEqual(imports[1]['properties']['level'], 2)
        self.assertEqual(imports[1]['properties']['imported'], 'Request')
        self.assertEqual([f['name'] for f in facts if f['kind'] == 'branch'], ['if', 'for', 'match', 'case'])
        self.assertTrue(all(f['properties']['lexical_only'] for f in facts
                            if f['kind'] in {'branch', 'state-write', 'call'}))
        writes = [f for f in facts if f['kind'] == 'state-write']
        self.assertEqual(writes[0]['owner'], 'run')
        self.assertEqual(writes[1]['properties']['operator'], 'Add')

    def test_facts_are_deterministic_and_identity_inputs_ignore_whitespace(self):
        original = 'class A:\n    def f(self, x:int=2):\n        return call(x)\n'
        shifted = '\n# comment\nclass A :\n    def f( self , x: int = 2 ) :\n        return call( x )\n'
        first = extract(original, 'a.py')
        self.assertEqual(first, extract(original, 'a.py'))
        def without_ranges(result):
            return [{k: v for k, v in fact.items() if k not in {'line', 'end_line'}}
                    for fact in result['facts']]
        self.assertEqual(without_ranges(first), without_ranges(extract(shifted, 'a.py')))

    def test_identical_call_occurrences_are_not_silently_dropped(self):
        result = extract('def run():\n    send()\n    send()\n', 'a.py')
        calls = [f for f in result['facts'] if f['kind'] == 'call']
        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[1]['properties']['occurrence'], 2)
        self.assertNotEqual(calls[0]['properties'], calls[1]['properties'])


if __name__ == '__main__':
    unittest.main()
