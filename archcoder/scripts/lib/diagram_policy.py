"""Explicit diagram decisions and code-focus coverage; no automatic semantic discovery."""
from .common import KINDS

REQUIRED = ('context', 'container', 'component', 'class', 'sequence')
ORDER = (*REQUIRED, *(kind for kind in KINDS if kind not in REQUIRED))
DECISIONS = {'required': '需要绘制', 'covered-by-other': '已有图覆盖',
             'not-applicable': '不适用', 'unassessed': '尚未分析',
             'insufficient-evidence': '证据不足'}
NAMES = dict(zip(KINDS, ('组件图', '时序图', '状态图', '数据流图', '容器图', '部署图',
                        '数据模型图', '活动图', '类图', '系统上下文图', '系统全景图', '动态协作图')))
QUESTIONS = {
    'context': '系统边界、用户与外部依赖是什么？',
    'container': '逻辑应用、运行边界与存储如何协作？',
    'component': '各应用的核心职责、接口和状态由哪些组件负责？',
    'class': '核心逻辑与安全风险涉及哪些代码对象及其关系？',
    'sequence': '核心场景如何从入口完成，失败与异步交互怎样处理？',
    'state': '是否存在需要单独说明的生命周期与合法状态转换？',
    'data-flow': '数据转换、存储或信任边界是否需要独立解释？',
    'deployment': '具体环境如何承载进程、实例与网络边界？',
    'er': '是否存在数据库、文件或其他持久化存储，其字段、键、约束和关联规则是什么？',
    'activity': '复杂分支、循环、并行与补偿流程是否需要独立解释？',
    'landscape': '范围是否跨多个独立系统及其所有者？',
    'dynamic': '是否有时序图尚未清晰表达的协作模式？',
}


def initial_assessments():
    return {kind: {'decision': 'required' if kind in REQUIRED else 'unassessed',
                   'question': QUESTIONS[kind], 'rationale': 'Await source/requirement inspection',
                   'evidence_refs': [], 'obligation_refs': [], 'view_refs': []} for kind in ORDER}


def initial_code_review():
    return {'security_status': 'unassessed', 'rationale': 'Inspect security-sensitive code boundaries',
            'evidence_refs': [], 'security_obligation_refs': [], 'targets': []}


def check(data, model, manifest):
    errors, gaps, rows = [], [], []
    assessments = data['diagram_assessments']
    views = {v['id']: v for v in manifest['views']}
    evidence = {e['id'] for e in model.get('evidence', [])}
    obligations = {o['id']: o for o in data['obligations']}
    stores = [s for s in data['discovery'] if s['kind'] == 'store']
    persistent = []
    for store in stores:
        label = 'store '+store['id']
        basis = set(store.get('evidence_refs', []))
        if not basis or basis - evidence:
            errors.append(label+': persistence classification requires registered evidence')
        state = store.get('persistence', 'unknown')
        if state == 'unknown':
            gaps.append({'id': label, 'reason': 'Inspect persistence before excluding the data model diagram'})
        elif state == 'transient':
            if not store.get('reason'):
                errors.append(label+': transient storage needs an inspected reason')
        else:
            persistent.append(store)
    mandatory = set(REQUIRED) | ({'er'} if persistent else set())
    for kind in ORDER:
        row = assessments[kind]
        decision, refs = row['decision'], set(row['view_refs'])
        own = {v['id'] for v in views.values() if v['kind'] == kind}
        label = 'diagram '+kind
        if refs - views.keys():
            errors.append(label+': unknown view_refs')
        if set(row['evidence_refs']) - evidence:
            errors.append(label+': unknown evidence_refs')
        if set(row['obligation_refs']) - obligations.keys():
            errors.append(label+': unknown obligation_refs')
        if kind in REQUIRED and decision != 'required':
            errors.append(label+': mandatory C4/sequence kind must be required')
        if kind in REQUIRED and not own:
            errors.append(label+': mandatory diagram missing')
        if kind == 'er' and persistent and (decision != 'required' or not own):
            errors.append(label+': persistent storage requires a data model diagram')
        if decision in {'required', 'covered-by-other', 'not-applicable'} and not row['evidence_refs']:
            errors.append(label+': assessed decision requires inspected evidence')
        if decision == 'required':
            if not refs or refs != own:
                errors.append(label+': required decision must reference all selected views of its own kind')
            if not row['obligation_refs']:
                errors.append(label+': required decision needs capability obligations')
        elif decision == 'covered-by-other':
            if not refs or own or any(views[v]['kind'] == kind for v in refs if v in views):
                errors.append(label+': substitute must name concrete views of another kind')
            if not row['obligation_refs']:
                errors.append(label+': substitution must identify the covered capabilities')
        elif decision == 'not-applicable':
            if own or refs:
                errors.append(label+': not-applicable conflicts with selected/referenced views')
        else:
            gaps.append({'id': label, 'reason': DECISIONS[decision]+': '+row['rationale']})
        rows.append({'kind': kind, 'label': NAMES[kind], 'mandatory': kind in mandatory,
                     **row, 'decision_label': DECISIONS[decision]})

    for store in persistent:
        owners = store['obligation_refs']
        if not owners:
            errors.append('store '+store['id']+': persistent storage needs capability coverage')
        for ident in owners:
            obligation = obligations.get(ident, {})
            if 'er' not in obligation.get('diagram_needs', []):
                errors.append(ident+': persistent storage capability requires er in diagram_needs')
            linked = set(obligation.get('view_refs', [])) & set(assessments['er']['view_refs'])
            if not linked:
                errors.append(ident+': persistent storage lacks scoped data model views')
            for vid in linked & views.keys():
                view = views[vid]
                if view['kind'] != 'er':
                    continue
                tables = [e for e in model['entities'] if e['id'] in view['entity_refs']]
                relations = [r for r in model['relations'] if r['id'] in view['relation_refs']]
                if not tables or any('data_model' not in item for item in tables+relations):
                    errors.append(vid+': data model view needs structured table/relationship details')
                for item in tables+relations:
                    detail = item.get('data_model', {})
                    if detail.get('completeness') == 'partial':
                        gaps.append({'id': vid+'/'+item['id'], 'reason': '; '.join(detail['gaps'])})

    # Needs belong to a capability, not just to a global type count. An unrelated
    # diagram of the same kind cannot discharge a capability's drawing obligation.
    for ident, obligation in obligations.items():
        for kind in obligation['diagram_needs']:
            row = assessments[kind]
            linked = set(row['view_refs']) & set(obligation.get('view_refs', []))
            if row['decision'] not in {'required', 'covered-by-other'} or not linked or ident not in row['obligation_refs']:
                gaps.append({'id': ident+'/'+kind, 'reason': 'Capability diagram need has no scoped view coverage'})
                if obligation['status'] == 'covered':
                    errors.append(ident+': covered capability lacks '+kind+' view coverage')

    review = data['code_review']
    if set(review['evidence_refs']) - evidence:
        errors.append('code_review: unknown evidence_refs')
    if set(review['security_obligation_refs']) - obligations.keys():
        errors.append('code_review: unknown security_obligation_refs')
    if review['security_status'] == 'unassessed':
        gaps.append({'id': 'code-security', 'reason': review['rationale']})
    elif not review['evidence_refs']:
        errors.append('code_review: security assessment requires inspected evidence')
    if review['security_status'] == 'not-identified' and review['security_obligation_refs']:
        errors.append('code_review: not-identified conflicts with security obligations')
    represented = {'core-logic': set(), 'security-risk': set()}
    seen = set()
    for target in review['targets']:
        key = (target['ref'], target['role'])
        if key in seen:
            errors.append('code_review: duplicate code target '+target['ref'])
        seen.add(key)
        refs = set(target['view_refs'])
        if not refs or refs - views.keys() or any(views[v]['kind'] != 'class' for v in refs if v in views):
            errors.append('code_review: code targets require existing class views')
        for vid in refs & views.keys():
            view = views[vid]
            keys = {'entity:'+eid for eid in view['alias_map'].values()}
            keys |= {'local:'+vid+':'+e['id'] for e in view.get('elements', [])}
            if target['ref'] not in keys:
                errors.append('code_review: '+target['ref']+' is not drawn in '+vid)
        if not target['evidence_refs'] or set(target['evidence_refs']) - evidence:
            errors.append('code_review: code target needs registered evidence')
        owners = set(target['obligation_refs'])
        if not owners or owners - obligations.keys():
            errors.append('code_review: code target needs known capability obligations')
        represented[target['role']].update(owners)
    core = {ident for ident, row in obligations.items() if row['core']}
    if not represented['core-logic']:
        errors.append('code_review: class views must include core logic, not only data fields')
    for ident in core - represented['core-logic']:
        gaps.append({'id': ident+'/code', 'reason': 'Core logic is not mapped to a class/code target'})
        if obligations[ident]['status'] == 'covered':
            errors.append(ident+': covered core capability lacks class/code detail')
    security = set(review['security_obligation_refs'])
    if review['security_status'] == 'identified':
        if not security or not represented['security-risk'] or security - represented['security-risk']:
            errors.append('code_review: identified security risks must be represented in class views')
    elif represented['security-risk']:
        errors.append('code_review: security-risk targets require identified security status')
    return errors, gaps, rows
