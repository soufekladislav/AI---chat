import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import vm from "node:vm";

const read = path => readFileSync(new URL("../"+path,import.meta.url),"utf8");
const feedScript=read("static/news.js");
const detailScript=read("static/news-article.js");

function element(tag="div"){
  return {
    tag,children:[],dataset:{},events:{},attributes:{},hidden:false,textContent:"",
    classList:{add(){}},
    append(...nodes){this.children.push(...nodes);},
    replaceChildren(){this.children=[];},
    get childElementCount(){return this.children.length;},
    addEventListener(name,fn){this.events[name]=fn;},
    setAttribute(name,value){this.attributes[name]=value;},
    querySelectorAll(){return [];},
    remove(){},
  };
}
const flush=()=>new Promise(resolve=>setImmediate(resolve));

test("Czech and foreign headlines and thumbnails link straight to publisher; AI remains separate",async()=>{
  const root=element();root.dataset={view:"feed",auth:"1",csrf:"test",category:"Sport",page:"0"};
  const list=element(),status=element(),more=element(),reload=element();
  const ids={"fn-list":list,"fn-status":status,"fn-more":more,"fn-reload":reload};
  const items=[
    {title:"Český titulek",url:"https://example.com/cs",language:"cs",source:"CZ",media:"example.com",click_token:"one",article_token:"a"},
    {title:"Foreign headline",title_cs:"Překlad titulku",url:"https://example.org/en",language:"en",source:"EN",media:"example.org",click_token:"two",article_token:"b"},
  ];
  const requests=[];
  const location={pathname:"/news",search:"?category=Sport",href:"/news?category=Sport"};
  const context={document:{querySelector:()=>root,getElementById:id=>ids[id],createElement:tag=>element(tag)},URL,URLSearchParams,location,
    fetch:async(path,options)=>{requests.push({path,options});return{ok:true,json:async()=>path==="/api/news/bookmarks"?{urls:[],favorites:[]}:{items,unavailable:0,more:false}};}};
  vm.runInNewContext(feedScript,context);
  await flush();
  assert.equal(list.children.length,2);
  for(const [i,card] of list.children.entries()){
    const [thumb,body]=card.children;
    const headline=body.children.find(n=>n.className==="fn-title");
    for(const link of [thumb,headline]){
      assert.equal(link.href,items[i].url);
      assert.equal(link.target,"_blank");
      assert.equal(link.rel,"noopener noreferrer");
    }
    const actions=body.children.find(n=>n.className==="fn-actions");
    const ask=actions.children.find(n=>n.textContent==="Zeptat se");
    await ask.events.click();
    assert.ok(location.href.startsWith("/news/article#"));
    assert.equal(JSON.parse(decodeURIComponent(location.href.split("#")[1])).token,items[i].article_token);
    assert.equal(JSON.parse(decodeURIComponent(location.href.split("#")[1])).back,"/news?category=Sport");
  }
  assert.equal(requests.filter(r=>r.path==="/api/news/click").length,0,"Rendering or opening AI is not a publisher click");
  const [thumb,body]=list.children[0].children;
  body.children.find(n=>n.className==="fn-title").events.click();
  thumb.events.auxclick({button:1});
  assert.equal(requests.filter(r=>r.path==="/api/news/click").length,2);
});

test("AI detail does not embed or contact publisher and counts explicit original click only",()=>{
  const ids={};for(const id of ["fn-article","fn-original","fn-article-status","fn-article-title","fn-back"])ids[id]=element();
  ids["fn-article"].dataset={ai:"0",auth:"1"};
  const info={url:"https://example.com/article",source:"Example",title:"Headline",back:"/news?category=Sport",click:"abc"};
  const requests=[];
  vm.runInNewContext(detailScript,{document:{getElementById:id=>ids[id]},location:{hash:"#"+encodeURIComponent(JSON.stringify(info)),origin:"https://chat.example.com",pathname:"/news/article"},URL,history:{replaceState(){}},fetch:async(path,options)=>{requests.push({path,options});return{ok:true};}});
  assert.equal(ids["fn-original"].href,info.url);
  assert.equal(ids["fn-back"].href,info.back);
  assert.equal(requests.length,0);
  ids["fn-original"].events.click();
  assert.equal(requests.length,1);
  assert.equal(requests[0].path,"/api/news/click");
  assert.doesNotMatch(read("templates/news_article.html"),/<iframe\b/i);
  assert.match(read("templates/news.html"),/href="\{\{ item.url \}\}" target="_blank" rel="noopener noreferrer"/);
});


test("feed renders original immediately and sequential signed batches replace titles",async()=>{
  const root=element();root.dataset={view:"feed",auth:"0",category:"Sport",page:"0"};
  const list=element(),status=element(),more=element(),reload=element();
  const ids={"fn-list":list,"fn-status":status,"fn-more":more,"fn-reload":reload};
  const items=[{title:"Original",url:"https://example.com/a",language:"en",source:"EN",media:"example.com"}];
  let release,requests=[];
  const gate=new Promise(resolve=>{release=resolve;});
  const context={document:{querySelector:()=>root,getElementById:id=>ids[id],createElement:tag=>element(tag)},URL,URLSearchParams,location:{pathname:"/news",search:""},
    fetch:async(path,options)=>{
      if(path==="/api/news/headlines"){
        requests.push(JSON.parse(options.body).batch);
        await gate;
        return {ok:true,json:async()=>({state:"translated",items:[{url:items[0].url,title:"Original",title_cs:"Český překlad"}]})};
      }
      return {ok:true,json:async()=>({items,translation_batches:["signed-one","signed-two"],unavailable:0,more:false})};
    }};
  vm.runInNewContext(feedScript,context);
  await flush();
  const [thumb,body]=list.children[0].children;
  const title=body.children.find(n=>n.className==="fn-title");
  assert.equal(title.textContent,"Original");
  assert.deepEqual(requests,["signed-one"]);
  release();await flush();
  assert.equal(title.textContent,"Český překlad");
  assert.equal(title.href,items[0].url);
  assert.deepEqual(requests,["signed-one","signed-two"]);
});
