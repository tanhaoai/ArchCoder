#!/usr/bin/env python3
"""Small bounded stdio LSP client for symbols and one definition, never a project runner."""
import argparse
import hashlib
import json
import queue
import subprocess
import tempfile
import threading
import time
from pathlib import Path


LANGUAGES={'.py':'python','.ts':'typescript','.tsx':'typescriptreact','.js':'javascript','.jsx':'javascriptreact','.java':'java','.kt':'kotlin','.cs':'csharp','.go':'go','.rs':'rust','.c':'c','.h':'c','.cpp':'cpp','.swift':'swift','.php':'php','.rb':'ruby'}
QUERIES={'symbols':('textDocument/documentSymbol','documentSymbolProvider'),'definition':('textDocument/definition','definitionProvider'),'type-definition':('textDocument/typeDefinition','typeDefinitionProvider'),'references':('textDocument/references','referencesProvider'),'implementation':('textDocument/implementation','implementationProvider'),'incoming':('callHierarchy/incomingCalls','callHierarchyProvider'),'outgoing':('callHierarchy/outgoingCalls','callHierarchyProvider')}

def probe(root, file, server, line=0, character=0, timeout=20, language=None, queries=None, initialization_options=None):
    root = Path(root).resolve()
    path = (root / file).resolve()
    if not path.is_relative_to(root):
        raise ValueError('File escapes source root')
    if line < 0 or character < 0 or timeout <= 0:
        raise ValueError('Coordinates must be nonnegative and timeout positive')
    content = path.read_bytes()
    text = content.decode('utf-8')
    lines = text.splitlines()
    if line >= len(lines) or character > len(lines[line].encode('utf-16-le')) // 2:
        raise ValueError('Position is outside the document (zero-based UTF-16 coordinates)')
    language=language or LANGUAGES.get(path.suffix)
    if not language:raise ValueError('Unknown source language; specify --language')
    queries=queries or [{'kind':'symbols','file':file,'line':line,'character':character},{'kind':'definition','file':file,'line':line,'character':character}]
    result = {'language':language,'queries':[],'documents':{},'transport': 'stdio LSP', 'server': server, 'file': file,
              'root': str(root), 'sha256': hashlib.sha256(content).hexdigest(),
              'position': {'line': line, 'character': character},
              'position_encoding': 'utf-16', 'records': [], 'status': 'failed'}
    deadline = time.monotonic() + timeout
    messages = queue.Queue()
    counter = 0
    # An isolated cwd prevents project-local Python imports by ordinary server startup.
    # Only invoke a trusted installed server; this is not an OS sandbox for server plugins.
    with tempfile.TemporaryDirectory(prefix='architecture-lsp-') as cwd, tempfile.TemporaryFile() as log:
        process = subprocess.Popen(server, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                   stderr=log, cwd=cwd)

        def receive():
            try:
                while True:
                    headers = {}
                    while True:
                        value = process.stdout.readline()
                        if not value:
                            raise EOFError('LSP server closed stdout')
                        if value == b'\r\n':
                            break
                        key, val = value.decode('ascii').split(':', 1)
                        headers[key.lower()] = val.strip()
                    length = int(headers['content-length'])
                    if not 0 < length <= 16 * 1024 * 1024:
                        raise ValueError('Invalid or oversized LSP message')
                    data = process.stdout.read(length)
                    if len(data) != length:
                        raise EOFError('Truncated LSP message')
                    messages.put(json.loads(data))
            except Exception as exc:
                messages.put(exc)

        reader = threading.Thread(target=receive, daemon=True)
        reader.start()

        def write(payload):
            data = json.dumps(payload).encode('utf-8')
            process.stdin.write(f'Content-Length: {len(data)}\r\n\r\n'.encode() + data)
            process.stdin.flush()

        def send(method, params, request=False):
            nonlocal counter
            payload = {'jsonrpc': '2.0', 'method': method, 'params': params}
            if request:
                counter += 1
                payload['id'] = counter
            write(payload)
            if not request:
                return None
            started = time.monotonic()
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise TimeoutError(f'LSP deadline exceeded during {method}')
                try:
                    msg = messages.get(timeout=remaining)
                except queue.Empty:
                    raise TimeoutError(f'LSP deadline exceeded during {method}') from None
                if isinstance(msg, Exception):
                    raise msg
                if 'method' in msg and 'id' in msg:
                    if msg['method']=='workspace/configuration':reply={'result':[{} for _ in msg.get('params',{}).get('items',[])]}
                    elif msg['method']=='workspace/workspaceFolders':reply={'result':[{'uri':root.as_uri(),'name':root.name}]}
                    elif msg['method'] in {'client/registerCapability','window/workDoneProgress/create'}:reply={'result':None}
                    else:reply={'error':{'code':-32601,'message':'Read-only probe does not support this server request'}}
                    write({'jsonrpc':'2.0','id':msg['id'],**reply})
                    continue
                if msg.get('id') == counter and 'method' not in msg:
                    result['records'].append({'method': method,
                        'elapsed_seconds': round(time.monotonic() - started, 3), 'response': msg})
                    if 'error' in msg:
                        raise RuntimeError(f"{method}: {msg['error']}")
                    return msg.get('result')

        try:
            initialized = send('initialize', {'processId': None, 'rootUri': root.as_uri(),
                'workspaceFolders':[{'uri':root.as_uri(),'name':root.name}],
                'capabilities': {'textDocument':{'callHierarchy':{}},'workspace':{'configuration':True,'workspaceFolders':True},'general': {'positionEncodings': ['utf-16']}},
                'initializationOptions': initialization_options or {}}, True)
            capabilities = (initialized or {}).get('capabilities', {})
            if capabilities.get('positionEncoding', 'utf-16') != 'utf-16':
                raise ValueError('Server did not negotiate UTF-16 positions')
            send('initialized', {})
            result['capabilities']=capabilities
            if language=='python':
                send('workspace/didChangeConfiguration', {'settings': {'pylsp': {'plugins': {
                    key: {'enabled': False} for key in ['pycodestyle', 'pyflakes', 'mccabe',
                        'pylint', 'ruff', 'autopep8', 'yapf', 'rope_autoimport']}}}})
            opened={}
            for query in queries:
                kind=query.get('kind');relative=query.get('file',file);qpath=(root/relative).resolve()
                if not qpath.is_relative_to(root):raise ValueError('Query file escapes source root')
                raw=qpath.read_bytes();qtext=raw.decode('utf-8');qlines=qtext.splitlines()
                qline=query.get('line',line);qchar=query.get('character',character)
                if qline<0 or qchar<0 or qline>=len(qlines) or qchar>len(qlines[qline].encode('utf-16-le'))//2:raise ValueError('Query position outside document')
                qlang=query.get('language') or (language if relative==file else LANGUAGES.get(qpath.suffix))
                if not qlang or kind not in QUERIES:raise ValueError('Unknown query language/kind')
                if qpath not in opened:
                    opened[qpath]=hashlib.sha256(raw).hexdigest()
                    result['documents'][relative]={'sha256':opened[qpath],'language':qlang}
                    send('textDocument/didOpen',{'textDocument':{'uri':qpath.as_uri(),'languageId':qlang,'version':1,'text':qtext}})
                method,capability=QUERIES[kind]
                item={**query,'file':relative,'language':qlang}
                if capabilities.get(capability) is None or capabilities.get(capability) is False:
                    item.update(status='unsupported',result=None);result['queries'].append(item);continue
                params={'textDocument':{'uri':qpath.as_uri()}}
                if kind!='symbols':params['position']={'line':qline,'character':qchar}
                if kind=='references':params['context']={'includeDeclaration':True}
                if kind in {'incoming','outgoing'}:
                    prepared=send('textDocument/prepareCallHierarchy',params,True) or []
                    answer=[{'item':entry,'calls':send(method,{'item':entry},True)} for entry in prepared]
                else:answer=send(method,params,True)
                item.update(status='returned' if answer else 'empty',result=answer);result['queries'].append(item)
            for qpath,expected in opened.items():
                if hashlib.sha256(qpath.read_bytes()).hexdigest()!=expected:raise ValueError('Source changed during semantic queries: '+str(qpath))
            result['symbol_count']=sum(len(q['result'] or []) for q in result['queries'] if q['kind']=='symbols')
            result['definition_resolved']=any(q['kind']=='definition' and bool(q['result']) for q in result['queries'])
            result['status']='completed' if all(q['status']=='returned' for q in result['queries']) else 'inconclusive'
            send('shutdown', None, True)
            send('exit', {})
        except Exception as exc:
            result.update(status='failed', error=f'{type(exc).__name__}: {exc}')
        finally:
            try:
                process.wait(timeout=0.5)
            except subprocess.TimeoutExpired:
                process.terminate()
                try:
                    process.wait(timeout=1)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
            reader.join(timeout=1)
            process.stdin.close()
            process.stdout.close()
            log.seek(0, 2)
            log.seek(max(0, log.tell() - 5000))
            result['server_log'] = log.read().decode(errors='replace')
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--initialization-options',help='JSON object with trusted server initialization settings')
    parser.add_argument('--language',help='LSP language ID; inferred for common file extensions')
    parser.add_argument('--queries',help='JSON array of kind/file/line/character queries in one server session')
    parser.add_argument('--query',action='append',choices=QUERIES,help='Query at the selected file/position; repeat for several capabilities')
    parser.add_argument('--root', required=True)
    parser.add_argument('--file', required=True)
    server = parser.add_mutually_exclusive_group(required=True)
    server.add_argument('--server', help='Trusted stdio server executable; use an absolute path')
    server.add_argument('--pylsp-python', help='Python interpreter with installed pylsp/Jedi')
    parser.add_argument('--server-arg', action='append', default=[])
    parser.add_argument('--cache-dir', help='Writable Jedi/Parso cache directory, required for --pylsp-python')
    parser.add_argument('--line', type=int, default=0, help='Zero-based line')
    parser.add_argument('--character', type=int, default=0, help='Zero-based UTF-16 code-unit offset')
    parser.add_argument('--timeout', type=float, default=20, help='Total query deadline in seconds')
    parser.add_argument('--output', required=True)
    args = parser.parse_args()
    if args.pylsp_python and (not args.cache_dir or args.server_arg):
        parser.error('--pylsp-python requires --cache-dir and does not accept --server-arg')
    command = [args.server, *args.server_arg]
    if args.pylsp_python:
        cache = Path(args.cache_dir).resolve()
        cache.mkdir(parents=True, exist_ok=True)
        launcher = ("import sys,jedi,parso.cache; from pathlib import Path; "
                    "cache=Path(sys.argv[1]); jedi.settings.cache_directory=str(cache/'jedi'); "
                    "parso.cache._default_cache_path=str(cache/'parso'); "
                    "sys.argv=[sys.argv[0]]; from pylsp.__main__ import main; main()")
        command = [str(Path(args.pylsp_python).resolve()), '-I', '-c', launcher, str(cache)]
    started = time.monotonic()
    try:
        queries=json.loads(Path(args.queries).read_text()) if args.queries else ([{'kind':kind,'file':args.file,'line':args.line,'character':args.character} for kind in args.query] if args.query else None)
        result = probe(args.root, args.file, command, args.line, args.character, args.timeout,args.language,queries,json.loads(Path(args.initialization_options).read_text()) if args.initialization_options else None)
    except Exception as exc:
        result = {'status': 'failed', 'error': f'{type(exc).__name__}: {exc}'}
    result['elapsed_seconds'] = round(time.monotonic() - started, 3)
    Path(args.output).write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps({key: result[key] for key in ['status', 'elapsed_seconds']}))
    return {'completed': 0, 'failed': 1, 'inconclusive': 2}[result['status']]


if __name__ == '__main__':
    raise SystemExit(main())
