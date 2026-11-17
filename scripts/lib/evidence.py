"""Resolve evidence to a checked text range without executing project code."""
from __future__ import annotations
import ast
import codecs
import io
import tokenize
from pathlib import Path


def decode(content, path, encoding=None):
    if encoding:
        codec = codecs.lookup(encoding).name
    elif content.startswith(codecs.BOM_UTF8):
        codec = 'utf-8-sig'
    elif content.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        codec = 'utf-16'
    elif Path(path).suffix == '.py':
        codec = tokenize.detect_encoding(io.BytesIO(content).readline)[0]
    else:
        codec = 'utf-8'
    try:
        text = content.decode(codec)
    except (UnicodeError, LookupError) as exc:
        raise ValueError(f'{path}: cannot decode evidence; register its encoding') from exc
    if '\x00' in text:
        raise ValueError(f'{path}: binary evidence has no source text range')
    return text, codec


def locate(path, ev, content=None):
    path = Path(path)
    text, codec = decode(path.read_bytes() if content is None else content, path, ev.get('encoding'))
    # Empty modules have a conventional source range 1:1 without executing them.
    lines = text.splitlines() or ['']
    start, end = ev.get('line'), ev.get('end_line')
    resolved = 'line'
    if start is None:
        symbol = ev.get('symbol', '')
        if path.suffix != '.py':
            raise ValueError(f'{ev["id"]}: register line/end_line for {symbol!r}; no symbol resolver for {path.suffix}')
        try:
            tree = ast.parse(text)
        except SyntaxError as exc:
            raise ValueError(f'{ev["id"]}: cannot resolve symbol; register a checked line range') from exc
        matches = []
        def visit(node, prefix=''):
            for child in ast.iter_child_nodes(node):
                if isinstance(child, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                    name = prefix + child.name
                    if symbol == name or ('.' not in symbol and symbol == child.name):
                        matches.append(child)
                    visit(child, name+'.')
                else:
                    visit(child, prefix)
        visit(tree)
        if len(matches) != 1:
            raise ValueError(f'{ev["id"]}: symbol {symbol!r} resolves to {len(matches)} declarations; register an explicit range')
        node = matches[0]
        start = min([node.lineno]+[d.lineno for d in node.decorator_list])
        end = node.end_lineno if end is None else end
        resolved = 'python-ast'
    if end is None:
        end = min(len(lines), start+15)
    if not 1 <= start <= end <= len(lines):
        raise ValueError(f'{ev["id"]}: evidence range {start}:{end} is outside {path.name} (1:{len(lines)})')
    return {'line': start, 'end_line': end, 'encoding': codec, 'locator': resolved,
            'excerpt': '\n'.join(f'{i+1}: {lines[i]}' for i in range(start-1,end)),
            'excerpt_start': start, 'excerpt_end': end,
            'excerpt_lines': [{'number': i+1, 'text': lines[i]} for i in range(start-1, end)]}
