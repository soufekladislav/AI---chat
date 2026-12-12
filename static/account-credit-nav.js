(() => {
  const links=[...document.querySelectorAll("[data-account-credit]")];
  if(!links.length)return;
  let busy=false,last=0;
  async function refresh(){
    if(busy||Date.now()-last<5000)return;
    busy=true;last=Date.now();
    try{
      const r=await fetch("/api/account/credits",{credentials:"same-origin",cache:"no-store"});
      if(!r.ok)throw Error();
      const {credit}=await r.json();
      for(const a of links){
        const label=a.querySelector("[data-credit-label]")||a;
        a.removeAttribute("target");a.removeAttribute("rel");a.href="/account/profile";
        if(credit?.state==="ready"&&typeof credit.credits==="number"){
          label.textContent=credit.credits.toLocaleString("cs-CZ",{maximumFractionDigits:2})+" kr.  Dobít";
          a.href="https://aiengine.freshcrackers.cz/account/login?next=%2Faccount%23buy-credits";a.target="_blank";a.rel="noopener noreferrer";
        }else label.textContent=credit?.state==="unlinked"?"Propojit účet":credit?.state==="unavailable"?"Kredit nedostupný":"Kredity";
      }
    }catch{for(const a of links)(a.querySelector("[data-credit-label]")||a).textContent="Kredit nedostupný";}finally{busy=false;}
  }
  refresh();window.addEventListener("focus",refresh);document.addEventListener("visibilitychange",()=>{if(!document.hidden)refresh();});
})();