import test from "node:test";
import assert from "node:assert/strict";
import vm from "node:vm";
import fs from "node:fs";
const script=fs.readFileSync(new URL("../wordpress/fresh-advisor/bridge.js",import.meta.url),"utf8");
function boot(state){
  const events={},nodes={};
  function element(tag){return {tag,style:{},listeners:{},children:[],setAttribute(k,v){this[k]=v;},append(...x){this.children.push(...x);},prepend(...x){this.children.unshift(...x);},replaceChildren(...x){this.children=x;},addEventListener(k,v){this.listeners[k]=v;},remove(){this.removed=true;},focus(){},contentWindow:{postMessage(){}}};}
  const document={createElement:element,getElementById:()=>null,body:{append(...els){for(const e of els)nodes[e.id]=e;}}};
  const window={FreshAdvisorConfig:{siteId:"site-a",chatOrigin:"https://chat.freshcrackers.cz",ajax:"https://example.com/ajax",brand:{name:"Paja",claim:"Test",color:"#587900"},pageId:1},addEventListener(k,v){events[k]=v;}};
  window.top=window;
  const sessionStorage={getItem:k=>state.get(k)??null,setItem:(k,v)=>state.set(k,v)};
  vm.runInNewContext(script,{window,document,URL,location:{origin:"https://example.com",href:"https://example.com/page"},sessionStorage});
  return {events,launcher:nodes["fresh-advisor-launcher"],panel:nodes["fresh-advisor-panel"]};
}
test("navigation preserves open state, explicit close persists",()=>{
  const state=new Map();
  const first=boot(state);assert.equal(first.panel.hidden,true);
  first.launcher.listeners.click();assert.equal(first.panel.hidden,false);
  first.events.pagehide();assert.equal(state.get("fresh-advisor:open:site-a"),"1");
  const second=boot(state);assert.equal(second.panel.hidden,false);
  second.events.keydown({key:"Escape"});assert.equal(state.get("fresh-advisor:open:site-a"),"0");
  assert.equal(boot(state).panel.hidden,true);
});

test("advisor overlay is above community header",()=>{const {panel,launcher}=boot(new Map());assert.match(panel.style.cssText,/z-index:2147483647/);assert.match(panel.style.cssText,/left:auto;right:auto;right:0/);assert.match(launcher.style.cssText,/z-index:2147483646/);});
