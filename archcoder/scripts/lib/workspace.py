"""Current two-mode workspaces and evidence-bound inline comparisons; Git owns history."""
from __future__ import annotations
import json
import hashlib
import os
import re
import shutil
from pathlib import Path
from types import SimpleNamespace
from .common import read_yaml, write_yaml, write_json, digest, inside
from .authoring import presentation_lock
from .references import assign, catalog, sha
from .validation import validate_bundle
from . import code_reader, review_store, analysis, identities, langgraph_view
from .evidence import locate

MODES=('to-be','as-is')
STATUSES={'conforms','partial','deviation','missing','unknown','extra'}
AUTHOR='docs/architecture'
BUILD='.cache/archcoder'


def workspace(repo):
    return Path(repo).resolve()/AUTHOR


def config(repo):
    path=workspace(repo)/'workspace.yaml'
    if not path.exists():raise ValueError('Run archcoder init --mode to-be or --mode as-is first')
    result=read_yaml(path)
    if result.get('schema_version')!=1:raise ValueError('Unsupported workspace version')
    return result


def input_files(root):
    root=Path(root)
    for folder in ('model','sources','styles'):
        if (root/folder).exists():
            for p in sorted((root/folder).rglob('*')):
                if p.is_file():
                    inside(root,str(p.relative_to(root)))
                    yield p
    for name in ['project.yaml','presentation.lock.yaml','coverage.yaml','analysis-receipt.json','identity-map.yaml', *sorted(p.name for p in root.glob('*.md'))]:
        p=root/name
        if p.is_file():yield p


def input_hash(root):
    return sha({str(p.relative_to(root)):digest(p) for p in input_files(root)})


def copy_inputs(source,destination):
    for path in input_files(source):
        dest=Path(destination)/path.relative_to(source)
        dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(path,dest)


def rebase_sources(source,destination):
    model=read_yaml(Path(destination)/'model/architecture.yaml')
    for item in model['sources']:
        original=(Path(source)/item['root']).resolve()
        item['root']=os.path.relpath(original,Path(destination).resolve())
    write_yaml(Path(destination)/'model/architecture.yaml',model)


def init(repo,project,mode):
    import blueprints
    if mode not in MODES:raise ValueError('Choose as-is or to-be')
    root=workspace(repo);root.mkdir(parents=True,exist_ok=True)
    if (root/'project.yaml').exists() and not (root/'workspace.yaml').exists():
        raise ValueError('Legacy bundle detected. Run archcoder migrate; the original will be backed up.')
    settings=config(repo) if (root/'workspace.yaml').exists() else {'schema_version':1,'project':project or Path(repo).resolve().name,'default_mode':mode,'latest':{}}
    author=root/mode
    if not (author/'project.yaml').exists():
        if author.exists() and any(author.iterdir()):raise ValueError('Mode directory contains unrecognized files')
        blueprints.prepare(SimpleNamespace(output=str(author),project=settings['project'],mode=mode,theme='editorial-light'))
    write_yaml(root/'workspace.yaml',settings)
    if not (root/'comparisons.yaml').exists():write_yaml(root/'comparisons.yaml',{'schema_version':1,'reviews':[]})
    ignore=Path(repo).resolve()/'.gitignore';text=ignore.read_text() if ignore.exists() else ''
    for rule in ('/.cache/archcoder/','/.agents/skills/archcoder/'):
        if rule not in text.splitlines():text=text.rstrip()+'\n'+rule+'\n'
    ignore.write_text(text)
    return {'author':str(author),'mode':mode,'workspace':str(root)}


def migrate(repo):
    root=workspace(repo)
    if (root/'workspace.yaml').exists():raise ValueError('Workspace already migrated')
    model,_,errors=validate_bundle(root)
    if errors:raise ValueError('\n'.join(errors))
    backup=root/'legacy-v3-backup'
    if backup.exists():raise ValueError('Migration backup already exists')
    copy_inputs(root,backup);rebase_sources(root,backup)
    target=root/model['mode'];copy_inputs(root,target);rebase_sources(root,target)
    write_yaml(target/'presentation.lock.yaml',presentation_lock())
    # Preserve the complete legacy source tree; move its entry points out of the active workspace.
    for name in ('model','sources','styles','project.yaml','presentation.lock.yaml'):
        p=root/name
        if p.is_dir():shutil.rmtree(p)
        elif p.exists():p.unlink()
    init(repo,model['project'],model['mode'])
    return {'migrated':str(target),'backup':str(backup)}


def evidence_excerpt(root,model):
    sources={s['id']:s for s in model['sources']};result={}
    for e in model.get('evidence',[]):
        source=sources[e['source']];path=inside((Path(root)/source['root']).resolve(),e['path'])
        content=path.read_bytes()
        if hashlib.sha256(content).hexdigest()!=e['sha256']:raise ValueError('Evidence changed during snapshot: '+e['path'])
        result[e['id']]={**e,**locate(path,e,content)}
    return result


def snapshot(repo,mode):
    root=workspace(repo);settings=config(repo);author=root/mode
    model,manifest,errors=validate_bundle(author)
    if model['mode']!=mode:raise ValueError('Mode directory differs from model mode')
    if model['project']!=settings['project']:raise ValueError('Model project differs from workspace identity')
    if errors:raise ValueError('\n'.join(errors))
    receipt,analysis_report=analysis.verify(author,model,manifest)
    manifest,report=langgraph_view.source_manifest(author,model,manifest,receipt['inventory'])
    from .view_directory import manifest_directory
    directory=manifest_directory(model, manifest)
    records=assign(root/'references.json',model,catalog(author,model,manifest))
    identity_map=identities.validate(author,records)
    fingerprint=input_hash(author)
    revision=('T' if mode=='to-be' else 'A')+sha([fingerprint,records,directory,'structural-name-sets-v1'])[:12]
    dest=root/'baselines'/mode/revision
    if not dest.exists():
        temp=dest.with_name(revision+'.tmp')
        if temp.exists():shutil.rmtree(temp)
        copy_inputs(author,temp)
        # Rebase using the final address, not the temporary directory's identity.
        rebase_sources(author,temp)
        base={'revision':revision,'mode':mode,'project':settings['project'],'input_hash':fingerprint,
              'directory':directory,'records':records,'identity_map':identity_map,'evidence':evidence_excerpt(author,model),'source_inventory':receipt['inventory'],'analysis':analysis_report,
              'update':receipt.get('update',{}),'code_files':code_reader.capture(author,model,temp),
              'requirements':model.get('requirements',[]),'decisions':model.get('decisions',[]),'assumptions':model.get('assumptions',[]),'home':manifest['home'],
              'views':{v['id']:v for v in manifest['views']}}
        if mode=='as-is':
            base['langgraphs']=report
        if input_hash(author)!=fingerprint or validate_bundle(author)[2]:
            raise ValueError('Inputs changed during snapshot; inspect changes and retry')
        analysis.verify(author,model,manifest)
        base['snapshot_hash']=input_hash(temp)
        base['metadata_hash']=sha(base)
        write_json(temp/'baseline.json',base)
        temp.rename(dest)
    base=load_baseline(repo,mode,revision)
    existing=reviews(repo)
    field='target_revision' if mode=='to-be' else 'actual_revision'
    # Recover every outstanding revision, including a retry after an interrupted publish.
    for old_revision in sorted({r[field] for r in existing if r[field]!=revision}):
        if not re.fullmatch(r'[TA][a-f0-9]{12}',old_revision):raise ValueError('Invalid review baseline address')
        old_path=root/'baselines'/mode/old_revision/'baseline.json'
        if old_path.exists():
            existing=review_store.advance(existing,load_baseline(repo,mode,old_revision),base)
        else:
            existing=[{**r,field:revision,'status':'unknown','previous_status':r.get('previous_status',r['status']),
                       'needs_review':True,'invalidation_reasons':sorted(set(r.get('invalidation_reasons',[])+[mode+' previous baseline unavailable: '+old_revision]))}
                      if r[field]==old_revision else r for r in existing]
    # Prepare both files before replacing either. Retain old baselines until publication
    # finishes, so retry can resolve reviews even if interrupted between the replacements.
    analysis.verify(author,model,manifest)
    if input_hash(author)!=fingerprint:raise ValueError('Inputs changed during snapshot; inspect changes and retry')
    settings['latest'][mode]=revision
    review_temp=root/'comparisons.pending.yaml';settings_temp=root/'workspace.pending.yaml'
    review_store.write(review_temp,existing);write_yaml(settings_temp,settings)
    review_temp.replace(root/'comparisons.yaml');settings_temp.replace(root/'workspace.yaml')
    for old in (root/'baselines'/mode).iterdir():
        if old.name!=revision and not old.is_symlink() and re.fullmatch(r'[TA][a-f0-9]{12}',old.name) and (old/'baseline.json').is_file():
            shutil.rmtree(old)
    return base


def load_baseline(repo,mode,revision):
    if mode not in MODES or not re.fullmatch(r'[TA][a-f0-9]{12}',revision):raise ValueError('Invalid baseline address')
    path=workspace(repo)/'baselines'/mode/revision
    if not (path/'baseline.json').exists():raise ValueError('Baseline replaced; use the current workspace or Git history: '+revision)
    base=json.loads((path/'baseline.json').read_text())
    if input_hash(path)!=base['snapshot_hash']:raise ValueError('Frozen baseline was edited: '+revision)
    if base.get('metadata_hash') and sha({k:v for k,v in base.items() if k!='metadata_hash'})!=base['metadata_hash']:
        raise ValueError('Frozen baseline metadata was edited: '+revision)
    code_reader.verify(path,base)
    return base


def stale(repo,base):
    root=workspace(repo);author=root/base['mode'];reasons=[]
    if not author.exists() or input_hash(author)!=base['input_hash']:reasons.append('当前模型已修改，需要重新生成基线')
    snap=root/'baselines'/base['mode']/base['revision']
    if not snap.exists():return reasons+['该分析已被当前结果替换']
    model=read_yaml(snap/'model/architecture.yaml')
    sources={s['id']:s for s in model['sources']}
    for ev in model['evidence']:
        try:
            path=inside((snap/sources[ev['source']]['root']).resolve(),ev['path'])
            if digest(path)!=ev['sha256']:reasons.append('源码依据已变化：'+ev['path'])
        except (OSError,ValueError):reasons.append('源码依据不可用：'+ev['path'])
    if base.get('source_inventory'):
        try:
            for change in analysis.differences(base['source_inventory'],analysis.inventory(snap,model)):
                reasons.append('源码清单已变化：'+change['source']+':'+change['path']+' ('+change['change']+')')
        except (OSError,ValueError) as exc:reasons.append('源码清单无法核对：'+str(exc))
    else:reasons.append('缺少全范围源码清单，需要重新分析')
    return sorted(set(reasons))


def reviews(repo):
    return review_store.read(workspace(repo)/'comparisons.yaml')


def validate_review(review,target,actual):
    required={'id','target_revision','actual_revision','target','actual','status','summary','rationale','evidence_refs'}
    allowed=required|{'requirement_refs','coverage','disposition','tasks','verification_refs','criterion_refs','mapping_id','attribute','dependency_refs','needs_review','previous_status','invalidation_reasons'}
    if not isinstance(review,dict) or set(review)-allowed or required-set(review):raise ValueError('Review fields missing/unsupported')
    if not re.fullmatch(r'[a-z][a-z0-9_]*',review['id']):raise ValueError('Review ID must be stable lowercase identifier')
    if 'attribute' in review and (not isinstance(review['attribute'],str) or not review['attribute'].strip()):raise ValueError('Attribute must name the reviewed property')
    for mode,refs in review.get('dependency_refs',{}).items():
        owner=target if mode=='to-be' else actual if mode=='as-is' else None
        if owner is None or not isinstance(refs,list) or any(k not in owner['records'] for k in refs):raise ValueError('Invalid review dependency_refs')
    if review['status'] not in STATUSES:raise ValueError('Unknown review status')
    for field,base in [('target',target),('actual',actual)]:
        keys=review[field]
        if not isinstance(keys,list) or len(keys)!=len(set(keys)) or any(k not in base['records'] for k in keys):raise ValueError('Unknown/duplicate '+field+' address')
    if not review['target'] and not review['actual']:raise ValueError('Review needs a target or actual subject')
    for field in ('summary','rationale'):
        if not isinstance(review[field],str) or not review[field].strip():raise ValueError('Review requires '+field)
    for field in ('evidence_refs','requirement_refs','tasks','verification_refs','criterion_refs'):
        if field in review and (not isinstance(review[field],list) or any(not isinstance(x,str) for x in review[field])):raise ValueError('Invalid '+field)
    if set(review['evidence_refs'])-set(actual['evidence']):raise ValueError('Review references unknown actual evidence')
    reqs={r['id'] for r in target['requirements']}
    if set(review.get('requirement_refs',[]))-reqs:raise ValueError('Unknown target requirement')
    criteria={r['id']+'/'+c['id']:c for r in target['requirements'] for c in r.get('acceptance',[])}
    if set(review.get('criterion_refs',[]))-set(criteria):raise ValueError('Unknown acceptance criterion')
    if set(review.get('verification_refs',[]))-set(actual['evidence']):raise ValueError('Unknown verification evidence')
    if review['status']=='conforms' and any(criteria[c].get('verification') in {'test','runtime'} for c in review.get('criterion_refs',[])) and not review.get('verification_refs'):
        raise ValueError('Test/runtime acceptance requires verification evidence')
    if 'coverage' in review and (not isinstance(review['coverage'],str) or not review['coverage'].strip()):raise ValueError('Coverage must describe inspected paths')
    status=review['status']
    if status in {'conforms','partial','deviation'} and (not review['target'] or not review['actual'] or not review['evidence_refs']):
        raise ValueError('Conformance conclusions require both sides and actual evidence')
    if status=='missing' and (not review['target'] or review['actual'] or not review.get('coverage') or not review['evidence_refs']):
        raise ValueError('Missing requires target-only subjects, inspected coverage and actual evidence')
    if status=='extra' and (review['target'] or not review['actual'] or not review['evidence_refs']):raise ValueError('Extra requires actual-only subjects and evidence')
    if review.get('disposition','open') not in {'open','change-code','revise-target','accepted-exception'}:raise ValueError('Invalid disposition')
    if review.get('disposition')=='accepted-exception' and not review['rationale']:raise ValueError('Exception needs rationale')
    return review


def compare(repo,target,actual):
    records=[];covered_t=set();covered_a=set();seen=set();validated=[];retired=[]
    for review in reviews(repo):
        if review.get('target_revision')!=target['revision'] or review.get('actual_revision')!=actual['revision']:continue
        if review.get('needs_review') and (set(review['target'])-set(target['records']) or set(review['actual'])-set(actual['records'])):
            retired.append(review);continue
        try:validate_review(review,target,actual)
        except ValueError:
            if review.get('needs_review'):retired.append(review);continue
            raise
        if review['id'] in seen:raise ValueError('Duplicate review ID in baseline pair')
        review_store.check_overlap(validated,review);validated.append(review)
        seen.add(review['id']);covered_t.update(review['target']);covered_a.update(review['actual'])
        records.append({**review,'origin':'reviewed','difference_id':'D-'+sha([target['revision'],actual['revision'],review['id']])[:10]})
    tr=target['records'];ar=actual['records']
    # Shared IDs supply candidate correspondence, never proof of behavioral correctness.
    for key in sorted(set(tr)|set(ar)):
        if (key in covered_t or key not in tr) and (key in covered_a or key not in ar):continue
        t=tr.get(key) if key not in covered_t else None;a=ar.get(key) if key not in covered_a else None
        if (t or a)['kind']=='view':continue
        changed=[]
        if t and a:
            changed=[f for f in sorted(set(t['semantic'])|set(a['semantic'])) if t['semantic'].get(f)!=a['semantic'].get(f)]
            summary='结构或语句不同，需审查：'+', '.join(changed) if changed else '登记结构一致，行为符合性待核查'
        else:summary='仅在目标中找到，尚不能判定未实现' if t else '仅在现状中找到，需要确认目标映射'
        records.append({'difference_id':'D-'+sha([target['revision'],actual['revision'],key])[:10],
                        'target':[key] if t else [],'actual':[key] if a else [],'status':'unknown','summary':summary,
                        'rationale':'自动结构比较；名称、ID 或结构相同不能证明需求已实现。',
                        'origin':'structural','changed_fields':changed,'evidence_refs':(a or {}).get('evidence_refs',[]),
                        'requirement_refs':(t or {}).get('requirement_refs',[])})
    for item in records:
        conclusion={k:item.get(k) for k in ('status','origin','summary','rationale','attribute','criterion_refs','coverage','needs_review','disposition')}
        item['decision_key']='finding:'+sha([review_store.dependencies(item,target),review_store.dependencies(item,actual),conclusion])
    for item in records:
        if item['origin']!='structural':continue
        reqs=set(item.get('requirement_refs',[]))
        related=[r['decision_key'] for r in records if r['origin']=='reviewed' and r['status'] in {'deviation','missing','partial'} and reqs.intersection(set(r.get('requirement_refs',[]))|{c.split('/')[0] for c in r.get('criterion_refs',[])})]
        if related:item['decision_key']='finding:'+sha([item['decision_key'],sorted(related)])
    return {'target_revision':target['revision'],'actual_revision':actual['revision'],'invalidated_reviews':retired,
            'stale':{'to-be':stale(repo,target),'as-is':stale(repo,actual)},'differences':records}


def import_review(repo,path):
    item=read_yaml(path)
    target=load_baseline(repo,'to-be',item['target_revision']);actual=load_baseline(repo,'as-is',item['actual_revision'])
    validate_review(item,target,actual)
    existing=reviews(repo)
    existing=[r for r in existing if (r.get('target_revision'),r.get('actual_revision'),r.get('id'))!=(item['target_revision'],item['actual_revision'],item['id'])]
    review_store.check_overlap(existing,item)
    for key in ('needs_review','previous_status','invalidation_reasons'):item.pop(key,None)
    existing.append(item);review_store.write(workspace(repo)/'comparisons.yaml',existing)
    return {'review':item['id'],'status':item['status']}


def import_decisions(repo,path):
    packet=json.loads(Path(path).read_text())
    settings=config(repo)
    if packet.get('schema_version')!=1 or packet.get('kind')!='review-decisions' or packet.get('project')!=settings['project'] or not isinstance(packet.get('decisions'),list):raise ValueError('Invalid project decision packet')
    target=load_baseline(repo,'to-be',settings['latest']['to-be']);actual=load_baseline(repo,'as-is',settings['latest']['as-is'])
    valid={d['decision_key'] for d in compare(repo,target,actual)['differences']}
    destination=workspace(repo)/'review-decisions.yaml'
    existing=read_yaml(destination) if destination.exists() else {'schema_version':1,'decisions':[]}
    merged={d['signature']:d for d in existing['decisions']}
    for d in packet['decisions']:
        if not isinstance(d,dict) or d.get('signature') not in valid or not isinstance(d.get('dismissed'),bool) or not isinstance(d.get('label'),str) or not isinstance(d.get('note'),str) or not d['note'].strip():raise ValueError('Decision is stale, unknown or missing a handling note; recheck current facts')
        merged[d['signature']]={k:d[k] for k in ('signature','dismissed','label','note')}
    write_yaml(destination,{'schema_version':1,'decisions':list(merged.values())})
    return {'imported':len(packet['decisions']),'file':str(destination),'review_conclusions_changed':False}


def import_feedback(repo,path):
    item=json.loads(Path(path).read_text())
    if item.get('schema_version')!=1 or item.get('kind') not in {'presentation','target-design','as-is-correction','implementation'}:raise ValueError('Invalid feedback format')
    base=load_baseline(repo,item['mode'],item['revision'])
    if item.get('project')!=base['project'] or item.get('key') not in base['records'] or item.get('view') not in base['records'][item['key']]['views']:
        raise ValueError('Feedback refers to another project or an unknown address')
    occ=item.get('occurrence')
    if occ is not None and (not isinstance(occ,str) or base['views'][item['view']]['alias_map'].get(occ)!=base['records'][item['key']]['id']):
        raise ValueError('Feedback occurrence does not match its entity')
    if not isinstance(item.get('message'),str) or not item['message'].strip():raise ValueError('Feedback message required')
    if item.get('difference_id'):
        target=load_baseline(repo,'to-be',item.get('target_revision',''))
        actual=load_baseline(repo,'as-is',item.get('actual_revision',''))
        if base['revision']!=(target if base['mode']=='to-be' else actual)['revision']:
            raise ValueError('Feedback baseline differs from comparison pair')
        differences=compare(repo,target,actual)['differences']
        side='target' if base['mode']=='to-be' else 'actual'
        if not any(d['difference_id']==item['difference_id'] and item['key'] in d[side] for d in differences):
            raise ValueError('Feedback difference does not contain its subject')
    # Keep imported comments inert; they are requests, never executable commands or model patches.
    allowed=['schema_version','project','mode','revision','view','key','occurrence','kind','message','difference_id','target_revision','actual_revision']
    item={k:item[k] for k in allowed if k in item};item['id']='F-'+sha(item)[:12];item['status']='open'
    write_json(workspace(repo)/'feedback'/f"{item['id']}.json",item)
    return {'feedback':item['id'],'status':'open','note':'Review the request and update authoritative sources; feedback does not alter code or facts.'}


def build_path(repo,base):return Path(repo).resolve()/BUILD/base['mode']


def render(repo,mode,no_browser=False,only=None,force=False,*,clean=False):
    import blueprints
    if mode not in MODES:raise ValueError('Choose as-is or to-be')
    previous_revision=config(repo)['latest'].get(mode)
    build=Path(repo).resolve()/BUILD/mode
    if clean and only:
        raise ValueError('--clean rebuilds the entire mode and cannot be combined with --only')
    if build.resolve() != build or (build/'.archcoder-build').is_symlink():
        raise ValueError('Refusing redirected build directory or marker')
    marker = build/'.archcoder-build'
    if clean and marker.exists() and (not marker.is_file() or
            not re.fullmatch(r'[AT][a-f0-9]{12}', marker.read_text().strip())):
        raise ValueError('Refusing unowned build directory')
    if build.exists() and any(build.iterdir()) and not (build/'.archcoder-build').exists():
        entries=[p for p in build.iterdir() if p.name!='.DS_Store']
        if not entries or any(not re.fullmatch(r'[TA][a-f0-9]{12}',p.name) or not (p/'.archcoder-build').is_file() or p.is_symlink() for p in entries):
            raise ValueError('Refusing unowned build directory')
        # A prior failed generation may already have advanced the internal fingerprint.
        # These are only reusable caches; current source validation still runs below.
        legacy=max(entries,key=lambda p:(p.name==previous_revision,p.stat().st_mtime_ns))
        if not clean:
            shutil.copytree(legacy,build,dirs_exist_ok=True)
    base=snapshot(repo,mode);source=workspace(repo)/'baselines'/mode/base['revision']
    if clean:
        from .delivery import discard_packaged_mode
        discard_packaged_mode(build, mode)
        if build.exists():
            shutil.rmtree(build)
    build.mkdir(parents=True,exist_ok=True);(build/'.archcoder-build').write_text(base['revision'])
    old_manifest=json.loads((build/'build-manifest.json').read_text()) if (build/'build-manifest.json').exists() else {}
    # Replace authored inputs instead of retaining deleted source/view definitions.
    for folder in ('model','sources','styles'):
        if (build/folder).exists():shutil.rmtree(build/folder)
    for path in build.glob('*.md'):path.unlink()
    copy_inputs(source,build);rebase_sources(source,build)
    write_json(build/'archcoder-context.json',{'current':base,'pairs':[],'opposite_versions':[]})
    selected=only
    if only:
        unknown=set(only)-set(base['views'])
        if unknown:raise ValueError('Unknown view: '+str(sorted(unknown)))
        selected=list(dict.fromkeys([*only,*[vid for vid in base['views'] if not (build/'rendered'/f'{vid}.svg').exists()]]))
    result=blueprints.render(SimpleNamespace(bundle=str(build),no_browser=no_browser,only=selected,force=force or clean,theme=None))
    refresh(repo)
    # Retire the single-page reader produced by the earlier LangGraph extension.
    legacy_page=inside(build,'langgraph.html')
    if legacy_page.exists() and 'langgraph.html' in old_manifest.get('navigation_outputs',{}):
        legacy_page.unlink()
    manifest_path = build/'build-manifest.json'
    records = json.loads(manifest_path.read_text()).get('views', {}) if manifest_path.is_file() else {}
    complete = set(records) == set(base['views']) and all(v.get('render_status') == 'passed' for v in records.values())
    if complete or not result.get('failed'):
        for vid,record in old_manifest.get('views',{}).items():
            if vid in base['views'] or vid in identities.retired_views(base):continue
            for name in [*record.get('outputs',{}),f'views/{vid}.html']:
                path=inside(build,name)
                if path.is_file():path.unlink()
        for page in (build/'views').glob('*.html'):
            if (page.stem not in base['views'] and page.stem not in identities.retired_views(base)) or page.stem==base['home']:page.unlink()
        for old in build.iterdir():
            if not old.is_symlink() and re.fullmatch(r'[TA][a-f0-9]{12}',old.name) and (old/'.archcoder-build').is_file():shutil.rmtree(old)
    # Record the inputs of an entire published generation, independently of
    # later accepted analysis or partial renders. Browser checks have their own status.
    if not only and complete:
        author = workspace(repo)/mode
        if input_hash(author) != base['input_hash']:
            raise ValueError('Inputs changed during rendering; update the diagrams again')
        pending = build/'.archcoder-generation.pending'
        write_json(pending, {'revision':base['revision'], 'inventory':base['source_inventory'],
                             'inputs':analysis.authored_hashes(author)})
        pending.replace(build/'.archcoder-generation.json')
    return {**result,'revision':base['revision'],'homepage':str(build/'index.html')}


def refresh(repo):
    """Publish comparison data inside both existing mode pages, with no compare page."""
    import blueprints
    from .styles import load_tokens
    root=workspace(repo);settings=config(repo);bases=[]
    for mode,revision in settings['latest'].items():
        base=load_baseline(repo,mode,revision);build=build_path(repo,base)
        if (build/'build-manifest.json').exists() and (build/'.archcoder-build').read_text()==revision:bases.append(base)
    pairs={}
    for t in bases:
        if t['mode']!='to-be':continue
        for a in bases:
            if a['mode']=='as-is':pairs[(t['revision'],a['revision'])]=compare(repo,t,a)
    for base in bases:
        build=build_path(repo,base);opposites=[b for b in bases if b['mode']!=base['mode']]
        opposite_mode='as-is' if base['mode']=='to-be' else 'to-be'
        others=[];comparisons=[]
        for other in opposites:
            others.append({**other,'build_relative':os.path.relpath(build_path(repo,other),build)})
            pair=pairs[(base['revision'],other['revision']) if base['mode']=='to-be' else (other['revision'],base['revision'])]
            comparisons.append({**pair,'opposite_revision':other['revision']})
        feedback=[]
        for p in sorted((root/'feedback').glob('*.json')):
            item=json.loads(p.read_text())
            if item['revision']==base['revision']:feedback.append(item)
        decisions=read_yaml(root/'review-decisions.yaml').get('decisions',[]) if (root/'review-decisions.yaml').exists() else []
        context={'shared_decisions':decisions,'current':base,'current_stale':stale(repo,base),'pairs':comparisons,'opposite_versions':others,
                 'default_opposite':settings['latest'].get(opposite_mode),'feedback':feedback}
        model,manifest,errors=validate_bundle(build,verify_evidence=False)
        if errors:raise ValueError('\n'.join(errors))
        write_json(build/'archcoder-context.json',context)
        manifest=langgraph_view.resolved(build,model,manifest)
        code_reader.publish(build,root/'baselines'/base['mode']/base['revision'],base)
        record=json.loads((build/'build-manifest.json').read_text())
        blueprints.write_index(build,model,manifest,record,load_tokens(build))
    return {'refreshed':len(bases),'comparison_pairs':len(pairs),'note':'Only current To-Be and As-Is are published. Git manages history.'}


def status(repo):
    settings=config(repo);result={'project':settings['project'],'modes':{}}
    for mode,rev in settings['latest'].items():
        base=load_baseline(repo,mode,rev)
        result['modes'][mode]={'revision':rev,'stale':stale(repo,base),'homepage':str(build_path(repo,base)/'index.html'),
                             'source_git':{key:row.get('git',{'state':'unrecorded'}) for key,row in base.get('source_inventory',{}).get('sources',{}).items()},
                             'update':base.get('update',{})}
    return result
