import importlib.util
import sys
import tempfile
import time
import unittest
from pathlib import Path

SPEC = importlib.util.spec_from_file_location('lsp_probe', Path(__file__).parents[2] / 'scripts/lsp_probe.py')
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)

SERVER = '''
import json,sys,time
mode=sys.argv[1]
while True:
 headers={}
 while True:
  line=sys.stdin.buffer.readline()
  if not line:sys.exit(0)
  if line==b'\\r\\n':break
  k,v=line.decode().split(':',1);headers[k.lower()]=v.strip()
 msg=json.loads(sys.stdin.buffer.read(int(headers['content-length'])))
 if msg['method']=='exit':sys.exit(0)
 if 'id' not in msg:continue
 if mode=='timeout':time.sleep(20)
 result=None
 if msg['method']=='initialize':result={'capabilities':{'documentSymbolProvider':True,'definitionProvider':True}}
 if msg['method']=='textDocument/documentSymbol':result=[{'name':'Demo'}]
 if msg['method']=='textDocument/definition':result=[] if mode=='empty' else [{'uri':'file:///example.py','range':{}}]
 reply={'jsonrpc':'2.0','id':msg['id'],'result':result}
 if mode=='error' and msg['method']=='textDocument/definition':reply={'jsonrpc':'2.0','id':msg['id'],'error':{'code':-32603,'message':'query failed'}}
 data=json.dumps(reply).encode();sys.stdout.buffer.write(f'Content-Length: {len(data)}\\r\\n\\r\\n'.encode()+data);sys.stdout.buffer.flush()
'''


class LspProbeTests(unittest.TestCase):
    def run_probe(self, mode, timeout=2):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / 'module.py').write_text('class Demo: pass\n')
            (root / 'server.py').write_text(SERVER)
            return MODULE.probe(root, 'module.py', [sys.executable, str(root / 'server.py'), mode], timeout=timeout)

    def test_query_success_and_empty_are_distinct(self):
        found = self.run_probe('success')
        self.assertEqual(found['status'], 'completed')
        self.assertEqual(found['symbol_count'], 1)
        self.assertEqual(len(found['sha256']), 64)
        self.assertEqual(self.run_probe('empty')['status'], 'inconclusive')

    def test_protocol_error_preserves_evidence_and_fails(self):
        result = self.run_probe('error')
        self.assertEqual(result['status'], 'failed')
        self.assertIn('query failed', result['error'])
        self.assertEqual(result['records'][-1]['method'], 'textDocument/definition')

    def test_timeout_stops_server(self):
        started = time.monotonic()
        result = self.run_probe('timeout', timeout=.2)
        self.assertEqual(result['status'], 'failed')
        self.assertIn('TimeoutError', result['error'])
        self.assertLess(time.monotonic() - started, 4)

    def test_file_escape_rejected_before_starting_server(self):
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaises(ValueError):
                MODULE.probe(folder, '../outside.py', ['nonexistent-server'])
