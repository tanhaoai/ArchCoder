"""Separate native legends from the reader canvas without guessing their content."""
from collections import Counter
import json
import re
import xml.etree.ElementTree as ET

NS = 'http://www.w3.org/2000/svg'


def without_legend(compiled):
    source = re.sub(r'(?ms)^[ \t]*legend\b[^\n]*\n.*?^[ \t]*endlegend\b[^\n]*', '', compiled)
    return re.sub(r'(?m)^\s*SHOW_LEGEND\(\)\s*$', '', source)


def attach(full_svg, reader_svg, kind):
    full, reader = ET.fromstring(full_svg), ET.fromstring(reader_svg)
    text = lambda n: ''.join(n.itertext()).replace('\xa0', ' ')
    nodes = [n for n in full.iter() if n.tag == '{'+NS+'}text']
    missing = Counter(text(n) for n in nodes)-Counter(text(n) for n in reader.iter() if n.tag == '{'+NS+'}text')
    selected = []
    for n in reversed(nodes):
        value = text(n)
        if missing[value] > 0:
            selected.append(n);missing[value] -= 1
    rows = {}
    rects = [n for n in full.iter() if n.tag == '{'+NS+'}rect']
    for n in sorted(selected, key=lambda n: (float(n.get('y', 0)), float(n.get('x', 0)))):
        value = text(n).strip()
        if not value or value == 'Legend':
            continue
        y = round(float(n.get('y', 0)), 1)
        row = rows.setdefault(y, {'text': '', 'color': None})
        row['text'] = (row['text']+' '+value).strip()
        x = float(n.get('x', 0));cy = y-float(n.get('font-size', 14))/2
        for rect in rects:
            rx, ry, w, h = (float(rect.get(k, 0)) for k in ('x', 'y', 'width', 'height'))
            fill = rect.get('fill', '').lower()
            if rx <= x <= rx+w and ry <= cy <= ry+h and re.fullmatch('#[0-9a-f]{6}', fill) and fill not in {'#ffffff', '#f8fafd', '#0b1220'} and h < 80:
                row['color'] = fill
    entries = list(rows.values())
    if kind == 'sequence' and not entries:
        entries = [{'text': s, 'color': None} for s in ('实线开放箭头 · 异步消息', '实线实心箭头 · 同步调用')]
    meta = ET.SubElement(reader, '{'+NS+'}metadata', {'data-archcoder-legend': 'true'})
    meta.text = json.dumps(entries, ensure_ascii=False)
    return ET.tostring(reader, encoding='unicode')


def entries(svg):
    root = ET.fromstring(svg)
    return next((json.loads(n.text) for n in root.iter() if n.get('data-archcoder-legend') == 'true'), [])
