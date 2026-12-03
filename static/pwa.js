/* Shared browser/PWA installer. Inspired by fresh-community/assets/install-pwa.js.
   No telemetry, no forced refresh or backend self-update, no private caching. */
(()=>{
"use strict";
if(window.top!==window||window.FreshChatPWA)return;
let installEvent=null,installedThisPage=false,lastCheck=0,announced=false,registration=null,registerPromise=null,dialog=null,retry=null,explanation=null,report=null,copy=null,diagnosticSerial=0,prompting=false;
const sw=navigator.serviceWorker;
const hadController=!!sw?.controller;
const modes=["standalone","minimal-ui","window-controls-overlay"];
const queries=modes.map(mode=>window.matchMedia("(display-mode: "+mode+")"));
const standalone=()=>navigator.standalone===true||queries.some(q=>q.matches);
const refresh=()=>document.querySelectorAll("[data-fc-install]").forEach(b=>{b.hidden=standalone()||installedThisPage;});
function readyState(){
  refresh();
  if(retry)retry.hidden=!installEvent||standalone();
}
window.addEventListener("beforeinstallprompt",event=>{
  event.preventDefault();installEvent=event;readyState();
  if(dialog&&explanation){explanation.textContent="Instalace je připravena. Klepni na Spustit instalaci.";void diagnose();}
});
window.addEventListener("appinstalled",()=>{installEvent=null;installedThisPage=true;readyState();closeGuide();});
queries.forEach(q=>q.addEventListener?.("change",refresh));
const ua=navigator.userAgent||"";
const ios=/iPad|iPhone|iPod/i.test(ua)||(navigator.platform==="MacIntel"&&navigator.maxTouchPoints>1);
const android=/Android/i.test(ua);
function closeGuide(){
  const old=dialog;dialog=null;retry=null;explanation=null;report=null;copy=null;diagnosticSerial++;
  if(old){if(old.open&&old.close)old.close();old.remove();}
}
function action(label,primary=false){
  const button=document.createElement("button");button.type="button";button.textContent=label;
  button.style.cssText="margin:5px 5px 5px 0;padding:10px 12px;border:1px solid #dfe6d7;border-radius:8px;font:600 13px system-ui;cursor:pointer;background:"+(primary?"#9EC415":"#fff")+";color:#17251a";
  return button;
}
function guide(message){
  if(dialog){if(message)explanation.textContent=message;readyState();return;}
  dialog=document.createElement("dialog");dialog.style.cssText="width:min(420px,calc(100vw - 32px));max-width:100%;max-height:85dvh;overflow:auto;box-sizing:border-box;border:1px solid #dfe6d7;border-radius:14px;padding:20px;font:14px/1.6 Poppins,system-ui,sans-serif;color:#17251a";
  const title=document.createElement("h2");title.textContent="Nainstalovat Fresh Chat";
  explanation=document.createElement("p");explanation.setAttribute("role","status");
  explanation.textContent=message||(ios?"Na iPhonu nebo iPadu systém vyžaduje instalaci přes Sdílet → Přidat na plochu.":"Prohlížeč zatím nenabídl instalační dialog. Kontroluji, zda je aplikace připravená. Pokud se nabídka zpřístupní, můžeš ji spustit přímo zde.");
  retry=action("Spustit instalaci",true);retry.hidden=!installEvent;retry.onclick=()=>void install();
  const check=action("Zkontrolovat PWA");check.onclick=()=>void diagnose();
  copy=action("Kopírovat diagnostiku");copy.onclick=async()=>{if(!report)return;try{await navigator.clipboard.writeText(report.textContent);copy.textContent="Zkopírováno";}catch{const selection=window.getSelection();const range=document.createRange();range.selectNodeContents(report);selection.removeAllRanges();selection.addRange(range);copy.textContent="Označeno ke kopírování";}};
  report=document.createElement("pre");report.style.cssText="font:12px/1.5 monospace;white-space:pre-wrap;overflow-wrap:anywhere;background:#f3f6ed;border-radius:8px;padding:10px";report.setAttribute("aria-live","polite");report.textContent="Kontroluji instalaci…";
  const manual=document.createElement("details");const summary=document.createElement("summary");summary.textContent="Další možnosti instalace";
  const tip=document.createElement("p");tip.textContent=ios?"Safari → Sdílet → Přidat na plochu. Pokud je k dispozici volba Otevřít jako webovou aplikaci, ponech ji zapnutou.":android?"Použij skutečný Chrome nebo podporovaný systémový prohlížeč, ne okno uvnitř e-mailu nebo sociální sítě. V nabídce prohlížeče zvol Nainstalovat aplikaci. Pouhý zástupce nemusí běžet bez adresního řádku.":"V Chrome nebo Edge lze instalovat také z nabídky prohlížeče.";
  const link=document.createElement("a");link.href="/install";link.textContent="Otevřít samostatnou instalační stránku";manual.append(summary,tip,link);
  const close=action("Zavřít");close.onclick=closeGuide;
  dialog.addEventListener("close",closeGuide,{once:true});dialog.append(title,explanation,retry,check,copy,report,manual,close);document.body.append(dialog);
  if(dialog.showModal)dialog.showModal();else dialog.setAttribute("open","");
  void diagnose();
}
async function diagnose(){
  if(!report)return;
  const serial=++diagnosticSerial;
  const lines=["Fresh Chat – kontrola instalace","HTTPS: "+(window.isSecureContext?"ANO":"NE"),"Zařízení: "+(ios?"iOS":android?"Android":"desktop / jiné"),"Samostatná aplikace: "+(standalone()?"ANO":"NE"),"Nativní instalační dialog: "+(installEvent?"PŘIPRAVEN":"zatím nenabídnut")];
  const get=async path=>{
    const url=new URL(path,location.href);if(url.origin!==location.origin)throw Error("jiná doména");
    const response=await fetch(url.href,{cache:"no-store",credentials:"omit",redirect:"error",signal:AbortSignal.timeout(8000)});
    if(!response.ok)throw Error("HTTP "+response.status);return response;
  };
  try{
    const response=await get("/manifest.webmanifest");const manifest=await response.json();
    if(manifest.id!=="/"||manifest.scope!=="/"||manifest.start_url!=="/"||manifest.display!=="standalone")throw Error("neplatná identita, start nebo režim");
    lines.push("Manifest: OK – standalone");
    for(const size of [192,512]){
      try{
        const icon=manifest.icons.find(x=>x.sizes===size+"x"+size&&(x.purpose||"any").split(/\s+/).includes("any"));
        if(!icon)throw Error("chybí");
        const response=await get(icon.src);if(!response.headers.get("content-type")?.startsWith("image/png"))throw Error("není PNG");
        const bitmap=await createImageBitmap(await response.blob());const correct=bitmap.width===size&&bitmap.height===size;bitmap.close();
        if(!correct)throw Error("nesprávné rozměry");lines.push("Ikona "+size+": OK");
      }catch{lines.push("Ikona "+size+": CHYBA");}
    }
  }catch{lines.push("Manifest: CHYBA");}
  try{
    const response=await get("/service-worker.js");
    if(!/javascript/.test(response.headers.get("content-type")||""))throw Error("MIME");
    lines.push("Service Worker soubor: OK");
    const reg=await registerPromise||await sw?.getRegistration("/");
    lines.push("Service Worker: "+(reg?.active?"AKTIVNÍ":reg?"čeká na aktivaci":"NENÍ"));
  }catch{lines.push("Service Worker: CHYBA");}
  lines[4]="Nativní instalační dialog: "+(installEvent?"PŘIPRAVEN":"zatím nenabídnut");
  if(!installEvent)lines.push("Prohlížeč zatím nepovolil nativní instalaci. Ani úspěšné technické kontroly nezaručují nabídku na konkrétním zařízení.");
  if(serial===diagnosticSerial&&report){report.textContent=lines.join("\n");readyState();}
}
async function install(){
  if(standalone()||installedThisPage||prompting)return;
  if(!installEvent){guide();return;}
  const event=installEvent;installEvent=null;prompting=true;readyState();
  try{
    // Must run in the actual click handler, before any async diagnostics.
    await event.prompt();const choice=await event.userChoice;
    if(choice?.outcome==="accepted"){closeGuide();}
    else if(choice?.outcome==="dismissed"){guide("Instalace nebyla potvrzena. Prohlížeč může nabídnout nový instalační dialog později.");}
  }catch{guide("Prohlížeč instalační dialog neotevřel. Zkontroluj PWA níže.");}
  finally{prompting=false;}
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
  try{registration=await registerPromise;await checkUpdate();}catch{/* Browser does not support install or offline */}
  document.addEventListener("visibilitychange",()=>{if(!document.hidden)void checkUpdate();});
  window.addEventListener("online",()=>{void checkUpdate();});
  window.setInterval(()=>{if(!document.hidden)void checkUpdate();},15*60*1000);
}
// Register immediately in the head, not after React/DOM load. Keep the same scope/id.
if(sw&&window.isSecureContext){registerPromise=sw.register("/service-worker.js",{scope:"/",updateViaCache:"none"});registerPromise.catch(()=>{});}
window.FreshChatPWA={standalone};
if(document.readyState==="loading")document.addEventListener("DOMContentLoaded",()=>void init(),{once:true});else void init();
})();
