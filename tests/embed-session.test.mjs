import test from "node:test";
import assert from "node:assert/strict";
import {makeApi} from "../frontend/src/api.ts";
import {watchEmbedContext} from "../frontend/src/embed-context.ts";
const originalNow=Date.now;
function setup(t){
  let now=1000000, renewCount=0;
  const cfg={accessToken:"old",expiresIn:900,mode:"drawer",draftNamespace:"identity:scope"};
  const events=[];
  const oldWindow=globalThis.window,oldFetch=globalThis.fetch;
  globalThis.window=new EventTarget();
  window.addEventListener("fc-embed-revoked",()=>events.push("revoked"));
  window.addEventListener("fc-embed-connection",e=>events.push(e.detail));
  window.FreshChatRenewSession=async()=>{renewCount++;return {...cfg,accessToken:"new"+renewCount};};
  const calls=[];
  globalThis.fetch=async(path,init)=>{calls.push({path,method:init.method||"GET",token:init.headers.get("Authorization")});return Response.json({ok:true});};
  Date.now=()=>now;
  t.after(()=>{Date.now=originalNow;globalThis.window=oldWindow;globalThis.fetch=oldFetch;});
  return {cfg,api:makeApi(cfg),events,calls,advance:ms=>{now+=ms;},renewals:()=>renewCount};
}
test("before expiry and after a suspended tab, renew once and keep same config",async t=>{
  const x=setup(t);
  await x.api.checkContext();assert.equal(x.renewals(),0);
  x.advance(12*60000);
  await Promise.all([x.api.checkContext(),x.api.list(),x.api.open("id")]);
  assert.equal(x.renewals(),1);assert.equal(x.cfg.accessToken,"new1");
  assert.ok(x.calls.slice(1).every(c=>c.token==="Bearer new1"));
  x.advance(40*60000);await x.api.checkContext();
  assert.equal(x.renewals(),2);assert.ok(!x.events.includes("revoked"));
});
test("expired read retries once; mutation is never replayed",async t=>{
  const x=setup(t);let reads=0,writes=0;
  globalThis.fetch=async(path,init)=>{
    if(init.method==="POST"){writes++;return Response.json({ok:false},{status:401});}
    reads++;return Response.json({ok:reads>1},{status:reads===1?401:200});
  };
  await x.api.checkContext();
  assert.equal(reads,2);assert.equal(x.renewals(),1);
  await assert.rejects(x.api.send("id","message","request"),/historii/);
  assert.equal(writes,1);assert.equal(x.renewals(),2);
});
test("deny changed scope, host logout or forbidden context",async t=>{
  const x=setup(t);x.advance(16*60000);
  window.FreshChatRenewSession=async()=>({...x.cfg,accessToken:"foreign",draftNamespace:"different"});
  await assert.rejects(x.api.list(),/oprávnění/);
  assert.equal(x.cfg.accessToken,undefined);assert.equal(x.calls.length,0);
  assert.ok(x.events.includes("revoked"));
});
test("host explicitly denies access",async t=>{
  const x=setup(t);x.advance(16*60000);
  window.FreshChatRenewSession=async()=>{throw Object.assign(Error("denied"),{status:403});};
  await assert.rejects(x.api.checkContext(),/oprávnění/);
  assert.ok(x.events.includes("revoked"));assert.equal(x.calls.length,0);
});
test("transient outage preserves scope and can recover",async t=>{
  const x=setup(t);x.advance(16*60000);
  const renew=window.FreshChatRenewSession;
  window.FreshChatRenewSession=async()=>{throw Error("network");};
  await assert.rejects(x.api.checkContext(),/nepodařilo/);
  assert.ok(x.events.includes("unavailable"));assert.ok(!x.events.includes("revoked"));
  window.FreshChatRenewSession=renew;
  await x.api.checkContext();assert.equal(x.cfg.accessToken,"new1");
});
test("renew waits until running mutation completes, never revokes live host reference",async t=>{
  const x=setup(t);
  let finish, started;
  const began=new Promise(resolve=>{started=resolve;});
  globalThis.fetch=async(path,init)=>{
    if(init.method==="POST"){started();return new Promise(resolve=>{finish=resolve;});}
    return Response.json({ok:true});
  };
  const mutation=x.api.send("id","message","request");
  await began;x.advance(12*60000);
  const check=x.api.checkContext();
  await Promise.resolve();await Promise.resolve();
  assert.equal(x.renewals(),0);
  finish(Response.json({ok:true,reply:"ok"}));
  await mutation;await check;
  assert.equal(x.renewals(),1);
});
test("server 403 never attempts silent renewal",async t=>{
  const x=setup(t);
  globalThis.fetch=async()=>Response.json({ok:false},{status:403});
  await assert.rejects(x.api.checkContext(),/oprávnění/);
  assert.equal(x.renewals(),0);assert.ok(x.events.includes("revoked"));
});

test("overlapping context checks share one request, never cache its result",async t=>{
  const x=setup(t);let finish,count=0;
  globalThis.fetch=async()=>{count++;return new Promise(resolve=>{finish=resolve;});};
  const a=x.api.checkContext(),b=x.api.checkContext(),c=x.api.checkContext();
  assert.equal(a,b);assert.equal(b,c);
  while(!finish)await Promise.resolve();
  assert.equal(count,1);finish(Response.json({ok:true}));await Promise.all([a,b,c]);
  finish=null;const next=x.api.checkContext();while(!finish)await Promise.resolve();
  assert.equal(count,2);finish(Response.json({ok:false},{status:403}));
  await assert.rejects(next,/oprávnění/);assert.ok(x.events.includes("revoked"));
});
test("failed heartbeat is not cached and subsequent request can recover",async t=>{
  const x=setup(t);let count=0;
  globalThis.fetch=async()=>{count++;return Response.json({ok:count>1},{status:count===1?503:200});};
  await assert.rejects(x.api.checkContext(),/HTTP 503/);
  await x.api.checkContext();assert.equal(count,2);
});

function heartbeatFixture(){
  const win=new EventTarget(),doc=new EventTarget();let tick=null,calls=0;
  doc.hidden=false;
  win.setInterval=(cb,ms)=>{assert.equal(ms,30000);tick=cb;return 5;};
  win.clearInterval=id=>{assert.equal(id,5);tick=null;};
  return {win,doc,check:async()=>{calls++;},tick:()=>tick?.(),count:()=>calls};
}
test("private host heartbeat pauses in hidden tabs and checks on resume",()=>{
  const x=heartbeatFixture();const stop=watchEmbedContext(x.check,true,x.win,x.doc);
  x.tick();assert.equal(x.count(),1);
  x.doc.hidden=true;x.doc.dispatchEvent(new Event("visibilitychange"));
  x.tick();x.win.dispatchEvent(new Event("focus"));x.win.dispatchEvent(new Event("online"));assert.equal(x.count(),1);
  x.doc.hidden=false;x.doc.dispatchEvent(new Event("visibilitychange"));assert.equal(x.count(),2);
  x.win.dispatchEvent(new Event("online"));x.tick();assert.equal(x.count(),4);
  stop();x.tick();x.win.dispatchEvent(new Event("focus"));x.doc.dispatchEvent(new Event("visibilitychange"));assert.equal(x.count(),4);
});
test("Advisor retains background heartbeat cadence",()=>{
  const x=heartbeatFixture();const stop=watchEmbedContext(x.check,false,x.win,x.doc);
  x.doc.hidden=true;x.tick();assert.equal(x.count(),1);stop();
});
