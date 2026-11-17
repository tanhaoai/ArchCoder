"""Syntax evidence tests; optional grammar tests skip without native wheels."""
import importlib.util
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
from lib import treesitter_facts


AVAILABLE = all(importlib.util.find_spec(name) is not None for name in (
    "tree_sitter", "tree_sitter_javascript", "tree_sitter_typescript"))


class OptionalBackend(unittest.TestCase):
    def test_missing_backend_is_explicit(self):
        with patch.object(treesitter_facts.importlib, "import_module", side_effect=ImportError("missing")):
            result = treesitter_facts.extract("class A {}", "a.js", "javascript")
        self.assertEqual(result["facts"], [])
        self.assertEqual(result["diagnostics"][0]["code"], "backend_unavailable")
        self.assertEqual(result["diagnostics"][0]["severity"], "error")

    def test_missing_grammar_is_explicit(self):
        real_import = treesitter_facts.importlib.import_module
        def missing_grammar(name):
            if name == "tree_sitter_javascript":
                raise ImportError("missing grammar")
            if name == "tree_sitter":
                return object()
            return real_import(name)
        with patch.object(treesitter_facts.importlib, "import_module", side_effect=missing_grammar):
            result = treesitter_facts.extract("class A {}", "a.js", "javascript")
        self.assertEqual(result["facts"], [])
        self.assertIn("missing grammar", result["diagnostics"][0]["message"])

    def test_unsupported_language(self):
        result = treesitter_facts.extract("", "a.rb", "ruby")
        self.assertEqual(result["diagnostics"][0]["code"], "unsupported_language")


@unittest.skipUnless(AVAILABLE, "Install archcoder/requirements-treesitter.txt")
class SyntaxFacts(unittest.TestCase):
    def extract(self, source, language="typescript"):
        return treesitter_facts.extract(source, "fixture.ts", language)

    def test_typescript_declarations_and_source_ranges(self):
        source = '''import {Client as Port} from "client";
@sealed
export class Service<T> extends Base<T> implements Contract {
  readonly title: string = "你好";
  async run(x: number): Promise<string> {
    return this.client.send(x);
  }
}
interface Contract extends Root, Other {
  run(x: number): Promise<string>;
  title?: string;
}
export function helper(x: number): string { return String(x); }
'''
        result = self.extract(source)
        self.assertEqual(result["diagnostics"], [])
        facts = {f["symbol"]: f for f in result["facts"]}
        self.assertEqual(facts["Service"]["properties"]["bases"], ["Base<T>"])
        self.assertEqual(facts["Service"]["properties"]["implements"], ["Contract"])
        self.assertEqual(facts["Service"]["properties"]["decorators"], ["@sealed"])
        self.assertEqual((facts["Service"]["line"], facts["Service"]["end_line"]), (2, 8))
        method = facts["Service.run"]
        self.assertEqual((method["line"], method["end_line"]), (5, 7))
        self.assertEqual(method["properties"]["signature"], "run(x: number): Promise<string>")
        self.assertTrue(method["properties"]["async"])
        self.assertEqual(method["properties"]["returns"], "Promise<string>")
        self.assertEqual(facts["Service.title"]["properties"]["value"], '"你好"')
        self.assertEqual(facts["Contract"]["properties"]["declaration_kind"], "interface")
        self.assertEqual(facts["Contract"]["properties"]["bases"], ["Root", "Other"])
        call = facts["Service.run.<call:this.client.send>"]
        self.assertTrue(call["properties"]["lexical_only"])
        self.assertEqual(call["properties"]["resolution"], "unresolved")
        self.assertEqual(facts["helper"]["kind"], "function")

    def test_js_exported_class_and_jsx(self):
        result = self.extract('export class View extends Base { render() { return <div>{show()}</div>; } }', "javascript")
        self.assertEqual(result["diagnostics"], [])
        facts = {f["symbol"]: f for f in result["facts"]}
        self.assertEqual(facts["View"]["properties"]["bases"], ["Base"])
        self.assertEqual(facts["View.render"]["kind"], "method")
        self.assertIn("View.render.<call:show>", facts)

    def test_tsx_and_nested_lexical_owners(self):
        result = self.extract('namespace UI { export function render(): JSX.Element { function inner() { return log(); } return <div/>; } }', "tsx")
        self.assertEqual(result["diagnostics"], [])
        facts = {f["symbol"]: f for f in result["facts"]}
        self.assertEqual(facts["UI.render.inner"]["owner"], "UI.render")
        self.assertIn("UI.render.inner.<call:log>", facts)

    def test_error_and_missing_nodes_do_not_become_verified_declarations(self):
        for source in (
            'class Broken { method( { ? } }\nfunction good() {}',
            'function broken(x { return x; }\nfunction good() {}',
        ):
            with self.subTest(source=source):
                result = self.extract(source)
                self.assertTrue(any(d["severity"] == "error" for d in result["diagnostics"]))
                self.assertFalse(any(f["name"] in {"Broken", "broken", "method"} for f in result["facts"]))
                self.assertEqual([f["symbol"] for f in result["facts"]], ["good"])
        missing = self.extract('function broken(x { return x; }')
        self.assertIn("missing_syntax", [d["code"] for d in missing["diagnostics"]])

    def test_duplicate_symbols_retained_and_reported(self):
        result = self.extract('function f(x: string): string; function f(x: number): number;')
        self.assertEqual(len([f for f in result["facts"] if f["symbol"] == "f"]), 2)
        self.assertIn("duplicate_symbol", [d["code"] for d in result["diagnostics"]])

    def test_unsupported_arrows_do_not_invent_owners(self):
        result = self.extract('function outer() { const fn = () => secret(); actual(); }')
        self.assertIn("unsupported_syntax", [d["code"] for d in result["diagnostics"]])
        self.assertEqual([f["name"] for f in result["facts"]], ["<module>", "outer", "actual"])

    def test_line_insertions_preserve_lexical_symbols(self):
        source = 'import {x} from "m"; function f() { x(); x(); }'
        first = self.extract(source)
        second = self.extract('\n\n' + source)
        self.assertEqual([f["symbol"] for f in first["facts"]], [f["symbol"] for f in second["facts"]])
        self.assertEqual(len([f for f in first["facts"] if f["kind"] == "call"]), 2)

    def test_default_parameter_calls_have_callable_owner(self):
        result = self.extract('function f(x = create()) { return x; }')
        call = next(f for f in result["facts"] if f["kind"] == "call")
        self.assertEqual(call["owner"], "f")
        self.assertEqual(call["name"], "create")

    def test_anonymous_and_computed_declarations_are_explicit_gaps(self):
        result = self.extract('export default function() {}; class C { [key()]() { hidden(); } }')
        self.assertEqual([f["symbol"] for f in result["facts"]], ["<module>", "C"])
        self.assertEqual(len([d for d in result["diagnostics"] if d["code"] == "unsupported_syntax"]), 2)


if __name__ == "__main__":
    unittest.main()
