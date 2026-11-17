import hashlib
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SKILL / 'scripts'))
sys.path.insert(0, str(SKILL / 'tests'))
from make_fixtures import make
from lib.authoring import migrate
from lib.common import read_yaml, write_yaml, inside, output
from blueprints import package_files
from lib.validation import validate_bundle
from repository import stage, initialize, AUTHOR, BUILD


class RepositoryWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = Path(self.tmp.name) / 'repo'
        self.author = make(self.repo / AUTHOR)
        migrate(self.author)
        shutil.move(self.author / 'materials', self.repo / 'materials')
        model = read_yaml(self.author / 'model/architecture.yaml')
        model['sources'][0]['root'] = '../..'
        write_yaml(self.author / 'model/architecture.yaml', model)

    def snapshot(self):
        return {str(p.relative_to(self.author)): hashlib.sha256(p.read_bytes()).hexdigest()
                for p in self.author.rglob('*') if p.is_file()}

    def test_relative_evidence_and_staging_are_cwd_independent(self):
        before = self.snapshot()
        self.assertEqual(validate_bundle(self.author)[2], [])
        build = stage(self.repo)
        self.assertEqual(validate_bundle(build)[2], [])
        self.assertEqual(self.snapshot(), before)
        (build / 'rendered').mkdir()
        artifact = build / 'rendered/kept.svg'
        artifact.write_text('cached')
        stage(self.repo)
        self.assertEqual(artifact.read_text(), 'cached')
        moved = self.repo.with_name('relocated')
        shutil.move(self.repo, moved)
        self.assertEqual(validate_bundle(moved / AUTHOR)[2], [])
        self.assertEqual(validate_bundle(stage(moved))[2], [])

    def test_preview_inputs_are_live_references_and_exports_include_them(self):
        build = stage(self.repo)
        for name in ('model', 'sources', 'styles', 'project.yaml', 'presentation.lock.yaml', 'README.md'):
            self.assertTrue((build / name).is_symlink(), name)
            self.assertEqual((build / name).resolve(), (self.author / name).resolve())
        document = self.author / 'README.md'
        document.write_text('canonical update')
        self.assertEqual((build / 'README.md').read_text(), 'canonical update')
        exported = {str(rel): p.read_bytes() for p, rel in package_files(build)}
        self.assertEqual(exported['README.md'], b'canonical update')
        self.assertEqual(exported['model/architecture.yaml'], (self.author / 'model/architecture.yaml').read_bytes())
        with self.assertRaisesRegex(ValueError, 'canonical'):
            output(build, 'README.md')
        (build / 'escape').symlink_to(self.author, target_is_directory=True)
        with self.assertRaisesRegex(ValueError, 'escapes'):
            inside(build, 'escape/README.md')

    def test_legacy_migration_preserves_divergent_copies(self):
        build = stage(self.repo)
        target = build / 'README.md'
        target.unlink()
        target.write_text('unsaved legacy edit')
        with self.assertRaisesRegex(ValueError, 'Divergent legacy input'):
            stage(self.repo)
        self.assertEqual(target.read_text(), 'unsaved legacy edit')
        target.write_bytes((self.author / 'README.md').read_bytes())
        stage(self.repo)
        self.assertTrue(target.is_symlink())

    def test_changed_evidence_is_not_automatically_rehashed(self):
        before = self.snapshot()
        (self.repo / 'materials/design.txt').write_text('changed source')
        with self.assertRaisesRegex(ValueError, 're-analyze'):
            stage(self.repo)
        self.assertEqual(self.snapshot(), before)
        self.assertFalse((self.repo / BUILD).exists())

    def test_init_preserves_authored_inputs_and_existing_ignore_rules(self):
        before = self.snapshot()
        (self.repo / '.gitignore').write_text('local-secrets/\n')
        initialize(self.repo, 'Fixture', 'as-is')
        initialize(self.repo, 'Fixture', 'as-is')
        self.assertEqual(self.snapshot(), before)
        rules = (self.repo / '.gitignore').read_text()
        self.assertIn('local-secrets/', rules)
        self.assertEqual(rules.count('/.cache/architecture-blueprints/'), 1)
        self.assertNotIn('/docs/architecture', rules)

    def test_fresh_init_contains_no_generated_directories(self):
        repo = Path(self.tmp.name) / "fresh"
        initialize(repo, "Fresh", "as-is")
        author = repo / AUTHOR
        self.assertTrue((author / "project.yaml").is_file())
        for name in ("views", "generated", "rendered", "validation"):
            self.assertFalse((author / name).exists(), name)

    def test_unowned_output_directory_is_preserved(self):
        build = self.repo / BUILD
        build.mkdir(parents=True)
        (build / 'important.txt').write_text('keep')
        with self.assertRaisesRegex(ValueError, 'not owned'):
            stage(self.repo)
        self.assertEqual((build / 'important.txt').read_text(), 'keep')


if __name__ == '__main__':
    unittest.main()
