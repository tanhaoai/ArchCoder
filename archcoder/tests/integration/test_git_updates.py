import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

SKILL=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(SKILL/'scripts'))
from lib import analysis, git_context
from lib.common import write_json, write_yaml
import archcoder


class GitUpdateTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.repo=Path(self.temp.name)/'repo';self.repo.mkdir()
        self.source=self.repo/'src';self.source.mkdir()
        self.author=self.repo/'docs/architecture/as-is';self.author.mkdir(parents=True)
        self.model={'sources':[{'id':'app','kind':'files','root':str(self.source)}],
                    'evidence':[{'id':'entry','source':'app','path':'main.py'}]}
        (self.source/'main.py').write_text('initial\n')

    def git(self,*args):
        return subprocess.check_output(['git','-C',str(self.repo),*args],stderr=subprocess.PIPE).decode().strip()

    def initialize(self):
        self.git('init','-b','main');self.git('config','user.name','Fixture');self.git('config','user.email','fixture@example.invalid')
        self.git('add','src');self.git('commit','-m','initial')

    def save(self):
        saved=analysis.inventory(self.author,self.model)
        write_json(self.author/'analysis-receipt.json',{'inventory':saved})
        return saved

    def test_commits_and_dirty_content_both_drive_update(self):
        self.initialize();saved=self.save()
        (self.source/'main.py').write_text('committed\n');self.git('add','src');self.git('commit','-m','change entry')
        (self.source/'main.py').write_text('unstaged\n')
        (self.source/'中文 new.py').write_text('new\n')
        plan=analysis.update_plan(self.author,self.model,'incremental')
        self.assertEqual(plan['strategy'],'incremental');self.assertEqual(plan['affected_evidence'],['entry'])
        self.assertEqual({p['path'] for p in plan['changes']},{'main.py','中文 new.py'})
        history=plan['history']['app'];self.assertTrue(history['available'])
        self.assertEqual(history['base'],saved['sources']['app']['git']['head'])
        self.assertEqual(history['commits'][0]['subject'],'change entry')
        info=analysis.inventory(self.author,self.model)['sources']['app']['git']
        self.assertTrue(info['dirty']);self.assertEqual(info['branch'],'main')

    def test_dirty_baseline_changes_even_when_head_and_diff_are_unchanged(self):
        self.initialize();(self.source/'main.py').write_text('dirty baseline\n');self.save()
        self.git('restore','src/main.py')
        plan=analysis.update_plan(self.author,self.model)
        self.assertEqual(plan['changes'],[{'source':'app','path':'main.py','change':'modified'}])
        self.assertEqual(plan['history']['app']['paths'],[])

    def test_renames_deletions_and_scoped_history(self):
        self.initialize();self.save()
        self.git('mv','src/main.py','src/renamed file.py')
        self.git('commit','-m','rename')
        (self.repo/'unrelated.txt').write_text('outside scope')
        self.git('add','unrelated.txt');self.git('commit','-m','outside scope')
        plan=analysis.update_plan(self.author,self.model)
        self.assertEqual(plan['history']['app']['paths'],[{'status':'R100','previous_path':'main.py','path':'renamed file.py'}])
        self.assertEqual([c['subject'] for c in plan['history']['app']['commits']],['rename'])
        self.assertEqual({c['change'] for c in plan['changes']},{'added','deleted'})
        self.git('mv','src/renamed file.py','src/再命名.py')
        rows=git_context.capture(self.source)['status']
        self.assertEqual(len(rows),1);self.assertIn('previous_path',rows[0])

    def test_git_is_optional_and_old_receipts_work(self):
        saved=self.save();self.assertEqual(saved['sources']['app']['git']['state'],'not-repository')
        del saved['sources']['app']['git'];del saved['sources']['app']['root']
        write_json(self.author/'analysis-receipt.json',{'inventory':saved})
        with patch.object(git_context,'run',side_effect=FileNotFoundError):
            current=analysis.inventory(self.author,self.model)
            plan=analysis.update_plan(self.author,self.model,'incremental')
        self.assertEqual(current['sources']['app']['backend'],'files')
        self.assertEqual(current['sources']['app']['git']['state'],'unavailable')
        self.assertEqual(plan['strategy'],'incremental');self.assertFalse(plan['history']['app']['available'])

    def test_unborn_and_detached_head(self):
        self.git('init','-b','main')
        self.assertEqual(git_context.capture(self.source)['state'],'unborn')
        self.git('config','user.name','Fixture');self.git('config','user.email','fixture@example.invalid')
        self.git('add','src');self.git('commit','-m','initial');self.git('checkout','--detach','HEAD')
        info=git_context.capture(self.source)
        self.assertEqual(info['state'],'available');self.assertIsNone(info['branch'])

    def test_full_request_overrides_reuse_and_does_not_read_history(self):
        self.initialize();self.save()
        with patch.object(git_context,'history',side_effect=AssertionError('full must not narrow from history')):
            plan=analysis.update_plan(self.author,self.model,'full')
        self.assertEqual(plan['strategy'],'full');self.assertEqual(plan['render_arguments'],['--clean'])
        self.assertEqual(plan['affected_evidence'],['entry'])

    def test_update_uses_documents_and_sources_since_last_render(self):
        self.initialize()
        self.save()
        old = self.author/'old.md'
        old.write_text('old')
        changed = self.author/'README.md'
        changed.write_text('initial')
        write_json(self.repo/'.cache/archcoder/as-is/.archcoder-generation.json',
                   {'revision':'A123','inputs':analysis.authored_hashes(self.author),
                    'inventory':analysis.inventory(self.author,self.model)})
        old.unlink()
        changed.write_text('updated')
        (self.author/'new.md').write_text('new')
        (self.source/'main.py').write_text('after render')
        self.save()  # Accepted analysis can advance without generating a new diagram.
        plan = analysis.update_plan(self.author,self.model)
        self.assertEqual((plan['baseline'],plan['rendered_revision']),('last-render','A123'))
        self.assertEqual([(c['path'],c['change']) for c in plan['architecture_changes']],
                         [('README.md','modified'),('new.md','added'),('old.md','deleted')])
        self.assertEqual(plan['changes'][0]['path'],'main.py')
        self.assertEqual(plan['render_arguments'],[])

    def test_missing_inventory_and_scope_change_require_full_inspection(self):
        plan=analysis.update_plan(self.author,self.model,'incremental')
        self.assertEqual(plan['requested'],'incremental');self.assertEqual(plan['strategy'],'full')
        self.save();other=self.repo/'other';other.mkdir();(other/'main.py').write_text('initial\n')
        self.model['sources'][0]['root']=str(other)
        plan=analysis.update_plan(self.author,self.model,'incremental')
        self.assertEqual(plan['strategy'],'full');self.assertEqual(plan['changes'][0]['change'],'scope-changed')

    def test_authored_snapshot_and_generated_scopes_match(self):
        saved=self.save()
        for location in ('docs/architecture/baselines/as-is/revision', '.cache/archcoder/as-is'):
            bundle=self.repo/location;bundle.mkdir(parents=True)
            current=analysis.inventory(bundle,self.model)
            self.assertEqual(analysis.differences(saved,current),[],location)
            self.assertEqual(current['sources']['app']['root'],'src')

    def test_malformed_receipt_requires_full_analysis(self):
        for content in ('[]','not json','{"inventory":{"sources":{"app":null}}}'):
            (self.author/'analysis-receipt.json').write_text(content)
            self.assertEqual(analysis.update_plan(self.author,self.model,'incremental')['strategy'],'full')

    def test_missing_or_diverged_commit_falls_back_without_losing_file_changes(self):
        self.initialize();saved=self.save()
        saved['sources']['app']['git']['head']='f'*40
        write_json(self.author/'analysis-receipt.json',{'inventory':saved})
        (self.source/'main.py').write_text('changed\n')
        plan=analysis.update_plan(self.author,self.model,'incremental')
        self.assertEqual(plan['strategy'],'incremental');self.assertFalse(plan['history']['app']['available'])
        self.assertEqual(plan['affected_evidence'],['entry'])

    def test_plan_is_read_only_and_start_persists_strategy(self):
        self.initialize();self.save()
        before={str(p):p.read_bytes() for p in self.author.rglob('*') if p.is_file()}
        analysis.update_plan(self.author,self.model,'incremental')
        self.assertEqual(before,{str(p):p.read_bytes() for p in self.author.rglob('*') if p.is_file()})
        self.model['project']='Fixture'
        current=analysis.start(self.author,self.model,'full')
        self.assertEqual(current['update']['strategy'],'full')
        pending=json.loads((self.author/'analysis-pending.json').read_text())
        self.assertEqual(pending['sources']['app']['git']['head'],self.git('rev-parse','HEAD'))

    def test_commit_only_changes_do_not_invalidate_content(self):
        self.initialize();saved=self.save();self.git('commit','--allow-empty','-m','metadata only')
        current=analysis.inventory(self.author,self.model)
        self.assertNotEqual(saved['sources']['app']['git']['head'],current['sources']['app']['git']['head'])
        self.assertEqual(analysis.differences(saved,current),[])

    def test_generated_architecture_files_do_not_make_source_scope_dirty(self):
        self.initialize()
        self.model['sources'][0]['root']=str(self.repo)
        (self.author/'untracked-note.md').write_text('generated analysis')
        current=analysis.inventory(self.author,self.model)
        self.assertFalse(current['sources']['app']['git']['dirty'])
        (self.repo/'src/extra.py').write_text('new')
        self.assertTrue(analysis.inventory(self.author,self.model)['sources']['app']['git']['dirty'])

    def test_acceptance_snapshot_and_status_preserve_provenance(self):
        from demo import create
        from lib import workspace
        demo=create(Path(self.temp.name)/'demo')
        state=workspace.status(demo)
        for mode,entry in state['modes'].items():
            base=workspace.load_baseline(demo,mode,entry['revision'])
            self.assertEqual(entry['update']['strategy'],'full')
            self.assertTrue(entry['source_git'])
            for source,metadata in entry['source_git'].items():
                self.assertEqual(metadata,base['source_inventory']['sources'][source]['git'])

    def test_cli_update_plan_does_not_require_acceptance_of_changed_hashes(self):
        import contextlib,io
        self.save();(self.source/'main.py').write_text('changed\n')
        write_yaml(self.author/'model/architecture.yaml',self.model)
        with contextlib.redirect_stdout(io.StringIO()) as output:
            code=archcoder.main(['--project-root',str(self.repo),'update-plan','--mode','as-is','--strategy','incremental'])
        self.assertEqual(code,0);self.assertEqual(json.loads(output.getvalue())['affected_evidence'],['entry'])


if __name__=='__main__':unittest.main()
