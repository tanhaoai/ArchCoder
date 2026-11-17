"""Explicit semantic identity migration; splits resolve to choices, never guesses."""
from pathlib import Path
import re
from .common import read_yaml,write_yaml

KEY=re.compile(r'^(?:entity|relation|view):[a-z][a-z0-9_]*$|^local:[a-z][a-z0-9_]*:[a-z][a-z0-9_]*$')


def load(author):
    path=Path(author)/'identity-map.yaml'
    data=read_yaml(path) if path.exists() else {'schema_version':1,'migrations':[]}
    if not isinstance(data,dict) or data.get('schema_version')!=1 or not isinstance(data.get('migrations'),list):raise ValueError('Invalid identity map')
    table={}
    for item in data['migrations']:
        if not isinstance(item,dict) or set(item)!={'from','to','reason'} or not KEY.fullmatch(item['from']) or not isinstance(item['to'],list) or not item['to'] or any(not isinstance(k,str) or not KEY.fullmatch(k) for k in item['to']) or not isinstance(item['reason'],str) or not item['reason'].strip():raise ValueError('Identity migration needs canonical from/to keys and reason')
        if item['from'] in table:raise ValueError('Duplicate identity migration')
        table[item['from']]=item
    for key in table:resolve(table,key)
    return table


def resolve(table,key,seen=None):
    seen=set() if seen is None else seen
    if key in seen:raise ValueError('Cyclic identity migration: '+key)
    if key not in table:return [key]
    return sorted({target for child in table[key]['to'] for target in resolve(table,child,seen|{key})})


def validate(author,records):
    table=load(author)
    for old in table:
        if old in records:raise ValueError('Migrated identity is still active: '+old)
        for target in resolve(table,old):
            if target not in records:raise ValueError('Migration target missing: '+target)
    return {key:{'targets':resolve(table,key),'reason':row['reason']} for key,row in table.items()}


def register(author,records,old,targets,reason):
    # Validate without modifying the existing ledger on failure.
    if not isinstance(old,str) or not KEY.fullmatch(old) or not isinstance(targets,list) or not targets or any(not isinstance(k,str) or not KEY.fullmatch(k) for k in targets) or not isinstance(reason,str) or not reason.strip() or old in records:raise ValueError('Migration requires a retired key, canonical targets and reason')
    table=load(author);table[old]={'from':old,'to':targets,'reason':reason}
    for key in table:
        for target in resolve(table,key):
            if target not in records:raise ValueError('Migration target missing: '+target)
    write_yaml(Path(author)/'identity-map.yaml',{'schema_version':1,'migrations':list(table.values())})
    return validate(author,records)[old]


def retired_views(base):
    pages={}
    for key,entry in base.get('identity_map',{}).items():
        parts=key.split(':')
        old=parts[1] if parts[0] in {'view','local'} else None
        if old and old not in base['views']:
            pages.setdefault(old,[]).append((key,entry))
    return pages


def publish(build,base):
    from jinja2 import Environment
    from urllib.parse import urlencode
    from .common import output
    pages=[]
    for old,items in retired_views(base).items():
        links=[]
        for key,entry in items:
            for target in entry['targets']:
                rec=base['records'][target];view=rec['views'][0]
                href=('../index.html' if view==base['home'] else view+'.html')+'#'+urlencode({'ref':target})
                links.append({'label':rec['label'],'reason':entry['reason'],'href':href})
        content=Environment(autoescape=True).from_string('''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>图位置已调整</title><body><h1>原图位置已调整</h1><p>请选择当前对应位置；拆分后的图保留多个入口。</p><ul>{% for link in links %}<li><a href="{{link.href}}">{{link.label}}</a> · {{link.reason}}</li>{% endfor %}</ul></body></html>''').render(links=links)
        rel='views/'+old+'.html';output(build,rel).write_text(content);pages.append(rel)
    return pages
