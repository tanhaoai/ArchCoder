#!/usr/bin/env python3
"""Render all ten normal/complex fixtures in both themes; record actual limits."""
import argparse
import contextlib
import importlib.util
import io
import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from types import SimpleNamespace

SKILL=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(SKILL/'scripts'));sys.path.insert(0,str(SKILL/'tests'))
from make_fixtures import make
from lib.common import read_yaml, write_json
from lib.validation import validate_bundle

spec=importlib.util.spec_from_file_location('compiler',SKILL/'scripts/blueprints.py');compiler=importlib.util.module_from_spec(spec);spec.loader.exec_module(compiler)


def main():
    p=argparse.ArgumentParser();p.add_argument('--no-browser',action='store_true');args=p.parse_args()
    results=[]
    for complex in (False,True):
        for theme in ('editorial-light','technical-dark'):
            name=('to-be-complex' if complex else 'as-is-normal')+'-'+theme
            root=make(SKILL/'tests/artifacts'/name,complex)
            _,manifest,errors=validate_bundle(root)
            if errors:raise ValueError(errors)
            compiler.render(SimpleNamespace(bundle=str(root),theme=theme,only=None,force=False,no_browser=args.no_browser))
            build=json.loads((root/'build-manifest.json').read_text())
            for v in manifest['views']:
                record=build['views'][v['id']]
                if record.get('render_status')=='passed' and v['kind'] in {'activity','state'}:
                    svg=ET.parse(root/f'rendered/{v["id"]}.svg')
                    visible=[e for e in svg.iter() if e.tag.split('}')[-1]=='ellipse' and e.get('fill')==build['theme']['text']]
                    if not visible:raise ValueError(f'{name}/{v["kind"]}: filled state/activity markers lack required contrast')
                    if complex and v['kind']=='activity':
                        bars=[e for e in svg.iter() if e.tag.split('}')[-1]=='rect' and e.get('height')=='6' and e.get('fill')==build['theme']['text']]
                        if len(bars)<2:raise ValueError(f'{name}: fork/join bars are not visibly preserved')
                result={'fixture':name,'kind':v['kind'],'source':str(root/v['source']),'render_status':record.get('render_status','failed'),'machine_status':record['machine_status'],'errors':record['errors'],'visual_review':record['visual_review']}
                results.append(result)
                if result['render_status']!='passed':print(result,flush=True)
    summary={'total':len(results),'rendered':sum(r['render_status']=='passed' for r in results),'browser_checks_run':not args.no_browser,'results':results}
    write_json(SKILL/'tests/expected/render-matrix.json',summary)
    print(json.dumps({k:v for k,v in summary.items() if k!='results'},indent=2))
    return int(summary['rendered']!=40)


if __name__=='__main__':sys.exit(main())
