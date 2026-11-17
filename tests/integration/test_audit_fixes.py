import copy
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from jinja2 import Environment,FileSystemLoader

SKILL=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(SKILL/'scripts'))
from demo import create
from lib import workspace as ws, code_reader
from lib.evidence import locate
from lib.validation import validate_bundle
from lib.common import read_yaml,write_yaml,digest

class EvidenceAndRendering(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.repo=create(Path(self.tmp.name)/'demo');self.author=ws.workspace(self.repo)/'as-is'

    def test_out_of_bounds_ranges_fail_and_symbol_only_resolves(self):
        path=self.author/'model/architecture.yaml';m=read_yaml(path)
        m['evidence'][0]['line']=999999;write_yaml(path,m)
        self.assertTrue(any('outside' in e for e in validate_bundle(self.author)[2]))
        ev=m['evidence'][0];ev.pop('line');ev['symbol']='submit'
        resolved=locate(self.repo/'orders.py',ev)
        self.assertEqual(resolved['line'],12);self.assertIn('result = charge(order)',resolved['excerpt'])
        ev['symbol']='does_not_exist'
        with self.assertRaisesRegex(ValueError,'0 declarations'):locate(self.repo/'orders.py',ev)
        ev.update(line=12,end_line=11)
        with self.assertRaisesRegex(ValueError,'outside'):locate(self.repo/'orders.py',ev)

    def test_non_utf8_snapshot_is_lossless_and_range_checked(self):
        source=self.repo/'legacy.py';content='# coding: gb18030\n# 支付\ndef pay():\n    return 42\n'.encode('gb18030');source.write_bytes(content)
        ev={'id':'legacy','source':'repo','path':'legacy.py','symbol':'pay','sha256':digest(source)}
        self.assertEqual(locate(source,ev)['line'],3)
        model={'sources':[{'id':'repo','root':str(self.repo)}],'evidence':[ev]}
        snap=self.repo/'snapshot';files=code_reader.capture(self.repo,model,snap)
        base={'project':'Test','mode':'as-is','revision':'A123456789012','code_files':files}
        build=self.repo/'build';code_reader.publish(build,snap,base)
        self.assertIn('支付',(build/next(iter(files.values()))['page']).read_text())
        self.assertEqual(next((snap/'code').glob('*.txt')).read_bytes(),content)

    def test_real_publisher_escapes_all_model_text(self):
        from lib.interactive import publish
        m,manifest,errs=validate_bundle(self.author);self.assertFalse(errs)
        attack='<img src=x onerror="window.injected=1">'
        m.update(project=attack,scope=attack,limitations=[attack])
        for v in manifest['views']:
            v.update(title=attack,description=attack)
            for suffix in ('.svg','.dark.svg'):
                p=self.author/'rendered'/f'{v["id"]}{suffix}';p.parent.mkdir(exist_ok=True)
                p.write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 500 500" data-content-top="0"><g><text x="10" y="40">Trusted diagram</text></g></svg>')
        publish(self.author,m,manifest,{}, {})
        html=(self.author/'index.html').read_text()
        self.assertNotIn(attack,html)
        self.assertIn('&lt;img',html)
        self.assertIn('Trusted diagram',html)
        self.assertIn('<svg',html)
        self.assertNotIn('&lt;svg',html)

class InstallationUpdate(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        spec=importlib.util.spec_from_file_location('installer',SKILL/'install.py');self.inst=importlib.util.module_from_spec(spec);spec.loader.exec_module(self.inst)
        self.dest=Path(self.tmp.name)/'installed';self.inst.install(self.dest)
        (self.dest/'.venv').mkdir();(self.dest/'.venv/kept').write_text('existing environment')

    def test_update_keeps_environment(self):
        result=self.inst.install(self.dest,update=True)
        self.assertEqual(result['setup'],'preserved')
        self.assertEqual((self.dest/'.venv/kept').read_text(),'existing environment')
        self.assertTrue((Path(result['backup'])/'.venv/kept').exists())

    def test_setup_failure_rolls_back(self):
        old=(self.dest/'.archcoder-install.json').read_bytes()
        with patch.object(self.inst,'bootstrap',side_effect=RuntimeError('setup failed')):
            with self.assertRaisesRegex(RuntimeError,'setup failed'):self.inst.install(self.dest,update=True,setup=True)
        self.assertEqual((self.dest/'.archcoder-install.json').read_bytes(),old)
        self.assertEqual((self.dest/'.venv/kept').read_text(),'existing environment')

    def test_preserved_python_still_executes_after_update(self):
        import subprocess,venv
        venv.EnvBuilder(with_pip=False,symlinks=True).create(self.dest/'.venv')
        self.inst.install(self.dest,update=True)
        result=subprocess.run([str(self.dest/'.venv/bin/python'),'-c','import sys; print(sys.prefix)'],text=True,capture_output=True,check=True)
        self.assertEqual(result.stdout.strip(),str(self.dest/'.venv'))

    def test_changed_dependencies_require_setup_without_mutating_install(self):
        import shutil
        source=Path(self.tmp.name)/'new-source';shutil.copytree(SKILL,source,ignore=self.inst.IGNORE)
        (source/'requirements.txt').write_text('different==1.0\n')
        marker=(self.dest/'.archcoder-install.json').read_bytes()
        with patch.object(self.inst,'SOURCE',source):
            with self.assertRaisesRegex(ValueError,'Dependencies changed'):self.inst.install(self.dest,update=True)
        self.assertEqual((self.dest/'.archcoder-install.json').read_bytes(),marker)
        self.assertEqual((self.dest/'.venv/kept').read_text(),'existing environment')

class AnalysisAndReview(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.repo=create(Path(self.tmp.name)/'repo');self.author=ws.workspace(self.repo)/'as-is'
        self.a=ws.load_baseline(self.repo,'as-is',ws.config(self.repo)['latest']['as-is'])
        self.t=ws.load_baseline(self.repo,'to-be',ws.config(self.repo)['latest']['to-be'])

    def test_new_uncited_file_invalidates_even_with_valid_evidence(self):
        (self.repo/'consumer.py').write_text('def consume(event): pass\n')
        self.assertTrue(any('consumer.py' in reason for reason in ws.stale(self.repo,self.a)))
        with self.assertRaisesRegex(ValueError,'inventory changed'):ws.snapshot(self.repo,'as-is')

    def test_coverage_missing_incomplete_or_changed_cannot_claim_complete(self):
        from lib import analysis
        model,manifest,_=validate_bundle(self.author)
        p=self.author/'coverage.yaml';data=read_yaml(p);p.unlink()
        self.assertEqual(analysis.coverage(self.author,model,manifest)['status'],'unassessed')
        data['obligations'][0]['status']='partial';data['obligations'][0]['gaps']=['Cancellation not traced'];write_yaml(p,data)
        analysis.start(self.author,model)
        with self.assertRaisesRegex(ValueError,'Complete coverage'):analysis.accept(self.author,model,manifest,'Inspected')
        data['claim']='partial';write_yaml(p,data)
        result=analysis.accept(self.author,model,manifest,'Documented cancellation gap')
        self.assertEqual(result['status'],'partial')
        self.assertEqual(ws.snapshot(self.repo,'as-is')['analysis']['status'],'partial')
        data['scope']='Changed scope';write_yaml(p,data)
        with self.assertRaisesRegex(ValueError,'Coverage changed'):ws.snapshot(self.repo,'as-is')

    def test_analysis_start_end_inventory_must_match(self):
        from lib import analysis
        m,v,_=validate_bundle(self.author);analysis.start(self.author,m)
        (self.repo/'new_route.py').write_text('def route(): pass\n')
        with self.assertRaisesRegex(ValueError,'during analysis'):analysis.accept(self.author,m,v,'Inspected previous files')

    def test_unrelated_display_change_keeps_findings_related_change_invalidates(self):
        p=self.author/'model/architecture.yaml';m=read_yaml(p)
        next(e for e in m['entities'] if e['id']=='caller')['name']='Renamed caller'
        write_yaml(p,m);new=ws.snapshot(self.repo,'as-is')
        self.assertEqual([r['status'] for r in ws.reviews(self.repo)],['deviation','conforms'])
        next(e for e in m['entities'] if e['id']=='payment')['responsibility']='Changed payment contract'
        write_yaml(p,m);new=ws.snapshot(self.repo,'as-is')
        reviews={r['id']:r for r in ws.reviews(self.repo)}
        self.assertTrue(reviews['async_delivery']['needs_review'])
        self.assertEqual(reviews['async_delivery']['status'],'unknown')
        self.assertEqual(reviews['money_type']['status'],'conforms')
        pair=ws.compare(self.repo,self.t,new)
        self.assertTrue(any(d.get('needs_review') for d in pair['differences']))

    def test_mapping_can_have_independent_property_findings(self):
        item=copy.deepcopy(ws.reviews(self.repo)[0]);item.update(id='idempotency',attribute='幂等处理',criterion_refs=['req_unique/ac_unique'],status='unknown',summary='Need concurrency evidence')
        path=self.repo/'finding.yaml';write_yaml(path,item);ws.import_review(self.repo,path)
        data=read_yaml(ws.workspace(self.repo)/'comparisons.yaml')
        self.assertEqual(data['schema_version'],2)
        self.assertEqual(len(data['mappings']),2);self.assertEqual(len(data['reviews']),3)
        findings=[d for d in ws.compare(self.repo,self.t,self.a)['differences'] if d['target']==['local:checkout:send']]
        self.assertEqual(len(findings),2)
        self.assertEqual({d['status'] for d in findings},{'deviation','unknown'})
        item['id']='duplicate';write_yaml(path,item)
        with self.assertRaisesRegex(ValueError,'same mapping'):ws.import_review(self.repo,path)

    def test_snapshot_failure_keeps_latest_and_retry_preserves_reviews(self):
        from lib import review_store
        path=self.author/'model/architecture.yaml';m=read_yaml(path)
        next(e for e in m['entities'] if e['id']=='caller')['name']='Renamed caller'
        write_yaml(path,m);before=ws.reviews(self.repo)
        with patch.object(review_store,'advance',side_effect=RuntimeError('interrupted')):
            with self.assertRaisesRegex(RuntimeError,'interrupted'):ws.snapshot(self.repo,'as-is')
        self.assertEqual(ws.config(self.repo)['latest']['as-is'],self.a['revision'])
        self.assertEqual(ws.reviews(self.repo),before)
        new=ws.snapshot(self.repo,'as-is')
        self.assertEqual([r['status'] for r in ws.reviews(self.repo)],['deviation','conforms'])
        self.assertTrue(all(r['actual_revision']==new['revision'] for r in ws.reviews(self.repo)))

    def test_retry_recovers_reviews_when_latest_already_changed(self):
        path=self.author/'model/architecture.yaml';m=read_yaml(path)
        next(e for e in m['entities'] if e['id']=='caller')['name']='Renamed caller'
        write_yaml(path,m)
        # Simulate an older publisher interrupted after changing latest, before reviews.
        from lib import review_store
        with patch.object(review_store,'advance',side_effect=RuntimeError('interrupted')):
            with self.assertRaises(RuntimeError):ws.snapshot(self.repo,'as-is')
        revisions=[p.name for p in (ws.workspace(self.repo)/'baselines/as-is').iterdir() if p.name!=self.a['revision']]
        config=ws.config(self.repo);config['latest']['as-is']=revisions[0];write_yaml(ws.workspace(self.repo)/'workspace.yaml',config)
        new=ws.snapshot(self.repo,'as-is')
        self.assertEqual([r['status'] for r in ws.reviews(self.repo)],['deviation','conforms'])
        self.assertTrue(all(r['actual_revision']==new['revision'] for r in ws.reviews(self.repo)))

    def test_source_added_during_capture_blocks_publication(self):
        path=self.author/'model/architecture.yaml';m=read_yaml(path);m['scope']+=' Updated explanation';write_yaml(path,m)
        original=code_reader.capture
        def changed(*args):
            result=original(*args);(self.repo/'new_consumer.py').write_text('def consume(): pass\n');return result
        with patch.object(code_reader,'capture',side_effect=changed):
            with self.assertRaisesRegex(ValueError,'inventory changed'):ws.snapshot(self.repo,'as-is')
        self.assertEqual(ws.config(self.repo)['latest']['as-is'],self.a['revision'])

    def test_shared_decisions_reject_changed_facts_without_changing_conclusions(self):
        pair=ws.compare(self.repo,self.t,self.a);finding=next(d for d in pair['differences'] if d['status']=='deviation')
        packet={'schema_version':1,'kind':'review-decisions','project':self.a['project'],'decisions':[{'signature':finding['decision_key'],'dismissed':True,'label':finding['summary'],'note':'Reviewed exception with team'}]}
        path=self.repo/'.cache/decisions.json';path.parent.mkdir(exist_ok=True);path.write_text(json.dumps(packet))
        before=ws.reviews(self.repo);ws.import_decisions(self.repo,path)
        self.assertEqual(ws.reviews(self.repo),before)
        packet['decisions'][0]['signature']='finding:obsolete';path.write_text(json.dumps(packet))
        with self.assertRaisesRegex(ValueError,'stale'):ws.import_decisions(self.repo,path)

    def test_identity_moves_splits_and_cycles(self):
        from lib import identities
        records=self.a['records'];old='local:retired:payment'
        result=identities.register(self.author,records,old,['local:checkout:send'],'Moved to checkout')
        self.assertEqual(result['targets'],['local:checkout:send'])
        identities.register(self.author,records,'view:old_checkout',['view:checkout','view:order_model'],'Split behavior and data')
        mapping=identities.validate(self.author,records)
        self.assertEqual(len(mapping['view:old_checkout']['targets']),2)
        build=self.repo/'.cache/aliases';identities.publish(build,{**self.a,'identity_map':mapping})
        html=(build/'views/old_checkout.html').read_text()
        self.assertIn('checkout.html',html);self.assertIn('order_model.html',html)
        with self.assertRaisesRegex(ValueError,'Cyclic'):identities.register(self.author,records,'view:loop',['view:loop'],'Invalid cycle')
        self.assertNotIn('view:loop',identities.load(self.author))
