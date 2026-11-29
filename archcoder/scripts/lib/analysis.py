"""Source membership/freshness and a capability coverage gate, independent of rendering."""
from __future__ import annotations
import fnmatch
import json
import os
import subprocess
from pathlib import Path
from .common import digest, read_yaml, write_json, write_yaml, inside
from .references import sha
from . import diagram_policy, git_context

SKIP={'.git','.cache','.agents','.codex','__pycache__','.venv','node_modules'}
STATUSES={'covered','partial','unassessed','unknown','excluded-with-reason'}


def matches(path,pattern):
    return pattern in ('*','**') or path==pattern.rstrip('/') or path.startswith(pattern.rstrip('/')+'/') or fnmatch.fnmatchcase(path,pattern) or (pattern.startswith('**/') and fnmatch.fnmatchcase(path,pattern[3:]))


def source_scope(author,root):
    # Both editable modes and frozen snapshots resolve against their project, not
    # their different nesting depths. Whole-project relocation preserves identity.
    author=Path(author).resolve()
    workspace=next((p.parent.parent for p in author.parents
                    if (p.name=='architecture' and p.parent.name=='docs')
                    or (p.name=='archcoder' and p.parent.name=='.cache')),author)
    return os.path.relpath(root,workspace)


def inventory(author,model):
    result={}
    for source in model['sources']:
        root=(Path(author)/source['root']).resolve()
        if not root.is_dir():raise ValueError('Source root unavailable: '+str(root))
        git=git_context.capture(root)
        if git['state'] in ('available','unborn'):
            listed=subprocess.run(['git','-C',str(root),'ls-files','-z','--cached','--others','--exclude-standard','--','.'],capture_output=True,check=True)
            names=sorted(set(os.fsdecode(x) for x in listed.stdout.split(b'\0') if x))
            backend='git'
        else:
            names=[];backend='files'
            for directory,dirs,files in os.walk(root,followlinks=False):
                dirs[:]=[d for d in dirs if d not in SKIP]
                names.extend(str((Path(directory)/n).relative_to(root)) for n in files)
                # Do not silently traverse out-of-scope directory symlinks.
                names.extend(str((Path(directory)/d).relative_to(root)) for d in dirs if (Path(directory)/d).is_symlink())
        files={}
        for name in sorted(names):
            rel=Path(name)
            if rel.is_absolute() or '..' in rel.parts:raise ValueError('Invalid inventory path')
            if any(part in SKIP for part in rel.parts) or name=='docs/architecture' or name.startswith('docs/architecture/'):continue
            path=root/rel
            if path.is_symlink():
                target=path.resolve()
                files[name]={'kind':'symlink','target':os.readlink(path),'sha256':digest(target) if target.is_file() and target.is_relative_to(root) else None}
            elif path.is_file():files[name]={'kind':'file','sha256':digest(path)}
            else:files[name]={'kind':'missing-or-submodule','sha256':None}
        result[source['id']]={'kind':source['kind'],'root':source_scope(author,root),'backend':backend,'git':git_context.scoped_status(git,files),'files':files}
    return {'schema_version':1,'sources':result}


def differences(saved,current):
    result=[]
    for source in sorted(set(saved['sources'])|set(current['sources'])):
        before=saved['sources'].get(source,{});after=current['sources'].get(source,{})
        if before and after and (before.get('kind')!=after.get('kind') or (before.get('root') and before['root']!=after.get('root'))):
            result.append({'source':source,'path':'@scope','change':'scope-changed'})
        old=before.get('files',{});new=after.get('files',{})
        for path in sorted(set(old)|set(new)):
            if old.get(path)!=new.get(path):result.append({'source':source,'path':path,'change':'added' if path not in old else 'deleted' if path not in new else 'modified'})
    return result


def authored_hashes(author):
    from .workspace import input_files
    return {p.relative_to(author).as_posix(): digest(p) for p in input_files(author)
            if p.name != 'analysis-receipt.json'}


def last_generation(author):
    from .workspace import BUILD, MODES
    author = Path(author).resolve()
    if author.name not in MODES or author.parent.name != 'architecture' or author.parent.parent.name != 'docs':
        return {}
    path = author.parents[2]/BUILD/author.name/'.archcoder-generation.json'
    try:
        data = json.loads(path.read_text())
    except (FileNotFoundError, ValueError):
        return {}
    if (isinstance(data, dict) and isinstance(data.get('inventory'), dict)
            and isinstance(data['inventory'].get('sources'), dict) and isinstance(data.get('inputs'), dict)):
        return data
    return {}


def update_plan(author,model,strategy='auto',current=None):
    """Plan inspection without accepting evidence or changing authored facts."""
    if strategy not in ('auto','full','incremental'):raise ValueError('Unknown update strategy')
    current=inventory(author,model) if current is None else current
    path=Path(author)/'analysis-receipt.json';saved=None;reasons=[]
    if path.exists():
        try:
            receipt=json.loads(path.read_text())
            candidate=receipt.get('inventory') if isinstance(receipt,dict) else None
            if isinstance(candidate,dict) and isinstance(candidate.get('sources'),dict):
                if all(isinstance(row,dict) and isinstance(row.get('files'),dict) for row in candidate['sources'].values()):saved=candidate
        except (ValueError,OSError):pass
    generation = last_generation(author) if strategy != 'full' else {}
    baseline = 'accepted-analysis' if saved is not None else None
    input_changes = []
    if generation:
        saved = generation['inventory']
        baseline = 'last-render'
        previous = generation['inputs']
        current_inputs = authored_hashes(Path(author))
        for name in sorted(previous.keys() | current_inputs.keys()):
            if previous.get(name) != current_inputs.get(name):
                kind = 'added' if name not in previous else 'deleted' if name not in current_inputs else 'modified'
                input_changes.append({'path':name, 'change':kind})
    if strategy=='full':reasons.append('Explicit full regeneration: inspect the entire declared scope and force all views to render')
    if saved is None:reasons.append('No usable accepted inventory: full scoped analysis required')
    changes=differences(saved,current) if saved is not None else []
    scope_changed=saved is not None and (set(saved['sources'])!=set(current['sources']) or any(c['change']=='scope-changed' for c in changes))
    if scope_changed:reasons.append('Source scope changed: full scoped analysis required')
    chosen='full' if strategy=='full' or saved is None or scope_changed else 'incremental'
    histories={}
    if chosen=='incremental':
        for source in model['sources']:
            ident=source['id'];root=(Path(author)/source['root']).resolve()
            histories[ident]=git_context.history(root,saved['sources'][ident].get('git',{}),current['sources'][ident].get('git',{}))
    changed={(c['source'],c['path']) for c in changes}
    evidence=[e['id'] for e in model.get('evidence',[]) if chosen=='full' or (e['source'],e['path']) in changed or (e['source'],'@scope') in changed]
    render_arguments = []
    if chosen == 'full':
        render_arguments = ['--clean'] if strategy == 'full' else ['--force']
    return {'requested':strategy,'strategy':chosen,'reasons':reasons,'changes':changes,
            'affected_evidence':evidence,'history':histories,
            'baseline':baseline,'rendered_revision':generation.get('revision'),'architecture_changes':input_changes,
            'render_arguments':render_arguments,
            'requires_inspection':True,
            'next_step':'Inspect changed evidence, classify new files and follow contracts into unchanged consumers before analysis-accept' if chosen=='incremental' else 'Inspect all scoped capabilities before analysis-accept; render every view with '+render_arguments[0]}


def coverage(author,model,manifest,current=None):
    path=Path(author)/'coverage.yaml'
    if not path.exists():return {'status':'unassessed','errors':['Missing coverage.yaml; run analysis-start and classify capabilities'],'gaps':[],'counts':{}}
    data=read_yaml(path);errors=[];gaps=[]
    from .validation import schema_errors
    if isinstance(data,dict) and data.get('schema_version')==1:
        return {'status':'invalid','errors':['Coverage v1 requires diagram assessment: run analysis-start, inspect all 12 kinds and code targets, then analysis-accept'],'gaps':[],'counts':{}}
    errors=schema_errors(data,'coverage')
    if errors:return {'status':'invalid','errors':errors,'gaps':[],'counts':{}}
    if not isinstance(data,dict) or data.get('schema_version')!=2 or data.get('claim') not in {'complete','partial'}:
        return {'status':'invalid','errors':['Invalid coverage schema_version/claim'],'gaps':[],'counts':{}}
    if not isinstance(data.get('scope'),str) or not data['scope'].strip():errors.append('Coverage requires a nonempty scope')
    obligations=data.get('obligations',[]);areas=data.get('areas',[]);discoveries=data.get('discovery',[])
    if not all(isinstance(x,list) and all(isinstance(r,dict) for r in x) for x in (obligations,areas,discoveries)):
        return {'status':'invalid','errors':['Coverage tables must contain records'],'gaps':[],'counts':{}}
    ids={r.get('id') for r in obligations};eids={e['id'] for e in model.get('evidence',[])};views={v['id'] for v in manifest['views']};sources={s['id'] for s in model['sources']}
    if not obligations:errors.append('Coverage requires at least one capability obligation')
    if None in ids or len(ids)!=len(obligations):errors.append('Coverage obligation IDs must be unique')
    for row in obligations:
        ident=str(row.get('id'));status=row.get('status')
        if status not in STATUSES:errors.append(ident+': invalid coverage status')
        if not isinstance(row.get('core'),bool):errors.append(ident+': core must be explicit')
        for name in ('capability','owner','code_detail'):
            if not isinstance(row.get(name),str) or not row[name].strip():errors.append(ident+': missing '+name)
        for field,valid in [('evidence_refs',eids),('view_refs',views)]:
            values=row.get(field,[])
            if not isinstance(values,list) or any(x not in valid for x in values):errors.append(ident+': invalid '+field)
        if status=='covered':
            for field in ('entrypoints','outcomes','state_owners','failure_paths','contracts','evidence_refs','view_refs'):
                value=row.get(field)
                if not isinstance(value,list) or not value or any(not isinstance(x,str) or not x.strip() for x in value):errors.append(ident+': covered requires '+field+' (explain non-applicability explicitly)')
            if row.get('gaps'):errors.append(ident+': covered cannot retain gaps')
        elif status=='excluded-with-reason':
            if not row.get('reason'):errors.append(ident+': excluded requires scope reason')
            if row.get('core'):errors.append(ident+': core obligations cannot be excluded; revise explicit scope first')
        else:
            gaps.append({'id':ident,'reason':row.get('gaps') or 'Not fully assessed'})
    for table in (areas,discoveries):
        seen=set()
        for row in table:
            if not row.get('id') or row['id'] in seen:errors.append('Discovery/area IDs must be unique')
            seen.add(row.get('id'))
            if row.get('source') not in sources:errors.append(str(row.get('id'))+': unknown source')
            refs=row.get('obligation_refs',[])
            if not isinstance(refs,list) or any(x not in ids for x in refs):errors.append(str(row.get('id'))+': invalid obligation_refs')
            if not refs and not row.get('reason'):errors.append(str(row.get('id'))+': classify or explain exclusion')
    if not discoveries: gaps.append({'id':'discovery','reason':'No entrypoint/store/contract discovery inventory'})
    assessed={r['id'] for r in obligations if r.get('status') in {'covered','excluded-with-reason'}}
    for row in discoveries:
        if row.get('kind') not in {'application','entrypoint','store','contract','environment','extension'}:errors.append(str(row.get('id'))+': invalid discovery kind')
        if not row.get('path'):errors.append(str(row.get('id'))+': discovery requires a path')
        if current and row.get('path') not in current['sources'].get(row.get('source'),{}).get('files',{}):errors.append(str(row.get('id'))+': discovery path not in source inventory')
        if set(row.get('obligation_refs',[]))-assessed:gaps.append({'id':row.get('id'),'reason':'Discovery obligation incomplete'})
    unclassified=[]
    if current:
        for source,record in current['sources'].items():
            for name,entry in record['files'].items():
                found=[r for r in areas if r.get('source')==source and any(matches(name,p) for p in r.get('paths',[]))]
                if not found:unclassified.append(source+':'+name)
                elif any(set(r.get('obligation_refs',[]))-assessed for r in found):gaps.append({'id':source+':'+name,'reason':'Area analysis incomplete'})
                if entry['sha256'] is None:gaps.append({'id':source+':'+name,'reason':'Source unavailable or external link/submodule; include separately or resolve'})
    if unclassified:gaps.append({'id':'unclassified-files','paths':unclassified,'reason':'Files have no coverage area classification'})
    diagram_errors, diagram_gaps, diagram_rows = diagram_policy.check(data, model, manifest)
    errors.extend(diagram_errors);gaps.extend(diagram_gaps)
    from .source_facts import summary as extraction_summary
    extraction = extraction_summary(author, model)
    if data['claim']=='complete' and gaps:errors.append('Complete coverage requires every scoped obligation/discovery/area to be closed')
    return {'status':'invalid' if errors else 'complete' if data['claim']=='complete' else 'partial','scope':data.get('scope'),'errors':errors,'gaps':gaps,
            'counts':{'obligations':len(obligations),'covered':sum(r.get('status')=='covered' for r in obligations),'unclassified_files':len(unclassified)},'obligations':obligations, 'diagram_assessments':diagram_rows, 'code_review':data['code_review'], 'extraction':extraction}


def start(author,model,strategy='auto'):
    current=inventory(author,model)
    current['update']=update_plan(author,model,strategy,current)
    write_json(Path(author)/'analysis-pending.json',current)
    path=Path(author)/'coverage.yaml'
    if not path.exists():
        write_yaml(path,{'schema_version':2,'claim':'partial','scope':model.get('scope') or model['project'],'areas':[], 'discovery':[],
                         'obligations':[{'id':'unassessed_scope','capability':'Scope discovery','owner':'unassessed','core':True,'entrypoints':[],'outcomes':[],'state_owners':[],'contracts':[],'failure_paths':[],'evidence_refs':[],'view_refs':[],'code_detail':'Not assessed','status':'unassessed','gaps':['Classify applications, entries, stores and contract families before claiming completeness']} ]})
    data=read_yaml(path)
    if data.get('schema_version') not in (1,2):raise ValueError('Unsupported coverage schema version')
    data['schema_version']=2
    data.setdefault('diagram_assessments',diagram_policy.initial_assessments())
    data.setdefault('code_review',diagram_policy.initial_code_review())
    for row in data.get('obligations',[]):row.setdefault('diagram_needs',[])
    write_yaml(path,data)
    return current


def accept(author,model,manifest,note):
    if not note.strip():raise ValueError('Analysis acceptance requires an inspection note')
    pending=Path(author)/'analysis-pending.json'
    if not pending.exists():raise ValueError('Run analysis-start before inspecting sources')
    current=inventory(author,model);changes=differences(json.loads(pending.read_text()),current)
    if changes:raise ValueError('Sources changed during analysis; inspect and restart: '+json.dumps(changes[:20],ensure_ascii=False))
    report=coverage(author,model,manifest,current)
    if report['errors']:raise ValueError('\n'.join(report['errors']))
    receipt={'schema_version':1,'inventory':current,'coverage_sha256':digest(Path(author)/'coverage.yaml'),'note':note,'analysis_status':report['status'],'update':json.loads(pending.read_text()).get('update',{})}
    receipt['update'].pop('history',None)
    write_summary(author,report)
    write_json(Path(author)/'analysis-receipt.json',receipt)
    return report


def verify(author,model,manifest):
    path=Path(author)/'analysis-receipt.json'
    if not path.exists():raise ValueError('Analysis receipt missing; run analysis-start, inspect coverage, then analysis-accept')
    receipt=json.loads(path.read_text());current=inventory(author,model)
    changes=differences(receipt['inventory'],current)
    if changes:raise ValueError('Source inventory changed; re-analyze: '+json.dumps(changes[:20],ensure_ascii=False))
    if digest(Path(author)/'coverage.yaml')!=receipt['coverage_sha256']:raise ValueError('Coverage changed; re-accept analysis')
    report=coverage(author,model,manifest,current)
    if report['errors']:raise ValueError('\n'.join(report['errors']))
    return receipt,report


def write_summary(author,report):
    path=Path(author)/'coverage.md';marker='<!-- ArchCoder generated from coverage.yaml -->'
    if path.exists() and not path.read_text().startswith(marker):
        notes=Path(author)/'coverage-notes.md'
        if notes.exists() and notes.read_bytes()!=path.read_bytes():raise ValueError('Preserve changed coverage.md before regenerating; coverage-notes.md already exists')
        if not notes.exists():path.rename(notes)
    clean=lambda value:str(value).replace('|',' / ').replace('\n',' ')
    lines=[marker,'# 分析覆盖', '',report['scope'],'', '状态：'+report['status']+'。图形与交互验收另行记录。','', '| 能力 | 所属 | 状态 | 证据 | 视图 | 剩余事项 |','|---|---|---|---|---|---|']
    for row in report['obligations']:
        lines.append('| '+' | '.join(clean(x) for x in [row['capability'],row['owner'],row['status'],', '.join(row.get('evidence_refs',[])),', '.join(row.get('view_refs',[])),'; '.join(row.get('gaps',[])) or row.get('reason','')])+' |')
    lines+=['', '## 逐类绘图评估', '', '| 类型 | 要求 | 决策 | 需要回答的问题 | 图 | 依据与理由 |', '|---|---|---|---|---|---|']
    for row in report.get('diagram_assessments',[]):
        lines.append('| '+' | '.join(clean(x) for x in [row['label'],'必需' if row['mandatory'] else '按需',row['decision_label'],row['question'],', '.join(row['view_refs']),row['rationale']+'; '+', '.join(row['evidence_refs'])])+' |')
    lines+=['', '## 代码与安全关注点', '']
    review=report.get('code_review',{})
    lines.append('安全相关代码评估：'+review.get('security_status','unassessed')+'；'+review.get('rationale',''))
    for target in review.get('targets',[]):
        lines.append('- '+clean(target['symbol'])+' ('+target['role']+') → '+', '.join(target['view_refs'])+' / '+target['ref']+'；'+clean(target['rationale']))
    lines+=['','未分类候选文件：'+str(report['counts']['unclassified_files'])+'。']
    extraction=report.get('extraction',{})
    lines+=['', '## 源码事实提取', '', '状态：'+extraction.get('status','not-run')+'；范围：'+extraction.get('scope','none')+'。',
            '解析绑定类：'+str(len(extraction.get('bound_classes',[])))+'；解析绑定数据表：'+str(len(extraction.get('bound_tables',[])))+'。']
    for gap in extraction.get('diagnostics',[]):
        lines.append('- '+clean(gap['path'])+'：'+clean(gap['message']))
    if (Path(author)/'coverage-notes.md').exists():lines+=['','[迁移前的分析说明](coverage-notes.md)；当前状态以 coverage.yaml 为准。']
    path.write_text('\n'.join(lines)+'\n')
