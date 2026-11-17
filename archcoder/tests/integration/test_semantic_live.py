"""Optional real language-server checks; no application imports or startup."""
import json,os,subprocess,sys,tempfile,unittest
from pathlib import Path
SKILL=Path(__file__).resolve().parents[2]

class LiveSemanticQueries(unittest.TestCase):
    def run_query(self,language,server_args,queries,extra=()):
        with tempfile.TemporaryDirectory() as tmp:
            output=Path(tmp)/'result.json';q=Path(tmp)/'queries.json';q.write_text(json.dumps(queries))
            root=SKILL/'tests/fixtures/semantic'/language
            result=subprocess.run([sys.executable,str(SKILL/'scripts/lsp_probe.py'),'--root',str(root),'--file',queries[0]['file'],'--queries',str(q),'--timeout','45','--output',str(output),*server_args,*extra],capture_output=True,text=True)
            self.assertIn(result.returncode,(0,2),result.stderr+result.stdout)
            return json.loads(output.read_text())

    @unittest.skipUnless(os.environ.get('ARCHCODER_TS_SERVER'),'Requires trusted TypeScript language server')
    def test_typescript_alias_interface_implementation_and_calls(self):
        kinds=['definition','references','implementation']
        queries=[{'kind':k,'file':'payment.ts','line':0,'character':20} for k in kinds]+[{'kind':'outgoing','file':'orders.ts','line':1,'character':18}]
        extra=['--initialization-options',os.environ['ARCHCODER_TS_INIT']] if os.environ.get('ARCHCODER_TS_INIT') else []
        result=self.run_query('typescript',['--server',os.environ['ARCHCODER_TS_SERVER'],'--server-arg=--stdio'],queries,extra)
        self.assertEqual(result['status'],'completed')
        impl=next(q for q in result['queries'] if q['kind']=='implementation')['result']
        self.assertTrue(any('payment.ts' in json.dumps(x) for x in impl))
        outgoing=next(q for q in result['queries'] if q['kind']=='outgoing')['result']
        self.assertTrue(any(x['calls'] for x in outgoing))
        self.assertEqual(len(result['documents']),2)

    @unittest.skipUnless(os.environ.get('ARCHCODER_TS_SERVER'),'Requires trusted TypeScript language server')
    def test_javascript_commonjs_cross_file_definition(self):
        extra=['--initialization-options',os.environ['ARCHCODER_TS_INIT']] if os.environ.get('ARCHCODER_TS_INIT') else []
        result=self.run_query('javascript',['--server',os.environ['ARCHCODER_TS_SERVER'],'--server-arg=--stdio'],[{'kind':'definition','file':'orders.js','line':1,'character':53},{'kind':'type-definition','file':'orders.js','line':1,'character':53},{'kind':'references','file':'orders.js','line':1,'character':53}],extra)
        self.assertEqual(result['status'],'completed')
        self.assertIn('orders.js',json.dumps(result['queries'][0]['result']))
        self.assertIn('payment.js',json.dumps(result['queries'][1]['result']))

    @unittest.skipUnless(os.environ.get('ARCHCODER_PYLSP_PYTHON'),'Requires trusted pylsp interpreter')
    def test_python_alias_cross_file_definition_and_capability_fallback(self):
        with tempfile.TemporaryDirectory() as cache:
            result=self.run_query('python',['--pylsp-python',os.environ['ARCHCODER_PYLSP_PYTHON'],'--cache-dir',cache],[{'kind':k,'file':'orders.py','line':4,'character':22} for k in ['definition','references','implementation']])
        records={q['kind']:q for q in result['queries']}
        self.assertIn('payment.py',json.dumps(records['definition']['result']))
        self.assertEqual(records['references']['status'],'returned')
        if result['capabilities'].get('implementationProvider'):
            self.assertIn(records['implementation']['status'],('empty','returned'))
        else:self.assertEqual(records['implementation']['status'],'unsupported')
