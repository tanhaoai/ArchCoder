"""Persistent human references and diagram-local semantic addresses."""
from __future__ import annotations
import hashlib
import json
import re
from pathlib import Path
from .common import inside, read_yaml, write_json

PREFIXES = {'entity':'E', 'relation':'R', 'view':'V', 'message':'M', 'branch':'B',
            'state':'S', 'transition':'T', 'field':'F', 'activity':'A', 'flow':'D', 'note':'N'}


def sha(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def catalog(root, model, manifest):
    records = {}
    views = manifest['views']
    for table, kind in [('entities','entity'), ('relations','relation')]:
        for item in model.get(table, []):
            vid = [v['id'] for v in views if item['id'] in v.get(kind+'_refs', [])]
            key = kind+':'+item['id']
            semantic = {k:item[k] for k in ('name','kind','responsibility','technology','parent','instance_of','from','to','label','contract','data_model','code_relation') if k in item}
            if item.get('code_model'):
                from .source_facts import code_semantic
                semantic['code_model'] = code_semantic(root, item['code_model'])
            records[key] = {'key':key, 'id':item['id'], 'kind':kind,
                            'label':item.get('name', item.get('label', item['id'])),
                            'views':vid, 'semantic':semantic,'evidence_status':item.get('evidence_status'),
                            **{k:item.get(k,[]) for k in ('requirement_refs','evidence_refs','decision_refs','assumption_refs')}}
    for view in views:
        vid=view['id']; source='' if view['kind']=='langgraph' else inside(root,view['source']).read_text()
        records['view:'+vid]={'key':'view:'+vid,'id':vid,'kind':'view','label':view['title'],
                             'views':[vid],'semantic':{'kind':view['kind'],'scope':view['scope']},
                             'requirement_refs':view.get('requirement_refs',[]),'evidence_refs':view.get('evidence_refs',[])}
        if view.get('dependency_interfaces'):
            records['view:'+vid]['semantic']['dependency_interfaces'] = view['dependency_interfaces']
        for e in view.get('elements',[]):
            key='local:'+vid+':'+e['id']
            lines=[(i+1,line.strip()) for i,line in enumerate(source.splitlines()) if re.search(r'\$L_'+re.escape(e['id'])+r'\b',line)]
            if view['kind']=='langgraph':
                semantic=e['semantic'];line=None
            elif e['id'] in view.get('code_elements', {}):
                from .source_facts import load
                fact = next(f for f in load(root)['facts'] if f['id'] == view['code_elements'][e['id']])
                semantic = {'kind': e['kind'], 'label': e['label'], 'source_fact': {
                    'kind': fact['kind'], 'symbol': fact['symbol'], 'properties': fact['properties']}}
                line = None
            elif view['kind']=='data-flow':
                data=read_yaml(inside(root,view['source']))
                matches=[f for f in data['flows'] if f['id']==e['id']]
                semantic=matches[0] if matches else {}
                line=None
            else:
                semantic={'statement':'\n'.join(l for _,l in lines),'label':e['label'],'kind':e['kind']}
                line=lines[0][0] if lines else None
            records[key]={**e,'key':key,'views':[vid],'semantic':semantic,'source':view['source'],'line':line}
    return records


def assign(index_path, model, records):
    """Never recycle a number; tombstones remain in this append-only identity ledger."""
    path=Path(index_path)
    index=json.loads(path.read_text()) if path.exists() else {'schema_version':1,'entries':{}}
    entries=index['entries']
    for key, rec in records.items():
        # Shared entity/relation identity is project-wide; views and local items are mode-scoped.
        persistent=key if rec['kind'] in {'entity','relation'} else model['mode']+':'+key
        if persistent not in entries:
            prefix=PREFIXES[rec['kind']]
            scope=model['mode']+':'+rec['views'][0] if key.startswith('local:') else 'project'
            used=[v['number'] for v in entries.values() if v['prefix']==prefix and v['scope']==scope]
            entries[persistent]={'prefix':prefix,'scope':scope,'number':max(used,default=0)+1}
        entry=entries[persistent];rec['short']=f"{entry['prefix']}{entry['number']:02}"
    for key,rec in records.items():
        if key.startswith('local:'):rec['short']=records['view:'+rec['views'][0]]['short']+'/'+rec['short']
    write_json(path,index)
    return records


def validate_elements(root, model, manifest):
    errors=[]
    tables={k:{r['id'] for r in model.get(k,[])} for k in ['requirements','evidence','decisions','assumptions']}
    for view in manifest['views']:
        from .source_facts import check_code_view
        errors.extend(check_code_view(root, model, view))
        elements=view.get('elements',[]);ids=[e['id'] for e in elements]
        if len(ids)!=len(set(ids)):errors.append(view['id']+': duplicate local element IDs')
        try:source=inside(root,view['source']).read_text()
        except OSError:continue
        used=set(re.findall(r'\$L_([a-z][a-z0-9_]*)\b',source))
        if used-set(ids):errors.append(view['id']+': unknown local label IDs '+str(sorted(used-set(ids))))
        for e in elements:
            if view['kind']=='data-flow':
                data=read_yaml(inside(root,view['source']))
                matches=[f for f in data['flows'] if f['id']==e['id']]
                if len(matches)!=1 or matches[0]['data']!=e['label']:
                    errors.append(view['id']+': local flow must match its typed source ID/data: '+e['id'])
            elif e['id'] in view.get('code_elements', {}):
                if re.search(r'\$L_'+re.escape(e['id'])+r'\b', source):
                    errors.append(view['id']+': mapped code element is generated; remove authored $L_'+e['id'])
            elif len(re.findall(r'\$L_'+re.escape(e['id'])+r'\b',source))!=1:
                errors.append(view['id']+': use $L_'+e['id']+' exactly once in its native statement')
            for field,table in [('requirement_refs','requirements'),('evidence_refs','evidence'),('decision_refs','decisions'),('assumption_refs','assumptions')]:
                if set(e.get(field,[]))-tables[table]:errors.append(view['id']+': unknown '+field+' on '+e['id'])
            if model['mode']=='as-is' and not e.get('evidence_refs'):
                errors.append(view['id']+': current local element needs evidence: '+e['id'])
            if model['mode']=='to-be' and not any(e.get(k) for k in ('requirement_refs','decision_refs','assumption_refs')):
                errors.append(view['id']+': target local element needs design basis: '+e['id'])
        for field in ('label',):
            if any('\n' in e[field] or '[[' in e[field] or ']]' in e[field] for e in elements):
                errors.append(view['id']+': local labels must be single-line plain text')
    return errors
