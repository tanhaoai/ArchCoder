"""Declared source scopes discover new owned files without rewriting the model."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import jsonschema

SKILL = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SKILL/'scripts'))
from lib.common import read_yaml, write_yaml
from lib import source_facts


class SourceRootTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.project = Path(temp.name)
        self.author = self.project/'docs/architecture/as-is'
        self.model_path = self.author/'model/architecture.yaml'
        self.model = {
            'schema_version': '1.0', 'mode': 'as-is', 'project': 'Example',
            'sources': [{'id': 'main', 'kind': 'files', 'root': '../../../src'}],
            'entities': [], 'relations': [],
            'extraction': {'schema_version': 1, 'roots': [{'source': 'main', 'path': '.'}]},
        }
        write_yaml(self.model_path, self.model)
        self.src = self.project/'src'
        self.write('core/start.py', 'def start(): pass')

    def write(self, name, body):
        path = self.src/name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body, encoding='utf-8')

    def cli(self, command, *, success=True):
        result = subprocess.run([sys.executable, str(SKILL/'scripts/archcoder.py'),
                                 '--project-root', str(self.project), command, '--mode', 'as-is'],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode == 0, success, result.stdout + result.stderr)
        return json.loads(result.stdout)

    def test_cli_addition_and_removal_change_membership_with_unchanged_config(self):
        schema = json.loads((SKILL/'assets/schemas/architecture.schema.json').read_text())
        jsonschema.validate(self.model, schema)
        original = self.model_path.read_bytes()
        self.assertEqual(self.cli('extract')['scope'], 'declared-roots')
        initial = (self.author/source_facts.STORE).read_bytes()
        self.assertEqual(self.cli('extract-check')['status'], 'passed')
        self.write('added.py', 'def added(): pass')
        self.assertIn('stale', ' '.join(self.cli('extract-check', success=False)['errors']))
        self.assertEqual(self.cli('extract')['files'], 2)
        self.assertEqual(self.cli('extract-check')['status'], 'passed')
        self.assertEqual(self.model_path.read_bytes(), original)
        (self.src/'added.py').unlink()
        self.assertIn('stale', ' '.join(self.cli('extract-check', success=False)['errors']))
        self.cli('extract')
        self.assertEqual((self.author/source_facts.STORE).read_bytes(), initial)

    def test_dependency_directories_and_symlinks_are_skipped(self):
        for path in ['node_modules/a/index.js', 'dist/app.js', 'third_party/lib.py',
                     'vendor/a.py', 'external/client.py', 'other/.git', 'other/more.py',
                     'custom-env/pyvenv.cfg', 'custom-env/foreign.py', 'core/notes.txt']:
            self.write(path, '')
        external = self.project/'outside'
        external.mkdir()
        (external/'private.py').write_text('class Private: pass')
        (self.src/'link.py').symlink_to(external/'private.py')
        (self.src/'linked').symlink_to(external, target_is_directory=True)
        files = source_facts.collect(self.author, self.model)['files']
        self.assertEqual([f['path'] for f in files], ['core/start.py'])
        for invalid in ('linked', '../outside', str(external), 'missing', 'node_modules/a'):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                self.model['extraction']['roots'][0]['path'] = invalid
                source_facts.collect(self.author, self.model)

    def test_overlapping_roots_merge_file_settings_and_preserve_explicit_selections(self):
        self.write('core/schema.sql', 'CREATE TABLE job (id INTEGER)')
        self.write('core/saver.py', 'DDL = "CREATE TABLE saved (name TEXT)"')
        self.write('outside.py', 'x = 1')
        config = self.model['extraction']
        config['roots'] = [{'source': 'main', 'path': 'core'}, {'source': 'main', 'path': './core'}]
        embedded = [{'symbol': 'DDL', 'dialect': 'sqlite'}]
        config['files'] = [{'source': 'main', 'path': 'core/schema.sql', 'dialect': 'sqlite'},
                           {'source': 'main', 'path': 'core/saver.py', 'embedded_sql': embedded},
                           {'source': 'main', 'path': 'outside.py'}]
        write_yaml(self.model_path, self.model)
        source_facts.refresh(self.author, source='main', paths=['core/saver.py'])
        files = {f['path']: f for f in source_facts.load(self.author)['files']}
        self.assertEqual(list(files), ['core/saver.py', 'core/schema.sql', 'core/start.py', 'outside.py'])
        self.assertEqual(files['core/schema.sql']['dialect'], 'sqlite')
        self.assertEqual(files['core/saver.py']['embedded_sql'], embedded)
        self.assertEqual(read_yaml(self.model_path)['extraction']['roots'], config['roots'])
        self.assertFalse(any(d['code'] == 'dialect-required' for d in source_facts.load(self.author)['diagnostics']))
