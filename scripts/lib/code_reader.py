"""Frozen, hash-checked source files and an offline full-file reader."""
from __future__ import annotations
import hashlib
from pathlib import Path
from jinja2 import Environment, FileSystemLoader, select_autoescape
from .common import SKILL, inside, output, digest
from .evidence import decode


def capture(author, model, destination):
    sources = {s['id']: s for s in model['sources']}
    files = {}
    for ev in model.get('evidence', []):
        key = ev['source']+':'+ev['path']
        if key in files:
            continue
        path = inside((Path(author)/sources[ev['source']]['root']).resolve(), ev['path'])
        content = path.read_bytes()
        if hashlib.sha256(content).hexdigest() != ev['sha256']:
            raise ValueError('Evidence changed during source capture: '+ev['path'])
        text, encoding = decode(content, path, ev.get('encoding'))
        ident = hashlib.sha256(key.encode()).hexdigest()[:24]
        snapshot = 'code/'+ev['sha256']+'.txt'
        output(destination, snapshot).write_bytes(content)
        files[key] = {'path': ev['path'], 'sha256': ev['sha256'], 'snapshot': snapshot,
                      'page': 'code/'+ident+'.html', 'encoding': encoding, 'lines': len(text.splitlines())}
    return files


def verify(snapshot, base):
    for entry in base.get('code_files', {}).values():
        path = inside(snapshot, entry['snapshot'])
        if not path.is_file() or digest(path) != entry['sha256']:
            raise ValueError('Frozen source was edited: '+entry['path'])


def publish(build, snapshot, base):
    env = Environment(loader=FileSystemLoader(SKILL/'assets/templates/html'), autoescape=True)
    live = set()
    for entry in base.get('code_files', {}).values():
        content, _ = decode(inside(snapshot, entry['snapshot']).read_bytes(), entry['path'], entry.get('encoding'))
        # split('\n') preserves the complete file, including a final empty line.
        page = env.get_template('code.html.j2').render(entry=entry, base=base, lines=content.split('\n'), content=content,
            source_css=(SKILL/'assets/templates/html/source-code.css').read_text(),
            source_js=(SKILL/'assets/templates/html/source-code.js').read_text())
        output(build, entry['page']).write_text(page, encoding='utf-8')
        live.add(entry['page'])
    folder = Path(build)/'code'
    if folder.exists():
        for path in folder.glob('*.html'):
            if str(path.relative_to(build)) not in live:
                path.unlink()
