"""Declared SQLite schema fixture, separate from the in-memory demo application."""
from copy import deepcopy
from pathlib import Path
from demo import create
from lib import workspace as ws, analysis
from lib.common import read_yaml, write_yaml, digest, STRATEGY_BY_KIND
from lib.validation import validate_bundle

DDL = '''PRAGMA foreign_keys = ON;
CREATE TABLE customers (id INTEGER PRIMARY KEY NOT NULL, name TEXT NOT NULL);
CREATE TABLE orders (
 id INTEGER PRIMARY KEY NOT NULL,
 customer_id INTEGER NOT NULL,
 status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','paid')),
 note TEXT,
 FOREIGN KEY (customer_id) REFERENCES customers(id) ON DELETE RESTRICT ON UPDATE CASCADE
);
CREATE INDEX orders_customer ON orders(customer_id);
-- Escaping/scroll fixture: </code><script>window.bad=1</script>
-- ''' + 'long_source_line_'*35 + '\n\t-- preserved tab\n'


def table(fields, **extra):
    return {'kind':'table','storage':'table','completeness':'complete','gaps':[],
            'fields':fields,'indexes':[],'constraints':[], **extra}


def field(name, type_, **extra):
    return {'name':name,'type':type_,'nullable':False,'description':name+' 字段',**extra}


def create_data_demo(destination):
    repo=create(destination)
    (repo/'schema.sql').write_text(DDL)
    for mode in ws.MODES:
        author=ws.workspace(repo)/mode
        model=read_yaml(author/'model/architecture.yaml')
        model['evidence'].append({'id':'ev_schema','source':'repo','path':'schema.sql','line':1,'end_line':13,'sha256':digest(repo/'schema.sql')})
        model['requirements'].append({'id':'req_schema','text':'使用样例 DDL 中声明的订单与客户存储结构','source':'schema.sql','evidence_refs':['ev_schema']})
        details={
            'customers':table([field('id','INTEGER',primary_key=True),field('name','TEXT')]),
            'stored_orders':table([field('id','INTEGER',primary_key=True),field('customer_id','INTEGER',foreign_key=True),field('status','TEXT',key=True,default='pending'),field('note','TEXT',nullable=True,description='可选备注')],indexes=[{'name':'orders_customer','fields':['customer_id'],'unique':False}],constraints=[{'name':'status_values','definition':"CHECK (status IN ('pending','paid'))"}])}
        for ident,detail in details.items():
            model['entities'].append({'id':ident,'name':'orders' if ident=='stored_orders' else ident,'kind':'record','responsibility':'独立 SQLite schema 样例','evidence_status':'proposed' if mode=='to-be' else 'confirmed','evidence_refs':['ev_schema'],'requirement_refs':['req_schema'],'data_model':detail})
        relation={'id':'order_customer','from':'stored_orders','to':'customers','kind':'foreign-key','label':'下单客户','evidence_refs':['ev_schema'],'requirement_refs':['req_schema'],'data_model':{'kind':'relationship','relationship_type':'foreign-key','completeness':'complete','gaps':[],'from_fields':['customer_id'],'to_fields':['id'],'from_cardinality':'zero-or-many','to_cardinality':'one','foreign_key':'FOREIGN KEY (customer_id) REFERENCES customers(id) ON DELETE RESTRICT ON UPDATE CASCADE','on_delete':'RESTRICT','on_update':'CASCADE','rules':['每个订单必须有一个客户；客户可以没有订单']}}
        model['relations'].append(relation)
        write_yaml(author/'model/architecture.yaml',model)
        source=f'sources/{mode}/storage';folder=author/source;folder.mkdir(parents=True)
        (folder/'content.puml').write_text('@startuml\nD_stored_orders()\nD_customers()\nR_order_customer()\n@enduml\n')
        view=deepcopy(read_yaml(author/f'sources/{mode}/order_model/view.yaml'))
        for field_name in ('focus_entity', 'parent_entity'):
            view.pop(field_name, None)
        view.update(id='storage',kind='er',source=source+'/content.puml',layout_source=source+'/layout.yaml',description_name='订单与客户',description='独立持久化结构示例；点击表与关系查看完整详情',entity_refs=list(details),alias_map={k:k for k in details},relation_refs=['order_customer'],elements=[],evidence_refs=['ev_schema'],requirement_refs=['req_schema'],notation="IE / Crow’s Foot",visual_strategy=STRATEGY_BY_KIND['er'])
        write_yaml(folder/'view.yaml',view)
        write_yaml(folder/'layout.yaml',{'schema_version':'3.1','view_id':'storage','engine':'plantuml','strategy':'automatic','constraints':{'direction':'left-to-right'}})
        project=read_yaml(author/'project.yaml');project['views'].append(source+'/view.yaml');project['view_plan']['er']={'views':['storage'],'questions':['订单与客户如何关联？'],'rationale':'Persistent SQL storage','split_axes':[]};project['coverage']['er']={'status':'insufficient-evidence','reason':'Await render review'};write_yaml(author/'project.yaml',project)
        flow_source=f'sources/{mode}/payloads';flow_folder=author/flow_source;flow_folder.mkdir(parents=True)
        write_yaml(flow_folder/'content.yaml',{'schema_version':'1.0','kind':'data-flow','nodes':[{'id':'caller','entity':'caller','type':'external'},{'id':'orders','entity':'orders','type':'process'},{'id':'payment','entity':'payment','type':'process'}],'flows':[{'id':'request','from':'caller','to':'orders','data':'订单标识与金额'},{'id':'charge','from':'orders','to':'payment','data':'待扣款订单'},{'id':'result','from':'payment','to':'orders','data':'扣款结果'}]})
        flow_view={**view,'id':'payloads','kind':'data-flow','source':flow_source+'/content.yaml','layout_source':flow_source+'/layout.yaml','description_name':'订单数据传递','entity_refs':['caller','orders','payment'],'alias_map':{k:k for k in ['caller','orders','payment']},'relation_refs':[],'evidence_refs':['ev_submit'],'requirement_refs':['req_async'],'notation':'DFD','visual_strategy':STRATEGY_BY_KIND['data-flow'],'elements':[{'id':ident,'kind':'flow','label':label,'evidence_refs':['ev_submit'],'requirement_refs':['req_async']} for ident,label in [('request','订单标识与金额'),('charge','待扣款订单'),('result','扣款结果')]]}
        write_yaml(flow_folder/'view.yaml',flow_view)
        write_yaml(flow_folder/'layout.yaml',{'schema_version':'3.1','view_id':'payloads','engine':'graphviz','strategy':'automatic','constraints':{'direction':'left-to-right'}})
        project['views'].append(flow_source+'/view.yaml');project['view_plan']['data-flow']={'views':['payloads'],'questions':['传递哪些数据？'],'rationale':'Inspect data labels','split_axes':[]};project['coverage']['data-flow']={'status':'insufficient-evidence','reason':'Await render review'};write_yaml(author/'project.yaml',project)
        ledger=read_yaml(author/'coverage.yaml');ledger['areas'][0]['paths'].append('schema.sql')
        ledger['discovery'].append({'id':'sqlite','source':'repo','path':'schema.sql','kind':'store','persistence':'persistent','evidence_refs':['ev_schema'],'obligation_refs':['data']})
        obligation=next(o for o in ledger['obligations'] if o['id']=='data');obligation['diagram_needs'].append('er');obligation['view_refs'].append('storage');obligation['evidence_refs'].append('ev_schema');obligation['state_owners'].append('SQLite: customers/orders declared separately from in-memory Order')
        ledger['diagram_assessments']['er'].update(decision='required',rationale='Declared persistent SQLite tables',evidence_refs=['ev_schema'],obligation_refs=['data'],view_refs=['storage'])
        ledger['diagram_assessments']['data-flow'].update(decision='required',rationale='Explicit payload inspection',view_refs=['payloads'])
        for obligation in ledger['obligations']:
            obligation['view_refs'].append('payloads')
        write_yaml(author/'coverage.yaml',ledger)
        model,manifest,errors=validate_bundle(author)
        if errors:raise ValueError(errors)
        analysis.start(author,model);analysis.accept(author,model,manifest,'Inspected the fixture DDL including FK, required fields, index and deletion/update policies; no application persistence claimed')
        ws.snapshot(repo,mode)
    return repo
