import contextlib
import importlib.util
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

SKILL=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(SKILL/'scripts'));sys.path.insert(0,str(SKILL/'tests'))
from make_fixtures import make
from lib.common import digest
from lib.styles import load_tokens
from lib.validation import validate_bundle

spec=importlib.util.spec_from_file_location('compiler',SKILL/'scripts/blueprints.py');compiler=importlib.util.module_from_spec(spec);spec.loader.exec_module(compiler)


class IncrementalTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=make(Path(self.tmp.name)/'as-is')

    def test_source_only_change_does_not_invalidate_other_view(self):
        model,manifest,errors=validate_bundle(self.root);self.assertFalse(errors)
        a,b=manifest['views'][:2];tokens=load_tokens(self.root)
        before=[compiler.fingerprint(self.root,model,v,tokens) for v in (a,b)]
        path=self.root/b['source'];path.write_text(path.read_text().replace('search(query)','search(normalized_query)'))
        after=[compiler.fingerprint(self.root,model,v,tokens) for v in (a,b)]
        self.assertEqual(before[0],after[0]);self.assertNotEqual(before[1],after[1])

    def test_real_render_cache_checks_artifact_content_and_rejects_unrun_checks(self):
        args=SimpleNamespace(bundle=str(self.root),theme=None,only=['component_fixture'],force=False,no_browser=True)
        with contextlib.redirect_stdout(io.StringIO()):compiler.render(args)
        record=json.loads((self.root/'build-manifest.json').read_text())['views']['component_fixture']
        self.assertEqual(record['render_status'],'passed');self.assertEqual(record['errors'],['browser-check-not-run'])
        with contextlib.redirect_stdout(io.StringIO()) as capture:cached=compiler.render(args)
        self.assertIn('cached component_fixture',capture.getvalue())
        self.assertEqual(cached['failed'],['component_fixture'])
        svg=self.root/'rendered/component_fixture.svg';original=digest(svg);svg.write_text(svg.read_text()+'<!-- changed artifact -->')
        with contextlib.redirect_stdout(io.StringIO()) as capture:compiler.render(args)
        self.assertNotIn('cached component_fixture',capture.getvalue());self.assertEqual(digest(svg),original)
        with self.assertRaisesRegex(ValueError,'checks failed'):compiler.package(args)


if __name__=='__main__':unittest.main()
