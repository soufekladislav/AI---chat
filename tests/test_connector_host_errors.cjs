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
  const ready=()=>events.get('message')({origin:'https://chat.freshcrackers.cz',source:frame.contentWindow,data:{type:'fresh-chat:ready',nonce:'test'}});
  return {container,errors,frame,mounted,ready,timers};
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
