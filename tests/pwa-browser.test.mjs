import test from "node:test";
import assert from "node:assert/strict";
import vm from "node:vm";
import fs from "node:fs";
const source=fs.readFileSync(new URL("../static/pwa.js",import.meta.url),"utf8");
function boot({standalone=false,ios=false,embedded=false}={}){
  const button={hidden:true,closest:()=>button};
  const wevents={},devents={},sevents={},children=[],media=[];
  let registered=0,updates=0,reloads=0,prompted=0;
  const document={readyState:"complete",hidden:false,body:{append(...els){children.push(...els);}},querySelectorAll:()=>[button],addEventListener:(n,f)=>devents[n]=f,createElement:()=>({style:{},setAttribute(){},addEventListener(){},append(...nodes){this.nodes=nodes;},remove(){},showModal(){this.open=true;}})};
  const sw={controller:{},addEventListener:(n,f)=>sevents[n]=f,register:async()=>{registered++;return {update:async()=>{updates++;}}}};
  const window={matchMedia:q=>{const m={matches:standalone&&q.includes("standalone"),addEventListener(n,f){this.listener=f;}};media.push(m);return m;},addEventListener:(n,f)=>wevents[n]=f,isSecureContext:true,setInterval(){}};
  window.top=embedded?{}:window;
  const navigator={standalone:ios,serviceWorker:sw,userAgent:ios?"iPhone Safari":"Chrome"};
  vm.runInNewContext(source,{window,navigator,document,MutationObserver:class{constructor(f){this.f=f;}observe(){}},location:{reload(){reloads++;}},confirm:()=>true});
  return {button,window,wevents,devents,sevents,media,children,get registered(){return registered;},get updates(){return updates;},get reloads(){return reloads;},get prompted(){return prompted;},prompt(){wevents.beforeinstallprompt({preventDefault(){},prompt:async()=>{prompted++;},userChoice:Promise.resolve({outcome:"accepted"})});},click(){devents.click({target:button,preventDefault(){}});}};
}
test("browser install prompt and installed event",async()=>{
  const b=boot();await Promise.resolve();
  assert.equal(b.button.hidden,false);assert.equal(b.registered,1);
  b.prompt();b.click();await Promise.resolve();
  assert.equal(b.prompted,1);b.wevents.appinstalled();assert.equal(b.button.hidden,true);
});
test("standalone, iOS and embedded do not show install button",()=>{
  for(const options of [{standalone:true},{ios:true},{embedded:true}]){
    const b=boot(options);assert.equal(b.button.hidden,true);
    if(options.embedded)assert.equal(b.registered,0);
  }
});
test("update announces, never reloads automatically",async()=>{
  const b=boot();await new Promise(resolve=>setImmediate(resolve));
  assert.equal(b.updates,1);
  b.sevents.controllerchange();assert.equal(b.children.length,1);
  assert.equal(b.reloads,0);
  b.children[0].nodes[1].onclick();assert.equal(b.reloads,1);
});
test("fallback opens guide and late native event makes retry available",async()=>{
  const b=boot();b.click();const dialog=b.children[0];assert.equal(dialog.open,true);
  const retry=dialog.nodes[2];assert.equal(retry.hidden,true);
  b.prompt();assert.equal(retry.hidden,false);retry.onclick();await Promise.resolve();
  assert.equal(b.prompted,1);
});
