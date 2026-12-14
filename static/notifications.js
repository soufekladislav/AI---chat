(() => {
"use strict";
if(window.top!==window)return;
const root=document.getElementById("fc-notices");
const csrf=root?.dataset.csrf;
const list=document.getElementById("fc-notices-list"),status=document.getElementById("fc-notices-status");
const toggle=document.getElementById("fc-push-toggle"),hint=document.getElementById("fc-push-status"),permission=document.getElementById("fc-push-permission"),read=document.getElementById("fc-notices-read");
let state=null,refreshing=false,changing=false,lastCount=0;
const updateCount=n=>{lastCount=n;document.querySelectorAll("[data-notice-count]").forEach(e=>{e.hidden=!n;e.textContent=n>99?"99+":String(n);});};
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
    list.append(row);
  }
  if(!items.length)list.append(element("p","Zatím nemáš žádná oznámení."));
}
function showHint(text){hint.textContent=text;hint.hidden=!text;}
function supported(){return "Notification" in window&&"serviceWorker" in navigator&&"PushManager" in window;}
function renderSettings(){
  toggle.checked=!!state.enabled;toggle.disabled=changing;
  read.disabled=changing||!state.unread;
  permission.hidden=true;showHint("");
  if(!state.enabled)return;
  if(!state.push_key){showHint("Oznámení v aplikaci jsou zapnutá. Systémová oznámení zatím nejsou dostupná.");return;}
  if(!supported()){showHint("Oznámení v aplikaci jsou zapnutá. Na iPhonu nainstaluj aplikaci na plochu.");return;}
  if(Notification.permission==="denied"){showHint("Systémová oznámení můžeš povolit v nastavení prohlížeče.");return;}
  if(Notification.permission!=="granted"||!state.browser_registered){showHint("Pro upozornění mimo aplikaci povol oznámení v prohlížeči.");permission.hidden=false;}
}
async function enroll(){
  if(!state.push_key||!supported()||Notification.permission==="denied")return;
  // Browser permission must be requested directly from the user's gesture.
  if(await Notification.requestPermission()!=="granted")return;
  const reg=await navigator.serviceWorker.getRegistration();
  if(!reg||!reg.active)throw Error("Obnov stránku a povol oznámení znovu.");
  let sub=await reg.pushManager.getSubscription();
  const key=state.push_key;
  const decode=v=>Uint8Array.from(atob(v.replace(/-/g,"+").replace(/_/g,"/")+"=".repeat((4-v.length%4)%4)),c=>c.charCodeAt(0));
  if(!sub)sub=await reg.pushManager.subscribe({userVisibleOnly:true,applicationServerKey:decode(key)});
  await api("/subscribe",sub.toJSON());
}
async function refresh(force=false){
  if(refreshing||(!force&&(document.hidden||changing)))return;
  refreshing=true;
  if(root){toggle.disabled=true;read.disabled=true;permission.disabled=true;}
  try{
    if(root){
      const d=await api("");state=d;updateCount(d.unread);render(d.items||[]);renderSettings();status.textContent="";
    }else{const d=await api("/count");updateCount(d.unread);}
  }catch(e){if(status)status.textContent=e.message;}
  finally{refreshing=false;if(root&&state){renderSettings();permission.disabled=false;}}
}
async function change(enable,onlyPermission=false){
  if(changing||refreshing||!state)return;
  changing=true;toggle.disabled=true;read.disabled=true;permission.disabled=true;
  let error="";
  try{
    if(enable){
      // Start the permission request before an awaited API call (Safari).
      try{await enroll();}catch(e){error=e.message;}
      if(!onlyPermission)await api("/preferences",{enabled:true});
    }else{
      await api("/preferences",{enabled:false});
      if(supported()){
        try{const reg=await navigator.serviceWorker.getRegistration();const sub=await reg?.pushManager.getSubscription();if(sub)await sub.unsubscribe();}catch{}
      }
    }
  }catch(e){error=e.message;}
  finally{changing=false;permission.disabled=false;await refresh(true);if(error)status.textContent=error;}
}
if(root){
  read.addEventListener("click",async()=>{if(changing||refreshing)return;changing=true;read.disabled=true;toggle.disabled=true;let error="";try{await api("/read",{all:true});}catch(e){error=e.message;}finally{changing=false;await refresh(true);if(error)status.textContent=error;}});
  toggle.addEventListener("change",()=>void change(toggle.checked));
  permission.addEventListener("click",()=>void change(true,true));
}
refresh();
setInterval(refresh,60000);
window.addEventListener("focus",()=>refresh());
document.addEventListener("visibilitychange",()=>{if(!document.hidden)refresh();});
// React topbar may render after the initial count request.
if(!root){const observer=new MutationObserver(()=>{if(document.querySelector("[data-notice-count]")){observer.disconnect();updateCount(lastCount);}});observer.observe(document.body,{childList:true,subtree:true});}
})();