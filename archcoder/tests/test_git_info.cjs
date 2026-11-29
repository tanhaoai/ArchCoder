const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const source=fs.readFileSync(__dirname+'/../assets/templates/html/review.js','utf8');
const snippet=source.slice(source.indexOf('const sourceInfo='),source.indexOf('const warning='));
function render(base){
  const nodes=[];
  const el=(tag,text,parent,cls)=>{const node={tag,text,parent,cls};nodes.push(node);return node;};
  vm.runInNewContext(snippet,{base,toolbar:{},el});
  return nodes.map(n=>n.text||'').join('\n');
}
assert.match(render({}),/历史源码版本未记录/);
const info=render({source_inventory:{sources:{app:{git:{state:'available',head:'a'.repeat(40),branch:null,dirty:true}},assets:{git:{state:'not-repository'}},legacy:{}}},update:{strategy:'incremental'}});
assert.match(info,/分离 HEAD/);assert.match(info,/包含未提交改动/);assert.match(info,/非 Git 源码/);assert.match(info,/历史 Git 信息未记录/);assert.match(info,/增量检查/);
assert.match(render({source_inventory:{sources:{app:{git:{state:'unborn'}}}},update:{strategy:'full'}}),/完整分析/);
assert.match(render({source_inventory:{sources:{app:{git:{state:'unavailable'}}}}}),/Git 不可用/);
console.log('PASS: source provenance, dirty/detached/unborn/non-Git and legacy metadata display');
