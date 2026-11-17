/* Offline source presentation, including older baselines with prefixed excerpts. */
(()=>{'use strict';
function lines(ev){
 if(Array.isArray(ev.excerpt_lines))return ev.excerpt_lines;
 const start=Number(ev.excerpt_start||ev.line||1);
 return String(ev.excerpt||'').split('\n').map((text,i)=>{const number=start+i,prefix=number+': ';return {number,text:text.startsWith(prefix)?text.slice(prefix.length):text};});
}
async function copy(text,control){
 try{if(navigator.clipboard?.writeText)await navigator.clipboard.writeText(text);else throw Error('fallback');}
 catch{const area=document.createElement('textarea');area.value=text;area.style.cssText='position:fixed;left:-10000px';document.body.append(area);area.select();const ok=document.execCommand('copy');area.remove();if(!ok){control.textContent='复制失败，请选择代码复制';return;}}
 const label=control.textContent;control.textContent='已复制';setTimeout(()=>control.textContent=label,1500);
}
function selectionCopy(view){
 view.addEventListener('copy',event=>{
  const selection=getSelection();if(!selection?.rangeCount||selection.isCollapsed)return;
  const range=selection.getRangeAt(0);
  if(!view.contains(range.startContainer)||!view.contains(range.endContainer))return;
  const parts=[];
  for(const code of view.querySelectorAll('.ac-source-text')){
   if(!range.intersectsNode(code))continue;
   const selected=document.createRange();selected.selectNodeContents(code);
   if(range.compareBoundaryPoints(Range.START_TO_START,selected)>0)selected.setStart(range.startContainer,range.startOffset);
   if(range.compareBoundaryPoints(Range.END_TO_END,selected)<0)selected.setEnd(range.endContainer,range.endOffset);
   parts.push(selected.toString());
  }
  if(parts.length){event.preventDefault();event.clipboardData.setData('text/plain',parts.join('\n'));}
 });
}
function render(ev,parent){
 const entries=lines(ev),tools=document.createElement('div');tools.className='ac-source-tools';parent.append(tools);
 const view=document.createElement('div');view.className='ac-source';view.tabIndex=0;view.setAttribute('aria-label','源码片段');
 const table=document.createElement('div');table.className='ac-source-table';view.append(table);
 for(const entry of entries){const row=document.createElement('div');row.className='ac-source-row';const number=document.createElement('span');number.className='ac-source-number';number.textContent=entry.number;number.setAttribute('aria-hidden','true');const code=document.createElement('code');code.className='ac-source-text';code.textContent=entry.text;row.append(number,code);table.append(row);}
 for(const [label,action] of [['自动换行',b=>{b.setAttribute('aria-pressed',String(view.classList.toggle('is-wrapped')));}],['复制代码',b=>copy(entries.map(l=>l.text).join('\n'),b)]]){const b=document.createElement('button');b.type='button';b.textContent=label;if(label==='自动换行')b.setAttribute('aria-pressed','false');b.onclick=()=>action(b);tools.append(b);}
 parent.append(view);selectionCopy(view);return view;
}
window.ArchCoderSource={lines,render,copy,selectionCopy};
})();
