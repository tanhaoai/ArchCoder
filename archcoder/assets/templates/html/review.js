/* ArchCoder references, feedback and inline comparison. No fetch or remote service. */
(()=>{'use strict';
const data=JSON.parse(document.getElementById('architecture-data').textContent),wf=data.workflow;
if(!wf)return;
const base=wf.current,current=document.body.dataset.view,prefix=document.body.dataset.prefix,$=id=>document.getElementById(id);
const labels={conforms:'符合',partial:'部分符合',deviation:'存在偏差',missing:'未实现',unknown:'待确认',extra:'额外实现'};
let selected=null,occurrence=null,activeDifference=null;
const pairedFrame=new URLSearchParams(location.search).get('paired')==='1'&&window.parent!==window;
let frameKeys=[],frameMarkers=[];
const decisionStorageKey='archcoder.dismissals.v1:'+new URL(prefix+'../',location.href).href+':'+base.project;
let decisions=[];
try{const saved=JSON.parse(localStorage.getItem(decisionStorageKey)||'[]');if(Array.isArray(saved))decisions=saved.filter(x=>typeof x?.signature==='string'&&typeof x?.label==='string');}catch{}
function el(tag,text,parent,cls){const n=document.createElement(tag);if(text!==undefined)n.textContent=text;if(cls)n.className=cls;if(parent)parent.append(n);return n;}
function button(text,parent,action){const b=el('button',text,parent);b.type='button';b.onclick=action;return b;}
function link(text,url,parent){const a=el('a',text,parent);a.href=url;return a;}
const modeName=m=>m==='to-be'?'目标设计':'当前实现';
document.body.classList.add('ac-reader');document.body.classList.toggle('ac-paired-frame',pairedFrame);
const main=document.querySelector('main'),canvas=document.querySelector('.diagram');
const toolbar=el('div',undefined,null,'ac-toolbar');canvas.before(toolbar);
const modeGroup=el('div',undefined,toolbar,'ac-modes');modeGroup.setAttribute('aria-label','架构模式');
for(const mode of ['to-be','as-is']){
 const item=button(modeName(mode)+' · '+(mode==='to-be'?'To-Be':'As-Is'),modeGroup,()=>{if(mode===base.mode)return;const b=other();if(b)location.href=pageURL(b,b.views[current]?current:b.home,'view:'+(b.views[current]?current:b.home));});
 item.setAttribute('aria-pressed',String(mode===base.mode));item.disabled=mode!==base.mode&&!wf.opposite_versions.length;
 if(item.disabled)item.title='此项目尚未生成'+modeName(mode);
}
const compareLabel=el('label',undefined,toolbar,'ac-compare-switch'),compareToggle=el('input',undefined,compareLabel);compareToggle.type='checkbox';compareToggle.id='ac-compare';compareLabel.append(' 对比目标与实现');
const options=el('details',undefined,toolbar,'ac-options');el('summary','图表选项',options);const optionBody=el('div',undefined,options,'ac-options-body');
const originalTools=document.querySelector('.toolbar');if(originalTools)optionBody.append(originalTools);
button('导出当前图 SVG',optionBody,exportReview);link('原生图（含图例）',prefix+'rendered/'+current+'.svg',optionBody);
const settings=el('div',undefined,null,'ac-comparison-settings');toolbar.after(settings);
// Fingerprints remain internal for evidence validation; the reader exposes only current modes.
const versions={value:wf.default_opposite||wf.opposite_versions[0]?.revision||''};
compareToggle.disabled=!versions.value;
if(compareToggle.disabled)compareLabel.title='生成另一模式后即可对比';
const readVersion=el('span','当前代码 / 当前需求',toolbar,'ac-version-note');
const sourceInfo=el('details',undefined,toolbar,'ac-options');el('summary','源码版本',sourceInfo);
const sourceInfoBody=el('div',undefined,sourceInfo,'ac-options-body');
el('p','分析时记录的信息；页面不会自动读取后续提交。',sourceInfoBody,'muted');
const sourceRows=Object.entries(base.source_inventory?.sources||{});
if(!sourceRows.length)el('p','历史源码版本未记录',sourceInfoBody);
for(const [source,row] of sourceRows){
 const git=row.git;el('strong',source,sourceInfoBody);
 if(git?.state==='available'){
  el('p',(git.branch||'分离 HEAD')+' · '+git.head,sourceInfoBody);
  el('p',git.dirty?'分析范围包含未提交改动（以文件指纹为准）':'分析范围无未提交改动',sourceInfoBody);
 }else el('p',git?.state==='unborn'?'Git 尚无提交，使用文件指纹':git?.state==='not-repository'?'非 Git 源码，使用文件指纹':git?.state==='unavailable'?'Git 不可用，使用文件指纹':'历史 Git 信息未记录',sourceInfoBody);
}
if(base.update?.strategy)el('p','本次分析：'+(base.update.strategy==='full'?'完整分析':'增量检查'),sourceInfoBody);
const warning=el('p','',null,'ac-warning');warning.id='ac-warning';settings.after(warning);
const pairWorkspace=el('section',undefined,null,'ac-pair-workspace');pairWorkspace.id='ac-pair-workspace';warning.after(pairWorkspace);pairWorkspace.hidden=true;
const pairGrid=el('div',undefined,pairWorkspace,'ac-pair-grid'),panes={};
for(const mode of (pairedFrame?[]:['to-be','as-is'])){
 const cell=el('section',undefined,pairGrid,'ac-pair-cell');cell.dataset.mode=mode;
 const head=el('div',undefined,cell,'ac-pair-head');el('h2',mode==='to-be'?'目标设计 · To-Be':'当前实现 · As-Is',head);
 el('p',mode==='to-be'?'当前需求与设计 · 标出缺失内容':'当前代码分析 · 标出错误、额外实现与偏差',head,'muted');
 const controls=el('div',undefined,head,'ac-pane-controls');const viewSelect=el('select',undefined,controls);viewSelect.setAttribute('aria-label',modeName(mode)+'对应图');
 const locate=button('定位选中元素',controls,()=>sendFocus(panes[mode],true));locate.dataset.locate=mode;locate.disabled=true;
 const note=el('p','点击图上的差异或待确认标记',head,'ac-pane-note');note.setAttribute('aria-live','polite');
 const frame=el('iframe',undefined,cell,'ac-pair-frame');frame.title=modeName(mode)+'架构图';frame.name='archcoder-'+mode;
 const empty=el('p','尚未找到对应图，请在图头选择。',cell,'ac-pane-empty');empty.hidden=true;
 const pane=panes[mode]={cell,frame,empty,viewSelect,locate,note,owner:null,keys:[],view:null,signature:null};
 viewSelect.onchange=()=>{pane.view=viewSelect.value;loadPane(pane,true);paintSummary();};
 frame.addEventListener('load',()=>sendFocus(pane,'fit'));
}
el('span','选择审查项会定位两侧元素；切换图仅影响本列，不会离开当前页面。',settings);
const decisionsTools=el('div',undefined,pairWorkspace,'ac-actions');
button('导出提醒处理',decisionsTools,()=>{const valid=new Set((pair()?.differences||[]).map(decisionSignature)),merged=new Map([...(wf.shared_decisions||[]),...decisions].filter(x=>valid.has(x.signature)).map(x=>[x.signature,{signature:x.signature,label:x.label,dismissed:x.dismissed!==false,note:x.note||'页面手动消除误报'}]));download('archcoder-decisions.json',JSON.stringify({schema_version:1,kind:'review-decisions',project:base.project,decisions:[...merged.values()]},null,2),'application/json');});
const decisionFile=el('input',undefined,decisionsTools);decisionFile.type='file';decisionFile.accept='.json';decisionFile.hidden=true;
button('导入提醒处理',decisionsTools,()=>decisionFile.click());
decisionFile.onchange=async()=>{try{const packet=JSON.parse(await decisionFile.files[0].text()),valid=new Set((pair()?.differences||[]).map(decisionSignature));if(packet.schema_version!==1||packet.kind!=='review-decisions'||packet.project!==base.project||!Array.isArray(packet.decisions))throw Error('项目或格式不匹配');if(packet.decisions.some(x=>!valid.has(x.signature)||typeof x.dismissed!=='boolean'||typeof x.label!=='string'||typeof x.note!=='string'||!x.note.trim()))throw Error('处理记录的依据已变化或格式无效，请重新核查');const merged=new Map(decisions.map(x=>[x.signature,x]));for(const item of packet.decisions)merged.set(item.signature,item);const next=[...merged.values()];localStorage.setItem(decisionStorageKey,JSON.stringify(next));decisions=next;paintSummary();el('p','已导入 '+packet.decisions.length+' 项提醒处理；审查结论未改变。',decisionsTools,'ac-feedback-note');}catch(error){el('p','未导入：'+error.message,decisionsTools,'ac-warning');}finally{decisionFile.value='';}};
const handled=el('details',undefined,pairWorkspace,'ac-handled');handled.id='ac-handled';handled.hidden=true;
const comparisonAnalysis=el('section',undefined,pairWorkspace,'ac-comparison-analysis');comparisonAnalysis.id='ac-comparison-analysis';

const summary=el('section',undefined,null,'ac-comparison-panel');pairGrid.after(summary);summary.id='ac-summary';summary.hidden=true;
el('h2','实现对照',summary);const summaryCount=el('p','',summary,'muted');
const graphTools=el('div',undefined,pairWorkspace,'ac-graph-tools');pairGrid.before(graphTools);
const filters=el('div',undefined,graphTools,'ac-filters');filters.setAttribute('aria-label','图上标记筛选');
el('span','黄色提醒：待确认 · 红色提醒：差异；点击查看对照',graphTools,'muted');
let differenceFilter='attention';
for(const [value,label] of [['attention','差异'],['unknown','待确认'],['all','全部']]){const control=button(label,filters,()=>{differenceFilter=value;const h=new URLSearchParams(location.hash.slice(1));h.set('filter',value);history.replaceState({},'',location.pathname+location.search+'#'+h);if(activeDifference&&!matchesFilter(activeDifference))closePanel();else paintSummary();});control.dataset.filter=value;}
const diffList=el('div',undefined,summary);diffList.id='ac-differences';
const indexDetails=el('details',undefined,null,'ac-panel ac-element-index');canvas.after(indexDetails);el('summary','图中元素索引',indexDetails);
const index=el('div',undefined,indexDetails,'ac-index');index.id='ac-index';
const requirements=el('details',undefined,null,'ac-panel');indexDetails.after(requirements);el('summary','需求与设计覆盖',requirements);
const nav=document.querySelector('.layout>nav'),navToggle=button('图目录',document.querySelector('header'),()=>{const open=document.body.classList.toggle('ac-nav-open');navToggle.setAttribute('aria-expanded',String(open));});navToggle.id='ac-nav-toggle';nav.id='ac-navigation';navToggle.setAttribute('aria-controls',nav.id);navToggle.setAttribute('aria-expanded','false');
const brandMode=document.querySelector('header .mode');if(brandMode)brandMode.textContent='ArchCoder';
function fold(title,parent){const d=el('details',undefined,parent,'ac-fold');el('summary',title,d);return d;}
function showDataModel(detail,parent){
 if(!detail)return;
 const section=el('section',undefined,parent,'ac-data-model');
 el('h3',detail.kind==='table'?'数据模型 · 完整字段':'数据模型 · 关联规则',section);
 if(detail.description)el('p',detail.description,section);
 if(detail.completeness==='partial')el('p','待补充：'+detail.gaps.join('；'),section,'ac-warning');
 function table(headings,rows){const wrap=el('div',undefined,section,'ac-data-table-scroll'),t=el('table',undefined,wrap,'ac-data-table'),head=el('tr',undefined,el('thead',undefined,t));if(headings[0]==='字段')t.classList.add('ac-fields-table');for(const h of headings)el('th',h,head);const body=el('tbody',undefined,t);for(const row of rows){const tr=el('tr',undefined,body);for(const value of row)el('td',value,tr);}return t;}
 const value=v=>v===undefined?'—':v===null?'NULL':String(v);
 if(detail.kind==='table'){
  table(['字段','类型','键','非空','默认值','说明'],detail.fields.map(f=>[f.name,f.type,[f.primary_key?'PK':'',f.foreign_key?'FK':''].filter(Boolean).join(' / ')||'—',f.nullable==='unknown'?'未确认':f.nullable?'否':'是',value(f.default),f.description||'—']));
  el('h4','索引',section);if(detail.indexes.length)table(['名称','字段 / 表达式','唯一'],detail.indexes.map(i=>[i.name,i.definition||i.fields.join(', '),i.unique?'是':'否']));else el('p',detail.completeness==='complete'?'无索引':'未登记索引',section,'muted');
  el('h4','约束',section);if(detail.constraints.length)table(['名称','定义'],detail.constraints.map(c=>[c.name,c.definition]));else el('p',detail.completeness==='complete'?'无额外约束':'未登记约束',section,'muted');
 }else{
  const types={'foreign-key':'数据库外键',logical:'逻辑关联',embedded:'嵌入关系'},counts={one:'恰好一个','zero-or-one':'零或一个','zero-or-many':'零到多个','one-or-many':'至少一个'};
  table(['属性','定义'],[['关系类型',types[detail.relationship_type]],['关联字段',detail.from_fields.join(', ')+' → '+detail.to_fields.join(', ')],['两端基数',counts[detail.from_cardinality]+' → '+counts[detail.to_cardinality]],['外键定义',detail.foreign_key||'不适用'],['删除策略',detail.on_delete],['更新策略',detail.on_update]]);
  el('h4','关联规则',section);for(const rule of detail.rules)el('p',rule,section);
 }
}
function showSemantic(rec,parent){
 showDataModel(rec.semantic?.data_model,parent);
 const semantic=rec.semantic||{},fields={responsibility:'职责',description:'说明',technology:'技术',label:'关系'};
 let shown=false;
 for(const [key,label] of Object.entries(fields))if(semantic[key]){el('p',label+'：'+(typeof semantic[key]==='string'?semantic[key]:JSON.stringify(semantic[key])),parent);shown=true;}
 if(!shown)el('p',rec.label,parent);
 const raw=fold('完整属性',parent);el('pre',JSON.stringify(semantic,null,2),raw,'ac-evidence');
}
function closePanel(){
 selected=null;occurrence=null;activeDifference=null;document.body.classList.remove('detail-open');$('detail').replaceChildren();$('results').replaceChildren();
 const h=new URLSearchParams(location.hash.slice(1));for(const k of ['ref','entity','difference','occurrence'])h.delete(k);history.replaceState({},'',location.pathname+location.search+'#'+h);
 paintSummary();
}
function pageURL(b,view,key){const relative=b.revision===base.revision?'':b.build_relative+'/';return prefix+relative+(view===b.home?'index.html':'views/'+view+'.html')+'#'+new URLSearchParams({ref:key,compare:compareToggle.checked?'1':'0',opposite:b.revision===base.revision?versions.value:base.revision});}
function other(){return wf.opposite_versions.find(b=>b.revision===versions.value);}
function pair(){return wf.pairs.find(p=>p.opposite_revision===versions.value);}
function currentKeys(d){return d[base.mode==='to-be'?'target':'actual'];}
function otherKeys(d){return d[base.mode==='to-be'?'actual':'target'];}
function isCurrent(d){return currentKeys(d).some(k=>base.records[k]?.views.includes(current));}
function oppositeViews(){
 const b=other();if(!b)return [];
 const matches=new Set();
 for(const d of pair()?.differences||[])if(isCurrent(d))for(const k of otherKeys(d))for(const v of b.records[k]?.views||[])matches.add(v);
 // Explicit shared view identity is only a navigation hint, never a conformance claim.
 if(b.views[current]?.kind===base.views[current]?.kind)matches.add(current);
 return [...matches];
}
function relevant(d){if(isCurrent(d))return true;if(currentKeys(d).length)return false;const match=oppositeViews(),b=other();return otherKeys(d).some(k=>b?.records[k]?.views.some(v=>match.includes(v)));}
function relatedFindings(d){
 if(d.origin!=='structural'||d.status!=='unknown')return [];
 const target=pairOwners()['to-be'],ids=new Set([...(d.requirement_refs||[]),...d.target.flatMap(k=>target.records[k]?.requirement_refs||[])]);
 return (pair()?.differences||[]).filter(r=>r.origin==='reviewed'&&['deviation','missing','partial'].includes(r.status)&&[...(r.requirement_refs||[]),...(r.criterion_refs||[]).map(c=>c.split('/')[0])].some(id=>ids.has(id)));
}
function displayStatus(d){const related=relatedFindings(d);return related.length?(related.some(r=>r.status!=='partial')?'deviation':'partial'):d.status;}
function statusLabel(d){if(d.needs_review)return '需复核';return relatedFindings(d).length?'关联需求差异':labels[d.status];}
function shortJudgement(d){
 if(d.origin==='reviewed'&&d.status==='deviation'&&/同步/.test(d.summary)&&/异步/.test(d.summary))return '同步/异步差异';
 return ({conforms:'一致',partial:'部分符合',deviation:'存在差异',missing:'缺少实现',unknown:'不确定',extra:'额外实现'})[d.status]||'不确定';
}
function decisionSignature(d){
 if(d.decision_key)return d.decision_key;
 const owners=pairOwners();
 const facts=mode=>{const owner=owners[mode],keys=d[mode==='to-be'?'target':'actual'];if(!owner)return null;
  const records=keys.map(k=>owner.records[k]).filter(Boolean),eids=new Set([...records.flatMap(r=>r.evidence_refs||[]),...(mode==='as-is'?[...(d.evidence_refs||[]),...(d.verification_refs||[])]:[])]);
  const rids=new Set([...(d.requirement_refs||[]),...records.flatMap(r=>r.requirement_refs||[]),...(d.criterion_refs||[]).map(c=>c.split('/')[0])]);
  const requirements=(owner.requirements||[]).filter(r=>rids.has(r.id));for(const req of requirements)for(const id of req.evidence_refs||[])eids.add(id);
  return {records:records.map(r=>({key:r.key,semantic:r.semantic,requirements:r.requirement_refs,evidence:r.evidence_refs})),requirements,evidence:[...eids].sort().map(id=>({id,evidence:owner.evidence?.[id]}))};};
 return JSON.stringify(canonical({target:facts('to-be'),actual:facts('as-is'),status:d.status,origin:d.origin,summary:d.summary,rationale:d.rationale,criteria:d.criterion_refs,related:relatedFindings(d).map(r=>decisionSignature(r))}));
}
function directlyDismissed(d){const signature=decisionSignature(d),local=decisions.find(x=>x.signature===signature),shared=(wf.shared_decisions||[]).find(x=>x.signature===signature);return local?local.dismissed!==false:shared?.dismissed===true;}
function isDismissed(d){if(directlyDismissed(d))return true;const related=relatedFindings(d);return related.length>0&&related.every(directlyDismissed);}
function setDismissed(d,dismiss,parent){
 const signature=decisionSignature(d),next=decisions.filter(x=>x.signature!==signature);
 next.push({signature,label:differenceTitle(d),dismissed:dismiss,note:dismiss?'页面手动消除误报':'页面手动恢复提醒',at:new Date().toISOString()});
 try{localStorage.setItem(decisionStorageKey,JSON.stringify(next));decisions=next;}catch{el('p','无法保存处理结果，请允许浏览器保存本地数据。',parent,'ac-warning');return;}
 closePanel();
}
function renderDecisions(){
 handled.replaceChildren();const items=(pair()?.differences||[]).filter(directlyDismissed);
 handled.hidden=!items.length;el('summary','已消除提醒（'+items.length+'）',handled);el('p','保存在当前浏览器，可恢复；相关代码或需求变化后重新提示。',handled,'muted');
 for(const d of items){const row=el('div',undefined,handled,'ac-dismissed-item');el('span',differenceTitle(d),row);button('恢复提醒',row,()=>setDismissed(d,false,handled));}
}
function matchesFilter(d){if(isDismissed(d))return false;const status=displayStatus(d);return differenceFilter==='all'||(differenceFilter==='unknown'?status==='unknown':!['unknown','conforms'].includes(status));}
function markerMode(d){
 if(d.status==='conforms')return null;
 const related=relatedFindings(d);
 if(d.status==='missing'||(!d.actual.length&&d.target.length)||(related.length&&related.every(r=>r.status==='missing')))return 'to-be';
 return d.actual.length?'as-is':null;
}
function graphRelevant(d){
 if(!panes['to-be']?.owner||!panes['as-is']?.owner)return relevant(d);
 return ['to-be','as-is'].some(mode=>d[mode==='to-be'?'target':'actual'].some(k=>panes[mode].owner.records[k]?.views.includes(panes[mode].view)));
}
function differences(key){return (pair()?.differences||[]).filter(d=>currentKeys(d).includes(key));}
function staleText(){const p=pair();return [...(wf.current_stale||[]),...(p?Object.entries(p.stale).flatMap(([m,rs])=>rs.map(r=>m+'：'+r)):[])];}
function renderWarnings(){const messages=staleText();warning.hidden=!messages.length;warning.textContent=messages.length?'需要刷新：'+[...new Set(messages)].join('；')+'。当前显示的是已保存版本，静态页面不会实时读取源码。':'';}
function updateHash(key){const h=new URLSearchParams(location.hash.slice(1));h.set('ref',key);h.delete('entity');h.delete('difference');h.set('compare',compareToggle.checked?'1':'0');if(versions.value)h.set('opposite',versions.value);if(occurrence)h.set('occurrence',occurrence);else h.delete('occurrence');history.pushState({},'',location.pathname+location.search+'#'+h);}
function markerBounds(node){
 const box=node.getBBox();if(node.tagName.toLowerCase()!=='a')return box;
 const participant=node.closest('.participant');
 if(participant){
  const b=participant.getBBox(),m=node.getCTM().inverse().multiply(participant.getCTM());
  const a=new DOMPoint(b.x,b.y).matrixTransform(m),z=new DOMPoint(b.x+b.width,b.y+b.height).matrixTransform(m);
  return {x:a.x,y:a.y,width:z.x-a.x,height:z.y-a.y};
 }
 // Native renderers put generated hints beside the trusted link, outside it.
 // Reserve the complete text row so warning icons do not cover those hints.
 let right=box.x+box.width;
 for(const label of node.parentElement.querySelectorAll('text')){
  const b=label.getBBox(),m=node.getCTM().inverse().multiply(label.getCTM());
  const points=[new DOMPoint(b.x,b.y).matrixTransform(m),new DOMPoint(b.x+b.width,b.y+b.height).matrixTransform(m)];
  const top=Math.min(...points.map(p=>p.y)),bottom=Math.max(...points.map(p=>p.y));
  if(Math.min(box.y+box.height,bottom)-Math.max(box.y,top)>Math.min(box.height,bottom-top)/2)right=Math.max(right,...points.map(p=>p.x));
 }
 return {x:box.x,y:box.y,width:right-box.x,height:box.height};
}
function mark(){
 document.querySelectorAll('.ac-legend [data-ref-key]').forEach(n=>n.classList.toggle('ac-selected',pairedFrame?frameKeys.includes(n.dataset.refKey):selected===n.dataset.refKey));
 document.querySelectorAll('.ac-ref-marker,.ac-diff-marker').forEach(n=>n.remove());
 const marked=new WeakMap();
 canvas.querySelectorAll('[data-ref-key]').forEach(n=>{
  const rec=base.records[n.dataset.refKey];if(!rec)return;
  // A leaf entity cannot drill down, but its fields and methods still expose evidence.
  // Override inherited aria-disabled on those independently actionable references.
  if(!n.matches('[aria-disabled=true]')){n.setAttribute('aria-disabled','false');n.setAttribute('tabindex','0');n.setAttribute('role','button');n.setAttribute('aria-label',rec.label);}
  n.classList.toggle('ac-selected',pairedFrame?frameKeys.includes(rec.key):selected===rec.key&&(!occurrence||n.dataset.occurrenceId===occurrence));
  const ds=pairedFrame?frameMarkers.filter(d=>d.keys.includes(rec.key)):compareToggle.checked?differences(rec.key).filter(d=>matchesFilter(d)&&markerMode(d)===base.mode).map(d=>({status:displayStatus(d),context:relatedFindings(d).length>0})):[];n.classList.toggle('ac-diff-outline',ds.length>0);
  if(!n.ownerSVGElement||!ds.length)return;
  // Typed flow labels carry the same identity as their thin paths. Annotate the
  // label, and deduplicate native multi-line anchors for each occurrence.
  if(n.hasAttribute('data-edge'))return;
  const markerKey=rec.key+'|'+(n.dataset.occurrenceId||''),seen=marked.get(n.ownerSVGElement)||new Set();
  if(seen.has(markerKey))return;
  try{const box=markerBounds(n);if(!box.width&&!box.height)return;const svg=n.ownerSVGElement,group=document.createElementNS('http://www.w3.org/2000/svg','g');svg.append(group);const transform=svg.getCTM().inverse().multiply(n.getCTM());group.setAttribute('transform','matrix('+[transform.a,transform.b,transform.c,transform.d,transform.e,transform.f].join(' ')+')');
   seen.add(markerKey);marked.set(svg,seen);group.setAttribute('data-marker-key',markerKey);
   group.setAttribute('class','ac-ref-marker');
   if(ds.length){
    const status=ds.some(d=>!['unknown','conforms'].includes(d.status))?'deviation':ds.some(d=>d.status==='unknown')?'unknown':ds[0].status;
    const badge=document.createElementNS(svg.namespaceURI,'g');badge.setAttribute('class','ac-diff-badge');badge.dataset.refKey=rec.key;badge.dataset.status=status;badge.setAttribute('role','button');badge.setAttribute('tabindex','0');badge.setAttribute('aria-label',(ds[0].context?'关联需求差异':labels[status])+'：'+rec.label);group.append(badge);
    badge.setAttribute('transform','translate('+(box.x+box.width/2-10)+' '+(box.y-22)+')');
    const title=document.createElementNS(svg.namespaceURI,'title');title.textContent=badge.getAttribute('aria-label');badge.append(title);
    const hit=document.createElementNS(svg.namespaceURI,'rect');hit.setAttribute('x','-2');hit.setAttribute('y','-2');hit.setAttribute('width','24');hit.setAttribute('height','24');hit.setAttribute('class','ac-status-hit');badge.append(hit);
    const shape=document.createElementNS(svg.namespaceURI,status==='unknown'?'polygon':'circle');shape.setAttribute('class','ac-status-icon-shape');
    if(status==='unknown')shape.setAttribute('points','10,1 19,18 1,18');else{shape.setAttribute('cx','10');shape.setAttribute('cy','10');shape.setAttribute('r','9');}badge.append(shape);
    const symbol=document.createElementNS(svg.namespaceURI,'path');symbol.setAttribute('class','ac-status-icon-mark');symbol.setAttribute('d',status==='conforms'?'M5.5 10 L8.5 13 L14.5 7':'M10 6.5 V11 M10 14.2 V14.3');badge.append(symbol);
   }
  }catch{}
 });

}
function pairOwners(){return {'to-be':base.mode==='to-be'?base:other(),'as-is':base.mode==='as-is'?base:other()};}
function frameURL(owner,view){const u=new URL(pageURL(owner,view,'view:'+view),location.href);u.searchParams.set('embedded','1');u.searchParams.set('paired','1');u.hash='';return u.href;}
function loadPane(pane,focus=false){
 const owner=pane.owner,view=pane.view,valid=owner?.views[view];
 pane.frame.hidden=!valid;pane.empty.hidden=!!valid;
 pane.locate.disabled=!valid||!pane.keys.some(k=>owner.records[k]?.views.includes(view));
 if(!valid){pane.note.textContent='尚未选择对应图；不会自动展示无关视图。';pane.frame.removeAttribute('src');pane.signature=null;return;}
 const signature=owner.revision+'/'+view;
 if(pane.signature!==signature){pane.signature=signature;pane.frame.src=frameURL(owner,view);}
 else sendFocus(pane,focus);
 const here=pane.keys.filter(k=>owner.records[k]?.views.includes(view));
 pane.note.textContent=pane.keys.length?(here.length?here.map(k=>owner.records[k].label).join('；')+(here.length<pane.keys.length?' · 还有 '+(pane.keys.length-here.length)+' 个对应元素位于其他图':''):'选中元素不在此图；请在图头切换。'):activeDifference?'此侧无对应元素':'点击图上的差异或待确认标记';
}
function sendFocus(pane,focus=false){
 if(!pane.owner||!pane.signature)return;
 pane.frame.contentWindow?.postMessage({type:'archcoder-pair-state',project:base.project,revision:pane.owner.revision,mode:pane.owner.mode,view:pane.view,keys:pane.keys,markers:(pair()?.differences||[]).filter(d=>matchesFilter(d)&&markerMode(d)===pane.owner.mode).map(d=>({keys:d[pane.owner.mode==='to-be'?'target':'actual'],status:displayStatus(d),context:relatedFindings(d).length>0})),focus,dark:document.body.classList.contains('dark'),numbered:false},'*');
}
function renderPair(d=null,focus=false){
 const enabled=compareToggle.checked&&!pairedFrame;pairWorkspace.hidden=!enabled;
 if(!enabled){for(const pane of Object.values(panes)){pane.frame.removeAttribute('src');pane.signature=null;}return;}
 const owners=pairOwners();
 for(const mode of ['to-be','as-is']){
  const pane=panes[mode],owner=owners[mode],keys=d?d[mode==='to-be'?'target':'actual']:[];
  const changed=pane.owner?.revision!==owner.revision;pane.owner=owner;pane.keys=keys;
  if(changed){pane.view=null;pane.viewSelect.replaceChildren();el('option','选择对应图',pane.viewSelect).value='';for(const [vid,v] of Object.entries(owner.views))el('option',v.title,pane.viewSelect).value=vid;}
  if(focus&&keys.length){const containing=[...new Set(keys.flatMap(k=>owner.records[k]?.views||[]))];if(!containing.includes(pane.view))pane.view=containing.includes(current)?current:containing[0];}
  if(!pane.view){if(owner===base)pane.view=current;else{const matches=oppositeViews();pane.view=matches.includes(current)?current:matches.length===1?matches[0]:null;}}
  pane.viewSelect.value=pane.view||'';loadPane(pane,focus);
 }
 if(!d){comparisonAnalysis.replaceChildren();el('p','点击图上标记，查看接口属性、需求与源码对照。',comparisonAnalysis,'muted');}
}
function canonical(value){if(Array.isArray(value))return value.map(canonical);if(value&&typeof value==='object')return Object.fromEntries(Object.keys(value).sort().map(k=>[k,canonical(value[k])]));return value;}
function fieldText(value){return value===undefined?'未登记':typeof value==='string'?value:JSON.stringify(value,null,2);}
function differenceTitle(d){
 const owners=pairOwners(),tr=d.target.map(k=>owners['to-be'].records[k]),ar=d.actual.map(k=>owners['as-is'].records[k]);
 const records=tr.length?tr:ar,owner=tr.length?owners['to-be']:owners['as-is'];
 const subject=rec=>{
  const sem=rec.semantic,call=(sem.statement||'').match(/^\s*([A-Za-z_]\w*)\s+[-.<>]+\s+([A-Za-z_]\w*)\s*:/);
  const from=sem.from||call?.[1],to=sem.to||call?.[2];
  if(from&&to){const a=owner.records['entity:'+from],b=owner.records['entity:'+to];if(a&&b)return a.label+' → '+b.label;}
  return rec.kind==='field'?rec.label.split(':')[0].trim():rec.label;
 };
 const name=[...new Set(records.map(subject))].join('、')||'未关联元素';
 const rec=records[0],sem=rec?.semantic||{};
 const property=d.attribute|| (rec?.kind==='entity'?(sem.responsibility||sem.description||'元素属性'):
  rec?.kind==='relation'?sem.label||'关系属性':rec?.kind==='message'?'调用方式':rec?.kind==='branch'?'分支条件':
  rec?.kind==='field'?'字段类型'+(rec.label.includes(':')?'：'+rec.label.split(':').slice(1).join(':').trim():''):rec?.kind==='view'?'视图范围':'元素属性');
 const related=relatedFindings(d),judgements=[...new Set(related.map(shortJudgement))];
 const judgement=related.length?'关联需求：'+judgements.join('、'):shortJudgement(d);
 return name+' · '+(!tr.length?'仅实现侧存在':!ar.length?'仅目标侧存在':property)+' · '+judgement;
}
function renderComparisonAnalysis(d){
 comparisonAnalysis.replaceChildren();const owners=pairOwners(),target=owners['to-be'],actual=owners['as-is'];
 const title=el('div',undefined,comparisonAnalysis,'ac-analysis-title');el('h2','接口与属性对照',title);
 const tr=d.target.map(k=>target.records[k]),ar=d.actual.map(k=>actual.records[k]);
 if(tr.length===1&&ar.length===1){
  const t=tr[0].semantic,a=ar[0].semantic,fields=[...new Set([...Object.keys(t),...Object.keys(a)])];
  const changed=fields.filter(k=>JSON.stringify(canonical(t[k]))!==JSON.stringify(canonical(a[k]))),same=fields.filter(k=>!changed.includes(k));
  el('p',fields.length?(changed.length?'接口与属性：不一致（'+changed.length+' 项不同，'+same.length+' 项一致）':'接口与属性：一致（'+same.length+' 项）'):'接口与属性：未登记',comparisonAnalysis,'ac-comparison-finding');
  const names={name:'名称',signature:'接口签名',parameters:'参数',return_type:'返回类型',label:'名称 / 关系',statement:'图中语句',responsibility:'职责',technology:'技术',description:'说明',from:'起点',to:'终点',kind:'元素类型',type:'类型',data_model:'数据模型'};
  const table=(keys,parent)=>{const wrap=el('div',undefined,parent,'ac-field-table-wrap'),table=el('table',undefined,wrap,'ac-field-table'),head=el('tr',undefined,el('thead',undefined,table));for(const label of ['比较项','实现目标','实现现状','结果'])el('th',label,head);const body=el('tbody',undefined,table);for(const k of keys){const row=el('tr',undefined,body);if(changed.includes(k))row.className='ac-field-changed';el('th',names[k]||k,row);if(k==='data_model'){for(const detail of [t[k],a[k]]){const cell=el('td',undefined,row);if(detail)showDataModel(detail,cell);else cell.textContent='未登记';}}else{el('td',fieldText(t[k]),row);el('td',fieldText(a[k]),row);}el('td',changed.includes(k)?'不一致':'一致',row);}};
  if(fields.length)table([...changed,...same],comparisonAnalysis);
 }else{
  el('p',!tr.length||!ar.length?'接口与属性：缺少对应项':'接口与属性：多项映射，按元素展示',comparisonAnalysis,'ac-comparison-finding');
  const groups=el('div',undefined,comparisonAnalysis,'ac-evidence-columns');for(const [heading,records] of [['目标元素',tr],['实现元素',ar]]){const card=el('section',undefined,groups,'ac-evidence-card');el('h3',heading,card);for(const rec of records){el('strong',rec.label,card);showSemantic(rec,card);}if(!records.length)el('p','无对应元素',card);}
 }
 if(d.origin==='reviewed'&&d.rationale){const reasoning=el('div',undefined,comparisonAnalysis,'ac-review-reason');el('strong','审查结论',reasoning);el('p',d.rationale,reasoning);}
 const related=relatedFindings(d);
 if(related.length){const context=el('section',undefined,comparisonAnalysis,'ac-related-findings');el('h3','关联需求已发现差异',context);for(const finding of related){el('p',differenceTitle(finding),context);el('p',finding.rationale,context);button('定位差异：'+differenceTitle(finding).split(' · ')[0],context,()=>showDifference(finding));}}
 const columns=el('div',undefined,comparisonAnalysis,'ac-evidence-columns');
 const requirementsCard=el('section',undefined,columns,'ac-evidence-card');el('h3','实现目标 · 需求与验收条件',requirementsCard);
 const reqIds=[...new Set([...(d.requirement_refs||[]),...tr.flatMap(r=>r.requirement_refs||[])])];
 if(!reqIds.length)el('p','未关联需求',requirementsCard,'muted');
 for(const id of reqIds){const req=target.requirements.find(r=>r.id===id);if(!req)continue;el('strong',id,requirementsCard);el('p',req.text,requirementsCard);if(req.source)el('p','来源：'+req.source,requirementsCard,'muted');for(const criterion of req.acceptance||[]){el('p','验收条件 '+criterion.id+'：'+criterion.text,requirementsCard);}if(!req.acceptance?.length)el('p','未登记验收条件',requirementsCard,'muted');}
 const codeCard=el('section',undefined,columns,'ac-evidence-card');el('h3','实现现状 · 源码片段',codeCard);
 const evidenceIds=[...new Set([...(d.evidence_refs||[]),...related.flatMap(r=>r.evidence_refs||[]),...ar.flatMap(r=>r.evidence_refs||[])])];
 if(!evidenceIds.length)el('p','未关联源码片段',codeCard,'muted');
 for(const id of evidenceIds){const ev=actual.evidence[id];if(!ev)continue;el('strong',ev.path+':'+(ev.line||ev.symbol||''),codeCard);el('p',id+' · 当前实现 '+actual.revision,codeCard,'muted');ArchCoderSource.render(ev,codeCard);fullCode(ev,actual,codeCard);}
 if(d.verification_refs?.length||d.coverage){const verification=fold('验证记录',comparisonAnalysis);if(d.verification_refs?.length)showEvidence(d.verification_refs,actual,verification);if(d.coverage)el('p','检查范围：'+d.coverage,verification);}
 const trace=fold('版本与证据指纹',comparisonAnalysis);el('p','左侧目标：'+target.revision+' · 右侧实现：'+actual.revision,trace);el('p','审查编号：'+d.difference_id,trace);
 for(const id of evidenceIds){const ev=actual.evidence[id];if(ev)el('p',id+' · SHA256 '+ev.sha256,trace,'ac-evidence');}
}
addEventListener('message',event=>{
 const message=event.data;if(!message||message.project!==base.project)return;
 if(pairedFrame&&event.source===parent&&message.type==='archcoder-pair-state'&&message.revision===base.revision&&message.mode===base.mode&&message.view===current){
  frameKeys=Array.isArray(message.keys)?message.keys.filter(k=>base.records[k]?.views.includes(current)):[];frameMarkers=Array.isArray(message.markers)?message.markers.filter(d=>Object.hasOwn(labels,d.status)&&Array.isArray(d.keys)).map(d=>({status:d.status,context:d.context===true,keys:d.keys.filter(k=>base.records[k]?.views.includes(current))})):[];
  if(document.body.classList.contains('dark')!==message.dark)$('theme').click();mark();
  if(message.focus)canvas.dispatchEvent(new CustomEvent('archcoder-focus',{detail:{keys:message.focus==='fit'?[]:frameKeys}}));return;
 }
 if(pairedFrame||!compareToggle.checked)return;
 const pane=Object.values(panes).find(p=>p.signature&&p.frame.contentWindow===event.source&&p.owner.revision===message.revision&&p.owner.mode===message.mode&&p.view===message.view);
 if(!pane)return;
 if(message.type==='archcoder-pair-ready')sendFocus(pane,'fit');
 if(message.type==='archcoder-pair-select'&&pane.owner.records[message.key]){const field=pane.owner.mode==='to-be'?'target':'actual';selectFindings((pair()?.differences||[]).filter(d=>d[field].includes(message.key)));}
});
function paintSummary(){
 diffList.replaceChildren();summary.hidden=!compareToggle.checked;settings.hidden=!compareToggle.checked;readVersion.hidden=compareToggle.checked;
 document.body.classList.toggle('ac-comparing',compareToggle.checked);renderPair(activeDifference);
 const all=pair()?.differences||[],items=all.filter(d=>graphRelevant(d)&&!isDismissed(d)),attention=items.filter(d=>!['conforms','unknown'].includes(displayStatus(d))),unknown=items.filter(d=>displayStatus(d)==='unknown');
 summaryCount.textContent='当前图 · '+attention.length+' 项差异 · '+unknown.length+' 项待确认';
 for(const control of filters.querySelectorAll('button')){control.setAttribute('aria-pressed',String(control.dataset.filter===differenceFilter));control.textContent=({attention:'差异 '+attention.length,unknown:'待确认 '+unknown.length,all:'全部 '+items.length})[control.dataset.filter];}
 const visible=items.filter(matchesFilter);
 for(const d of visible){const control=button('',diffList,()=>showDifference(d));control.className='ac-difference';control.dataset.status=displayStatus(d);el('span',statusLabel(d),control,'ac-status');el('span',differenceTitle(d),control,'ac-difference-title');const refs=currentKeys(d).map(k=>base.records[k]).filter(Boolean);if(refs.length)el('small',refs.map(r=>r.label).join('、'),control,'muted');}
 if(!visible.length)el('p',items.length?(unknown.length?'当前筛选下没有条目，可切换「待确认」。':'当前筛选下没有条目，可查看全部审查结果。'):'当前图尚无审查记录',diffList,'ac-empty');
 for(const r of pair()?.invalidated_reviews||[]){const details=fold('需重新定位 · '+r.summary,diffList);el('p',(r.invalidation_reasons||[]).join('；'),details);el('p',[...r.target,...r.actual].join(' / '),details);}
 const unmatched=all.filter(d=>!isDismissed(d)&&!graphRelevant(d)&&!currentKeys(d).length);
 if(unmatched.length){const details=fold('其他未定位内容（'+unmatched.length+'）',diffList);for(const d of unmatched)button(statusLabel(d)+' · '+differenceTitle(d),details,()=>showDifference(d));}
 for(const a of document.querySelectorAll('nav a')){const u=new URL(a.href,location.href);const h=new URLSearchParams(u.hash.slice(1));h.set('compare',compareToggle.checked?'1':'0');h.set('filter',differenceFilter);if(versions.value)h.set('opposite',versions.value);u.hash=h.toString();a.href=u.href;}
 renderWarnings();mark();renderRequirements();renderDecisions();
}
function openPanel(){document.body.classList.add('detail-open');$('results').replaceChildren();const p=$('detail');p.replaceChildren();return p;}
const codeDialog=el('dialog',undefined,document.body,'ac-code-dialog');codeDialog.id='ac-code-dialog';
const codeHeader=el('div',undefined,codeDialog,'ac-code-header'),codeTitle=el('h2','完整源码',codeHeader);codeTitle.id='ac-code-title';codeDialog.setAttribute('aria-labelledby',codeTitle.id);
const codeExpand=link('独立打开 ↗','#',codeHeader);codeExpand.target='_blank';codeExpand.rel='noopener';button('关闭',codeHeader,()=>codeDialog.close());
const codeFrame=el('iframe',undefined,codeDialog);codeFrame.title='完整源码';
addEventListener('message',event=>{if(event.source===codeFrame.contentWindow&&event.data?.type==='archcoder-close-code')codeDialog.close();});
function fullCode(ev,owner,parent){
 const file=owner.code_files?.[ev.source+':'+ev.path];if(!file)return;
 button(owner.mode==='as-is'?'查看完整代码':'查看完整文件',parent,()=>{
  const path=prefix+(owner.revision===base.revision?'':owner.build_relative+'/')+file.page;
  const url=new URL(path,location.href);url.hash='L'+Math.max(1,ev.line||ev.excerpt_start||1);
  codeTitle.textContent=ev.path;codeExpand.href=url.href;codeFrame.src=url.href;codeDialog.showModal();
 });
}
function showEvidence(ids,b,parent){for(const id of ids||[]){const ev=b.evidence[id];if(!ev)continue;const d=el('details',undefined,parent);el('summary',ev.path+':'+(ev.line||ev.symbol)+' · '+id,d);el('p','内容 SHA256：'+ev.sha256,d,'ac-short');ArchCoderSource.render(ev,d);fullCode(ev,b,d);}}
function showRequirements(ids,b,parent){for(const id of ids||[]){const req=b.requirements.find(r=>r.id===id);if(!req)continue;el('h3',id,parent);el('p',req.text,parent);if(req.source)el('p','来源：'+req.source,parent,'muted');showEvidence(req.evidence_refs,b,parent);for(const c of req.acceptance||[])el('p',c.id+' · '+c.text+' ['+(c.verification||'manual')+']',parent);}}
function showRef(key,occ=null,save=true){
 const rec=base.records[key];if(!rec){const migration=base.identity_map?.[key];if(migration){const p=openPanel();el('h2','原位置已调整',p);el('p',migration.reason,p);for(const target of migration.targets){const r=base.records[target];if(r)link(r.label,pageURL(base,r.views[0],target),p);}}return;}if(pairedFrame){parent.postMessage({type:'archcoder-pair-select',project:base.project,revision:base.revision,mode:base.mode,view:current,key},'*');return;}if(compareToggle.checked){const matches=differences(key);if(matches.length){selectFindings(matches);return;}}selected=key;occurrence=occ;activeDifference=null;
 if(save)updateHash(key);const p=openPanel();if(compareToggle.checked)button('← 返回差异列表',p,closePanel);el('h2',rec.label,p);const meta=fold('引用与来源',p);el('code',key+(occ?' / occurrence:'+occ:''),meta);el('p',modeName(base.mode)+' · '+base.revision,meta,'muted');
 if(rec.semantic.responsibility)el('p',rec.semantic.responsibility,p);
 showDataModel(rec.semantic.data_model,p);
 if(rec.semantic.statement)el('pre',rec.semantic.statement,p,'ac-evidence');
 if(rec.source)el('p','图源：'+rec.source+(rec.line?':'+rec.line:''),meta,'muted');
 const actions=el('div',undefined,p,'ac-actions');button('复制定位信息',actions,()=>copy(referenceText(rec),p));button('复制定位链接',actions,()=>copy(location.href,p));
 const entity=rec.kind==='entity'?data.entities[rec.id]:null;
 if(entity&&!compareToggle.checked){for(const layer of ['security','operations'])if($(layer).checked){const hints=fold(layer==='security'?'安全与权限':'运行与质量',p);for(const hint of entity.hints?.[layer]||[])el('p',hint.text,hints);if(!(entity.hints?.[layer]||[]).length)el('p','尚未登记约束，不代表已验证。',hints);}for(const v of Object.values(data.views).filter(v=>v.focus_entity===(entity.instance_of||entity.id)&&v.id!==current))link('查看内部：'+v.title,pageURL(base,v.id,key),actions);}
 if(!compareToggle.checked)for(const v of rec.views.filter(v=>v!==current))link('关联图：'+base.views[v].title,pageURL(base,v,key),p);
 if(rec.requirement_refs?.length)showRequirements(rec.requirement_refs,base,fold('关联需求',p));if(rec.evidence_refs?.length)showEvidence(rec.evidence_refs,base,fold('源码证据',p));
 if(compareToggle.checked)for(const d of differences(key)){const b=button(statusLabel(d)+' · '+differenceTitle(d),p,()=>showDifference(d));b.className='ac-difference';b.dataset.status=d.status;}
 feedbackForm(rec,p);
 for(const f of wf.feedback||[])if(f.key===key){el('p',f.id+' · '+f.status+' · '+f.message,p);if(f.resolution)el('p','处理说明：'+f.resolution+' → '+f.resolved_revision,p);}
 mark();
}
function referenceText(rec){const view=rec.views.includes(current)?current:rec.views[0];return ['ArchCoder · '+base.project,base.mode+' / '+base.revision,'图：'+base.views[view].title,'图标识：view:'+view,'元素：'+rec.label,'地址：'+rec.key+(occurrence?' / occurrence:'+occurrence:''),'需求：'+(rec.requirement_refs||[]).join(', '),activeDifference?'差异：'+activeDifference.difference_id+' / 目标 '+pair().target_revision+' / 现状 '+pair().actual_revision:''].filter(Boolean).join('\n');}
function differenceReferenceText(d){
 const owners=pairOwners(),lines=['ArchCoder · '+base.project,'对照：'+differenceTitle(d),'状态：'+statusLabel(d),'差异编号：'+d.difference_id];
 for(const mode of ['to-be','as-is']){const owner=owners[mode],keys=d[mode==='to-be'?'target':'actual'];lines.push((mode==='to-be'?'目标版本：':'实现版本：')+owner.revision);for(const key of keys){const rec=owner.records[key],view=rec.views.includes(panes[mode]?.view)?panes[mode].view:rec.views.includes(current)?current:rec.views[0];lines.push('图：'+owner.views[view].title,'图标识：view:'+view,'元素：'+rec.label,'地址：'+key);}if(!keys.length)lines.push('无对应元素');}
 for(const finding of relatedFindings(d))lines.push('关联差异：'+finding.difference_id+' · '+differenceTitle(finding));
 return lines.join('\n');
}
async function copy(text,parent){try{if(!navigator.clipboard)throw Error();await navigator.clipboard.writeText(text);el('p','已复制',parent,'ac-feedback-note');}catch{const t=el('textarea',undefined,parent,'ac-copy-fallback');t.value=text;t.setAttribute('aria-label','复制内容');t.focus();t.select();}}
function download(name,text,type){const u=URL.createObjectURL(new Blob([text],{type})),a=document.createElement('a');a.href=u;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(u),1000);}
function feedbackForm(rec,parent){
 const form=fold('提出修改',parent);form.classList.add('ac-feedback');
 const kind=el('select',undefined,form);kind.setAttribute('aria-label','修改类型');
 for(const [value,text] of [['presentation','展示调整'],['target-design','目标设计修改'],['as-is-correction','现状描述纠正'],['implementation','实现变更请求']]){const o=el('option',text,kind);o.value=value;}
 kind.value=base.mode==='to-be'?'target-design':'as-is-correction';
 const message=el('textarea',undefined,form);message.placeholder='说明希望修改的行为、原因或验收条件';message.setAttribute('aria-label','修改建议');
 const packet=()=>({schema_version:1,project:base.project,mode:base.mode,revision:base.revision,view:rec.views.includes(current)?current:rec.views[0],key:rec.key,occurrence,kind:kind.value,message:message.value.trim(),...(activeDifference?{difference_id:activeDifference.difference_id,target_revision:pair().target_revision,actual_revision:pair().actual_revision}:{})});
 const actions=el('div',undefined,form,'ac-actions');button('复制修改请求',actions,()=>{if(!message.value.trim()){message.focus();return;}copy(referenceText(rec)+'\n类型：'+kind.value+'\n修改建议：'+message.value.trim(),form);});
 button('导出修改请求',actions,()=>{if(!message.value.trim()){message.focus();return;}download('archcoder-feedback.json',JSON.stringify(packet(),null,2),'application/json');});
 el('p','复制请求交给开发助手，图和元素位置会自动附上。',form,'ac-feedback-note');
}
function selectFindings(items){
 const visible=items.filter(matchesFilter);items=visible.length?visible:items.filter(d=>!isDismissed(d));if(!items.length)return;
 if(!visible.length){differenceFilter='all';paintSummary();}
 if(items.length===1){showDifference(items[0]);return;}
 activeDifference=null;const panel=openPanel();el('h2','选择要核查的属性',panel);
 for(const d of items){const control=button(differenceTitle(d),panel,()=>showDifference(d));control.className='ac-difference';}
}
function showDifference(d){
 activeDifference=d;const p=openPanel();button('← 返回差异列表',p,closePanel);el('span',statusLabel(d),p,'ac-status');el('h2',differenceTitle(d),p);
 if(isDismissed(d)){el('p','此提醒已在本机消除。',p,'muted');button('恢复提醒',p,()=>{if(directlyDismissed(d))setDismissed(d,false,p);else for(const related of relatedFindings(d))if(directlyDismissed(related))setDismissed(related,false,p);});}
 else if(displayStatus(d)!=='conforms')button('消除此提醒',p,()=>setDismissed(d,true,p));
 if(d.needs_review){el('p','依据已变化，需要重新核查。',p,'ac-warning');for(const reason of d.invalidation_reasons||[])el('p',reason,p,'muted');}
 if(staleText().length)el('p','此结论的依据需要刷新。',p,'ac-warning');
 el('p','两侧已显示对应图。图头的「定位选中元素」可重新居中；具体属性和证据见图下方。',p,'muted');
 if(d.disposition)el('p','处理决定：'+({'change-code':'修改实现','change-target':'调整目标','revise-target':'调整目标','open':'待处理','accepted-exception':'接受例外','defer':'暂缓处理'}[d.disposition]||d.disposition),p);
 for(const task of d.tasks||[])el('p','建议任务：'+task,p);
 button('复制定位信息',p,()=>copy(differenceReferenceText(d),p));
 selected=currentKeys(d)[0]||null;occurrence=null;if(selected)feedbackForm(base.records[selected],p);
 const h=new URLSearchParams(location.hash.slice(1));h.delete('ref');h.delete('entity');h.delete('occurrence');h.set('difference',d.difference_id);h.set('filter',differenceFilter);h.set('compare','1');h.set('opposite',versions.value);history.replaceState({},'',location.pathname+location.search+'#'+h);
 mark();renderPair(d,'fit');renderComparisonAnalysis(d);
}
function renderRequirements(){
 requirements.querySelectorAll(':scope > :not(summary)').forEach(n=>n.remove());
 const target=base.mode==='to-be'?base:(compareToggle.checked?other():null);requirements.hidden=!target||target.mode!=='to-be';
 if(!target||target.mode!=='to-be'){el('p','选择目标基线后查看需求覆盖。',requirements);return;}
 for(const req of target.requirements){const box=el('div',undefined,requirements);el('h3',req.id+' · '+req.text,box);
  const refs=Object.values(target.records).filter(r=>(r.requirement_refs||[]).includes(req.id)&&r.kind!=='view');
  el('p',refs.length?'设计已关联 '+refs.length+' 个元素':'设计覆盖缺口：未关联具体元素',box);
  for(const r of refs)link(r.label,pageURL(target,r.views[0],r.key),box);
  const ds=(pair()?.differences||[]).filter(d=>(d.requirement_refs||[]).includes(req.id));
  el('p','关联元素审查：'+(ds.length?[...new Set(ds.map(d=>labels[d.status]))].join('、'):'待核查；图示关联不代表需求已实现'),box);
  for(const c of req.acceptance||[]){const checks=(pair()?.differences||[]).filter(d=>(d.criterion_refs||[]).includes(req.id+'/'+c.id));el('p',c.id+' · '+c.text+' ['+(c.verification||'manual')+'] · '+(checks.length?[...new Set(checks.map(d=>labels[d.status]))].join('、'):'待核查'),box);}
 }
}
function exportReview(){const svg=canvas.querySelector(document.body.classList.contains('dark')?'.dark-diagram svg':'.light-diagram svg').cloneNode(true);svg.setAttribute('xmlns','http://www.w3.org/2000/svg');const exportStyle=document.createElementNS(svg.namespaceURI,'style');exportStyle.textContent='.ac-ref-marker,.ac-diff-marker{font:12px monospace;fill:#147d98;paint-order:stroke;stroke:#fff;stroke-width:2px}.ac-diff-marker{fill:#a15b00}.ac-status-hit{fill:transparent;stroke:none}.ac-status-icon-shape{fill:#ef4444;stroke:#b91c1c;stroke-width:1}.ac-status-icon-mark{fill:none;stroke:#fff;stroke-width:2;stroke-linecap:round;stroke-linejoin:round}.ac-diff-badge[data-status=unknown] .ac-status-icon-shape{fill:#facc15;stroke:#a16207}.ac-diff-badge[data-status=unknown] .ac-status-icon-mark{stroke:#713f12}.ac-diff-badge[data-status=conforms] .ac-status-icon-shape{fill:#16a34a;stroke:#166534}';svg.prepend(exportStyle);const caption=document.createElementNS(svg.namespaceURI,'text');const vb=svg.getAttribute('viewBox').split(/[ ,]+/).map(Number);caption.setAttribute('x',vb[0]+8);caption.setAttribute('y',vb[1]+18);caption.setAttribute('font-size','12');caption.setAttribute('fill','#147d98');caption.textContent=base.mode+' / '+base.revision+(compareToggle.checked?' / 对照 '+versions.value:'');svg.append(caption);const title=document.createElementNS(svg.namespaceURI,'title');title.textContent=base.project+' / '+base.mode+' / '+base.revision+' / '+base.views[current].title+(compareToggle.checked?' / 对照 '+versions.value:'');svg.prepend(title);const desc=document.createElementNS(svg.namespaceURI,'desc');desc.textContent=title.textContent+'\n'+(document.querySelector('.ac-legend')?.textContent||'')+'\n'+Object.values(base.records).filter(r=>r.views.includes(current)).map(r=>r.label+' '+r.key).join('\n');svg.prepend(desc);download('archcoder-'+base.revision+'-'+current+'-review.svg',new XMLSerializer().serializeToString(svg),'image/svg+xml');}
for(const rec of Object.values(base.records).filter(r=>r.views.includes(current))){const b=button(rec.label,index,()=>showRef(rec.key));b.dataset.reference=rec.key;}
document.querySelectorAll('.ac-legend [data-ref-key]').forEach(n=>n.addEventListener('click',()=>showRef(n.dataset.refKey)));
// Delay drillable-element selection so the first click cannot move the canvas
// before the second click of a double-click reaches the same element.
let pendingSelection=null;
canvas.addEventListener('click',event=>{
 clearTimeout(pendingSelection);
 if(event.target.closest('.ac-legend')||(!pairedFrame&&event.target.closest('.drill-badge')))return;
 const n=event.target.closest('[data-ref-key]');if(!n)return;
 event.preventDefault();event.stopImmediatePropagation();
 if(n.matches('[aria-disabled=true]'))return;
 const select=()=>showRef(n.dataset.refKey,n.dataset.occurrenceId||null);
 if(!pairedFrame&&n.closest('.drillable-entity')){if(event.detail<2)pendingSelection=setTimeout(select,350);}else select();
},true);
canvas.addEventListener('dblclick',event=>{clearTimeout(pendingSelection);if(pairedFrame){event.preventDefault();event.stopImmediatePropagation();}},true);
canvas.addEventListener('keydown',event=>{if(event.target.closest('.ac-legend')||(!pairedFrame&&event.target.closest('.drill-badge')))return;if(!['Enter',' '].includes(event.key))return;const n=event.target.closest('[data-ref-key]');if(n){event.preventDefault();event.stopImmediatePropagation();if(!n.matches('[aria-disabled=true]'))showRef(n.dataset.refKey,n.dataset.occurrenceId||null);}},true);
// Let the existing viewport suppress selection after dragging before our capture handler.
const search=$('search');search.placeholder='名称或稳定标识';search.addEventListener('input',()=>{const q=search.value.trim().toLowerCase();const p=$('results');p.replaceChildren();if(!q){closePanel();return;}selected=null;activeDifference=null;$('detail').replaceChildren();document.body.classList.add('detail-open');for(const rec of Object.values(base.records).filter(r=>(r.label+' '+r.key).toLowerCase().includes(q)))button(rec.label,p,()=>{if(rec.views.includes(current))showRef(rec.key);else location.href=pageURL(base,rec.views[0],rec.key);});});
function changeComparison(){selected=null;occurrence=null;activeDifference=null;const h=new URLSearchParams(location.hash.slice(1));for(const key of ['difference','ref','entity','occurrence'])h.delete(key);h.set('compare',compareToggle.checked?'1':'0');if(versions.value)h.set('opposite',versions.value);history.replaceState({},'',location.pathname+location.search+'#'+h);paintSummary();if(selected)showRef(selected,occurrence,false);else{document.body.classList.remove('detail-open');$('detail').replaceChildren();$('results').replaceChildren();}}
for(const layer of ['security','operations'])$(layer).addEventListener('change',()=>{if(selected&&!activeDifference)showRef(selected,occurrence,false);});
compareToggle.onchange=changeComparison;
$('theme').addEventListener('click',()=>requestAnimationFrame(()=>{mark();for(const pane of Object.values(panes))sendFocus(pane);}));$('close-detail').addEventListener('click',event=>{event.stopImmediatePropagation();closePanel();},true);
function restore(){selected=null;occurrence=null;activeDifference=null;document.body.classList.remove('detail-open');$('detail').replaceChildren();const h=new URLSearchParams(location.hash.slice(1));differenceFilter=['attention','unknown','all'].includes(h.get('filter'))?h.get('filter'):'attention';compareToggle.checked=!pairedFrame&&h.get('compare')==='1'&&!compareToggle.disabled;paintSummary();const key=h.get('ref');if(key)showRef(key,h.get('occurrence'),false);const d=pair()?.differences.find(d=>d.difference_id===h.get('difference'));if(d&&compareToggle.checked)showDifference(d);}
addEventListener('keydown',event=>{if(event.key==='Escape'&&!document.querySelector('dialog[open]')){options.open=false;if(document.body.classList.contains('detail-open'))closePanel();document.body.classList.remove('ac-nav-open');navToggle.setAttribute('aria-expanded','false');}});
addEventListener('storage',event=>{if(event.key!==decisionStorageKey)return;try{const saved=JSON.parse(event.newValue||'[]');decisions=Array.isArray(saved)?saved.filter(x=>typeof x?.signature==='string'&&typeof x?.label==='string'):[];closePanel();}catch{}});
addEventListener('popstate',restore);addEventListener('hashchange',restore);addEventListener('pageshow',restore);restore();
if(pairedFrame){const ready=()=>parent.postMessage({type:'archcoder-pair-ready',project:base.project,revision:base.revision,mode:base.mode,view:current},'*');addEventListener('pageshow',ready);ready();}
})();
