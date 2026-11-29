(()=>{'use strict';
const data=JSON.parse(document.getElementById('architecture-data').textContent),prefix=document.body.dataset.prefix,current=document.body.dataset.view;
const $=id=>document.getElementById(id);let selected=null;
const linkFor=id=>id===data.home?prefix+'index.html':prefix+'views/'+id+'.html';
function el(tag,text,parent){const e=document.createElement(tag);e.textContent=text;if(parent)parent.append(e);return e;}
function link(text,url,parent){const a=el('a',text,parent);a.href=url;return a;}
function highlight(ids){document.querySelectorAll('[data-entity-id]').forEach(n=>{n.classList.toggle('highlight',ids.includes(n.dataset.entityId));});}
function details(id,save=true){const e=data.entities[id];if(!e)return;selected=id;document.body.classList.add('detail-open');highlight([id]);const p=$('detail');p.replaceChildren();el('h2',e.name,p);el('code',id,p);el('p',e.responsibility,p);el('p','事实状态：'+e.evidence_status,p);if(e.technology)el('p','技术 / 接口：'+e.technology,p);
 if(save){const u=new URL(location.href);u.hash='entity='+encodeURIComponent(id);history.pushState({},'',u);}
 el('h3','关联视图',p);const dest=e.views.filter(v=>v!==current);dest.forEach(v=>link(data.views[v].title,linkFor(v)+'#entity='+encodeURIComponent(id),p));if(!dest.length)el('p','当前实体没有其他视图。',p);
 el('h3','关键关系',p);data.relations.filter(r=>r.from===id||r.to===id).forEach(r=>el('p',data.entities[r.from].name+' → '+data.entities[r.to].name+'：'+r.label,p));
 el('h3','来源与依据',p);for(const ref of e.evidence_refs||[]){const ev=data.evidence.find(x=>x.id===ref);if(ev)link(ev.path+':'+(ev.line||ev.symbol),prefix+'evidence.md#'+ref,p);}for(const k of ['requirement_refs','decision_refs','assumption_refs'])for(const ref of e[k]||[])el('p',k+': '+ref,p);
 for(const k of ['security','operations'])if($(k).checked){el('h3',k==='security'?'安全与权限':'运行与质量',p);const hints=(e.hints||{})[k]||[];if(!hints.length)el('p','未登记约束；不代表已验证安全或质量。',p);hints.forEach(h=>el('p','['+h.basis+'] '+h.text,p).className='hint');}}

 function internalViews(id){
  const owner=data.entities[id]?.instance_of||id;
  const targets=data.drill_targets?.[current]?.[owner];
  if(targets)return targets.map(key=>data.views[key]);
  return Object.values(data.views).filter(v=>v.id!==current&&(v.parent_entity ? v.parent_view===current&&v.parent_entity===owner : v.focus_entity===owner&&(['component','class'].includes(v.kind)||(v.kind==='langgraph'&&v.parent_view===current))));
 }
 function entryView(id){
  if(current!==data.home||id!==data.entry)return null;
  const candidates=(data.entities[id]?.views||[]).map(key=>data.views[key]).filter(v=>v?.kind==='container');
  const bound=candidates.find(v=>v.parent_view===current&&v.parent_entity===id);
  if(bound)return bound.id;
  const legacy=candidates.filter(v=>!v.parent_view&&!v.parent_entity);
  return legacy.length===1?legacy[0].id:null;
 }
 function canEnter(id){return internalViews(id).length>0||entryView(id)!==null;}
 function targetDescription(views){
  if(views.some(view=>view.dependency_interfaces?.length)){
   return views.some(view=>view.kind==='er')?'项目接口与数据模型':'项目使用的接口';
  }
  if(views.length&&views.every(view=>view.kind==='er'))return '数据模型';
  if(views.length&&views.every(view=>view.kind==='class'))return '代码实现';
  return '内部结构';
 }
 function markEntry(n){
  const id=n.dataset.entityId,active=canEnter(id);
  const targetType=targetDescription(internalViews(id));
  const tableDetails=data.views[current]?.kind==='er'&&data.workflow?.current?.records?.['entity:'+id]?.semantic?.data_model;
  n.classList.toggle('drillable-entity',active);n.classList.toggle('leaf-entity',!active&&!tableDetails);
  if(tableDetails&&!active){
   n.setAttribute('tabindex','0');n.setAttribute('role','button');n.setAttribute('aria-label','查看完整字段');
   return;
  }
  n.setAttribute('aria-label',(data.entities[id]?.name||id)+(active?'：可进入'+targetType:'：无下一级视图'));
  if(!active){
   n.setAttribute('aria-disabled','true');n.removeAttribute('tabindex');n.removeAttribute('role');
   if(n.tagName==='BUTTON')n.disabled=true;
   return;
  }
  n.setAttribute('tabindex','0');n.setAttribute('role','button');
  if(!n.ownerSVGElement||n.querySelector('.drill-badge'))return;
  const box=n.getBBox();if(!box.width||!box.height)return;
  const ns='http://www.w3.org/2000/svg',badge=document.createElementNS(ns,'g');
  badge.setAttribute('class','drill-badge');badge.setAttribute('role','button');badge.setAttribute('tabindex','0');
  badge.setAttribute('aria-label','进入 '+(data.entities[id]?.name||id)+' 的'+targetType);
  const title=document.createElementNS(ns,'title');title.textContent='点击箭头或双击元素查看'+targetType;badge.append(title);
  badge.setAttribute('transform',`translate(${box.x+box.width-11} ${box.y+11})`);
  const tile=document.createElementNS(ns,'rect');for(const [key,value] of Object.entries({x:-8,y:-8,width:16,height:16,rx:4}))tile.setAttribute(key,value);badge.append(tile);
  const arrow=document.createElementNS(ns,'path');arrow.setAttribute('d','M -2 -4 L 2 0 L -2 4');badge.append(arrow);n.append(badge);
 }
 const embedded=new URLSearchParams(location.search).get('embedded')==='1';
 document.body.classList.toggle('embedded',embedded);
 if(embedded){
  for(const link of document.querySelectorAll('.interface-code-link')){
   const url=new URL(link.href);
   url.searchParams.set('embedded','1');
   link.href=url.href;
  }
 }
 // Carry the directory position on the link itself so offline file pages work
 // even when different files cannot share browser storage.
 const sidebar=document.querySelector('.layout > nav');
 if(sidebar&&!embedded){
  const rememberOffset=event=>{
   const link=event.target.closest('a[href]');
   if(!link)return;
   const url=new URL(link.href);
   url.searchParams.set('navScroll',String(sidebar.scrollTop));
   link.href=url.href;
  };
  sidebar.addEventListener('click',rememberOffset);
  sidebar.addEventListener('auxclick',rememberOffset);
  addEventListener('pageshow',event=>{
   if(event.persisted)return;
   const offset=Number(new URLSearchParams(location.search).get('navScroll'));
   if(!Number.isFinite(offset)||offset<=0)return;
   // A mobile directory may first become visible when the reader opens it.
   const observer=new ResizeObserver(()=>{
    if(sidebar.clientHeight){sidebar.scrollTop=offset;observer.disconnect();}
   });
   observer.observe(sidebar);
  });
 }
 function closeDrill(){
  if($('drilldown').open)$('drilldown').close();
  $('drill-items').replaceChildren();
  const u=new URL(location.href),h=new URLSearchParams(u.hash.slice(1));h.delete('drill');u.hash=h.toString();history.replaceState(history.state,'',u);
 }
 function showDrill(id,save=true){
  const views=internalViews(id);if(!views.length)return;
  const hash=new URLSearchParams({entity:id,from_view:current,from_entity:id});
  if(embedded){location.href=linkFor(views[0].id)+'?embedded=1#'+hash;return;}
  if(save){const u=new URL(location.href);u.hash=new URLSearchParams({drill:id});history.pushState({},'',u);}
  const targetType=targetDescription(views);
  $('drill-title').textContent=data.entities[id].name+' · '+targetType;
  const list=$('drill-items');list.replaceChildren();
  const tabs=el('div','',list);tabs.className='drill-tabs';
  const frame=el('iframe','',list);frame.title=data.entities[id].name+' '+targetType;
  function openView(v){frame.src=linkFor(v.id)+'?embedded=1#'+hash;$('drill-expand').href=linkFor(v.id)+'#'+hash;}
  if(views.length>1)for(const v of views){
   const sharedTitle=views.some(other=>other.id!==v.id&&other.title===v.title);
   el('button',sharedTitle&&v.scope?v.scope:v.title,tabs).onclick=()=>openView(v);
  }
  openView(views[0]);
  if(!$('drilldown').open)$('drilldown').showModal();
 }
 // file:// frames may have opaque origins; validate the exact window and known IDs.
 addEventListener('message',event=>{
  if(embedded){
   if(event.source!==parent||event.data?.type!=='blueprint-history')return;
   if(event.data.direction==='back')history.back();
   if(event.data.direction==='forward')history.forward();
   return;
  }
  const frame=$('drill-items').querySelector('iframe');
  if(!frame||event.source!==frame.contentWindow||event.data?.type!=='blueprint-view')return;
  const view=data.views[event.data.view];if(!view)return;
  const hash=new URLSearchParams();
  for(const key of ['entity','from_entity'])if(data.entities[event.data[key]])hash.set(key,event.data[key]);
  if(data.views[event.data.from_view])hash.set('from_view',event.data.from_view);
  $('drill-expand').href=linkFor(view.id)+'#'+hash;
  $('drill-title').textContent=view.title;
 });
 for(const direction of ['back','forward'])$('drill-'+direction).onclick=()=>{
  $('drill-items').querySelector('iframe')?.contentWindow.postMessage({type:'blueprint-history',direction},'*');
 };
 $('drill-close').onclick=closeDrill;
 $('drilldown').addEventListener('cancel',event=>{event.preventDefault();closeDrill();});
 function updateUp(){
  const h=new URLSearchParams(location.hash.slice(1)),from=h.get('from_view');
  const target=data.views[from]?from:data.views[current].parent_view;
  const up=$('up');up.hidden=!target;
  if(target){const owner=h.get('from_entity');up.href=linkFor(target)+(embedded?'?embedded=1':'')+(data.entities[owner]?'#'+new URLSearchParams({entity:owner}):'');}
 }
 function activate(n){const id=n.dataset.entityId;
  const v=entryView(id);if(v){location.href=linkFor(v)+'#entity='+encodeURIComponent(id);return;}
  if(internalViews(id).length)showDrill(id);
 }
 document.querySelectorAll('[data-entity-id]').forEach(n=>{
  const actionable=canEnter(n.dataset.entityId);markEntry(n);
  if(!actionable)return;
  n.addEventListener('click',ev=>{ev.preventDefault();ev.stopPropagation();if(data.workflow&&!ev.target.closest('.drill-badge'))details(n.dataset.entityId);else activate(n);});
  n.addEventListener('dblclick',ev=>{if(!actionable||document.body.classList.contains('ac-paired-frame'))return;ev.preventDefault();ev.stopPropagation();activate(n);});
  n.addEventListener('keydown',ev=>{if(ev.key==='Enter'||ev.key===' '){ev.preventDefault();ev.stopPropagation();if(data.workflow&&!ev.target.closest('.drill-badge'))details(n.dataset.entityId);else activate(n);}});
 });
 function closeDetails(){selected=null;document.body.classList.remove('detail-open');$('detail').replaceChildren();$('results').replaceChildren();$('search').value='';highlight([]);history.replaceState({},'',location.pathname+location.search);}
 $('close-detail').onclick=closeDetails;
 document.addEventListener('keydown',e=>{if(e.key==='Escape'&&!$('drilldown').open)closeDetails();});
 $('search').addEventListener('input',()=>{document.body.classList.add('detail-open');const q=$('search').value.trim().toLowerCase();$('results').replaceChildren();const found=q?Object.values(data.entities).filter(e=>(e.id+' '+e.name).toLowerCase().includes(q)):[];highlight(found.map(e=>e.id));found.forEach(e=>el('button',e.name+' · '+e.id,$('results')).onclick=()=>details(e.id));if(q&&!found.length)el('p','没有匹配的实体。',$('results'));});
 ['security','operations'].forEach(k=>$(k).onchange=()=>{if(selected)details(selected,false);});
 $('back').onclick=()=>{if(history.length>1)history.back();else location.href=prefix+'index.html';};
 $('forward').onclick=()=>history.forward();
 // Shared viewBox keeps both themes aligned; transforms never change authored SVGs.
 const canvas=document.querySelector('.diagram'),svgs=Array.from(canvas.querySelectorAll('svg'));
 const surfaceRect=()=>svgs.find(s=>s.getBoundingClientRect().width>0)?.getBoundingClientRect()||canvas.getBoundingClientRect();
 const legend=canvas.querySelector('.ac-legend');
 if(legend){
  const reserveLegend=()=>{canvas.style.setProperty('--legend-width',legend.open?(legend.offsetWidth+24)+'px':'0px');canvas.style.setProperty('--legend-height',legend.open?(legend.offsetHeight+24)+'px':'0px');};
  legend.addEventListener('toggle',reserveLegend);new ResizeObserver(reserveLegend).observe(legend);reserveLegend();
 }
 const original=svgs[0].getAttribute('viewBox').split(/[ ,]+/).map(Number);
 // Native drawings sit inside a translated group; fit that content instead of
 // the presentation sheet's wide margins. Keep the full viewBox as fallback.
 const nativeGroups=Array.from(svgs[0].querySelectorAll?.(':scope > g')||[]);
 const points=[];
 for(const group of nativeGroups){try{
  const box=group.getBBox(),matrix=group.transform.baseVal.consolidate()?.matrix;
  if(!box.width||!box.height)continue;
  for(const [x,y] of [[box.x,box.y],[box.x+box.width,box.y],[box.x,box.y+box.height],[box.x+box.width,box.y+box.height]]){
   const point=svgs[0].createSVGPoint();point.x=x;point.y=y;points.push(matrix?point.matrixTransform(matrix):point);
  }
 }catch{}}
 if(points.length){const xs=points.map(p=>p.x),ys=points.map(p=>p.y),x=Math.min(...xs),y=Math.min(...ys),w=Math.max(...xs)-x,h=Math.max(...ys)-y;
  if([x,y,w,h].every(Number.isFinite)&&w>0&&h>0)original.splice(0,4,x-18,y-18,w+36,h+36);
 }

 let viewport=original.slice(),fitted=original.slice(),drag=null,suppressClick=false;
 const controls=document.createElement('div');controls.className='canvas-controls';
 controls.setAttribute('role','group');controls.setAttribute('aria-label','图形视图操作');
 const zoomOut=el('button','−',controls),readout=el('span','100%',controls),zoomIn=el('button','+',controls),reset=el('button','适应',controls);
 zoomOut.setAttribute('aria-label','缩小');zoomIn.setAttribute('aria-label','放大');reset.setAttribute('aria-label','重置并适应视图');readout.className='canvas-scale';canvas.append(controls);
 function paintViewport(){svgs.forEach(s=>s.setAttribute('viewBox',viewport.join(' ')));readout.textContent=Math.round(fitted[2]/viewport[2]*100)+'%';}
 function fitViewport(){
  const ratio=surfaceRect().width/surfaceRect().height;
  let w=original[2]*1.08,h=original[3]*1.08;
  if(w/h<ratio)w=h*ratio;else h=w/ratio;
  fitted=[original[0]+original[2]/2-w/2,original[1]+original[3]/2-h/2,w,h];viewport=fitted.slice();paintViewport();
 }
 function zoomViewport(factor,px=.5,py=.5){
  const scale=Math.min(8,Math.max(.25,fitted[2]/viewport[2]*factor)),w=fitted[2]/scale,h=fitted[3]/scale;
  viewport=[viewport[0]+(viewport[2]-w)*px,viewport[1]+(viewport[3]-h)*py,w,h];paintViewport();
 }
 zoomOut.onclick=()=>zoomViewport(1/1.25);zoomIn.onclick=()=>zoomViewport(1.25);reset.onclick=fitViewport;
 // Embedded comparison panes can center selected records without navigating.
 canvas.addEventListener('archcoder-focus',event=>{
  const keys=event.detail?.keys||[];if(!keys.length){fitViewport();return;}
  const svg=svgs.find(s=>s.getBoundingClientRect().width>0);if(!svg)return;
  const points=[];
  for(const node of svg.querySelectorAll('[data-ref-key]'))if(keys.includes(node.dataset.refKey)){try{
   const box=node.getBBox(),matrix=svg.getScreenCTM().inverse().multiply(node.getScreenCTM());
   for(const [x,y] of [[box.x,box.y],[box.x+box.width,box.y],[box.x,box.y+box.height],[box.x+box.width,box.y+box.height]]){const point=svg.createSVGPoint();point.x=x;point.y=y;points.push(point.matrixTransform(matrix));}
  }catch{}}
  if(!points.length)return;
  const xs=points.map(p=>p.x),ys=points.map(p=>p.y),left=Math.min(...xs),top=Math.min(...ys),right=Math.max(...xs),bottom=Math.max(...ys),ratio=surfaceRect().width/surfaceRect().height;
  let w=Math.max(right-left+80,fitted[2]/1.2),h=Math.max(bottom-top+80,fitted[3]/1.2);
  if(w/h<ratio)w=h*ratio;else h=w/ratio;
  viewport=[(left+right-w)/2,(top+bottom-h)/2,w,h];paintViewport();
 });

 canvas.addEventListener('wheel',ev=>{
  if(ev.target.closest('.canvas-controls,.ac-legend'))return;
  ev.preventDefault();const b=surfaceRect();
  const delta=ev.deltaY*(ev.deltaMode===1?16:ev.deltaMode===2?surfaceRect().height:1);
  zoomViewport(Math.exp(-Math.max(-200,Math.min(200,delta))*.002),(ev.clientX-b.left)/b.width,(ev.clientY-b.top)/b.height);
 },{passive:false});
 canvas.addEventListener('pointerdown',ev=>{
  suppressClick=false;
  if(ev.button!==0||!ev.isPrimary||ev.target.closest('.canvas-controls,.ac-legend'))return;
  suppressClick=false;drag={id:ev.pointerId,x:ev.clientX,y:ev.clientY,box:viewport.slice(),moved:false};
 });
 canvas.addEventListener('pointermove',ev=>{
  if(!drag||ev.pointerId!==drag.id)return;
  const dx=ev.clientX-drag.x,dy=ev.clientY-drag.y;
  if(!drag.moved&&Math.hypot(dx,dy)<5)return;
  if(!drag.moved){drag.moved=true;canvas.setPointerCapture(ev.pointerId);canvas.classList.add('panning');}
  viewport=[drag.box[0]-dx*drag.box[2]/surfaceRect().width,drag.box[1]-dy*drag.box[3]/surfaceRect().height,drag.box[2],drag.box[3]];paintViewport();
 });
 function endPan(ev){if(!drag||ev.pointerId!==drag.id)return;suppressClick=drag.moved;drag=null;canvas.classList.remove('panning');if(canvas.hasPointerCapture(ev.pointerId))canvas.releasePointerCapture(ev.pointerId);}
 for(const event of ['pointerup','pointercancel','lostpointercapture'])canvas.addEventListener(event,endPan);
 canvas.addEventListener('click',ev=>{if(suppressClick){ev.preventDefault();ev.stopImmediatePropagation();suppressClick=false;}},true);
 canvas.addEventListener('keydown',ev=>{
  if(ev.target!==canvas)return;
  if(['+','=','-','0','ArrowLeft','ArrowRight','ArrowUp','ArrowDown'].includes(ev.key))ev.preventDefault();
  if(ev.key==='+'||ev.key==='=')zoomViewport(1.25);else if(ev.key==='-')zoomViewport(1/1.25);else if(ev.key==='0')fitViewport();
  else if(ev.key.startsWith('Arrow')){const step=viewport[2]*.05;viewport[0]+=ev.key==='ArrowLeft'?-step:ev.key==='ArrowRight'?step:0;viewport[1]+=ev.key==='ArrowUp'?-step:ev.key==='ArrowDown'?step:0;paintViewport();}
 });
 $('zoom').onchange=()=>{fitViewport();if($('zoom').value!=='fit')zoomViewport(Number($('zoom').value));};
 let previousSize=null;
 const surfaceObserver=new ResizeObserver(()=>{const size=[surfaceRect().width,surfaceRect().height];if(!size[0]||!size[1])return;
  if(!previousSize){fitViewport();}else if(size[0]!==previousSize[0]||size[1]!==previousSize[1]){
   const cx=viewport[0]+viewport[2]/2,cy=viewport[1]+viewport[3]/2,scale=fitted[2]/viewport[2];fitViewport();viewport=[cx-fitted[2]/scale/2,cy-fitted[3]/scale/2,fitted[2]/scale,fitted[3]/scale];paintViewport();
  }previousSize=size;
 });
 for(const svg of svgs)surfaceObserver.observe(svg.parentElement);

 function theme(dark){document.body.classList.toggle('dark',dark);$('theme').textContent=dark?'切换浅色':'切换深色';document.querySelectorAll('[data-entity-id]').forEach(markEntry);}try{theme(localStorage.getItem('bp-theme')==='dark');}catch{}
 $('theme').onclick=()=>{const dark=!document.body.classList.contains('dark');theme(dark);try{localStorage.setItem('bp-theme',dark?'dark':'light');}catch{}};
 function restore(){if($('drilldown').open)$('drilldown').close();updateUp();const id=new URLSearchParams(location.hash.slice(1)).get('entity');if(id&&data.entities[id])details(id,false);else{selected=null;document.body.classList.remove('detail-open');highlight([]);$('detail').replaceChildren();$('results').replaceChildren();}}
 function restoreNavigation(){restore();const drill=new URLSearchParams(location.hash.slice(1)).get('drill');if(!embedded&&drill&&data.entities[drill])showDrill(drill,false);if(embedded){const h=new URLSearchParams(location.hash.slice(1));parent.postMessage({type:'blueprint-view',view:current,entity:h.get('entity'),from_view:h.get('from_view'),from_entity:h.get('from_entity')},'*');}}
 addEventListener('popstate',restoreNavigation);addEventListener('pageshow',restoreNavigation);restoreNavigation();
})();
