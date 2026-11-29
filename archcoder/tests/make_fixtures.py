"""Create portable normal/complex fixtures for both authoring workflows."""
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from lib.common import KINDS, SKILL, STRATEGY_BY_KIND, digest, output, write_yaml


def make(base,complex=False):
    root=Path(base);mode='to-be' if complex else 'as-is'
    material=output(root,'materials/design.txt')
    material.write_text('''Fixture declaration: Search Service
The API invokes a search worker. Workspaces are user-owned files.
The worker searches a rebuildable index and returns results.
Jobs have success, failure and cancellation paths. Request timeout is not proof
of external work cancellation. Per-process memory is not shared among workers.
SQLite Job(id PRIMARY KEY NOT NULL), Event(id PRIMARY KEY NOT NULL,
job_id REFERENCES Job(id) NOT NULL) are the persistent audit records.
Authentication is checked at the API. Filesystem authorization is separate.
R1: Search requests must preserve user-owned source data.
R2: Record audit events; model cancellation and recovery explicitly.
R3: Distinguish logical workers, instances and tenant access control.
''')
    ev={'id':'ev_spec','source':'source_main','path':'materials/design.txt','line':1,'symbol':'Fixture declaration','sha256':digest(material)}
    model={'schema_version':'1.0','project':'Fixture Complex' if complex else 'Fixture Normal','mode':mode,'scope':'Synthetic declared system; no production runtime claims','sources':[{'id':'source_main','kind':'requirements' if complex else 'files','root':str(root.resolve())}],'entities':[],'relations':[],'evidence':[ev], 'requirements':[{'id':'req_search','text':'Preserve source files and return ranked search results','source':'materials/design.txt:R1'},{'id':'req_runtime','text':'Audit, cancel/recover, instance and trust boundaries','source':'materials/design.txt:R2-R3'}] if complex else [],'assumptions':[{'id':'assume_local','text':'Use one local host until deployment scale is specified'}] if complex else [],'decisions':[{'id':'decision_sqlite','text':'Use local SQLite audit records with explicit foreign key enforcement'}] if complex else [],'limitations':['Synthetic validation fixture; not an extracted production system.']}
    definitions=[('caller','Search client','external'),('api','Search API','container'),('worker','Search worker','component'),('store','Derived index','store'),('job','Job','record'),('event','Event','record'),('process','Worker process','instance'),('system','Search Service','system')]
    for eid,name,kind in definitions:
        e={'id':eid,'name':name,'kind':kind,'responsibility':'Fixture '+name,'technology':'Python / SQLite' if eid in {'job','event'} else 'Python','evidence_status':'proposed' if complex else 'confirmed','evidence_refs':['ev_spec']}
        if complex:e.update(requirement_refs=['req_search','req_runtime'],decision_refs=['decision_sqlite'])
        if eid=='process':e['instance_of']='worker'
        if eid in {'api','store'}:e['parent']='system'
        if eid=='worker':e['parent']='api'
        model['entities'].append(e)
    if complex:
        model['entities'].append({'id':'process_b','name':'Worker process B','kind':'instance','responsibility':'Separate runtime instance of the same logical worker','technology':'Python','evidence_status':'proposed','evidence_refs':['ev_spec'],'requirement_refs':['req_runtime'],'instance_of':'worker'})
    relation={'id':'api_worker','kind':'delegates_to','from':'api','to':'worker','label':'search request','evidence_refs':['ev_spec']}
    if complex:relation['requirement_refs']=['req_search']
    model['relations'].append(relation)
    native={
    'component':('''left to right direction
component "$N_api" as api
component "$N_worker" as worker
interface "Search contract" as contract
api - contract
R_api_worker()
''',{'api':'api','worker':'worker'},['contract'],['api_worker']),
    'sequence':('''actor "$N_caller" as caller
participant "$N_api" as api
participant "$N_worker" as worker
caller -> api : search(query)
api -> worker : search(query)
alt result available
 worker --> api : ranked results
else failure
 worker --> api : error
end
api --> caller : response
''',{'caller':'caller','api':'api','worker':'worker'},[],[]),
    'state':('''caption $N_job
state "Pending" as pending
state "Running" as running
state "Done" as done
state "Failed" as failed
[*] --> pending
pending --> running : execute [enabled]
running --> done : success / persist event
running --> failed : error / persist event
done --> [*]
failed --> [*]
''',{'job':'job'},['pending','running','done','failed'],[]),
    'container':('''LAYOUT_LEFT_RIGHT()
System_Ext(caller, $N_caller, "Search input")
System_Boundary(system, $N_system) {
 Container(api, $N_api, $T_api, $D_api)
 ContainerDb(store, $N_store, "Local files", "Rebuildable search index")
}
Rel(caller, api, "Search API")
Rel(api, store, "Read index")
''',{'caller':'caller','system':'system','api':'api','store':'store'},[],[]),
    'deployment':('''node "Local host" as host {
 node "$N_process" as process {
  artifact "$N_worker" as worker
 }
 database "$N_store" as store
}
worker --> store : local index reads
''',{'process':'process','worker':'worker','store':'store'},['host'],[]),
    'er':('''entity "$N_job" as job {
 * id : TEXT <<PK>>
 --
 status : TEXT
}
entity "$N_event" as event {
 * id : TEXT <<PK>>
 --
 * job_id : TEXT <<FK>>
 payload : TEXT [optional]
}
job ||--o{ event : records
''',{'job':'job','event':'event'},[],[]),
    'activity':('''start
partition "$N_worker" {
 :Validate query;
 if (valid?) then (yes)
  :Read index;
  :Rank results;
 else (no)
  :Return error;
  stop
 endif
 :Return results;
}
stop
''',{'worker':'worker'},[],[]),
    'class':('''interface "SearchProtocol" as protocol {
 + search(query)
}
class "$N_worker" as worker {
 + search(query)
}
class "$N_job" as job {
 + id : str
 + status : str
}
class "$N_event" as event {
 + job_id : str
}
protocol <|.. worker
job "1" *-- "0..*" event
worker --> job : executes
''',{'worker':'worker','job':'job','event':'event'},['protocol'],[])}
    native['context']=('LAYOUT_LEFT_RIGHT()\nSystem_Ext(caller, $N_caller, "Caller")\nSystem(system, $N_system, "Search system")\nRel(caller, system, "Search")',{'caller':'caller','system':'system'},[],[])
    if complex:
        a,m,l,r=native['sequence'];a=a.replace('alt result available','loop bounded retries\npar index A\n worker -> worker : recall A\nelse index B\n worker -> worker : recall B\nend\nopt cancel requested\n api ->> worker : cancellation signal\nend\nend\nalt result available');native['sequence']=(a,m,l,r)
        a,m,l,r=native['state'];a=a.replace('[*] --> pending','state "Active execution" as active {\n state "Waiting" as waiting\n state "Recovering" as recovering\n [*] --> waiting\n waiting --> recovering : resume / restore\n}\nstate "Cancelled" as cancelled\n[*] --> pending').replace('running --> failed','running --> cancelled : cancel / persist cancellation\nfailed --> active : retry [budget remains]\ncancelled --> [*]\nrunning --> failed');native['state']=(a,m,l+['active','waiting','recovering','cancelled'],r)
        a,m,l,r=native['activity'];a=a.replace(':Read index;', 'fork\n :Read index A;\nfork again\n :Read index B;\nend fork\nrepeat\n :Refresh partial result;\nrepeat while (more pages?)');native['activity']=(a,m,l,r)
        a,m,l,r=native['deployment'];a+='\nnode "Worker host B" as host_b {\n node "$N_process_b" as process_b {\n  artifact "Worker code" as code_b\n }\n}\nnote bottom of process\nPer-process Future / memory\nNot shared with process_b\nend note\n';m={**m,'process_b':'process_b'};native['deployment']=(a,m,l+['host_b','code_b'],r)
    manifest={'schema_version':'1.0','decomposition_scope':{'partial':'Synthetic rendering and notation slices'},'home':'context_fixture','entry_entity':'system','coverage':{k:{'status':'failed','reason':'Not rendered/reviewed'} for k in KINDS},'views':[]}
    def add(kind,source,mapping,locals=(),relations=()):
        vid=kind.replace('-','_')+'_fixture';typed=kind in {'data-flow','security'}
        path=f'sources/{vid}.view.yaml' if typed else f'sources/{vid}.puml'
        if typed:write_yaml(output(root,path),source)
        else:
            if kind=='component':source=source.replace('"$N_api" as api','"$N_api" as api <<orchestrator>>')
            if kind=='container':source='\n'.join(line.rsplit(')',1)[0]+', $tags="storage")' if line.strip().startswith('ContainerDb(') else line for line in source.splitlines())
            output(root,path).write_text('@startuml\n'+source+'\n@enduml\n')
        manifest['views'].append({'id':vid,'kind':kind,'title':f'Fixture · {kind}'+(' complex' if complex else ' normal'),'mode':mode,'scope':model['scope'],'source':path,'theme':'editorial-light','entity_refs':list(dict.fromkeys(mapping.values())),'relation_refs':list(relations),'evidence_refs':['ev_spec'],'requirement_refs':['req_search','req_runtime'] if complex else [],'alias_map':mapping,'local_aliases':list(locals),'notation':'C4-PlantUML' if kind=='container' else ('IE / Crow\'s Foot' if kind=='er' else kind),'constructs':['complex' if complex else 'normal'],'description':'Portable semantic and rendering fixture.','visual_strategy':STRATEGY_BY_KIND[kind],'status':'failed'})
    for kind in KINDS:
        if kind in native:add(kind,*native[kind])
        elif kind=='data-flow':
            add(kind,{'schema_version':'1.0','kind':kind,'level':0,'nodes':[{'id':'caller','entity':'caller','type':'external'},{'id':'worker','entity':'worker','type':'process'},{'id':'store','entity':'store','type':'store'}],'flows':[{'id':'query','from':'caller','to':'worker','data':'query'},{'id':'lookup','from':'worker','to':'store','data':'index lookup'},{'id':'candidates','from':'store','to':'worker','data':'candidates'},{'id':'result','from':'worker','to':'caller','data':'ranked results'}],'layout':{'rankdir':'LR'}},{'caller':'caller','worker':'worker','store':'store'})
    owners = {'container':('context_fixture','system'), 'component':('container_fixture','api'),
              'class':('component_fixture','worker')}
    for view in manifest['views']:
        if view['kind'] in owners:
            view['parent_view'], view['parent_entity'] = owners[view['kind']]
    manifest['view_plan']={k:{'views':[v['id'] for v in manifest['views'] if v['kind']==k],'questions':[f'How does this bounded synthetic {k} scenario work?'] if any(v['kind']==k for v in manifest['views']) else [],'rationale':'One bounded synthetic question; extra views would duplicate this fixture. Real repositories must decide independently.','split_axes':[]} for k in KINDS}
    write_yaml(output(root,'model/architecture.yaml'),model);write_yaml(output(root,'views/manifest.yaml'),manifest)
    output(root,'styles/tokens.yaml').write_text((SKILL/'assets/themes/editorial-light.yaml').read_text())
    output(root,'README.md').write_text('# Portable fixture\n\n'+model['scope']+'\n')
    if complex:
        output(root,'requirements-map.md').write_text('# Requirements mapping\n\nreq_search → api, worker, store; component, sequence, data-flow.\nreq_runtime → job, event, process; state, activity, ER, deployment, security, class.\n')
        output(root,'decisions.md').write_text('# Decisions\n\ndecision_sqlite: local SQLite audit; enable foreign-key enforcement.\n')
    output(root,'assumptions.md').write_text('# Assumptions\n\n'+('assume_local: one local host; production scale unknown.\n' if complex else 'Declared synthetic current system only.\n'))
    output(root,'evidence.md').write_text('# Evidence\n\nmaterials/design.txt:1 — fixture declaration, SHA256 '+ev['sha256']+'\n')
    return root


if __name__=='__main__':
    for complexity in (False,True):
        print(make(SKILL/'tests/fixtures'/('to-be-complex' if complexity else 'as-is-normal'),complexity))
