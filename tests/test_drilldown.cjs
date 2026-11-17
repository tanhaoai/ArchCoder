const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const source=fs.readFileSync(__dirname+'/../assets/templates/html/navigation.js','utf8');
const data={entities:{app:{},worker:{},leaf:{},instance:{instance_of:'app'}},views:{overview:{id:'overview',kind:'container'},components:{id:'components',kind:'component',focus_entity:'app'},code:{id:'code',kind:'class',focus_entity:'worker'},unrelated:{id:'unrelated',kind:'component',focus_entity:'elsewhere',entity_refs:['app','worker']}}};
const ctx=vm.createContext({data,current:'overview'});
vm.runInContext(source.slice(source.indexOf(' function internalViews'),source.indexOf(' const embedded=')),ctx);
const ids=id=>Array.from(vm.runInContext(`internalViews('${id}').map(v=>v.id)`,ctx));
assert.deepEqual(ids('app'),['components']);assert.deepEqual(ids('instance'),['components']);assert.deepEqual(ids('worker'),['code']);assert.deepEqual(ids('leaf'),[]);
ctx.current='components';assert.deepEqual(ids('app'),[]);
console.log('PASS: container scope, component code scope, instance identity, leaf no-op, unrelated views excluded, no self recursion');
ctx.data.home='home';ctx.data.entry='app';ctx.data.entities.app.views=['components'];ctx.current='home';
assert.equal(vm.runInContext("canEnter('app')",ctx),true);
delete ctx.data.views.components;
assert.equal(vm.runInContext("canEnter('app')",ctx),false,'home entry without actual container destination is inert');
ctx.data.entities.app.views.push('overview');
assert.equal(vm.runInContext("entryView('app')",ctx),'overview');
assert.equal(vm.runInContext("canEnter('leaf')",ctx),false);
function node(id){return {dataset:{entityId:id},attrs:{tabindex:'0',role:'button'},classes:new Set(),tagName:'BUTTON',classList:{toggle(k,on){on?this.owner.classes.add(k):this.owner.classes.delete(k);}},setAttribute(k,v){this.attrs[k]=v;},removeAttribute(k){delete this.attrs[k];}};}
for(const [id,active] of [['app',true],['leaf',false]]){const n=node(id);n.classList.owner=n;ctx.n=n;vm.runInContext('markEntry(n)',ctx);assert.equal(n.classes.has('drillable-entity'),active);assert.equal(n.classes.has('leaf-entity'),!active);assert.equal(n.attrs.tabindex,active?'0':undefined);assert.equal(n.disabled===true,!active);assert.match(n.attrs['aria-label'],active?/可进入/:/无下一级/);}
console.log('PASS: visual affordance matches real destinations, leaf state and keyboard semantics');
