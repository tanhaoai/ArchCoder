#!/usr/bin/env python3
"""Create a small, inspectable order-processing project for both ArchCoder modes."""
from pathlib import Path
import argparse
import sys
from lib import workspace as ws
from lib.common import KINDS, STRATEGY_BY_KIND, digest, write_yaml
from lib.authoring import presentation_lock

CODE='''"""Deliberately synchronous sample implementation for architecture comparison."""
from dataclasses import dataclass

@dataclass
class Order:
    id: str
    total: int

def charge(order):
    return {"order_id": order.id, "charged": order.total}

def submit(order):
    # Direct synchronous call; no persistent idempotency record in this sample.
    result = charge(order)
    if result is None:
        raise RuntimeError("payment unavailable")
    print("audit", order.id)
    return result
'''


def create(destination):
    repo=Path(destination).resolve()
    if repo.exists() and any(repo.iterdir()):raise ValueError('Demo destination must be empty')
    repo.mkdir(parents=True,exist_ok=True);(repo/'orders.py').write_text(CODE)
    (repo/'requirements.md').write_text('REQ-001: 提交订单后异步处理扣款。\nREQ-002: 相同订单不得重复扣款。\nREQ-003: 金额使用整数最小货币单位。\n')
    for mode in ws.MODES:
        author=Path(ws.init(repo,'订单示例',mode)['author']);target=mode=='to-be'
        evidence=[{'id':'ev_submit','source':'repo','path':'orders.py','line':12,'symbol':'submit','sha256':digest(repo/'orders.py')},
                  {'id':'ev_order','source':'repo','path':'orders.py','line':4,'symbol':'Order','sha256':digest(repo/'orders.py')},
                  {'id':'ev_requirements','source':'repo','path':'requirements.md','line':1,'sha256':digest(repo/'requirements.md')}]
        requirements=[{'id':'req_async','text':'提交订单后异步处理扣款','source':'requirements.md:1','acceptance':[{'id':'ac_async','text':'提交路径发布事件，扣款由异步消费者执行','verification':'static'}]},
                      {'id':'req_unique','text':'相同订单不得重复扣款','source':'requirements.md:2','acceptance':[{'id':'ac_unique','text':'并发重复请求只产生一次扣款','verification':'test'}]},
                      {'id':'req_money','text':'金额使用整数最小货币单位','source':'requirements.md:3','acceptance':[{'id':'ac_money','text':'订单金额为整数','verification':'static'}]}]
        for requirement in requirements:requirement['evidence_refs']=['ev_requirements']
        entities=[]
        for eid,name,kind,desc in [('caller','用户','external','提交订单'),('system','订单系统','system','处理订单与扣款'),('orders','订单应用','container','接收订单与返回受理结果'),('payment','扣款处理','component','执行扣款'),('submission','orders.py','component','订单提交编排与扣款边界'),('order','Order','record','保存订单标识与金额')]:
            e={'id':eid,'name':name,'kind':kind,'responsibility':desc,'evidence_status':'proposed' if target else 'confirmed','evidence_refs':['ev_order' if eid=='order' else 'ev_submit'],'requirement_refs':['req_money' if eid=='order' else 'req_async']}
            if eid=='orders':e['parent']='system'
            if eid=='order':e['parent']='submission'
            if eid in {'payment','submission'}:e['parent']='orders'
            entities.append(e)
        model={'schema_version':'1.0','project':'订单示例','short_name':'订单','mode':mode,'scope':'小型可检查示例；目标设计与同步示例代码对照，不代表生产运行验证。','sources':[{'id':'repo','kind':'files','root':'../../..'}],'entities':entities,
               'relations':[{'id':'use_system','from':'caller','to':'system','kind':'uses','label':'提交订单','evidence_refs':['ev_submit'],'requirement_refs':['req_async']},{'id':'submit','from':'caller','to':'orders','kind':'calls','label':'提交订单','evidence_refs':['ev_submit'],'requirement_refs':['req_async']}],
               'evidence':evidence,'requirements':requirements,'decisions':[{'id':'dec_async','text':'采用异步事件处理扣款'}] if target else [],'assumptions':[],'limitations':['并发幂等需要测试证据；本示例未运行应用代码。']}
        write_yaml(author/'model/architecture.yaml',model)
        coverage={k:{'status':'not-applicable','reason':'Outside this example scope'} for k in KINDS}
        plans={k:{'views':[],'questions':[],'rationale':'Outside example scope','split_axes':[]} for k in KINDS}
        refs=[]
        sequence_header='actor "$N_caller" as caller\nparticipant "$N_orders" as orders\nparticipant "$N_payment" as payment\ncaller -> orders : submit(order)\n'
        sequence_body=('alt $L_failure\n orders --> caller : 复用已受理结果\nelse 首次请求\n orders ->> payment : $L_send\n orders --> caller : 已受理\nend\n' if target else
                       'orders -> payment : $L_send\npayment --> orders : result\nalt $L_failure\n orders --> caller : 抛出错误\nelse 结果可用\n orders -> orders : $L_audit\n orders --> caller : result\nend\n')
        definitions=[('overview','context','系统边界',{'caller':'caller','system':'system'},[],['use_system'],[],
                      'Person_Ext(caller, $N_caller, "提交订单")\nSystem(system, $N_system, $D_system)\nR_use_system()\n'),
                     ('containers','container','订单应用边界',{'caller':'caller','orders':'orders','system':'system'},[],['submit'],[],
                      'Person_Ext(caller, $N_caller, "提交订单")\nSystem_Boundary(system, $N_system) {\n Container(orders, $N_orders, "Python", $D_orders)\n}\nR_submit()\n'),
                     ('components','component','提交与扣款职责',{'orders':'orders','submission':'submission','payment':'payment'},[],[],[],
                      'Container_Boundary(orders, $N_orders) {\n Component(submission, $N_submission, "Python module", $D_submission)\n Component(payment, $N_payment, "Python function", $D_payment)\n}\nRel(submission, payment, "'+('发布扣款事件' if target else '同步调用 charge(order)')+'")\n'),
                     ('checkout','sequence','提交与扣款',{'caller':'caller','orders':'orders','payment':'payment'},[],[],
                      [{'id':'send','kind':'message','label':'发布扣款事件' if target else '同步调用 charge(order)','requirement_refs':['req_async'],'evidence_refs':['ev_submit']},
                       {'id':'failure','kind':'branch','label':'已受理的重复请求' if target else '扣款结果为空','requirement_refs':['req_unique'],'evidence_refs':['ev_submit']},
                       *([] if target else [{'id':'audit','kind':'message','label':'打印审计信息','evidence_refs':['ev_submit']}])],
                      sequence_header+sequence_body),
                     ('order_model','class','订单数据与核心逻辑',{'order':'order','submission':'submission'},[],[],
                      [{'id':'total','kind':'field','label':'total : int','requirement_refs':['req_money'],'evidence_refs':['ev_order']}],
                      'class "$N_order" as order {\n + id : str\n + $L_total\n}\nclass "$N_submission" as submission <<module>> {\n + submit(order)\n + '+('consume_charge(order)' if target else 'charge(order)')+'\n}\nsubmission ..> order : 使用订单与金额\n')]
        for vid,kind,name,aliases,locals_,relations,elements,source in definitions:
            folder=f'sources/{mode}/{vid}';path=author/folder;path.mkdir(parents=True,exist_ok=True)
            (path/'content.puml').write_text('@startuml\n'+source+'@enduml\n')
            view={'id':vid,'kind':kind,'mode':mode,'scope':'orders','source':folder+'/content.puml','layout_source':folder+'/layout.yaml','description_name':name,
                  'description':'点击元素或编号提出修改；开启差异查看目标与实现。','theme':'editorial-light','entity_refs':list(dict.fromkeys(aliases.values())),
                  'relation_refs':relations,'evidence_refs':['ev_submit','ev_order'],'requirement_refs':['req_async','req_unique','req_money'],'alias_map':aliases,'local_aliases':locals_,
                  'notation':{'context':'C4 Context','container':'C4 Container','component':'C4 Component'}.get(kind,'UML'),'constructs':[],'visual_strategy':STRATEGY_BY_KIND[kind],'elements':elements}
            if vid!='overview':view['parent_view']='containers' if vid in {'components','checkout'} else 'components' if vid=='order_model' else 'overview'
            if vid=='containers':view['parent_entity']='system'
            if vid=='components':view['parent_entity']='orders'
            if vid=='order_model':view['parent_entity']='submission'
            if 'parent_entity' in view:view.pop('description_name')
            write_yaml(path/'view.yaml',view)
            write_yaml(path/'layout.yaml',{'schema_version':'3.1','view_id':vid,'engine':'plantuml','strategy':'automatic','constraints':{'direction':'left-to-right'} if kind in {'context','class'} else {}})
            refs.append(folder+'/view.yaml');coverage[kind]={'status':'insufficient-evidence','reason':'Await rendering and review'};plans[kind]={'views':[vid],'questions':[name],'rationale':'Explains '+name,'split_axes':[]}
        write_yaml(author/'project.yaml',{'schema_version':'3.1','decomposition_scope':{'partial':'Comparison example for order submission'},'coverage':coverage,'view_plan':plans,'views':refs,'home':'overview','entry_entity':'system'})
        for name,text in [('README.md','# 订单示例\n'),('assumptions.md','无隐含部署假设。\n'),('evidence.md','# 依据\n\n## ev_submit\norders.py:12 submit\n\n## ev_order\norders.py:4 Order\n'),('requirements-map.md','req_async → checkout/send；req_unique → checkout/failure；req_money → order_model/total。\n'),('decisions.md','目标采用异步事件；现状以源码为准。\n')]:
            (author/name).write_text(text)
        write_yaml(author/'presentation.lock.yaml',presentation_lock())
    from lib import analysis
    from lib.validation import validate_bundle
    for mode in ws.MODES:
        author=ws.workspace(repo)/mode
        model,manifest,errors=validate_bundle(author)
        if errors:raise ValueError('\n'.join(errors))
        write_yaml(author/'coverage.yaml',{'schema_version':2,'claim':'complete','scope':'Static order example: orders.py and requirements.md; no runtime correctness claim',
            'areas':[{'id':'sample','source':'repo','paths':['orders.py','requirements.md'],'obligation_refs':['checkout','data']},
                     {'id':'tooling','source':'repo','paths':['.gitignore'],'obligation_refs':[],'reason':'Generated ignore configuration'}],
            'discovery':[{'id':'submit','source':'repo','path':'orders.py','kind':'entrypoint','obligation_refs':['checkout']},
                         {'id':'order','source':'repo','path':'orders.py','kind':'contract','obligation_refs':['data']}],
            'obligations':[{'id':ident,'capability':cap,'owner':'orders','core':True,'entrypoints':[entry],
                'outcomes':[outcome],'state_owners':['Order: process-local object; no persistent store'],
                'contracts':['submit(Order), charge(Order), Order.total: int'],
                'failure_paths':['Empty payment result raises RuntimeError; target additionally handles duplicate orders'],
                'evidence_refs':[ev],'view_refs':views,'code_detail':'Order fields explained in class view; control flow in checkout',
                'diagram_needs':['class','sequence'] if ident=='checkout' else ['class'],'status':'covered','gaps':[]} for ident,cap,entry,outcome,ev,views in [
                    ('checkout','Order submission and charge','submit','Result or payment error','ev_submit',['overview','containers','components','checkout','order_model']),
                    ('data','Order data contract','Order','Integer amount declaration','ev_order',['order_model'])]]})
        from lib.common import read_yaml
        ledger=read_yaml(author/'coverage.yaml')
        from lib.diagram_policy import initial_assessments
        ledger['diagram_assessments']=initial_assessments()
        omit={
            'landscape': ('not-applicable','One order-processing system; external caller is already in the context view.'),
            'dynamic': ('covered-by-other','Checkout sequence already explains the same submission/charge collaboration.'),
            'activity': ('covered-by-other','The single outcome/duplicate branch is readable directly in the checkout sequence.'),
            'state': ('not-applicable','This sample has no explicit order lifecycle or state-transition contract.'),
            'er': ('not-applicable','Only an in-memory Order value object is declared; there are no persistent entity relationships.'),
            'data-flow': ('covered-by-other','Order and charge-result payloads are shown along the checkout interactions; no additional transformations.'),
            'deployment': ('not-applicable','The declared example has no environment or deployment topology to model.')}
        for kind,row in ledger['diagram_assessments'].items():
            own=[v['id'] for v in manifest['views'] if v['kind']==kind]
            row.update(evidence_refs=['ev_requirements' if mode=='to-be' else 'ev_submit'],obligation_refs=['checkout','data'])
            if own:row.update(decision='required',rationale='Explain '+row['question']+' within the declared order sample.',view_refs=own)
            else:
                decision,reason=omit[kind];row.update(decision=decision,rationale=reason,view_refs=['checkout'] if decision=='covered-by-other' else [])
        ledger['code_review']={'security_status':'identified',
            'rationale':'Repeated charging affects payment integrity; inspect submission and amount handling. This is a code-focus decision, not a vulnerability verdict.',
            'evidence_refs':['ev_submit','ev_requirements'],'security_obligation_refs':['checkout'],
            'targets':[{'ref':ref,'symbol':symbol,'role':role,'rationale':reason,'evidence_refs':[evidence],
                        'view_refs':['order_model'],'obligation_refs':[obligation]}
                       for ref,symbol,role,reason,evidence,obligation in [
                           ('entity:submission','orders.py:submit','core-logic','Coordinates submission, payment and error handling.','ev_submit','checkout'),
                           ('entity:order','Order','core-logic','Defines the order identifier and integer amount contract.','ev_order','data'),
                           ('entity:submission','orders.py:submit','security-risk','Handles repeated requests at the payment integrity boundary.','ev_submit','checkout')]]}
        write_yaml(author/'coverage.yaml',ledger)
        analysis.start(author,model);analysis.accept(author,model,manifest,'Inspected the complete synthetic sample and target requirements; analysis coverage is distinct from implementation acceptance')
    t=ws.snapshot(repo,'to-be');a=ws.snapshot(repo,'as-is')
    reviews=[{'id':'async_delivery','target_revision':t['revision'],'actual_revision':a['revision'],'target':['local:checkout:send'],'actual':['local:checkout:send'],'status':'deviation','summary':'目标要求异步事件，当前为同步函数调用','rationale':'orders.py submit 直接调用 charge，未经过事件发布或消费者。','evidence_refs':['ev_submit'],'requirement_refs':['req_async'],'criterion_refs':['req_async/ac_async'],'disposition':'change-code','tasks':['定义扣款事件与消费端接口','替换提交路径的同步扣款调用并补充失败处理']},
             {'id':'money_type','target_revision':t['revision'],'actual_revision':a['revision'],'target':['local:order_model:total'],'actual':['local:order_model:total'],'status':'conforms','summary':'订单金额声明为整数','rationale':'Order.total 的类型声明为 int；仅核对静态声明，不声称运行时类型强制。','evidence_refs':['ev_order'],'requirement_refs':['req_money'],'criterion_refs':['req_money/ac_money']}]
    write_yaml(ws.workspace(repo)/'comparisons.yaml',{'schema_version':1,'reviews':reviews})
    return repo

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('destination');args=p.parse_args()
    try:print(create(args.destination))
    except (ValueError,OSError) as e:print(e,file=sys.stderr);sys.exit(1)
