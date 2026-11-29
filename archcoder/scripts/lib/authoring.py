"""Versioned author inputs, explicit layout capabilities and migration."""
from __future__ import annotations
import copy
import hashlib
import json
import re
from pathlib import Path
from .common import SKILL, inside, output, read_yaml, write_yaml, digest, is_c4

TYPE_NAMES={'langgraph':'LangGraph 执行图','context':'系统上下文图','container':'容器图','deployment':'部署图','landscape':'系统全景图','dynamic':'动态图','component':'组件图','sequence':'时序图','activity':'活动图','state':'状态机图','er':'数据模型图','class':'类图','data-flow':'数据流图'}
GRAPH_KINDS={'landscape','dynamic','context','container','deployment','component','state','er','class'}
LAYOUT_LINE=re.compile(r'^(?:left to right direction|top to bottom direction|LAYOUT_LEFT_RIGHT\(\)|LAYOUT_TOP_DOWN\(\)|skinparam (?:nodesep|ranksep) \d+)\s*$',re.M)

def topic(model,view):
    if view.get('description_name'):
        return view['description_name']
    # Earlier manifests stored the complete generated heading in the title field.
    name = view['title']
    kind = TYPE_NAMES[view['kind']]
    for project in filter(None, (model.get('short_name'), model.get('project'))):
        prefix = f"{project} · {kind} · "
        if name.startswith(prefix):
            return name[len(prefix):]
    return name.removeprefix(f"{kind} · ")


def title(model,view):
    return f"{TYPE_NAMES[view['kind']]} · {topic(model,view)}"


def load_manifest(root):
    project=inside(root,'project.yaml')
    if not project.exists():return read_yaml(inside(root,'views/manifest.yaml'))
    data=read_yaml(project)
    if data.get('schema_version')!='3.1':raise ValueError('project.yaml requires schema_version 3.1')
    manifest={**data,'schema_version':'1.0','views':[]}
    for ref in data['views']:
        if not isinstance(ref,str):raise ValueError('project views must reference view.yaml paths')
        v=read_yaml(inside(root,ref))
        if 'layout_source' not in v:raise ValueError(f'{ref}: layout_source required')
        manifest['views'].append(v)
    return manifest

def presentation_lock():
    files=[*sorted((SKILL/'assets/templates').rglob('*')),*sorted((SKILL/'assets/themes').glob('*.yaml'))]
    return {'schema_version':'3.1','toolchain':digest(SKILL/'toolchain.lock.json'),'presentation':{str(p.relative_to(SKILL)):digest(p) for p in files if p.is_file()}}

def verify_presentation(root):
    path=inside(root,'presentation.lock.yaml')
    if (Path(root)/'project.yaml').exists() and (not path.exists() or read_yaml(path)!=presentation_lock()):
        raise ValueError('Presentation lock changed: review the template/toolchain upgrade, then run lock-presentation')

def load_layout(root,view):
    if not view.get('layout_source'):return None
    data=read_yaml(inside(root,view['layout_source']))
    if not isinstance(data,dict) or set(data)-{'schema_version','view_id','engine','strategy','constraints','reason'}:
        raise ValueError('Unsupported layout field')
    if data.get('schema_version')!='3.1' or data.get('view_id')!=view['id'] or data.get('strategy')!='automatic':
        raise ValueError('Layout version, view ID or strategy mismatch')
    engine='graphviz' if view['kind']=='data-flow' else 'plantuml'
    if data.get('engine')!=engine:raise ValueError('Layout engine differs from view kind')
    c=data.get('constraints',{})
    allowed={'direction','nodesep','ranksep'} if view['kind'] in GRAPH_KINDS or engine=='graphviz' else set()
    if not isinstance(c,dict) or set(c)-allowed:raise ValueError(f"Unsupported layout constraints for {view['kind']}: {set(c)-allowed}")
    if c.get('direction','top-to-bottom') not in {'top-to-bottom','left-to-right'}:raise ValueError('Unsupported layout direction')
    for k in ('nodesep','ranksep'):
        if k in c and (isinstance(c[k],bool) or not isinstance(c[k],(int,float)) or not 0<c[k]<=500):raise ValueError(f'Invalid {k}')
    return data

def layout_puml(root,view):
    data=load_layout(root,view)
    if not data:return ''
    c=data.get('constraints',{});lines=[]
    if view['kind'] in GRAPH_KINDS:
        direction=c.get('direction','top-to-bottom')
        if is_c4(view):lines.append('LAYOUT_TOP_DOWN()' if direction=='top-to-bottom' else 'LAYOUT_LEFT_RIGHT()')
        else:lines.append('top to bottom direction' if direction=='top-to-bottom' else 'left to right direction')
    for k in ('nodesep','ranksep'):
        if k in c:lines.append(f'skinparam {k} {c[k]}')
    return '\n'.join(lines)+'\n'

def semantic_source(root,view):
    path=inside(root,view['source'])
    return read_yaml(path) if view['kind']=='data-flow' else path.read_text()

def hashes(root,model,view,tokens):
    def hash_value(value):return hashlib.sha256(json.dumps(value,ensure_ascii=False,sort_keys=True).encode()).hexdigest()
    selected={k:sorted([e for e in model.get(k,[]) if e['id'] in view.get(ref,[])],key=lambda e:e['id']) for k,ref in [('entities','entity_refs'),('relations','relation_refs'),('evidence','evidence_refs'),('requirements','requirement_refs')]}
    for entity in selected['entities']:
        if entity.get('code_model'):
            from .source_facts import code_semantic
            # A class/module can expose different member subsets in different views.
            aliases = [a for a, ident in view['alias_map'].items() if ident == entity['id']]
            for alias in aliases:
                code = {**entity['code_model'], 'members': view.get('code_members', {}).get(alias, entity['code_model']['members'])}
                selected.setdefault('code_facts', {})[alias] = code_semantic(root, code)
    semantic={k:v for k,v in view.items() if k not in {'status','theme','layout_source','title','description_name','description','parent_view'}}
    semantic.pop('source',None)
    return {'content':hash_value([semantic,semantic_source(root,view),selected]),'layout':hash_value(load_layout(root,view)), 'presentation':hash_value([{'toolchain':digest(SKILL/'toolchain.lock.json'),'templates':{str(p.relative_to(SKILL)):digest(p) for p in sorted((SKILL/'assets/templates').rglob('*')) if p.is_file() and 'html' not in p.parts}},tokens]),'navigation':hash_value([model,view.get('parent_view'),view.get('title'),view.get('description')])}

def migrate(root):
    root=Path(root)
    if (root/'project.yaml').exists():raise ValueError('Already migrated; edit sources/*/view.yaml and layout.yaml directly')
    model=read_yaml(root/'model/architecture.yaml');manifest=load_manifest(root)
    refs=[];old=[]
    for original in manifest['views']:
        v=copy.deepcopy(original);vid=v['id'];path=inside(root,v['source']);old.append(path)
        folder=f"sources/{v['mode']}/{vid}"
        c={};source=path.read_text()
        if v['kind']=='data-flow':
            data=read_yaml(path);legacy=data.pop('layout',{})
            unknown=set(legacy)-{'rankdir','nodesep','ranksep'}
            if unknown:raise ValueError(f'Cannot migrate layout keys: {unknown}')
            if legacy.get('rankdir','LR') not in {'LR','TB'}:raise ValueError('Unsupported rankdir')
            c={'direction':'left-to-right' if legacy.get('rankdir','LR')=='LR' else 'top-to-bottom',**{k:legacy[k] for k in ('nodesep','ranksep') if k in legacy}}
            new_source=folder+'/content.yaml';write_yaml(output(root,new_source),data)
        else:
            for match in LAYOUT_LINE.finditer(source):
                line=match.group().strip()
                if line.startswith('skinparam'):
                    _,k,n=line.split();c[k]=int(n)
                else:c['direction']='left-to-right' if line in {'left to right direction','LAYOUT_LEFT_RIGHT()'} else 'top-to-bottom'
            source=LAYOUT_LINE.sub('',source)
            source=re.sub(r'\n{3,}','\n\n',source)
            new_source=folder+'/content.puml';output(root,new_source).write_text(source)
        v['source']=new_source;v['layout_source']=folder+'/layout.yaml'
        old_title=topic(model,v);short=model.get('short_name',model['project'])
        name=re.sub(r'^'+re.escape(short)+r'\s*[·/：:]\s*','',old_title)
        v['description_name']=name if name!=TYPE_NAMES[v['kind']] else '系统边界与外部交互'
        v.pop('title',None);v.pop('status',None)
        layout={'schema_version':'3.1','view_id':vid,'engine':'graphviz' if v['kind']=='data-flow' else 'plantuml','strategy':'automatic','constraints':c}
        write_yaml(output(root,v['layout_source']),layout)
        ref=folder+'/view.yaml';write_yaml(output(root,ref),v);refs.append(ref)
    project={**manifest,'schema_version':'3.1','views':refs}
    write_yaml(root/'project.yaml',project);write_yaml(root/'presentation.lock.yaml',presentation_lock())
    for path in old:path.unlink()
    (root/'views/manifest.yaml').unlink()
    return {'migrated':str(root),'views':len(refs)}
