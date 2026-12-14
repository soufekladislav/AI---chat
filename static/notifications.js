(() => {
"use strict";
if(window.top!==window)return;
const root=document.getElementById("fc-notices");
const csrf=root?.dataset.csrf;
const list=document.getElementById("fc-notices-list"),status=document.getElementById("fc-notices-status");
const push=document.getElementById("fc-push-toggle"),pushStatus=document.getElementById("fc-push-status"),news=document.getElementById("fc-news-notice");
let key=null,refreshing=false,lastCount=0,subscription=null;
const updateCount=n=>{lastCount=n;document.querySelectorAll("[data-notice-count]").forEach(e=>{e.hidden=!n;e.textContent=String(n);});};
async function api(path,body){
  const r=await fetch("/api/notices"+path,body===undefined?{credentials:"same-origin",cache:"no-store"}:{method:"POST",credentials:"same-origin",cache:"no-store",headers:{"Content-Type":"application/json","X-CSRF-Token":csrf},body:JSON.stringify(body)});
  if(!r.ok)throw Error(r.status===401?"Přihlas se prosím znovu.":"Oznámení nejsou nyní dostupná.");
  return r.json();
}
function element(tag,text){const e=document.createElement(tag);if(text!==undefined)e.textContent=text;return e;}
function render(items){
  list.replaceChildren();
  for(const item of items){
    const row=element("article");row.className="softbox fc-notice-item"+(item.read_at?"":" fc-notice-unread");
    row.append(element("strong",item.title),element("p",item.body));
    const a=element("a","Otevřít");a.href=["/","/news","/account/profile","/account/notifications","/install"].includes(item.target)?item.target:"/account/notifications";
    row.append(a);
    if(!item.read_at){
      const b=element("button","Přečteno");b.type="button";b.className="secondary";
      b.addEventListener("click",async()=>{b.disabled=true;try{await api("/read",{id:item.id});await refresh();}catch(e){status.textContent=e.message;}finally{b.disabled=false;}});row.append(b);
    }
    list.append(row);
  }
  if(!items.length)list.append(element("p","Zatím nemáš žádná oznámení."));
}
async function inspectPush(){
  if(!push)return;
  if(!key){push.disabled=true;pushStatus.textContent="Serverový Web Push zatím není aktivní.";return;}
  if(!("Notification" in window)||!("serviceWorker" in navigator)||!("PushManager" in window)){
    push.disabled=true;pushStatus.textContent="Systémová oznámení nejsou v tomto prohlížeči dostupná. Na iPhonu nainstaluj aplikaci na plochu.";return;
  }
  if(Notification.permission==="denied"){push.disabled=true;pushStatus.textContent="Oznámení jsou blokována v nastavení prohlížeče.";return;}
  const registration=await navigator.serviceWorker.getRegistration();
  if(!registration){push.disabled=true;pushStatus.textContent="Service worker zatím není připraven. Obnov stránku.";return;}
  subscription=await registration.pushManager.getSubscription();
  // Local permission is not proof of server-side registration.
  push.disabled=false;push.textContent=subscription?"Znovu propojit oznámení na zařízení":"Povolit oznámení na zařízení";
  pushStatus.textContent=subscription?"Zařízení má odběr. Pro potvrzení aktuálního účtu použij propojení.":"Oznámení lze povolit.";
  document.getElementById("fc-push-disable")?.remove();
  if(subscription){
    const off=element("button","Vypnout na tomto zařízení");off.id="fc-push-disable";off.className="secondary";off.type="button";
    off.addEventListener("click",async()=>{off.disabled=true;try{await api("/unsubscribe",{endpoint:subscription.endpoint});await subscription.unsubscribe();await inspectPush();}catch(e){pushStatus.textContent=e.message;}finally{off.disabled=false;}});push.after(off);
  }
}
async function refresh(){
  if(refreshing||document.hidden)return;refreshing=true;
  try{
    if(root){
      const d=await api("");updateCount(d.unread);render(d.items||[]);news.checked=!!d.news_enabled;news.disabled=false;
      if(key!==d.push_key||push.disabled){key=d.push_key;await inspectPush();}
      status.textContent="";
    }else{const d=await api("/count");updateCount(d.unread);}
  }catch(e){if(status)status.textContent=e.message;}
  finally{refreshing=false;}
}
if(root){
  document.getElementById("fc-notices-read").addEventListener("click",async()=>{try{await api("/read",{all:true});await refresh();}catch(e){status.textContent=e.message;}});
  news.addEventListener("change",async()=>{news.disabled=true;try{await api("/preferences",{news_enabled:news.checked});}catch(e){news.checked=!news.checked;status.textContent=e.message;}finally{news.disabled=false;}});
  push.addEventListener("click",async()=>{
    push.disabled=true;
    try{
      // Permission is requested only in a direct user gesture.
      if(await Notification.requestPermission()!=="granted")throw Error("Oznámení nebyla povolena.");
      const reg=await navigator.serviceWorker.ready;
      let sub=await reg.pushManager.getSubscription();
      const decode=v=>Uint8Array.from(atob(v.replace(/-/g,"+").replace(/_/g,"/")+"=".repeat((4-v.length%4)%4)),c=>c.charCodeAt(0));
      if(!sub)sub=await reg.pushManager.subscribe({userVisibleOnly:true,applicationServerKey:decode(key)});
      await api("/subscribe",sub.toJSON());await inspectPush();pushStatus.textContent="Odběr tohoto zařízení je uložen.";
    }catch(e){pushStatus.textContent=e.message||"Odběr se nepodařilo uložit.";}
    finally{push.disabled=false;}
  });
}
refresh();
// Same lightweight strategy as Fresh Community; no polling hidden pages.
setInterval(refresh,60000);
window.addEventListener("focus",refresh);
document.addEventListener("visibilitychange",()=>{if(!document.hidden)refresh();});
// React sidebar may render after initial request.
if(!root){const observer=new MutationObserver(()=>{if(document.querySelector("[data-notice-count]")){observer.disconnect();updateCount(lastCount);}});observer.observe(document.body,{childList:true,subtree:true});}
})();