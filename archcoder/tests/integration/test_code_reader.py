import json
import sys
import tempfile
import unittest
from pathlib import Path

SKILL=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(SKILL/'scripts')]
from demo import create
from lib import workspace as ws, code_reader, analysis
from lib.validation import validate_bundle
from lib.common import read_yaml,write_yaml,digest


class FullCodeReader(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.repo=create(Path(self.temp.name)/'repo')
        self.base=ws.load_baseline(self.repo,'as-is',ws.config(self.repo)['latest']['as-is'])
        self.snapshot=ws.workspace(self.repo)/'baselines/as-is'/self.base['revision']

    def test_full_file_is_frozen_and_escaped_with_line_anchors(self):
        author=ws.workspace(self.repo)/'as-is';model=read_yaml(author/'model/architecture.yaml')
        source=self.repo/'orders.py'
        source.write_text(source.read_text()+"\n# </code><script>window.bad=1</script>\n# LAST_LINE\n")
        for ev in model['evidence']:
            if ev['path']=='orders.py':ev['sha256']=digest(source)
        write_yaml(author/'model/architecture.yaml',model)
        analysis.start(author,model);analysis.accept(author,model,validate_bundle(author)[1],'Inspected added literal text; unchanged sample behavior')
        base=ws.snapshot(self.repo,'as-is');snapshot=ws.workspace(self.repo)/'baselines/as-is'/base['revision']
        entry=next(f for f in base['code_files'].values() if f['path']=='orders.py')
        source.write_text('new unanalysed code')
        build=self.repo/'reader';code_reader.publish(build,snapshot,base)
        html=(build/entry['page']).read_text()
        self.assertIn('LAST_LINE',html)
        self.assertIn('&lt;script&gt;window.bad=1&lt;/script&gt;',html)
        self.assertNotIn('<script>window.bad=1</script>',html)
        self.assertIn('id="L12"',html)
        self.assertNotIn('new unanalysed code',html)
        self.assertTrue(ws.stale(self.repo,base))

    def test_snapshot_source_tampering_is_rejected(self):
        entry=next(iter(self.base['code_files'].values()))
        (self.snapshot/entry['snapshot']).write_text('tampered')
        with self.assertRaisesRegex(ValueError,'Frozen source was edited'):
            ws.load_baseline(self.repo,'as-is',self.base['revision'])

    def test_semantic_keys_survive_reordering_and_display_rename(self):
        author=ws.workspace(self.repo)/'as-is';model=read_yaml(author/'model/architecture.yaml')
        keys=set(self.base['records']);model['entities'].reverse()
        model['entities'][0]['name']='新的显示名称'
        write_yaml(author/'model/architecture.yaml',model)
        updated=ws.snapshot(self.repo,'as-is')
        self.assertEqual(set(updated['records']),keys)
        for key in keys:self.assertEqual(updated['records'][key]['key'],self.base['records'][key]['key'])

if __name__=='__main__':unittest.main()
