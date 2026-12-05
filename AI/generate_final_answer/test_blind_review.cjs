// Verify the self-contained review UI logic without a browser dependency.
const fs = require('fs'), vm = require('vm'), assert = require('assert');
const html = fs.readFileSync(process.argv[2], 'utf8');
const raw = html.match(/<script id="data" type="application\/json">([\s\S]*?)<\/script>/)[1];
const script = html.match(/<script>([\s\S]*?)<\/script>/)[1];
const data = JSON.parse(raw), elements = {}, storage = {};
for (const id of ['data','saveStatus','status','progress','query','reveal','results','meta','worry','cards','prev','next','nextTodo','export','import','file']) {
  elements[id] = {textContent:id==='data'?raw:'', innerHTML:'', hidden:id==='results', value:'', style:{}};
}
const context = {
  document:{getElementById:id=>elements[id],querySelector:s=>elements[s.slice(1)]},
  localStorage:{getItem:k=>storage[k]||null,setItem:(k,v)=>storage[k]=v},
  window:{scrollTo(){}}, alert(){}, setTimeout(){}, console,
};
vm.createContext(context); vm.runInContext(script,context);
assert(elements.reveal.disabled);
assert(elements.results.hidden);
assert(!Object.values(data.names).some(name=>elements.cards.innerHTML.includes(name)));
assert.strictEqual((elements.cards.innerHTML.match(/<article /g)||[]).length,3);
vm.runInContext(`
for(const row of D.rows)for(const c of row.cards)update(c.id,{verdict:'deliverable'});
`,context);
assert(!elements.reveal.disabled);
assert(elements.results.hidden, 'must not auto-reveal after last rating');
elements.reveal.onclick();
assert(!elements.results.hidden);
for (const stats of Object.values(vm.runInContext('calculate()',context))) {
  assert.strictEqual(stats.deliverable,data.rows.length);
}
vm.runInContext("update(D.rows[0].cards[0].id,{verdict:'unsure'});",context);
assert(elements.reveal.disabled);
assert(elements.results.hidden);
vm.runInContext("update(D.rows[0].cards[0].id,{verdict:'inappropriate',issues:['forced_metaphor'],note:'test'});",context);
const exported = vm.runInContext('recordArray()',context);
assert.strictEqual(exported.length,data.rows.length*3);
assert(exported.find(r=>r.card_id===data.rows[0].cards[0].id).after_results_revealed);
vm.runInContext('records=validateRecords(recordArray());render();',context);
assert.throws(()=>vm.runInContext("validateRecords([{card_id:'invalid',verdict:'deliverable',issues:[],note:''}])",context));
assert.throws(()=>vm.runInContext('validateRecords([recordArray()[0],recordArray()[0]])',context));
assert.throws(()=>vm.runInContext("validateRecords([{...recordArray()[0],verdict:'invalid'}])",context));
console.log(`Verified ${data.rows.length} queries: hidden identity, completion lock, reveal, re-lock, aggregation, record round trip, invalid imports.`);
