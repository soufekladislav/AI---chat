const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const source=fs.readFileSync('static/fresh-chat-connector.js','utf8');
function harness(fetchImpl){
  const events=new Map(),timers=new Map();let seq=0,frame=null;
  class Element{
    constructor(){this.style={};this.children=[];this.textContent='';}
    replaceChildren(...children){this.children=children;}
    remove(){this.removed=true;}
  }
  const win={addEventListener:(k,fn)=>events.set(k,fn),removeEventListener:k=>events.delete(k)};
  const document={currentScript:{src:'https://chat.freshcrackers.cz/static/fresh-chat-connector.js'},
    createElement(tag){const e=new Element();if(tag==='iframe'){frame=e;e.contentWindow={postMessage:(data,origin)=>{e.sent={data,origin};}};}return e;}};
  vm.runInNewContext(source,{window:win,document,URL,HTMLElement:Element,location:{origin:'https://host.example'},
    AbortController,fetch:fetchImpl,setTimeout:fn=>{timers.set(++seq,fn);return seq;},clearTimeout:id=>timers.delete(id)});
  const container=new Element(),errors=[];
  const mounted=win.FreshChatConnector.mount({container,appCode:'karel',grantUrl:'/fresh-chat/bootstrap',mode:'drawer',onError:e=>errors.push(e)});
  const message=(type='fresh-chat:ready',nonce='a'.repeat(64),origin='https://chat.freshcrackers.cz',sender=frame.contentWindow)=>events.get('message')?.({origin,source:sender,data:{type,nonce}});
  const ready=()=>message();
  return {container,errors,frame,mounted,ready,message,timers};
}
test('specific machine error, no upstream secret text',async()=>{
  const h=harness(async()=>({ok:false,status:503,json:async()=>({code:'billing_changed',error:'SECRET'})}));
  await h.ready();
  assert.equal(h.errors[0].code,'billing_changed');assert.equal(h.errors[0].status,503);
  assert.ok(h.frame.removed);assert.ok(!h.container.textContent.includes('SECRET'));h.mounted.destroy();
});
test('grant reaches only the registered iframe origin',async()=>{
  const h=harness(async()=>({ok:true,status:200,json:async()=>({grant:'test-grant'})}));
  await h.ready();assert.equal(h.frame.sent.origin,'https://chat.freshcrackers.cz');
  assert.equal(h.frame.sent.data.grant,'test-grant');assert.equal(h.errors.length,0);h.mounted.destroy();
});
test('malformed response and timeout have stable codes',async()=>{
  const h=harness(async()=>({ok:false,status:403,json:async()=>{throw Error('SECRET');}}));
  await h.ready();assert.equal(h.errors[0].code,'host_response_invalid');h.mounted.destroy();
  const t=harness(async()=>{throw Error('not called');});
  [...t.timers.values()][0]();assert.equal(t.errors[0].code,'frame_timeout');t.mounted.destroy();
});

test('renew requires registered origin, current iframe and valid fresh nonce',async()=>{
  const requests=[];const h=harness(async(url,init)=>{requests.push(JSON.parse(init.body));return {ok:true,status:200,json:async()=>({grant:'grant-'+requests.length})};});
  await h.message('fresh-chat:renew','b'.repeat(64));assert.equal(requests.length,0);
  await h.message('fresh-chat:ready','bad');assert.equal(requests.length,0);
  await h.ready();assert.equal(requests.length,1);
  await h.message('fresh-chat:renew','b'.repeat(64),'https://other.example');
  await h.message('fresh-chat:renew','b'.repeat(64),'https://chat.freshcrackers.cz',{});
  assert.equal(requests.length,1);
  await h.message('fresh-chat:renew','b'.repeat(64));assert.equal(requests.length,2);
  assert.equal(h.frame.sent.data.grant,'grant-2');assert.equal(h.frame.sent.data.nonce,'b'.repeat(64));
  assert.deepEqual(requests[0].context,requests[1].context);assert.equal(h.frame.removed,undefined);
  h.mounted.destroy();await h.message('fresh-chat:renew','c'.repeat(64));assert.equal(requests.length,2);
});
test('renewal denial returns correlated error without destroying iframe or leaking details',async()=>{
  let count=0;const h=harness(async()=>++count===1?{ok:true,status:200,json:async()=>({grant:'initial'})}:{ok:false,status:403,json:async()=>({error:'SECRET'})});
  await h.ready();await h.message('fresh-chat:renew','b'.repeat(64));
  assert.equal(h.frame.sent.data.type,'fresh-chat:grant-error');assert.equal(h.frame.sent.data.status,403);
  assert.equal(h.frame.sent.data.nonce,'b'.repeat(64));assert.ok(!JSON.stringify(h.frame.sent).includes('SECRET'));
  assert.equal(h.frame.removed,undefined);h.mounted.destroy();
});
