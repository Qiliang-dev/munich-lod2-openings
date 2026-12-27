/* Exercise the exact script embedded in the built demo with a minimal DOM/canvas test double.
   Browser rendering and screen-reader behavior need separate manual verification. */
const assert=require("node:assert/strict"), fs=require("node:fs"), vm=require("node:vm"), path=require("node:path");
let nodes=new Map();
const ctx=new Proxy({}, {get:(target,key)=>key==="measureText"?(s=>({width:s.length*7})):()=>{},set:(target,key,value)=>true});
class Node {
 constructor(){this.events={};this.children=[];this.attributes={};this.width=800;this.height=500;this.value="0";this.classList={toggle(){}}}
 addEventListener(name,fn){this.events[name]=fn}
 append(x){this.children.push(x)}
 replaceChildren(...x){this.children=x}
 setAttribute(k,v){this.attributes[k]=v}
 getContext(){return ctx}
 focus(){}
 click(){if(!this.disabled)this.events.click?.()}
}
const document={getElementById(id){if(!nodes.has(id))nodes.set(id,new Node());return nodes.get(id)},createElement(){return new Node()}};
const html=fs.readFileSync(path.join(__dirname,"../examples/demo.html"),"utf8");
const script=html.match(/<script>([\s\S]*?)<\/script>/)[1];
const context=vm.createContext({document,console,Math,URL,Blob,setTimeout});
vm.runInContext(script,context);
const el=id=>nodes.get(id);
assert.match(el("status").textContent,/Receiving approach/);
el("next").click();el("next").click();
assert.match(el("status").textContent,/WAITING/);
assert.equal(el("next").disabled,true);
el("next").click();assert.match(el("status").textContent,/WAITING/);
el("gate").click();assert.match(el("status").textContent,/RELEASE PRESENT/);
el("next").click();assert.match(el("status").textContent,/storage bay/);
el("prev").click();assert.match(el("status").textContent,/WAITING/);
el("route").value="1";el("route").events.change();
assert.match(el("status").textContent,/Buffer approach/);
assert.equal(el("gate").disabled,true);
el("next").click();el("next").click();
assert.match(el("status").textContent,/End of review route/);
assert.equal(el("next").disabled,true);
console.log("Passed: rendered-state review, simulated release, previous step, route switch and end state.");
