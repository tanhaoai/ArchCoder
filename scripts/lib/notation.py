"""Render-only reading aids for the supported PlantUML dialect.

Keep operators, endpoints, guards, aliases and trusted anchors unchanged. Text is
added before native layout, so SVG, PNG and offline HTML share the same hints.
This is intentionally not a general PlantUML parser: unknown syntax stays native.
"""
from __future__ import annotations

import re

STAMP = "' ArchCoder notation hints v1"
ENDPOINT = r'(?:\[\*\]|\[H\*?\]|"[^"\n]+"|[\w.$]+)'
EDGE = re.compile(
    rf'^(?P<indent>\s*)(?P<left>{ENDPOINT})\s*'
    r'(?P<lm>"[^"\n]+"\s+)?'
    r'(?P<arrow>(?:\[[^\]\n]+\]|[-.<>|ox*{}\\/])+)' 
    r'\s*(?P<rm>"[^"\n]+"\s+)?'
    rf'(?P<right>{ENDPOINT})(?P<tail>\s*(?:\+\+|--|\*\*|!!)?\s*)'
    r'(?::(?P<label>.*))?$')
IE = {'||': '恰好一个', '|o': '零或一个', 'o|': '零或一个',
      '}o': '零到多个', 'o{': '零到多个', '}|': '至少一个', '|{': '至少一个'}


def _append(line, hint):
    """Do not duplicate an explicit author-provided reading aid."""
    if f'【{hint}】' in line:
        return line
    return line.rstrip() + f' 【{hint}】'


def _edge_hint(match, kind):
    arrow = match['arrow']
    styles = re.findall(r'\[([^\]]+)\]', arrow)
    if any(re.search(r'\b(hidden|invisible)\b', s) for s in styles):
        return None
    arrow = re.sub(r'\[[^\]]+\]', '', arrow)
    left, right = match['left'], match['right']
    if kind == 'sequence':
        if '<' in arrow and '>' in arrow:
            return None
        if 'x' in arrow:
            return '丢失消息'
        # Dashed replies must not become async labels just because the head is open.
        dashed = '--' in arrow or any(re.search(r'\b(dashed|dotted)\b', s) for s in styles)
        if dashed:
            return None
        if arrow in {'->>', '<<-'}:
            return '异步'
        if arrow in {'->', '<-'}:
            return '同步'
    elif kind in {'component', 'er'}:
        ie = re.fullmatch(r'(\|\||\|o|\}o|\}\|)(--|\.\.)(\|\||o\||o\{|\|\{)', arrow)
        if kind == 'er' and ie:
            return f'{ie[1]}：{IE[ie[1]]}；{ie[3]}：{IE[ie[3]]}'
        if arrow in {'<|--', '--|>', '<|-', '-|>'}:
            return '继承'
        if arrow in {'<|..', '..|>'}:
            return '接口实现'
        if arrow in {'*--', '--*', '*-', '-*'}:
            return '组合'
        if arrow in {'o--', '--o', 'o-', '-o'}:
            return '聚合'
        if arrow in {'..>', '<..'}:
            return '依赖'
        if arrow in {'-->', '<--', '->', '<-'}:
            return '定向关联'
        if arrow in {'--', '-'}:
            return '关联'
    elif kind == 'state':
        if arrow.startswith('<') and not arrow.endswith('>'):
            left, right = right, left
        elif not arrow.endswith('>') or arrow.startswith('<'):
            return None
        if left == '[*]':
            return '初始转移'
        if right == '[*]':
            return '进入终态'
    return None


def annotate_source(source, kind):
    if kind not in {'sequence', 'er', 'component', 'state', 'activity'} or STAMP in source:
        return source
    out, legends = [], []
    block = None
    member_depth = 0
    def explain(text):
        if text not in legends:
            legends.append(text)
    for line in source.splitlines():
        stripped = line.strip()
        if block:
            out.append(line)
            if (block == 'comment' and "'/" in stripped) or re.match(r'end\s*'+block+r'\b', stripped):
                block = None
            continue
        if stripped.startswith("/'"):
            out.append(line)
            if "'/" not in stripped[2:]:
                block = 'comment'
            continue
        if stripped.startswith(("'", '!', '@', 'skinparam')):
            out.append(line)
            continue
        if re.match(r'(?:note|hnote|rnote|legend|header|footer|title)\b', stripped):
            word = stripped.split()[0]
            if word in {'legend', 'header', 'footer', 'title'}:
                if word == 'legend' or stripped == word:
                    block = word
            elif ':' not in stripped and not re.match(r'(?:note|hnote|rnote)\s+"', stripped):
                block = 'note'
            out.append(line)
            continue
        edge = EDGE.fullmatch(line)
        if edge and re.search(r'[-.]', edge['arrow']):
            if re.search(r'\[[^\]]*\b(?:hidden|invisible)\b', edge['arrow']):
                out.append(line)
                continue
            hint = _edge_hint(edge, kind)
            if hint:
                # Preserve the complete original edge including endpoint cardinalities.
                line = _append(line if edge['label'] is not None else line.rstrip()+' :', hint)
            out.append(line)
            continue
        if kind == 'sequence':
            if re.match(r'^(activate|deactivate)\b', stripped):
                explain('生命线窄矩形：激活区间')
            elif re.match(r'^(create|destroy)\b', stripped):
                explain('生命线起点：创建对象；生命线 X：销毁对象')
        elif kind == 'er':
            if re.match(r'^(?:abstract\s+)?(?:class|interface|entity|enum)\b.*\{\s*$', stripped):
                member_depth = 1
            elif member_depth:
                if stripped == '}':
                    member_depth = 0
                elif re.match(r'^\*\s+\S', stripped):
                    line = _append(line, '非空')
        elif kind == 'activity':
            if re.match(r'^fork(?:\s|$)', stripped):
                explain('分叉粗横条：并行执行各分支')
            if stripped == 'end fork':
                explain('汇合粗横条：等待并行分支后汇合')
            if stripped == 'start':
                explain('实心圆：流程开始')
            if stripped == 'stop':
                explain('靶心圆：终止整个活动')
            if stripped == 'end':
                explain('带 X 的圆：结束当前流，不要求其他流同时结束')
        elif kind == 'state':
            for token, text in [('<<choice>>', '菱形：按守卫条件选择转移'),
                                ('<<fork>>', '分叉粗横条：分出并行状态路径'),
                                ('<<join>>', '汇合粗横条：同步汇合并行状态路径')]:
                if token in stripped:
                    explain(text)
        out.append(line)
    if legends:
        hint_text = '\n'.join(legends)
        # Respect existing scope legends. PlantUML only displays the last legend.
        end = next((i for i, line in enumerate(out) if re.match(r'^\s*endlegend\b', line)), None)
        if end is not None:
            out[end:end] = [hint_text]
        else:
            end = next((i for i, line in enumerate(out) if line.strip() == '@enduml'), len(out))
            out[end:end] = ['legend bottom', hint_text, 'endlegend']
    return STAMP+'\n'+'\n'.join(out)+ ('\n' if source.endswith('\n') else '')
