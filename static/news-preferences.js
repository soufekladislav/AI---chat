(() => {
  const box=document.getElementById("fn-pref-assistant"),form=document.getElementById("fn-pref-form");
  if(!box||!form)return;
  const btn=document.getElementById("fn-pref-propose"),status=document.getElementById("fn-pref-status");
  btn.addEventListener("click",async()=>{
    const prompt=document.getElementById("fn-pref-prompt").value.trim();
    if(!prompt){status.textContent="Napiš, jaké zprávy chceš sledovat.";return;}
    btn.disabled=true;status.textContent="Připravuji návrh…";
    try{
      const r=await fetch("/api/news/preferences/propose",{method:"POST",cache:"no-store",headers:{"Content-Type":"application/json","X-CSRF-Token":box.dataset.csrf},body:JSON.stringify({prompt})});
      const data=await r.json();if(!r.ok||!data.ok)throw Error(data.error||"Návrh není dostupný.");
      const p=data.proposal;form.querySelectorAll("input[name=categories]").forEach(n=>n.checked=p.categories.includes(n.value));
      form.querySelector("input[name=foreign]").checked=p.foreign;form.querySelector("input[name=regions]").value=p.regions;
      status.textContent="Návrh je připravený. Zkontroluj ho a potvrď tlačítkem Uložit nastavení Fresh News.";
    }catch(e){status.textContent=e.message;}finally{btn.disabled=false;}
  });
})();