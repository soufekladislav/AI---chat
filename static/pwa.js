/* Shared browser/PWA installer. Inspired by fresh-community/assets/install-pwa.js.
   No telemetry, no forced refresh or backend self-update, no private caching. */
(()=>{
"use strict";
if(window.top!==window||window.FreshChatPWA)return;
let installEvent=null,installedThisPage=false,lastCheck=0,announced=false,registration=null;
const sw=navigator.serviceWorker;
const hadController=!!sw?.controller;
const modes=["standalone","minimal-ui","window-controls-overlay","fullscreen"];
const queries=modes.map(mode=>window.matchMedia("(display-mode: "+mode+")"));
const standalone=()=>navigator.standalone===true||queries.some(q=>q.matches);
const refresh=()=>document.querySelectorAll("[data-fc-install]").forEach(b=>{b.hidden=standalone()||installedThisPage;});
window.addEventListener("beforeinstallprompt",event=>{event.preventDefault();installEvent=event;refresh();});
window.addEventListener("appinstalled",()=>{installEvent=null;installedThisPage=true;refresh();});
queries.forEach(q=>q.addEventListener?.("change",refresh));
function guide(){
  const ua=navigator.userAgent||"";
  const ios=/iPad|iPhone|iPod/.test(ua)||(navigator.platform==="MacIntel"&&navigator.maxTouchPoints>1);
  const safari=/Safari/.test(ua)&&!/Chrome|Chromium|CriOS|FxiOS|Edg/.test(ua);
  const message=ios?"Na iPhonu nebo iPadu otevři Fresh Chat v Safari, klepni na Sdílet → Přidat na plochu a potvrď.":/Android/i.test(ua)?"V Chrome otevři nabídku ⋮ → Nainstalovat aplikaci nebo Přidat na plochu.":safari?"V Safari zvol Soubor → Přidat do Docku, pokud je tato možnost dostupná.":"V Chrome nebo Edge otevři nabídku prohlížeče a zvol instalaci aplikace nebo ikonu instalace v adresním řádku. Pokud prohlížeč instalaci nepodporuje, používej Fresh Chat přímo na webu.";
  const dialog=document.createElement("dialog");dialog.style.cssText="max-width:min(420px,90vw);border:1px solid #dfe6d7;border-radius:14px;padding:22px;font:14px/1.6 Poppins,system-ui,sans-serif;color:#17251a";
  const title=document.createElement("h2");title.textContent="Nainstalovat Fresh Chat";
  const text=document.createElement("p");text.textContent=message;
  const close=document.createElement("button");close.type="button";close.textContent="Zavřít";close.style.cssText="background:#9EC415;color:#182400;border:0;border-radius:8px;padding:9px 16px;font-weight:600;cursor:pointer";
  close.onclick=()=>{if(dialog.open&&dialog.close)dialog.close();else dialog.remove();};
  dialog.addEventListener("close",()=>dialog.remove(),{once:true});dialog.append(title,text,close);document.body.append(dialog);
  if(dialog.showModal)dialog.showModal();else dialog.setAttribute("open","");
}
async function install(){
  if(standalone())return;
  if(!installEvent){guide();return;}
  const event=installEvent;installEvent=null;
  try{await event.prompt();await event.userChoice;}catch{guide();}
}
document.addEventListener("click",event=>{if(event.target.closest?.("[data-fc-install]")){event.preventDefault();void install();}});
function notice(){
  if(announced||!hadController)return;announced=true;
  const wrap=document.createElement("aside");wrap.setAttribute("role","status");wrap.style.cssText="position:fixed;right:14px;bottom:80px;z-index:20000;max-width:min(355px,90vw);padding:15px;border-radius:12px;background:#17251a;color:#fff;font:13px/1.5 Poppins,system-ui,sans-serif;box-shadow:0 8px 24px #0003";
  const text=document.createElement("div");text.textContent="Je dostupná nová verze Fresh Chatu. Dokonči běžící požadavky a ulož rozepsané změny před obnovením.";
  const update=document.createElement("button");update.type="button";update.textContent="Aktualizovat";update.style.cssText="margin:8px 8px 0 0;background:#9EC415;color:#182400;border:0;border-radius:8px;padding:8px 12px;cursor:pointer";
  update.onclick=()=>{if(confirm("Obnovit aplikaci? Neodeslané přílohy a neuložené formuláře se mohou ztratit."))location.reload();};
  const later=document.createElement("button");later.type="button";later.textContent="Později";later.style.cssText="background:transparent;color:#fff;border:1px solid #fff;border-radius:8px;padding:8px 12px;cursor:pointer";later.onclick=()=>wrap.remove();
  wrap.append(text,update,later);document.body.append(wrap);
}
async function checkUpdate(){
  if(!registration||Date.now()-lastCheck<15*60*1000)return;
  lastCheck=Date.now();try{await registration.update();}catch{/* offline */}
}
async function init(){
  refresh();
  // React inserts the button after the head script has captured beforeinstallprompt.
  new MutationObserver(refresh).observe(document.body,{childList:true,subtree:true});
  if(!sw||!window.isSecureContext)return;
  sw.addEventListener("controllerchange",notice);
  try{registration=await sw.register("/service-worker.js",{scope:"/",updateViaCache:"none"});await checkUpdate();}catch{/* Browser does not support install or offline */}
  document.addEventListener("visibilitychange",()=>{if(!document.hidden)void checkUpdate();});
  window.addEventListener("online",()=>{void checkUpdate();});
  window.setInterval(()=>{if(!document.hidden)void checkUpdate();},15*60*1000);
}
window.FreshChatPWA={standalone};
if(document.readyState==="loading")document.addEventListener("DOMContentLoaded",()=>void init(),{once:true});else void init();
})();
