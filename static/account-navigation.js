/* One sidebar for desktop, mobile browser and installed PWA. */
(() => {
  "use strict";
  const sidebar=document.getElementById("account-sidebar");
  const main=document.getElementById("account-main");
  const opener=document.querySelector("[data-account-menu-open]");
  const close=sidebar?.querySelector("[data-account-menu-close]");
  const overlay=document.querySelector("[data-account-menu-overlay]");
  if(!sidebar||!main||!opener||!close||!overlay)return;
  const mobile=window.matchMedia("(max-width:767px)");
  let opened=false,focusBefore=null;
  function setOpen(value,restore=true){
    const next=Boolean(value&&mobile.matches);
    if(next===opened&&!next){
      sidebar.classList.remove("account-sidebar-open");
      overlay.hidden=true;main.inert=false;
      return;
    }
    if(next&&!opened)focusBefore=document.activeElement;
    opened=next;
    document.body.classList.toggle("account-nav-open",next);
    sidebar.classList.toggle("account-sidebar-open",next);
    opener.setAttribute("aria-expanded",String(next));
    overlay.hidden=!next;main.inert=next;
    if(next){
      sidebar.setAttribute("role","dialog");
      sidebar.setAttribute("aria-modal","true");
      close.focus({preventScroll:true});
    }else{
      sidebar.removeAttribute("role");sidebar.removeAttribute("aria-modal");
      if(restore&&mobile.matches)(focusBefore||opener).focus({preventScroll:true});
      focusBefore=null;
    }
  }
  opener.addEventListener("click",()=>setOpen(true));
  close.addEventListener("click",()=>setOpen(false));
  overlay.addEventListener("click",()=>setOpen(false));
  document.addEventListener("keydown",event=>{
    if(!opened)return;
    if(event.key==="Escape"){event.preventDefault();setOpen(false);return;}
    if(event.key!=="Tab")return;
    const elements=[...sidebar.querySelectorAll("a[href],button:not([disabled]),input:not([type=hidden]):not([disabled])")].filter(el=>el.getClientRects().length);
    if(!elements.length)return;
    const first=elements[0],last=elements[elements.length-1];
    if(event.shiftKey&&(document.activeElement===first||!sidebar.contains(document.activeElement))){
      event.preventDefault();last.focus();
    }else if(!event.shiftKey&&(document.activeElement===last||!sidebar.contains(document.activeElement))){
      event.preventDefault();first.focus();
    }
  });
  const resize=()=>{if(!mobile.matches)setOpen(false,false);};
  if(mobile.addEventListener)mobile.addEventListener("change",resize);
  else if(mobile.addListener)mobile.addListener(resize);
  window.addEventListener("pageshow",()=>setOpen(false,false));
  sidebar.querySelectorAll("a[href]").forEach(link=>link.addEventListener("click",()=>{if(opened)setOpen(false,false);}));
})();