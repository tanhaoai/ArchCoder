#!/usr/bin/env python3
"""Offline, source-preserving compiler for scoped architecture overviews and engineering views."""
from __future__ import annotations

import argparse
import hashlib
import json
import platform
import shutil
import sys
import zipfile
from importlib.metadata import version
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape
from playwright.sync_api import sync_playwright

from lib import plantuml_renderer, typed_svg_renderer
from lib.common import KINDS, SKILL, TYPED, digest, inside, output, read_yaml, run, write_json, write_yaml
from lib.interactive import annotate, publish
from lib.presentation import enhance
from lib.authoring import migrate, hashes, verify_presentation, presentation_lock
from lib.preview import browser_capture, decorate, write_page
from lib.styles import load_tokens
from lib.validation import check_svg, validate_bundle
from lib.runtime_environment import inspect_host, java_major


def doctor(lock=False):
    tools={"python":platform.python_version(),"platform":platform.platform(),"theme_version":"3.1"}
    tools['host']=inspect_host()
    failures=list(tools['host']['failures'])
    if sys.version_info<(3,11):failures.append('Python 3.11+ is required')
    for name,argv in (("java",["java","-version"]),("graphviz",["dot","-V"]),("plantuml",["java","-Djava.awt.headless=true","-jar",str(SKILL/"assets/vendor/plantuml/plantuml.jar"),"-version"])):
        if not tools['host']['executables']['java' if name=='plantuml' else name]:continue
        try:
            tools[name]=run(argv)
            if name=='java':
                major=java_major(tools[name])
                if major is None or major<17:failures.append('Java 17+ is required; detected: '+tools[name].splitlines()[0])
        except (OSError, ValueError) as exc:failures.append(str(exc))
    tools["python_packages"]={k:version(k) for k in ("PyYAML","jsonschema","Jinja2","playwright","Pillow")}
    try:
        with sync_playwright() as p:
            tools["chromium"]={"executable":p.chromium.executable_path,"sha256":digest(p.chromium.executable_path),"launch_verified":False}
            browser=p.chromium.launch(headless=True)
            tools["chromium"].update(version=browser.version,launch_verified=True)
            browser.close()
    except Exception as exc:failures.append("Chromium: "+str(exc)[:600])
    tools["fonts"]={}
    try:
        if not tools['host']['executables']['fontconfig']:raise ValueError('Install fontconfig and expose fc-match on PATH; font checks cannot be skipped')
        for name in ("Heiti SC","Menlo"):
            path=run(["fc-match","-f","%{file}",name])
            tools["fonts"][name]={"path":path,"sha256":digest(path),"resolved_family":run(["fc-match","-f","%{family}",name])}
    except (OSError,ValueError) as exc:failures.append("Fonts: "+str(exc))
    tools["vendor"]={str(p.relative_to(SKILL)):digest(p) for p in sorted((SKILL/"assets/vendor").rglob("*")) if p.is_file()}
    tools["c4_version"]="2.15.0beta1"
    tools["plantuml_origin"]="PlantUML 1.2025.2 GPL distribution, obtained from an existing local tool installation; version verified with -version and identity pinned by SHA256."
    tools["failures"]=failures
    # Record observed failures as well: a lock identifies an environment, not a PASS.
    if lock:
        write_json(SKILL/"toolchain.lock.json",tools)
    return tools


def verify_vendor():
    path=SKILL/"toolchain.lock.json"
    if not path.exists():raise ValueError("Run doctor --lock after verifying the local toolchain")
    lock=json.loads(path.read_text())
    if lock.get('failures'):raise ValueError('Toolchain checks failed; resolve doctor failures and run doctor --lock again')
    host=lock.get('host')
    if host and (host['system'],host['architecture'])!=(platform.system(),platform.machine()):
        raise ValueError('Toolchain lock belongs to another host system/architecture; run doctor --lock on this host')
    for name,sha in lock["vendor"].items():
        if digest(inside(SKILL,name))!=sha:raise ValueError(f"Pinned dependency changed: {name}")
    if platform.python_version()!=lock['python']:raise ValueError('Python differs from toolchain lock; revalidate environment')
    for name,locked in lock['python_packages'].items():
        if version(name)!=locked:raise ValueError(f'{name} differs from toolchain lock')
    if run(['java','-version'])!=lock['java'] or run(['dot','-V'])!=lock['graphviz']:
        raise ValueError('Java/Graphviz differ from toolchain lock; revalidate environment')
    for family,record in lock['fonts'].items():
        actual=run(['fc-match','-f','%{file}',family])
        if digest(actual)!=record['sha256']:raise ValueError(f'Font {family} differs from toolchain lock')


def prepare(args):
    root=Path(args.output).resolve()
    if (root/"model/architecture.yaml").exists():raise ValueError("Package already exists; preserve IDs and edit existing sources")
    for name in ("model","views","sources","styles"):
        output(root,name+"/.keep").parent.mkdir(parents=True,exist_ok=True)
    write_yaml(output(root,"model/architecture.yaml"),{"schema_version":"1.0","project":args.project,"mode":args.mode,"scope":"Fill from analyzed material","sources":[],"entities":[],"relations":[],"evidence":[],"requirements":[],"assumptions":[],"decisions":[],"limitations":[]})
    write_yaml(output(root,"views/manifest.yaml"),{"schema_version":"1.0","coverage":{k:{"status":"insufficient-evidence","reason":"Not analyzed"} for k in KINDS},"view_plan":{k:{'views':[],'questions':[],'rationale':'Not analyzed; select views by question and complexity','split_axes':[]} for k in KINDS},"views":[],"home":"context_home","entry_entity":"system"})
    shutil.copy2(SKILL/f"assets/themes/{args.theme}.yaml",output(root,"styles/tokens.yaml"))
    output(root,"README.md").write_text(f"# {args.project}\n\nMode: `{args.mode}`. Analyze source material and register evidence/requirements before rendering.\n",encoding="utf-8")
    migrate(root)
    # Migration consumes the legacy manifest; keep authoring free of empty output folders.
    legacy_views = root / "views"
    if legacy_views.is_dir() and not any(legacy_views.iterdir()):
        legacy_views.rmdir()
    return {"prepared":str(root)}


def fingerprint(root,model,view,tokens):
    parts=hashes(root,model,view,tokens)
    content={"hashes":{k:v for k,v in parts.items() if k!='navigation'},
             "title":view['title'],"description":view.get('description'),
             "compiler":{str(p.relative_to(SKILL)):digest(p) for p in sorted((SKILL/'scripts').rglob('*.py')) if p.name not in {'interactive.py'}}}
    return hashlib.sha256(json.dumps(content,ensure_ascii=False,sort_keys=True).encode()).hexdigest()


from lib import langgraph_view

def render(args):
    root=Path(args.bundle).resolve();verify_vendor();verify_presentation(root)
    model,manifest,errors=validate_bundle(root)
    if errors:raise ValueError("\n".join(errors))
    manifest=langgraph_view.resolved(root,model,manifest,write_sources=True)
    from lib.view_directory import manifest_directory
    manifest['directory']=manifest_directory(model, manifest)
    tokens=load_tokens(root,args.theme)
    if args.theme:
        write_yaml(output(root,"styles/tokens.yaml"),tokens)
    old_path=inside(root,"build-manifest.json")
    old=json.loads(old_path.read_text()) if old_path.exists() else {"views":{}}
    current_ids={v['id'] for v in manifest['views']}
    records={k:v for k,v in old.get("views",{}).items() if k in current_ids}
    failed=[]
    for view in manifest["views"]:
        if args.only and view["id"] not in args.only:continue
        view["theme"]=tokens["theme"]
        key=fingerprint(root,model,view,tokens)
        previous=records.get(view["id"],{})
        artifacts=previous.get("outputs",{})
        intact=bool(artifacts) and all(inside(root,p).exists() and digest(inside(root,p))==sha for p,sha in artifacts.items())
        reusable=previous.get("machine_status")=="passed" or (args.no_browser and previous.get('render_status')=='passed')
        if not args.force and previous.get("fingerprint")==key and reusable and intact:
            previous["changed"]=[]
            previous["hashes"]=hashes(root,model,view,tokens)
            print(f"cached {view['id']}",flush=True)
            continue
        parts=hashes(root,model,view,tokens)
        record={"hashes":parts,"changed":[k for k,v in parts.items() if previous.get("hashes",{}).get(k)!=v],"fingerprint":key,"kind":view["kind"],"machine_status":"failed","visual_review":"visual-review-not-run","errors":[]}
        try:
            renderer=typed_svg_renderer if view["kind"] in TYPED else plantuml_renderer
            if view["kind"]=="langgraph":renderer=langgraph_view
            native=renderer.render(root,model,view,tokens)
            svg=annotate(decorate(enhance(native,view,model,tokens),view,tokens),view)
            svg_errors=check_svg(svg)
            if svg_errors:raise ValueError("; ".join(svg_errors))
            dark_tokens=load_tokens(root,'technical-dark')
            dark_native=renderer.render(root,model,view,dark_tokens)
            dark_view={**view,'id':view['id']+'__dark'}
            dark_svg=annotate(decorate(enhance(dark_native,view,model,dark_tokens),dark_view,dark_tokens),dark_view)
            if check_svg(dark_svg):raise ValueError('Invalid dark SVG')
            output(root,f'rendered/{view["id"]}.dark.svg').write_text(dark_svg,encoding='utf-8')
            for suffix, theme, theme_tokens, themed_view in [('reader', tokens['theme'], tokens, view), ('reader.dark', 'technical-dark', dark_tokens, dark_view)]:
                raw_reader=inside(root,f'generated/reader/{view["id"]}.{theme}.svg')
                reader_native=raw_reader.read_text() if renderer is plantuml_renderer and raw_reader.exists() else (dark_native if theme=='technical-dark' else native)
                reader_svg=annotate(decorate(enhance(reader_native,view,model,theme_tokens),themed_view,theme_tokens),themed_view)
                if check_svg(reader_svg):raise ValueError('Invalid reader SVG')
                output(root,f'rendered/{view["id"]}.{suffix}.svg').write_text(reader_svg,encoding='utf-8')

            svg_path=output(root,f'rendered/{view["id"]}.svg');svg_path.write_text(svg,encoding="utf-8")
            page_path=write_page(root,model,view,svg,tokens)
            if args.no_browser:
                # Diagnostic rasterization only, never counted as browser validation.
                if shutil.which("rsvg-convert"):
                    run(["rsvg-convert", "--zoom", "2", "--output", str(output(root,f'rendered/{view["id"]}.png')), str(svg_path)])
                    record["png_backend"]="librsvg diagnostic preview; browser-check-not-run"
                record["errors"].append("browser-check-not-run")
            else:
                geometry=browser_capture(root,view,page_path,tokens)
                write_json(output(root,f'validation/{view["id"]}-geometry.json'),geometry)
                for field in ("outside","tiny","overlaps","transit","remote_requests_blocked"):
                    if geometry[field]:record["errors"].append(f"{field}: {geometry[field]}")
                record["geometry"]=geometry
            record["machine_status"]="failed" if record["errors"] else "passed"
            record['render_status']='passed' if not [e for e in record['errors'] if e!='browser-check-not-run'] else 'failed'
            paths=[f'rendered/{view["id"]}.reader.svg',f'rendered/{view["id"]}.reader.dark.svg',f'rendered/{view["id"]}.svg',f'rendered/{view["id"]}.dark.svg',f'generated/previews/{view["id"]}.html']
            if view['kind']=='langgraph':paths.append(view['source'])
            if inside(root,f'rendered/{view["id"]}.png').exists():paths.append(f'rendered/{view["id"]}.png')
            if not args.no_browser:paths.append(f'validation/{view["id"]}-page.png')
            record["outputs"]={p:digest(inside(root,p)) for p in paths}
        except Exception as exc:
            record["errors"].append(str(exc))
        records[view["id"]]=record
        if record["machine_status"]!="passed":failed.append(view["id"])
        print(f'{record["machine_status"]} {view["id"]}'+(" · "+"; ".join(record["errors"]) if record["errors"] else " · awaiting screenshot review"),flush=True)
    failed=[v['id'] for v in manifest['views'] if (not args.only or v['id'] in args.only) and records.get(v['id'],{}).get('machine_status')!='passed']
    build={"schema_version":"1.0","project":model["project"],"mode":model["mode"],"theme":tokens,"toolchain":json.loads((SKILL/"toolchain.lock.json").read_text()),"inputs":{str(p.relative_to(root)):digest(p) for folder in ("model","views","sources","styles") for p in sorted((root/folder).rglob("*")) if p.is_file()},"views":records}
    write_json(output(root,"generated/reports/changes.json"),{vid:{"changed":rec.get("changed",[]),"hashes":rec.get("hashes",{})} for vid,rec in records.items()})
    write_json(output(root,"build-manifest.json"),build)
    write_index(root,model,manifest,build,tokens)
    return {"rendered":len(records),"failed":failed,"visual_review":"Use review only after inspecting the actual screenshots"}


def write_index(root,model,manifest,build,tokens):
    payload=publish(root,model,manifest,build,tokens)
    from lib import identities
    aliases=identities.publish(root,payload['workflow']['current']) if payload.get('workflow') else []
    build['navigation_outputs']={str(p.relative_to(root)):digest(p) for p in [root/'index.html',root/'manifest.json',*[root/alias for alias in aliases],*[root/f"views/{v['id']}.html" for v in manifest['views'] if v['id']!=manifest['home']],*sorted((root/'code').glob('*.html'))] if p.exists()}
    if (root/'build-manifest.json').exists():write_json(root/'build-manifest.json',build)


def review(args):
    root=Path(args.bundle).resolve();build_path=inside(root,"build-manifest.json")
    build=json.loads(build_path.read_text())
    for vid in args.view:
        record=build["views"][vid]
        if record["machine_status"]!="passed" and not (args.preview and record.get('render_status')=='passed'):
            raise ValueError(f"{vid}: repair machine failures before visual acceptance")
        if not inside(root,f"rendered/{vid}.png").exists():raise ValueError("A screenshot is required")
        record["visual_review"]="agent-reviewed" if args.verdict=="pass" else "failed"
        record["review_note"]=args.note
        record['review_source']='raster-preview' if args.preview else 'browser-screenshot'
        record["reviewed_png_sha256"]=digest(inside(root,f"rendered/{vid}.png"))
        record["reviewed_svg_sha256"]=digest(inside(root,f"rendered/{vid}.svg"))
    write_json(build_path,build)
    return check(args)


def check(args):
    root=Path(args.bundle).resolve();model,manifest,errors=validate_bundle(root)
    manifest=langgraph_view.resolved(root,model,manifest)
    bp=inside(root,"build-manifest.json");build=json.loads(bp.read_text()) if bp.exists() else {"views":{}}
    tokens=load_tokens(root)
    try:verify_presentation(root)
    except ValueError as exc:errors.append(str(exc))
    interaction=inside(root,'validation/interactive.json')
    interaction_errors=[]
    if not interaction.exists() or json.loads(interaction.read_text()).get('status')!='passed':
        interaction_errors.append('interactive-browser-check-not-run or failed')
    else:
        checked=json.loads(interaction.read_text()).get('navigation_outputs',{})
        if checked!=build.get('navigation_outputs',{}) or not checked:interaction_errors.append('interactive browser review stale')
    for rel,sha in build.get('navigation_outputs',{}).items():
        if not inside(root,rel).exists() or digest(inside(root,rel))!=sha:errors.append('changed navigation artifact: '+rel)
    required=['README.md','assumptions.md']+(['evidence.md'] if model['mode']=='as-is' else ['requirements-map.md','decisions.md'])
    errors.extend('Missing deliverable: '+name for name in required if not inside(root,name).is_file())
    for view in manifest.get("views",[]):
        record=build["views"].get(view["id"],{})
        problems=[]
        if record.get("machine_status")!="passed":problems.extend(record.get('errors') or ['machine checks incomplete'])
        if record.get("visual_review")!="agent-reviewed":problems.append("visual-review-not-run or rejected")
        if record.get("fingerprint")!=fingerprint(root,model,view,tokens):problems.append("stale build inputs")
        for rel,sha in record.get("outputs",{}).items():
            if not inside(root,rel).exists() or digest(inside(root,rel))!=sha:problems.append("changed artifact: "+rel)
        for ext in ("png","svg"):
            path=inside(root,f'rendered/{view["id"]}.{ext}')
            if not path.exists() or record.get(f"reviewed_{ext}_sha256")!=digest(path):problems.append(f"{ext} review missing/stale")
        view["status"]="failed" if problems else ("assumption-based" if model["mode"]=="to-be" and model.get("assumptions") else "generated")
        errors.extend(view["id"]+": "+p for p in problems)
    for kind in (*KINDS,'langgraph'):
        selected=[v for v in manifest.get("views",[]) if v["kind"]==kind]
        if selected:
            state="failed" if any(v["status"]=="failed" for v in selected) else selected[0]["status"]
            manifest["coverage"][kind]={"status":state,"reason":"All selected views rendered and reviewed" if state!="failed" else "See validation/report.json"}
    write_yaml(output(root,"generated/resolved-manifest.yaml" if (root/"project.yaml").exists() else "views/manifest.yaml"),manifest)
    machine=["JSON Schema","ID/reference/ownership","evidence file SHA256","supported source alias and relation macros","typed flow semantics and explicit decomposition data-name balancing","artifact hashes","review freshness"]
    unverified=["formal UML semantics","arbitrary PlantUML extensions","automated behavioral equivalence across diagrams","native UML geometry beyond text bounds","production runtime verification"]
    if build['views'] and all(r.get('render_status')=='passed' for r in build['views'].values()):machine.append('SVG XML/safety/accessibility')
    if build['views'] and all('geometry' in r for r in build['views'].values()):machine.extend(['browser text bounds/minimum font size','typed node/label intersections','typed edge transit'])
    else:unverified.append('Playwright browser geometry and font check: not run')
    from lib import analysis
    render_status='failed' if errors else 'passed'
    errors.extend(interaction_errors)
    analysis_report=analysis.coverage(root,model,manifest)
    errors.extend(analysis_report['errors'])
    try:
        _,analysis_report=analysis.verify(root,model,manifest)
    except (ValueError,OSError) as exc:
        errors.append(str(exc));analysis_report={**analysis_report,'status':'invalid','errors':analysis_report['errors']+[str(exc)]}
    report={"analysis_status":analysis_report['status'],"analysis":analysis_report,"render_status":render_status,"interaction_status":('not-run' if not interaction.exists() else 'failed') if interaction_errors else 'passed',"status":"failed" if errors else "passed","errors":errors,"machine_checked":machine,"agent_reviewed":[v["id"] for v in manifest["views"] if build["views"].get(v["id"],{}).get("visual_review")=="agent-reviewed"],"not_checked":unverified,"coverage":manifest["coverage"]}
    write_json(output(root,"validation/report.json"),report)
    write_index(root,model,manifest,build,tokens)
    if bp.exists():
        write_json(bp,build)
    return report


def package_files(root):
    """Resolve permitted preview references only when creating a frozen export."""
    def visit(directory):
        for p in sorted(directory.iterdir()):
            rel = p.relative_to(root)
            if any(part in {"dist", "__pycache__"} for part in rel.parts):
                continue
            resolved = inside(root, str(rel))
            if p.is_symlink() and (len(rel.parts) != 1 or resolved.is_relative_to(root)):
                continue
            if resolved.is_dir():
                yield from visit(p)
            elif resolved.is_file():
                yield p, rel
    yield from visit(root)


def package(args):
    report=check(args)
    if report["status"]!="passed":raise ValueError("Cannot package: checks failed")
    root=Path(args.bundle).resolve();archive=output(root,"dist/archcoder.zip")
    with zipfile.ZipFile(archive,"w",zipfile.ZIP_DEFLATED) as z:
        for p, relative in package_files(root):
            z.write(p, relative)
    return {"archive":str(archive),"sha256":digest(archive)}


def main():
    parser=argparse.ArgumentParser(description=__doc__);sub=parser.add_subparsers(dest="command",required=True)
    p=sub.add_parser("doctor");p.add_argument("--lock",action="store_true")
    p=sub.add_parser("prepare");p.add_argument("--project",required=True);p.add_argument("--mode",choices=("as-is","to-be"),required=True);p.add_argument("--output",required=True);p.add_argument("--theme",choices=("editorial-light","technical-dark"),default="editorial-light")
    for name in ("render","check","package","review","migrate","lock-presentation"):
        p=sub.add_parser(name);p.add_argument("bundle")
        if name=="render":
            p.add_argument("--theme",choices=("editorial-light","technical-dark"));p.add_argument("--only",action="append");p.add_argument("--force",action="store_true");p.add_argument("--no-browser",action="store_true")
        if name=="review":
            p.add_argument("--view",action="append",required=True);p.add_argument("--verdict",choices=("pass","fail"),required=True);p.add_argument("--note",required=True)
            p.add_argument('--preview',action='store_true',help='Record a raster-preview review without accepting unrun browser checks')
    args=parser.parse_args()
    try:
        if args.command=="migrate":result=migrate(Path(args.bundle).resolve())
        elif args.command=="lock-presentation":
            write_yaml(output(Path(args.bundle).resolve(),"presentation.lock.yaml"),presentation_lock());result={"locked":args.bundle}
        else:result=doctor(args.lock) if args.command=="doctor" else globals()[args.command](args)
        print(json.dumps(result,ensure_ascii=False,indent=2))
        return int(bool(result.get("failures") or result.get("failed") or result.get("status")=="failed"))
    except Exception as exc:
        print(f"ERROR: {exc}",file=sys.stderr);return 1


if __name__=="__main__":sys.exit(main())
