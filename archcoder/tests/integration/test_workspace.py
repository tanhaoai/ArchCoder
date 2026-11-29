import copy
import importlib.util
import json
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

SKILL=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(SKILL/'scripts'))
sys.path.insert(0,str(SKILL/'tests'))
from demo import create
from lib import workspace as ws
from lib.references import catalog,assign
from lib.common import read_yaml,write_yaml,write_json
from lib.validation import validate_bundle

class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.repo=create(Path(self.temp.name)/'repo');self.root=ws.workspace(self.repo)
        latest=ws.config(self.repo)['latest'];self.t=ws.load_baseline(self.repo,'to-be',latest['to-be']);self.a=ws.load_baseline(self.repo,'as-is',latest['as-is'])
    def test_only_current_mode_baselines_and_stable_references(self):
        self.assertNotEqual(self.t['revision'],self.a['revision'])
        self.assertEqual(ws.snapshot(self.repo,'to-be')['revision'],self.t['revision'])
        old=self.t['records']['entity:orders']['short']
        path=self.root/'to-be/model/architecture.yaml';model=read_yaml(path)
        model['entities'].reverse();next(e for e in model['entities'] if e['id']=='orders')['name']='重命名订单应用';write_yaml(path,model)
        t2=ws.snapshot(self.repo,'to-be')
        self.assertNotEqual(t2['revision'],self.t['revision']);self.assertEqual(t2['records']['entity:orders']['short'],old)
        with self.assertRaisesRegex(ValueError,'replaced'):ws.load_baseline(self.repo,'to-be',self.t['revision'])
        self.assertEqual([p.name for p in (self.root/'baselines/to-be').iterdir()],[t2['revision']])
        self.assertEqual(ws.build_path(self.repo,t2),self.repo/'.cache/archcoder/to-be')
        updated={r['id']:r for r in ws.reviews(self.repo)}
        self.assertTrue(updated['async_delivery']['needs_review'])
        self.assertEqual(updated['async_delivery']['status'],'unknown')
        self.assertEqual(updated['money_type']['status'],'conforms')
        self.assertTrue(ws.stale(self.repo,self.t));self.assertFalse(ws.stale(self.repo,self.a))
    def test_presentation_only_snapshot_retains_evidence_bound_reviews(self):
        (self.root/'to-be/README.md').write_text('Updated presentation documentation')
        updated=ws.snapshot(self.repo,'to-be')
        self.assertNotEqual(updated['revision'],self.t['revision'])
        self.assertEqual(len(ws.reviews(self.repo)),2)
        self.assertTrue(all(r['target_revision']==updated['revision'] for r in ws.reviews(self.repo)))
        self.assertEqual(len(list((self.root/'baselines/to-be').glob('*/baseline.json'))),1)

    def test_render_migrates_owned_cache_and_removes_old_generated_views(self):
        build=ws.build_path(self.repo,self.a);legacy=build/self.a['revision']
        (legacy/'rendered').mkdir(parents=True);(legacy/'views').mkdir()
        (legacy/'.archcoder-build').write_text(self.a['revision'])
        (build/'.DS_Store').write_bytes(b'Finder metadata')
        (legacy/'rendered/retired.svg').write_text('old view')
        (legacy/'rendered/cached.svg').write_text('retained cache')
        (legacy/'views/retired.html').write_text('old page')
        write_json(legacy/'build-manifest.json',{'views':{'retired':{'outputs':{'rendered/retired.svg':'oldhash'}}}})
        with patch('blueprints.render',return_value={'failed':[]}),patch.object(ws,'refresh',return_value={}):
            ws.render(self.repo,'as-is')
        self.assertFalse(legacy.exists())
        self.assertFalse((build/'rendered/retired.svg').exists())
        self.assertFalse((build/'views/retired.html').exists())
        self.assertTrue((build/'rendered/cached.svg').exists())
        self.assertEqual(validate_bundle(build)[2],[])

    def test_clean_render_removes_owned_outputs_before_drawing(self):
        build=ws.build_path(self.repo,self.a)
        build.mkdir(parents=True)
        (build/'.archcoder-build').write_text(self.a['revision'])
        (build/'obsolete.html').write_text('obsolete')
        import zipfile
        archive=build.parent/'dist/archcoder.zip'
        archive.parent.mkdir()
        with zipfile.ZipFile(archive,'w') as bundle:
            bundle.writestr('as-is/.archcoder-build',self.a['revision'])
            bundle.writestr('README.txt','ArchCoder offline diagrams\n')
        other=ws.build_path(self.repo,self.t)
        other.mkdir(parents=True)
        (other/'other.html').write_text('keep')
        with self.assertRaisesRegex(ValueError,'cannot be combined'):
            ws.render(self.repo,'as-is',only=['checkout'],clean=True)
        def draw(args):
            self.assertTrue(args.force)
            self.assertIsNone(args.only)
            self.assertFalse((build/'obsolete.html').exists())
            self.assertFalse(archive.exists())
            self.assertTrue((build/'project.yaml').is_file())
            return {'failed':[]}
        with patch('blueprints.render',side_effect=draw),patch.object(ws,'refresh'):
            ws.render(self.repo,'as-is',clean=True)
        self.assertTrue((other/'other.html').is_file())
        self.assertTrue((self.root/'as-is/project.yaml').is_file())

    def test_render_preserves_unowned_directory(self):
        build=ws.build_path(self.repo,self.a);build.mkdir(parents=True)
        (build/'notes.txt').write_text('keep me')
        for clean in (False,True):
            with self.assertRaisesRegex(ValueError,'unowned'):ws.render(self.repo,'as-is',clean=clean)
        self.assertEqual((build/'notes.txt').read_text(),'keep me')

    def test_semantic_difference_is_conservative_and_reviewed(self):
        result=ws.compare(self.repo,self.t,self.a);ds=result['differences']
        self.assertTrue(any(d['status']=='deviation' and 'local:checkout:send' in d['target'] for d in ds))
        self.assertTrue(any(d['status']=='conforms' and 'local:order_model:total' in d['target'] for d in ds))
        self.assertTrue(any(d['status']=='unknown' and not d['target'] and d['actual']==['local:checkout:audit'] for d in ds))
        self.assertTrue(any(d['status']=='unknown' and d['target']==['entity:orders'] for d in ds))
        self.assertEqual(len({d['difference_id'] for d in ds}),len(ds))
    def test_review_requires_evidence_and_scoped_missing_proof(self):
        review=copy.deepcopy(ws.reviews(self.repo)[0]);review['evidence_refs']=[]
        with self.assertRaisesRegex(ValueError,'evidence'):ws.validate_review(review,self.t,self.a)
        review.update(status='missing',actual=[],evidence_refs=['ev_submit'])
        with self.assertRaisesRegex(ValueError,'coverage'):ws.validate_review(review,self.t,self.a)
        review['coverage']='Inspected complete submit function and runtime wiring'
        ws.validate_review(review,self.t,self.a)
    def test_many_to_one_mapping_and_conflict_rejected(self):
        review=copy.deepcopy(ws.reviews(self.repo)[0]);review['target'].append('local:checkout:failure');review['status']='partial'
        p=self.repo/'review.yaml';write_yaml(p,review);ws.import_review(self.repo,p)
        result=ws.compare(self.repo,self.t,self.a)
        self.assertFalse(any(d['origin']=='structural' and 'local:checkout:failure' in d['target'] for d in result['differences']))
        review['id']='conflict';write_yaml(p,review)
        with self.assertRaisesRegex(ValueError,'overlaps'):ws.import_review(self.repo,p)
    def test_changed_code_marks_both_models_stale_and_blocks_snapshot(self):
        (self.repo/'orders.py').write_text('changed code')
        self.assertTrue(ws.stale(self.repo,self.a))
        with self.assertRaisesRegex(ValueError,'re-analyze'):ws.snapshot(self.repo,'as-is')
    def test_feedback_is_versioned_inert_and_project_checked(self):
        packet={'schema_version':1,'project':self.t['project'],'mode':'to-be','revision':self.t['revision'],'view':'checkout','key':'local:checkout:send','kind':'target-design','message':'改成带补偿的异步事件'}
        p=self.repo/'feedback.json';write_json(p,packet);before=ws.input_hash(self.root/'to-be')
        result=ws.import_feedback(self.repo,p)
        self.assertEqual(before,ws.input_hash(self.root/'to-be'));self.assertTrue((self.root/'feedback'/(result['feedback']+'.json')).exists())
        packet['project']='wrong';write_json(p,packet)
        with self.assertRaises(ValueError):ws.import_feedback(self.repo,p)
    def test_current_snapshot_tampering_is_detected(self):
        path=self.root/'baselines/to-be'/self.t['revision']/'sources/to-be/checkout/content.puml';path.write_text('changed')
        with self.assertRaisesRegex(ValueError,'edited'):ws.load_baseline(self.repo,'to-be',self.t['revision'])
    def test_difference_feedback_is_bound_to_pair_and_subject(self):
        diff=next(d for d in ws.compare(self.repo,self.t,self.a)['differences'] if d['status']=='deviation')
        packet={'schema_version':1,'project':self.t['project'],'mode':'to-be','revision':self.t['revision'],'view':'checkout','key':'local:checkout:send','kind':'implementation','message':'Implement event delivery','difference_id':diff['difference_id'],'target_revision':self.t['revision'],'actual_revision':self.a['revision']}
        p=self.repo/'feedback.json';write_json(p,packet);ws.import_feedback(self.repo,p)
        packet['key']='local:checkout:failure';write_json(p,packet)
        with self.assertRaisesRegex(ValueError,'subject'):ws.import_feedback(self.repo,p)
    def test_local_elements_must_resolve_to_native_source_and_basis(self):
        path=self.root/'to-be/sources/to-be/checkout/view.yaml';v=read_yaml(path);v['elements'][0]['id']='missing';write_yaml(path,v)
        errors=validate_bundle(self.root/'to-be')[2]
        self.assertTrue(any('unknown local label' in e for e in errors));self.assertTrue(any('exactly once' in e for e in errors))
    def test_reference_numbers_are_not_recycled(self):
        index=self.root/'references.json';old=copy.deepcopy(self.t['records']);items={k:v for k,v in old.items() if k!='entity:orders'}
        items['entity:new']={**old['entity:orders'],'key':'entity:new','id':'new'}
        assign(index,{'mode':'to-be'},items)
        self.assertNotEqual(items['entity:new']['short'],old['entity:orders']['short'])
    def test_relocation_keeps_evidence_valid(self):
        moved=self.repo.with_name('moved');shutil.move(self.repo,moved)
        self.assertEqual(validate_bundle(ws.workspace(moved)/'as-is')[2],[])
        self.assertFalse(ws.stale(moved,ws.load_baseline(moved,'as-is',self.a['revision'])))

    def test_requirement_bytes_and_criteria_are_tracked(self):
        (self.repo/'requirements.md').write_text('changed requirement')
        self.assertTrue(any('requirements.md' in r for r in ws.stale(self.repo,self.t)))
        review=copy.deepcopy(ws.reviews(self.repo)[0])
        review.update(status='conforms',criterion_refs=['req_unique/ac_unique'])
        with self.assertRaisesRegex(ValueError,'verification evidence'):ws.validate_review(review,self.t,self.a)
    def test_metadata_integrity_and_mode_identity(self):
        path=self.root/'baselines/to-be'/self.t['revision']/'baseline.json'
        data=json.loads(path.read_text());data['records']['entity:orders']['label']='tampered';write_json(path,data)
        with self.assertRaisesRegex(ValueError,'metadata'):ws.load_baseline(self.repo,'to-be',self.t['revision'])
        path=self.root/'as-is/model/architecture.yaml';model=read_yaml(path);model['project']='another project';write_yaml(path,model)
        with self.assertRaisesRegex(ValueError,'identity'):ws.snapshot(self.repo,'as-is')
    def test_legacy_migration_keeps_backup_and_rebases_sources(self):
        from make_fixtures import make
        from lib.authoring import migrate
        repo=Path(self.temp.name)/'legacy';root=make(repo/ws.AUTHOR);migrate(root)
        result=ws.migrate(repo)
        self.assertTrue(Path(result['backup']).is_dir())
        self.assertFalse((root/'project.yaml').exists())
        self.assertEqual(validate_bundle(root/'as-is')[2],[])
        ws.init(repo,None,'to-be')
        self.assertTrue((root/'as-is/model/architecture.yaml').exists())


class InstallTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        spec=importlib.util.spec_from_file_location('archcoder_installer',SKILL/'install.py');self.module=importlib.util.module_from_spec(spec);spec.loader.exec_module(self.module)
    def test_self_contained_install_and_safe_update(self):
        dest=Path(self.temp.name)/'skills/archcoder';self.module.install(dest)
        self.assertTrue((dest/'SKILL.md').exists());self.assertTrue((dest/'assets/vendor/plantuml/plantuml.jar').exists())
        self.assertFalse((dest/'toolchain.lock.json').exists());self.assertFalse((dest/'.venv').exists())
        with self.assertRaises(ValueError):self.module.install(dest)
        self.module.install(dest,update=True)
        (dest/'README.md').write_text('local edit')
        with self.assertRaisesRegex(ValueError,'locally modified'):self.module.install(dest,update=True)
    def test_archive_contains_installable_folder_without_host_state(self):
        import zipfile
        archive=Path(self.temp.name)/'archcoder.zip';self.module.archive(archive)
        with zipfile.ZipFile(archive) as z:
            self.assertIn('archcoder/SKILL.md',z.namelist());self.assertIn('archcoder/install.py',z.namelist())
            self.assertNotIn('archcoder/toolchain.lock.json',z.namelist())
