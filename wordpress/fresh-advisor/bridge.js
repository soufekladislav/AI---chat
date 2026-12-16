/* First-party browser relay: never holds Engine or service keys. */
(()=>{
"use strict";
const cfg=window.FreshAdvisorConfig;
if(!cfg||!cfg.siteId||cfg.chatOrigin!=="https://chat.freshcrackers.cz"||window.top!==window||document.getElementById("fresh-advisor-launcher"))return;
const ajax=new URL(cfg.ajax,location.href);if(ajax.origin!==location.origin)return;
const color=/^#[0-9a-f]{6}$/i.test(cfg.brand.color)?cfg.brand.color:"#587900";
const side=cfg.brand.position==="left"?"left":"right",width=Math.max(360,Math.min(640,Number(cfg.brand.width)||460));
const rgb=[1,3,5].map(i=>parseInt(color.slice(i,i+2),16)/255).map(v=>v<=.04045?v/12.92:Math.pow((v+.055)/1.055,2.4));const ink=.2126*rgb[0]+.7152*rgb[1]+.0722*rgb[2]>.179?"#17251a":"#fff";
const dark=cfg.brand.theme==="dark";
// Keep the verified chat frame mounted while the selected public article loads.
let articleCompact=false,articleView=null,articleCancel=null,articleGeneration=0;
try{sessionStorage.removeItem("fresh-advisor:listen:"+cfg.siteId);}catch{}
function sameArticle(a,b){
  try{const x=new URL(a),y=new URL(b);return x.origin===y.origin&&x.pathname.replace(/\/+$/,"")===y.pathname.replace(/\/+$/,"")&&x.search===y.search;}catch{return false;}
}
function extractArticle(doc,title){
  const selectors=[".elementor-widget-theme-post-content","main article .wp-block-post-content","article .wp-block-post-content","article .entry-content","article .post-content","main .wp-block-post-content",".entry-content"];
  for(const selector of selectors){
    const matches=Array.from(doc.querySelectorAll(selector)).filter(el=>el.getClientRects().length&&typeof el.innerText==="string"&&el.innerText.trim());
    if(matches.length!==1)continue;
    const text=matches[0].innerText.trim();
    if(text.length>100000)throw Error("Článek je příliš dlouhý pro předčítání.");
    return {title,text,lang:doc.documentElement?.lang||"cs-CZ"};
  }
  throw Error("Text veřejného článku se nepodařilo načíst.");
}
const launcher=document.createElement("button"),panel=document.createElement("section"),header=document.createElement("header"),close=document.createElement("button"),body=document.createElement("div");
launcher.id="fresh-advisor-launcher";launcher.type="button";launcher.textContent=cfg.brand.name;launcher.style.cssText="position:fixed;bottom:18px;"+side+":18px;z-index:2147483646!important;padding:12px 18px;border:0;border-radius:28px;display:flex;align-items:center;gap:8px;color:"+ink+";font:600 14px system-ui;cursor:pointer;box-shadow:0 3px 14px #0004;background:"+color;
if(cfg.brand.launcherHtml){launcher.innerHTML=cfg.brand.launcherHtml;launcher.style.padding="0";launcher.style.background="transparent";launcher.style.boxShadow="none";launcher.setAttribute("aria-label",cfg.brand.name+" – otevřít chat");}
else if(cfg.brand.avatar){const img=document.createElement("img");img.src=cfg.brand.avatar;img.alt="";img.width=36;img.height=36;img.style.cssText="border-radius:50%;object-fit:cover";launcher.prepend(img);}
launcher.setAttribute("aria-expanded","false");launcher.setAttribute("aria-controls","fresh-advisor-panel");
panel.id="fresh-advisor-panel";panel.setAttribute("role","dialog");panel.setAttribute("aria-label",cfg.brand.name);panel.hidden=true;panel.style.cssText="position:fixed;top:0;bottom:0;left:auto;right:auto;"+side+":0;width:min(100vw,"+width+"px);height:100vh;height:100dvh;z-index:2147483647!important;margin:0;padding:0;border:0;background:"+(dark?"#161616":"#fff")+";color-scheme:"+(dark?"dark":"light")+";box-shadow:-5px 0 24px #0003;display:none;flex-direction:column;overflow:hidden";
header.style.cssText="display:flex;align-items:center;justify-content:space-between;padding:10px 14px;color:"+ink+";font:600 14px system-ui;background:"+color;
if(cfg.brand.headerHtml){const custom=document.createElement("div");custom.style.cssText="flex:1;min-width:0;overflow-wrap:anywhere";custom.innerHTML=cfg.brand.headerHtml;header.append(custom);}
else{const label=document.createElement("div");label.style.cssText="display:flex;align-items:center;gap:8px";if(cfg.brand.avatar){const img=document.createElement("img");img.src=cfg.brand.avatar;img.alt="";img.width=40;img.height=40;img.style.cssText="object-fit:cover;border-radius:50%";label.append(img);}const words=document.createElement("div");const name=document.createElement("strong");name.textContent=cfg.brand.name;words.append(name);if(cfg.brand.claim){const claim=document.createElement("div");claim.style.cssText="font-size:11px;font-weight:400";claim.textContent=cfg.brand.claim;words.append(claim);}label.append(words);header.append(label);}close.type="button";close.textContent="×";close.setAttribute("aria-label","Zavřít poradce");close.style.cssText="border:0;background:transparent;color:"+ink+";font:26px system-ui;cursor:pointer";header.append(close);body.style.cssText="flex:1 1 0;min-height:0;min-width:0;overflow:hidden";panel.append(header,body);document.body.append(launcher,panel);
if(typeof header.querySelectorAll==="function")for(const a of header.querySelectorAll("a[href]")){
  try{const u=new URL(a.getAttribute("href"),location.origin);if(!["http:","https:"].includes(u.protocol)||u.username||u.password){a.removeAttribute("href");continue;}a.href=u.href;a.target=u.origin===location.origin?"_self":"_blank";a.rel="noopener noreferrer";}catch{a.removeAttribute("href");}
}
// Keep launcher above an actually visible Fresh Community bottom control.
function mobileHost(){return Boolean(window.matchMedia?.("(max-width:767px)").matches);}
function fitPanel(){
  const mobile=mobileHost(),vp=window.visualViewport;
  const compactArticle=mobile&&articleCompact&&(!vp||vp.height>=560);
  if(articleSize){articleSize.hidden=!mobile||!articleView;articleSize.textContent=articleCompact?"Celý chat":"Zobrazit článek";}
  panel.style.boxSizing="border-box";
  panel.style.maxWidth="100%";
  panel.style.width=mobile?"100%":"min(100vw,"+width+"px)";
  panel.style.top=compactArticle?(vp?Math.max(0,vp.offsetTop+Math.floor(vp.height*.52))+"px":"52dvh"):mobile&&vp?Math.max(0,vp.offsetTop)+"px":"0";
  panel.style.bottom="auto";
  panel.style.height=compactArticle?(vp?Math.max(1,Math.floor(vp.height*.48))+"px":"48dvh"):mobile&&vp?Math.max(1,Math.floor(vp.height))+"px":"100dvh";
  panel.style.maxHeight=panel.style.height;
  panel.style.left=mobile?"0":side==="left"?"0":"auto";
  panel.style.right=mobile?"0":side==="right"?"0":"auto";
  header.style.flex="0 0 auto";
  const compact=mobile&&vp&&vp.height<550;
  header.style.maxHeight=compact?"22%":"35%";
  header.style.paddingBottom=compact?"4px":"10px";
  header.style.overflow="auto";
  header.style.paddingTop=compact?"max(4px, env(safe-area-inset-top))":"max(10px, env(safe-area-inset-top))";
}
function positionLauncher(){
  if(!window.matchMedia)return;
  const mobile=mobileHost();
  let bottom=18;
  if(mobile&&document.querySelectorAll){
    for(const nav of document.querySelectorAll(".arc-floating-nav,.arc-mobile-community-return")){
      if(!nav.getClientRects().length)continue;
      const rect=nav.getBoundingClientRect();
      if(rect.height>0&&rect.top<window.innerHeight&&rect.bottom>window.innerHeight/2){
        bottom=Math.max(bottom,Math.ceil(window.innerHeight-rect.top+12));
      }
    }
  }
  launcher.style.bottom=mobile?"max("+bottom+"px, calc(12px + env(safe-area-inset-bottom)))":"18px";
  launcher.style[side]=mobile?"12px":"18px";
}
const articleSize=document.createElement("button");articleSize.hidden=true;
if(articleSize){articleSize.type="button";articleSize.style.cssText="border:0;background:transparent;color:inherit;font:inherit;cursor:pointer;padding:6px";articleSize.addEventListener("click",()=>{articleCompact=!articleCompact;fitPanel();});header.append(articleSize);}
positionLauncher();fitPanel();
function resizePanel(){positionLauncher();fitPanel();}
window.addEventListener("resize",resizePanel,{passive:true});
window.visualViewport?.addEventListener("resize",fitPanel,{passive:true});
window.visualViewport?.addEventListener("scroll",fitPanel,{passive:true});
window.addEventListener("load",positionLauncher,{once:true});
window.addEventListener("pageshow",positionLauncher);
if(typeof ResizeObserver==="function"&&document.querySelectorAll){
  const observer=new ResizeObserver(positionLauncher);
  for(const nav of document.querySelectorAll(".arc-floating-nav,.arc-mobile-community-return"))observer.observe(nav);
}
let iframe=null,nonce=null,actor=null,generation=0,opening=false,lastTrigger=launcher,initRequest=null,initAbort=null;
function closeArticle(stopAudio=true){
  articleGeneration++;
  articleCancel?.();articleCancel=null;
  articleView?.remove();articleView=null;articleCompact=false;fitPanel();
  if(stopAudio&&iframe&&nonce)iframe.contentWindow.postMessage({type:"fresh-advisor:voice-stop",nonce},cfg.chatOrigin);
}
async function openArticle(href){
  const target=new URL(href,location.origin);
  if(target.origin!==location.origin||target.protocol!=="https:"||target.username||target.password)throw Error("Článek není dostupný.");
  closeArticle(false);const current=articleGeneration;
  const answer=await hostRequest({op:"api",actor,path:"/api/advisor/article",method:"POST",body:{href:target.href}});
  if(current!==articleGeneration||panel.hidden)throw Error("Poslech byl zastaven.");
  if(!answer.result?.ok||!answer.result.article?.url)throw Error(answer.result?.error||"Článek není dostupný.");
  const approved=new URL(answer.result.article.url);
  if(approved.origin!==location.origin||approved.protocol!=="https:"||approved.username||approved.password)throw Error("Článek není dostupný.");
  const title=answer.result.article.title||"Článek";
  const view=document.createElement("section"),bar=document.createElement("header"),dismiss=document.createElement("button"),frame=document.createElement("iframe");
  view.id="fresh-advisor-article";view.setAttribute("aria-label",title);view.style.cssText="position:fixed;inset:0;z-index:2147483645;background:#fff;display:flex;flex-direction:column;";
  bar.style.cssText="display:flex;align-items:center;justify-content:space-between;padding:8px 12px;background:#fff;color:#222;font:600 14px system-ui";
  const label=document.createElement("span");label.textContent=title;dismiss.type="button";dismiss.textContent="Zavřít článek";dismiss.addEventListener("click",()=>closeArticle());bar.append(label,dismiss);
  frame.title=title;frame.setAttribute("sandbox","allow-same-origin");frame.referrerPolicy="no-referrer";frame.style.cssText="width:100%;border:0;flex:1;min-height:0";
  view.append(bar,frame);articleView=view;articleCompact=true;
  return new Promise((resolve,reject)=>{
    let timer;function done(error,data){clearTimeout(timer);frame.removeEventListener("load",loaded);if(articleGeneration===current)articleCancel=null;error?reject(error):resolve(data);}
    function loaded(){try{if(articleGeneration!==current||!sameArticle(frame.contentWindow.location.href,approved.href)){done(Error("Článek změnil adresu."));return;}done(null,extractArticle(frame.contentDocument,title));}catch(e){done(e);}}
    articleCancel=()=>done(Error("Poslech byl zastaven."));timer=setTimeout(()=>done(Error("Článek se včas nenačetl.")),20000);
    frame.addEventListener("load",loaded);frame.src=approved.href;document.body.append(view);fitPanel();
  });
}
function syncTriggers(expanded){
  for(const button of document.querySelectorAll('[data-fresh-advisor-open]'))button.setAttribute('aria-expanded',expanded?'true':'false');
}
const stateKey="fresh-advisor:open:"+cfg.siteId;
function saveOpen(open){try{sessionStorage.setItem(stateKey,open?"1":"0");}catch{}}
function wasOpen(){try{return sessionStorage.getItem(stateKey)==="1";}catch{return false;}}
function discard(){closeArticle();generation++;opening=false;initAbort?.abort();initAbort=null;initRequest=null;iframe?.remove();iframe=null;nonce=null;actor=null;}
function hide(persist=true,retain=false){
  if(persist)saveOpen(false);
  closeArticle();
  if(typeof panel.hidePopover==="function"&&panel.matches(":popover-open"))panel.hidePopover();
  // Retain a fully authenticated frame only for an ordinary close on this page.
  // Never reuse it across navigation or expose it before rechecking host identity.
  if(!retain||!actor||!nonce||opening)discard();
  panel.hidden=true;panel.style.display="none";launcher.hidden=false;launcher.style.display="flex";positionLauncher();launcher.setAttribute("aria-expanded","false");launcher.setAttribute("aria-busy","false");syncTriggers(false);if(persist)(lastTrigger?.isConnected===false?launcher:lastTrigger||launcher).focus();
}
function reveal(focus){
  saveOpen(true);fitPanel();panel.hidden=false;panel.style.display="flex";
  if(typeof panel.showPopover==="function"){panel.setAttribute("popover","manual");try{panel.showPopover();}catch{panel.removeAttribute("popover");}}
  launcher.hidden=true;launcher.style.display="none";launcher.setAttribute("aria-expanded","true");launcher.setAttribute("aria-busy","false");syncTriggers(true);if(focus)close.focus();
}
async function hostRequest(data,signal){
  try{
    const options={method:"POST",credentials:"same-origin",cache:"no-store",headers:{"Content-Type":"application/json"},body:JSON.stringify(data)};
    if(signal)options.signal=signal;
    const response=await fetch(ajax.href,options);
    return {status:response.status,result:await response.json()};
  }catch{return {status:503,result:{ok:false,error:"Požadavek nebyl potvrzen. Neopakuj jej automaticky."}};}
}
function fresh(focus){
  discard();
  // Start the authenticated WP bootstrap only on an explicit/remembered open,
  // in parallel with the public iframe document. Do not expose it before the
  // verified frame handshake; abort obsolete requests on close/navigation.
  initAbort=typeof AbortController==="function"?new AbortController():null;
  initRequest=hostRequest({op:"init"},initAbort?.signal);
  iframe=document.createElement("iframe");iframe.title=cfg.brand.name;iframe.allow="autoplay";iframe.referrerPolicy="no-referrer";iframe.style.cssText="display:block;width:100%;height:100%;border:0";
  iframe.src=cfg.chatOrigin+"/advisor/frame?site="+encodeURIComponent(cfg.siteId)+"&theme="+(dark?"dark":"light")+"&ui=0.2.16";
  body.replaceChildren(iframe);reveal(focus);
}
async function resume(focus){
  opening=true;launcher.setAttribute("aria-busy","true");const current=generation;
  try{
    const response=await fetch(ajax.href,{method:"POST",credentials:"same-origin",cache:"no-store",headers:{"Content-Type":"application/json"},body:JSON.stringify({op:"api",actor,path:"/api/status",method:"GET",body:null})});
    const result=await response.json();
    if(current!==generation)return;
    if(response.ok&&result.ok&&result.authorization_verified){opening=false;reveal(focus);return;}
  }catch{if(current!==generation)return;}
  // Expired session, changed account or transport failure: discard and init again.
  if(current===generation){opening=false;fresh(focus);}
}
function show(focus=true){if(opening||!panel.hidden)return;if(iframe&&actor&&nonce){void resume(focus);return;}fresh(focus);}
window.addEventListener("message",async event=>{
  if(!iframe||event.origin!==cfg.chatOrigin||event.source!==iframe.contentWindow||!event.data)return;
  const d=event.data;
  if(d.type==="fresh-advisor:ready"&&typeof d.nonce==="string"&&d.nonce.length<=100){if(!nonce)nonce=d.nonce;return;}
  // A verified frame may navigate only to its own host. Host width, not
  // the narrow desktop iframe, determines whether the drawer should close.
  if(d.type==="fresh-advisor:link"&&nonce&&d.nonce===nonce){
    if(panel.hidden)return;
    if(d.kind==="internal"){
      let target;
      try{target=new URL(d.href,location.origin);if(!["http:","https:"].includes(target.protocol)||target.origin!==location.origin||target.username||target.password)return;}catch{return;}
      if(mobileHost())hide(true);
      location.assign(target.href);
    }else if(d.kind==="external"&&mobileHost())hide(true);
    return;
  }
  if(d.type!=="fresh-advisor:rpc"||!nonce||d.nonce!==nonce||typeof d.id!=="string"||!["init","api","article"].includes(d.op))return;
  const current=generation;let status=503,result={ok:false,error:"Poradce není dostupný."};
  try{
    if(d.op!=="init"&&!actor)throw Error("No session");
    if(d.op==="article"){if(panel.hidden)throw Error("Chat je zavřený.");const article=await openArticle(d.data?.href);status=200;result={ok:true,article};}
    else{
    const data=d.op==="init"?{op:"init"}:{op:"api",actor,path:d.data?.path,method:d.data?.method,body:d.data?.body,page_id:cfg.pageId};
    const response=d.op==="init"&&initRequest?await initRequest:await hostRequest(data);
    status=response.status;result=response.result;
    if(d.op==="init"){if(current===generation){initRequest=null;initAbort=null;}if(result.ok){if(typeof result.actor!=="string")throw Error("No identity");if(current===generation){actor=result.actor;}result={...result};delete result.actor;}}}
  }catch(error){result={ok:false,error:d.op==="article"?(error?.message||"Článek není dostupný."):"Požadavek nebyl potvrzen. Neopakuj jej automaticky."};}
  if(current===generation&&iframe){
    if(d.op==="init"&&result.ok&&result.config){
      result={...result,config:{...result.config,articleVoice:result.config.articleVoiceOneClick===true}};
    }
    if(panel.hidden&&(status===401||status===403)){discard();launcher.setAttribute("aria-busy","false");return;}
    iframe.contentWindow.postMessage({type:"fresh-advisor:result",nonce,id:d.id,status,result},cfg.chatOrigin);
  }
});
header.addEventListener("click",e=>{
  const a=e.target?.closest?.("a[href]");
  if(!a||!mobileHost()||e.defaultPrevented||e.button!==0||e.ctrlKey||e.metaKey||e.shiftKey||e.altKey)return;
  saveOpen(false);
  window.setTimeout(()=>{if(iframe)hide(false);},0);
});
launcher.addEventListener("click",()=>{lastTrigger=launcher;show();});
document.addEventListener("click",event=>{
  const button=event.target?.closest?.("button[data-fresh-advisor-open]");
  if(!button||button.disabled||event.defaultPrevented)return;
  event.preventDefault();
  lastTrigger=button;
  if(panel.hidden)show();else {syncTriggers(true);close.focus();}
});close.addEventListener("click",()=>hide(true,true));window.addEventListener("keydown",e=>{if(iframe&&!panel.hidden&&e.key==="Escape")hide(true,true);});
// Page navigation is not a user close. Session storage is scoped to this site and browser tab.
window.addEventListener("pagehide",()=>{if(iframe)hide(false);});window.addEventListener("pageshow",()=>{if(wasOpen())show(false);});if(wasOpen())show(false);
})();
