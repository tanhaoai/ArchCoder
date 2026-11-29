#!/usr/bin/env python3
"""ArchCoder: requirements, architecture references, code evidence and inline comparison."""
from __future__ import annotations
import argparse
import json
import sys
from pathlib import Path
from types import SimpleNamespace
from lib import workspace as ws
from lib.common import write_yaml, write_json
from lib.authoring import presentation_lock


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--project-root',default='.',help='Repository containing docs/architecture')
    sub=p.add_subparsers(dest='command',required=True)
    q=sub.add_parser('init');q.add_argument('--mode',choices=ws.MODES,required=True);q.add_argument('--project')
    sub.add_parser('migrate')
    q=sub.add_parser('doctor');q.add_argument('--lock',action='store_true')
    for name in ('name-sets','render','snapshot','check','lock-presentation','review','package','browser-check'):
        q=sub.add_parser(name);q.add_argument('--mode',choices=ws.MODES,required=True)
        if name=='name-sets':
            q.add_argument('--dependency-interfaces', action='store_true', help='List eligible dependencies in each container view')
        if name=='render':
            q.add_argument('--no-browser',action='store_true');q.add_argument('--only',action='append');q.add_argument('--force',action='store_true')
            q.add_argument('--clean',action='store_true',help='Remove the selected mode’s owned build directory and regenerate every view from source')
        if name=='review':
            q.add_argument('--view',action='append',required=True);q.add_argument('--verdict',choices=['pass','fail'],required=True);q.add_argument('--note',required=True);q.add_argument('--preview',action='store_true')
    q=sub.add_parser('identity-map');q.add_argument('--mode',choices=ws.MODES,required=True);q.add_argument('--from',dest='old',required=True);q.add_argument('--to',action='append',required=True);q.add_argument('--reason',required=True)
    q=sub.add_parser('resolve-reference');q.add_argument('--mode',choices=ws.MODES,required=True);q.add_argument('--key',required=True)
    for name in ('analysis-start','analysis-accept','coverage-check','update-plan'):
        q=sub.add_parser(name);q.add_argument('--mode',choices=ws.MODES,required=True)
        if name=='analysis-accept':q.add_argument('--note',required=True)
        if name in ('analysis-start','update-plan'):q.add_argument('--strategy',choices=['auto','full','incremental'],default='auto')
    for name in ('status','refresh'):sub.add_parser(name)
    q=sub.add_parser('compare');q.add_argument('--target');q.add_argument('--actual');q.add_argument('--output')
    q=sub.add_parser('review-import');q.add_argument('file')
    q=sub.add_parser('decisions-import');q.add_argument('file')
    q=sub.add_parser('feedback-import');q.add_argument('file')
    q=sub.add_parser('feedback-resolve');q.add_argument('id');q.add_argument('--resolution',required=True);q.add_argument('--revision',required=True)
    q=sub.add_parser('tasks');q.add_argument('--target');q.add_argument('--actual');q.add_argument('--output',required=True)
    q=sub.add_parser('refs');q.add_argument('--mode',choices=ws.MODES,required=True)
    q=sub.add_parser('extract',help='Extract reproducible facts from selected As-Is source files')
    q.add_argument('--mode',choices=['as-is'],default='as-is');q.add_argument('--source');q.add_argument('--path',action='append')
    q.add_argument('--language',choices=['python','sql','javascript','typescript','tsx']);q.add_argument('--dialect')
    q=sub.add_parser('extract-check',help='Re-extract and verify source fact bindings without rendering')
    q.add_argument('--mode',choices=['as-is'],default='as-is')
    q=sub.add_parser('bind-source',help='Bind an existing As-Is class/table entity to an extracted declaration')
    q.add_argument('--mode',choices=['as-is'],default='as-is');q.add_argument('--entity',required=True)
    q.add_argument('--fact',required=True);q.add_argument('--member',action='append')
    args=p.parse_args(argv);repo=Path(args.project_root).resolve()
    try:
        if args.command=='init':result=ws.init(repo,args.project,args.mode)
        elif args.command=='name-sets':
            from lib.authoring import load_manifest
            from lib.common import read_yaml
            from lib.view_directory import allowed_names, interface_names, CHILD_KINDS
            root = ws.workspace(repo)/args.mode
            entities = {e['id']: e for e in read_yaml(root/'model/architecture.yaml')['entities']}
            views = load_manifest(root)['views']
            if args.dependency_interfaces:
                result = {v['id']: interface_names(v, entities) for v in views if v['kind'] == 'container'}
            else:
                result = {v['id']: allowed_names(v, entities) for v in views if v['kind'] in CHILD_KINDS}
        elif args.command=='extract':
            from lib.source_facts import refresh
            result=refresh(ws.workspace(repo)/args.mode,source=args.source,paths=args.path,language=args.language,dialect=args.dialect)
        elif args.command=='bind-source':
            from lib.source_facts import bind
            result=bind(ws.workspace(repo)/args.mode,args.entity,args.fact,args.member)
        elif args.command=='extract-check':
            from lib import source_facts
            from lib.common import read_yaml
            root=ws.workspace(repo)/args.mode;model=read_yaml(root/'model/architecture.yaml')
            errors=source_facts.check(root,model) if model.get('extraction') else ['Run extract before extract-check']
            result={'status':'failed' if errors else 'passed','errors':errors,'extraction':source_facts.summary(root,model)}
        elif args.command in ('identity-map','resolve-reference'):
            from lib import identities
            from lib.references import catalog
            from lib.validation import validate_bundle
            author=ws.workspace(repo)/args.mode;model,manifest,errors=validate_bundle(author)
            if errors:raise ValueError('\n'.join(errors))
            from lib.langgraph_view import source_manifest
            manifest,_=source_manifest(author,model,manifest)
            records=catalog(author,model,manifest)
            if args.command=='identity-map':result=identities.register(author,records,args.old,args.to,args.reason)
            else:
                targets=identities.resolve(identities.load(author),args.key)
                if any(k not in records for k in targets):raise ValueError('Reference does not resolve to current records')
                result={'key':args.key,'targets':targets,'choice_required':len(targets)>1}
        elif args.command in ('analysis-start','analysis-accept','coverage-check','update-plan'):
            from lib import analysis
            from lib.validation import validate_bundle
            root=ws.workspace(repo)/args.mode
            if args.command in ('analysis-start','update-plan'):
                from lib.common import read_yaml
                operation=analysis.start if args.command=='analysis-start' else analysis.update_plan
                result=operation(root,read_yaml(root/'model/architecture.yaml'),args.strategy)
            else:
                model,manifest,errors=validate_bundle(root)
                if errors:raise ValueError('\n'.join(errors))
                result=analysis.accept(root,model,manifest,args.note) if args.command=='analysis-accept' else analysis.coverage(root,model,manifest,analysis.inventory(root,model))
                if result.get('errors'):result['status']='failed'
        elif args.command=='migrate':result=ws.migrate(repo)
        elif args.command=='doctor':
            import blueprints
            result=blueprints.doctor(args.lock)
            if result['failures']:
                print(json.dumps(result,ensure_ascii=False,indent=2));return 1
        elif args.command=='lock-presentation':
            path=ws.workspace(repo)/args.mode/'presentation.lock.yaml'
            if not (path.parent/'project.yaml').exists():raise ValueError('Initialize this mode first')
            write_yaml(path,presentation_lock());result={'locked':str(path)}
        elif args.command=='render':result=ws.render(repo,args.mode,args.no_browser,args.only,args.force,clean=args.clean)
        elif args.command=='snapshot':
            base=ws.snapshot(repo,args.mode);result={'revision':base['revision'],'records':len(base['records'])}
        elif args.command in ('status','refresh'):result=getattr(ws,args.command)(repo)
        elif args.command in ('compare','tasks'):
            latest=ws.config(repo)['latest'];t=args.target or latest.get('to-be');a=args.actual or latest.get('as-is')
            if not t or not a:raise ValueError('Create both target and actual baselines first')
            result=ws.compare(repo,ws.load_baseline(repo,'to-be',t),ws.load_baseline(repo,'as-is',a))
            if args.command=='tasks':
                lines=['# ArchCoder implementation tasks',f'Target: {t}; actual: {a}',
                       'Review evidence before changing code. Accepted exceptions remain visible in comparisons.','']
                for d in result['differences']:
                    if d['status']=='conforms' or d.get('disposition')=='accepted-exception':continue
                    lines += [f"- [ ] {d['difference_id']} [{d['status']}] {d['summary']}",
                              '  - Target: '+', '.join(d['target']), '  - Actual: '+', '.join(d['actual']),
                              '  - Evidence: '+', '.join(d.get('evidence_refs',[]))]
                    lines += ['  - '+task for task in d.get('tasks',[])]
                if any(result['stale'].values()):lines.insert(2,'STALE: refresh evidence and baselines before implementation.')
                path=Path(args.output);path.parent.mkdir(parents=True,exist_ok=True);path.write_text('\n'.join(lines)+'\n')
                result={'tasks':str(path)}
            elif args.output:write_json(Path(args.output),result)
        elif args.command=='review-import':
            result=ws.import_review(repo,args.file);result['publication']=ws.refresh(repo)
        elif args.command=='decisions-import':
            result=ws.import_decisions(repo,args.file);result['publication']=ws.refresh(repo)
        elif args.command=='feedback-import':
            result=ws.import_feedback(repo,args.file);result['publication']=ws.refresh(repo)
        elif args.command=='feedback-resolve':
            if not __import__('re').fullmatch(r'F-[a-f0-9]{12}',args.id):raise ValueError('Invalid feedback ID')
            path=ws.workspace(repo)/'feedback'/f'{args.id}.json';item=json.loads(path.read_text())
            base=ws.load_baseline(repo,item['mode'],args.revision)
            if not args.resolution.strip():raise ValueError('Resolution note required')
            item.update(status='resolved',resolution=args.resolution,resolved_revision=base['revision']);write_json(path,item)
            result={'feedback':args.id,'status':'resolved','publication':ws.refresh(repo)}
        elif args.command=='refs':
            from lib.references import catalog, assign
            from lib.validation import validate_bundle
            root=ws.workspace(repo)/args.mode;m,v,errors=validate_bundle(root)
            if errors:raise ValueError('\n'.join(errors))
            from lib.langgraph_view import source_manifest
            v,_=source_manifest(root,m,v)
            records=assign(ws.workspace(repo)/'references.json',m,catalog(root,m,v))
            result={'references':records}
        else:
            import blueprints
            latest=ws.config(repo)['latest'].get(args.mode)
            if not latest:raise ValueError('Render this mode first')
            base=ws.load_baseline(repo,args.mode,latest);build=ws.build_path(repo,base)
            reasons=ws.stale(repo,base)
            if reasons:raise ValueError('Baseline stale: '+'; '.join(reasons))
            if args.command=='browser-check':
                from lib.delivery import browser_check
                result=browser_check(build)
            elif args.command=='package':
                from lib.delivery import package_workspace
                result=package_workspace(repo)
            else:
                args.bundle=str(build);result=getattr(blueprints,args.command)(args)
        print(json.dumps(result,ensure_ascii=False,indent=2))
        return int(bool(result.get('failed') or result.get('status')=='failed'))
    except (ValueError,OSError,KeyError,TypeError) as exc:
        print('ArchCoder: '+str(exc),file=sys.stderr);return 1

if __name__=='__main__':sys.exit(main())
