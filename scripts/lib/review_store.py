"""Separate correspondence identity from findings and track each finding's dependencies."""
from __future__ import annotations
import re
from .common import read_yaml, write_yaml
from .references import sha


def mapping_id(target, actual):
    return 'map_'+sha([sorted(target),sorted(actual)])[:16]


def read(path):
    data=read_yaml(path)
    if not isinstance(data,dict) or data.get('schema_version') not in (1,2) or not isinstance(data.get('reviews'),list):
        raise ValueError('Invalid comparisons.yaml')
    if data['schema_version']==1:return data['reviews']
    maps={m['id']:m for m in data.get('mappings',[])}
    result=[]
    for r in data['reviews']:
        if r.get('mapping_id') not in maps:raise ValueError('Unknown correspondence: '+str(r.get('mapping_id')))
        m=maps[r['mapping_id']]
        result.append({**r,'target':m['target'],'actual':m['actual']})
    return result


def write(path,reviews):
    maps={};findings=[]
    for r in reviews:
        ident=mapping_id(r['target'],r['actual'])
        maps[ident]={'id':ident,'target':r['target'],'actual':r['actual']}
        findings.append({k:v for k,v in {**r,'mapping_id':ident}.items() if k not in ('target','actual')})
    write_yaml(path,{'schema_version':2,'mappings':list(maps.values()),'reviews':findings})


def check_overlap(existing,item):
    for r in existing:
        if (r['target_revision'],r['actual_revision'])!=(item['target_revision'],item['actual_revision']):continue
        overlap=set(r['target'])&set(item['target']) or set(r['actual'])&set(item['actual'])
        if not overlap:continue
        same=set(r['target'])==set(item['target']) and set(r['actual'])==set(item['actual'])
        if not same:raise ValueError('Review overlaps another mapping; update that mapping instead')
        facet=lambda x:(x.get('attribute',''),tuple(sorted(x.get('criterion_refs',[]))))
        if facet(r)==facet(item):raise ValueError('Finding overlaps the same mapping and property/criteria; update that review instead')


def dependencies(review,base):
    mode=base['mode'];keys=set(review['target' if mode=='to-be' else 'actual'])
    keys.update(review.get('dependency_refs',{}).get(mode,[]))
    # Follow ownership, relation endpoints and aliases actually used in a local statement.
    queue=list(keys)
    while queue:
        key=queue.pop();rec=base['records'].get(key)
        if rec is None:continue
        sem=rec.get('semantic',{});added=set()
        for field in ('parent','instance_of','from','to'):
            if sem.get(field):added.add('entity:'+sem[field])
        if key.startswith('local:'):
            view=base['views'].get(rec['views'][0],{})
            words=set(re.findall(r'\b[a-zA-Z_]\w*\b',sem.get('statement','')))
            added.update('entity:'+eid for alias,eid in view.get('alias_map',{}).items() if alias in words)
        for k in added-keys:keys.add(k);queue.append(k)
    reqids=set(review.get('requirement_refs',[]))|{x.split('/')[0] for x in review.get('criterion_refs',[])}
    evidence=set(review.get('evidence_refs',[])+review.get('verification_refs',[])) if mode=='as-is' else set()
    records={}
    for key in sorted(keys):
        r=base['records'].get(key)
        if r is None:records[key]=None;continue
        records[key]={k:r.get(k) for k in ('semantic','requirement_refs','evidence_refs','decision_refs','assumption_refs','evidence_status')}
        reqids.update(r.get('requirement_refs',[]));evidence.update(r.get('evidence_refs',[]))
    reqs={r['id']:r for r in base['requirements'] if r['id'] in reqids}
    for req in reqs.values():evidence.update(req.get('evidence_refs',[]))
    decisions={d['id']:d for d in base.get('decisions',[]) if any(d['id'] in ((r or {}).get('decision_refs') or []) for r in records.values())}
    assumptions={d['id']:d for d in base.get('assumptions',[]) if any(d['id'] in ((r or {}).get('assumption_refs') or []) for r in records.values())}
    return {'records':records,'requirements':reqs,'decisions':decisions,'assumptions':assumptions,'evidence':{e:base['evidence'].get(e) for e in sorted(evidence)}}


def advance(reviews,previous,current):
    field='target_revision' if current['mode']=='to-be' else 'actual_revision'
    result=[]
    for r in reviews:
        if r[field]!=previous['revision']:result.append(r);continue
        before,after=dependencies(r,previous),dependencies(r,current)
        updated={**r,field:current['revision']}
        if before!=after:
            changed=[kind+':'+key for kind in before for key in sorted(set(before[kind])|set(after[kind])) if before[kind].get(key)!=after[kind].get(key)]
            updated.update(status='unknown',previous_status=r.get('previous_status',r['status']),needs_review=True,
                           invalidation_reasons=sorted(set(r.get('invalidation_reasons',[])+[current['mode']+' '+x for x in changed])))
        result.append(updated)
    return result
