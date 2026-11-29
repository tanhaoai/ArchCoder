const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const source=fs.readFileSync(__dirname+'/../assets/templates/html/navigation.js','utf8');
const data={entities:{app:{},worker:{},leaf:{},instance:{instance_of:'app'}},views:{overview:{id:'overview',kind:'container'},components:{id:'components',kind:'component',focus_entity:'app'},code:{id:'code',kind:'class',focus_entity:'worker'},unrelated:{id:'unrelated',kind:'component',focus_entity:'elsewhere',entity_refs:['app','worker']}}};
const ctx=vm.createContext({data,current:'overview'});
vm.runInContext(source.slice(source.indexOf(' function internalViews'),source.indexOf(' const embedded=')),ctx);
const ids=id=>Array.from(vm.runInContext(`internalViews('${id}').map(v=>v.id)`,ctx));
assert.deepEqual(ids('app'),['components']);assert.deepEqual(ids('instance'),['components']);assert.deepEqual(ids('worker'),['code']);assert.deepEqual(ids('leaf'),[]);
ctx.current='components';assert.deepEqual(ids('app'),[]);
data.views.execution={id:'execution',kind:'langgraph',focus_entity:'worker',parent_view:'components'};
assert.deepEqual(ids('worker'),['code','execution']);
ctx.current='overview';assert.deepEqual(ids('worker'),['code']);
ctx.data.entities.store={};
ctx.data.views.schema={id:'schema',kind:'er',parent_entity:'store',parent_view:'overview'};
assert.deepEqual(ids('store'),['schema']);
ctx.current='components';assert.deepEqual(ids('store'),[]);
console.log('PASS: container scope, component code scope, instance identity, leaf no-op, unrelated views excluded, no self recursion');
ctx.data.home='home';ctx.data.entry='app';ctx.data.entities.app.views=['components'];ctx.current='home';
assert.equal(vm.runInContext("canEnter('app')",ctx),true);
delete ctx.data.views.components;
assert.equal(vm.runInContext("canEnter('app')",ctx),false,'home entry without actual container destination is inert');
ctx.data.entities.app.views.push('overview');
assert.equal(vm.runInContext("entryView('app')",ctx),'overview');
assert.equal(vm.runInContext("canEnter('leaf')",ctx),false);
ctx.data.views.secondary={id:'secondary',kind:'container',parent_view:'home',parent_entity:'other'};
ctx.data.views.owned={id:'owned',kind:'container',parent_view:'home',parent_entity:'app'};
ctx.data.entities.app.views.unshift('secondary','owned');
assert.equal(vm.runInContext("entryView('app')",ctx),'owned');
function node(id){return {dataset:{entityId:id},attrs:{tabindex:'0',role:'button'},classes:new Set(),tagName:'BUTTON',classList:{toggle(k,on){on?this.owner.classes.add(k):this.owner.classes.delete(k);}},setAttribute(k,v){this.attrs[k]=v;},removeAttribute(k){delete this.attrs[k];}};}
for(const [id,active] of [['app',true],['leaf',false]]){const n=node(id);n.classList.owner=n;ctx.n=n;vm.runInContext('markEntry(n)',ctx);assert.equal(n.classes.has('drillable-entity'),active);assert.equal(n.classes.has('leaf-entity'),!active);assert.equal(n.attrs.tabindex,active?'0':undefined);assert.equal(n.disabled===true,!active);assert.match(n.attrs['aria-label'],active?/可进入/:/无下一级/);}
console.log('PASS: visual affordance matches real destinations, leaf state and keyboard semantics');

// Workspace review must not turn a non-expandable entity into an interactive button.
ctx.data.workflow={};
const external=node('leaf');external.classList.owner=external;ctx.external=external;
vm.runInContext('markEntry(external)',ctx);
assert.equal(external.attrs['aria-disabled'],'true');
assert.equal(external.attrs.tabindex,undefined);
assert.equal(external.disabled,true);

ctx.data.views.schema.kind='er';ctx.current='schema';
ctx.data.workflow.current={records:{'entity:store':{semantic:{data_model:{kind:'table'}}}}};
const table=node('store');ctx.table=table;table.classList.owner=table;
vm.runInContext('markEntry(table)',ctx);
assert.equal(table.attrs.tabindex,'0');
assert.equal(table.attrs['aria-disabled'],undefined);
assert.equal(table.classes.has('leaf-entity'),false);

// Storage and alternate owner projections share the compiler's checked targets.
ctx.current='overview';
ctx.data.drill_targets={overview:{store:['schema'],worker:['code','execution']}};
assert.deepEqual(ids('store'),['schema']);
assert.deepEqual(ids('worker'),['code','execution']);
const store=node('store');store.classList.owner=store;ctx.store=store;
vm.runInContext('markEntry(store)',ctx);
assert.match(store.attrs['aria-label'],/可进入数据模型/);

ctx.data.views.store_interface={id:'store_interface',kind:'component',dependency_interfaces:[{consumer:'worker'}]};
ctx.data.drill_targets.overview.store=['store_interface','schema'];
vm.runInContext('markEntry(store)',ctx);
assert.match(store.attrs['aria-label'],/可进入项目接口与数据模型/);
ctx.data.drill_targets.overview.store=['store_interface'];
vm.runInContext('markEntry(store)',ctx);
assert.match(store.attrs['aria-label'],/可进入项目使用的接口/);
