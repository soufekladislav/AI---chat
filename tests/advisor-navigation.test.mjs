import test from "node:test";
import assert from "node:assert/strict";
import vm from "node:vm";
import fs from "node:fs";
const script=fs.readFileSync(new URL("../wordpress/fresh-advisor/bridge.js",import.meta.url),"utf8");
function boot(state,{theme="light",mobile=false,nav=false,viewport=null,fetcher=null,article=null,href="https://example.com/page",articleText=""}={}){
  const events={},nodes={},inlineButtons=[];
  function element(tag){return {tag,style:{},listeners:{},children:[],setAttribute(k,v){this[k]=v;},append(...x){this.children.push(...x);},prepend(...x){this.children.unshift(...x);},replaceChildren(...x){this.children=x;},addEventListener(k,v){this.listeners[k]=v;},removeEventListener(k){delete this.listeners[k];},remove(){this.removed=true;},focus(){this.focused=true;},contentWindow:{postMessage(){}}};}
  const document={createElement:element,getElementById:()=>null,addEventListener(k,v){events['document:'+k]=v;},documentElement:{lang:"cs-CZ"},querySelectorAll:selector=>selector==='[data-fresh-advisor-open]'?inlineButtons:articleText&&selector==="article .entry-content"?[{innerText:articleText,getClientRects:()=>[{}]}]:nav?[{getClientRects:()=>[{}],getBoundingClientRect:()=>({height:65,top:735,bottom:800})}]:[],body:{append(...els){for(const e of els)nodes[e.id]=e;}}};
  const window={FreshAdvisorConfig:{siteId:"site-a",chatOrigin:"https://chat.freshcrackers.cz",ajax:"https://example.com/ajax",brand:{name:"Paja",claim:"Test",color:"#587900",theme},pageId:1,article},innerHeight:800,matchMedia:()=>({matches:mobile}),addEventListener(k,v){events[k]=v;}};
  window.top=window;
  if(viewport)window.visualViewport={...viewport,addEventListener(){}};
  const navigated=[];const location={origin:"https://example.com",href,assign:url=>navigated.push(url),reload:()=>navigated.push(href)};
  const sessionStorage={getItem:k=>state.get(k)??null,setItem:(k,v)=>state.set(k,v),removeItem:k=>state.delete(k)};
  vm.runInNewContext(script,{window,document,URL,location,sessionStorage,fetch:fetcher,setTimeout,clearTimeout});
  return {events,navigated,inlineButtons,element,nodes,launcher:nodes["fresh-advisor-launcher"],panel:nodes["fresh-advisor-panel"]};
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

test("site theme and mobile launcher above visible community navigation",()=>{
  const dark=boot(new Map(),{theme:"dark",mobile:true,nav:true});
  assert.match(dark.panel.style.cssText,/background:#161616;color-scheme:dark/);
  assert.match(dark.launcher.style.bottom,/77px/);
  const light=boot(new Map(),{mobile:true});
  assert.match(light.panel.style.cssText,/background:#fff;color-scheme:light/);
  assert.match(light.launcher.style.bottom,/18px/);
  assert.equal(boot(new Map(),{nav:true}).launcher.style.bottom,"18px");
});

test("dark theme is carried to the frame before AJAX initialization",()=>{const a=boot(new Map(),{theme:"dark"});a.launcher.listeners.click();assert.match(a.panel.children[1].children[0].src,/&theme=dark&ui=0.2.15/);});

function linkEvent(app,kind,href,nonce="verified"){
  const source=app.panel.children[1].children[0].contentWindow,origin="https://chat.freshcrackers.cz";
  app.events.message({source,origin,data:{type:"fresh-advisor:ready",nonce:"verified"}});
  app.events.message({source,origin,data:{type:"fresh-advisor:link",nonce,kind,href}});
}
test("mobile internal link closes persistently, desktop keeps chat open",()=>{
  for(const mobile of [true,false]){
    const state=new Map(),a=boot(state,{mobile,viewport:{height:510,offsetTop:12}});
    a.launcher.listeners.click();
    assert.equal(a.panel.style.width,mobile?"100%":"min(100vw,460px)");
    assert.equal(a.panel.style.height,mobile?"510px":"100dvh");
    linkEvent(a,"internal","https://example.com/article");
    assert.deepEqual(a.navigated,["https://example.com/article"]);
    assert.equal(state.get("fresh-advisor:open:site-a"),mobile?"0":"1");
    assert.equal(a.panel.hidden,mobile);
  }
});
test("reject forged nonce and cross-origin internal links; close mobile after external native link",()=>{
  const state=new Map(),a=boot(state,{mobile:true});a.launcher.listeners.click();
  linkEvent(a,"internal","https://evil.example/");linkEvent(a,"internal","https://example.com/","wrong");
  assert.deepEqual(a.navigated,[]);assert.equal(a.panel.hidden,false);
  linkEvent(a,"external");assert.equal(a.panel.hidden,true);assert.equal(state.get("fresh-advisor:open:site-a"),"0");
});

test("reopening same page reuses authenticated iframe only after current session check",async()=>{
  let authorized=true;
  const fetcher=async(_url,options)=>{
    const data=JSON.parse(options.body);
    if(data.op==="init")return {status:200,ok:true,json:async()=>({ok:true,actor:"guest-a",config:{}})};
    assert.equal(data.actor,"guest-a");
    return {status:authorized?200:403,ok:authorized,json:async()=>({ok:authorized,authorization_verified:authorized})};
  };
  const state=new Map(),a=boot(state,{fetcher});a.launcher.listeners.click();
  const first=a.panel.children[1].children[0],source=first.contentWindow,origin="https://chat.freshcrackers.cz";
  await a.events.message({source,origin,data:{type:"fresh-advisor:ready",nonce:"test-nonce"}});
  await a.events.message({source,origin,data:{type:"fresh-advisor:rpc",nonce:"test-nonce",id:"init-1",op:"init"}});
  a.events.keydown({key:"Escape"});assert.equal(a.panel.hidden,true);assert.equal(first.removed,undefined);
  a.launcher.listeners.click();assert.equal(a.panel.hidden,true);
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(a.panel.hidden,false);assert.equal(a.panel.children[1].children[0],first);
  a.events.keydown({key:"Escape"});authorized=false;
  a.launcher.listeners.click();await new Promise(resolve=>setImmediate(resolve));
  assert.equal(first.removed,true);assert.notEqual(a.panel.children[1].children[0],first);
});

test("multiple shortcode buttons open a single existing panel and restore focus",()=>{
  const state=new Map(),a=boot(state);
  const first=a.element("button"),second=a.element("button");
  a.inlineButtons.push(first,second);
  const click=button=>a.events["document:click"]({target:{closest:()=>button},preventDefault(){}});
  click(first);
  assert.equal(a.panel.hidden,false);
  const iframe=a.panel.children[1].children[0];
  assert.equal(first["aria-expanded"],"true");
  assert.equal(second["aria-expanded"],"true");
  click(second);
  assert.equal(a.panel.children[1].children[0],iframe);
  a.events.keydown({key:"Escape"});
  assert.equal(first["aria-expanded"],"false");
  assert.equal(second["aria-expanded"],"false");
  assert.equal(second.focused,true);
  assert.equal(a.panel.hidden,true);
});


test("cold open starts WP bootstrap before iframe handshake; one init only",async()=>{
  let calls=0;
  const fetcher=async(_url,options)=>{
    const data=JSON.parse(options.body);assert.equal(data.op,"init");calls++;
    return {status:200,ok:true,json:async()=>({ok:true,actor:"guest-a",config:{}})};
  };
  const a=boot(new Map(),{mobile:true,viewport:{height:330,offsetTop:10},fetcher});
  assert.equal(calls,0);
  a.launcher.listeners.click();
  assert.equal(calls,1);
  assert.equal(a.panel.style.height,"330px");
  assert.equal(a.panel.style.maxHeight,"330px");
  assert.equal(a.panel.children[0].style.maxHeight,"22%");
  const source=a.panel.children[1].children[0].contentWindow,origin="https://chat.freshcrackers.cz";
  let delivered;source.postMessage=data=>{delivered=data;};
  await a.events.message({source,origin,data:{type:"fresh-advisor:ready",nonce:"test-nonce"}});
  await a.events.message({source,origin,data:{type:"fresh-advisor:rpc",nonce:"test-nonce",id:"init-1",op:"init"}});
  assert.equal(calls,1);assert.equal(delivered.result.ok,true);assert.equal(delivered.result.actor,undefined);
});

test("article listen stays in same document, validates actor/nonce/public URL, and returns visible text in one request",async()=>{
  const state=new Map(),origin="https://chat.freshcrackers.cz";let calls=0;
  const fetcher=async(_url,options)=>{const data=JSON.parse(options.body);if(data.op==="init")return {status:200,json:async()=>({ok:true,actor:"guest-a",config:{articleVoiceOneClick:true}})};calls++;assert.equal(data.actor,"guest-a");assert.equal(data.path,"/api/advisor/article");assert.equal(data.body.href,"https://example.com/article");return {status:200,json:async()=>({ok:true,article:{url:"https://example.com/article",title:"Title"}})};};
  const a=boot(state,{mobile:true,fetcher});a.launcher.listeners.click();const frame=a.panel.children[1].children[0],source=frame.contentWindow;let reply;source.postMessage=data=>{reply=data;};
  const event=(type,data={})=>a.events.message({origin,source,data:{type,nonce:"listen-nonce",...data}});
  await event("fresh-advisor:ready");await event("fresh-advisor:rpc",{id:"early",op:"article",data:{href:"https://example.com/article"}});assert.equal(calls,0);
  await event("fresh-advisor:rpc",{id:"init",op:"init"});assert.equal(reply.result.config.articleVoice,true);
  await event("fresh-advisor:rpc",{id:"bad",op:"article",data:{href:"https://evil.example/article"}});assert.equal(calls,0);
  await event("fresh-advisor:rpc",{id:"bad-nonce",op:"article",nonce:"wrong",data:{href:"https://example.com/article"}});assert.equal(calls,0);
  const pending=event("fresh-advisor:rpc",{id:"listen",op:"article",data:{href:"https://example.com/article"}});
  await new Promise(resolve=>setImmediate(resolve));const view=a.nodes["fresh-advisor-article"],reader=view.children[1];assert.equal(reader.src,"https://example.com/article");assert.equal(reader.sandbox,"allow-same-origin");assert.equal(a.panel.style.height,"48dvh");assert.equal(a.panel.children[1].children[0],frame);assert.deepEqual(a.navigated,[]);
  reader.contentWindow.location={href:"https://example.com/article"};reader.contentDocument={documentElement:{lang:"cs-CZ"},querySelectorAll:s=>s==="article .entry-content"?[{innerText:"Full visible article.",getClientRects:()=>[{}]}]:[]};reader.listeners.load();await pending;
  assert.equal(reply.result.article.text,"Full visible article.");assert.equal(calls,1);a.events.keydown({key:"Escape"});assert.equal(view.removed,true);
});
test("legacy redirect request does not navigate or prompt a second click",async()=>{const a=boot(new Map(),{fetcher:async()=>({status:200,json:async()=>({ok:true,actor:"guest-a",config:{}})})});a.launcher.listeners.click();const source=a.panel.children[1].children[0].contentWindow,origin="https://chat.freshcrackers.cz";await a.events.message({origin,source,data:{type:"fresh-advisor:ready",nonce:"test"}});await a.events.message({origin,source,data:{type:"fresh-advisor:rpc",nonce:"test",id:"init",op:"init"}});await a.events.message({origin,source,data:{type:"fresh-advisor:listen",nonce:"test",href:"https://example.com/article"}});assert.deepEqual(a.navigated,[]);});
