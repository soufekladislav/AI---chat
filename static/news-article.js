(() => {
  const root=document.getElementById("fn-article"),link=document.getElementById("fn-original"),status=document.getElementById("fn-article-status");
  let info;
  try{
    info=JSON.parse(decodeURIComponent(location.hash.slice(1)));
    const u=new URL(info.url);
    if(u.protocol!=="https:"||u.username||u.password||u.port||u.origin===location.origin||!/^([a-z0-9-]+\.)+[a-z]{2,63}$/i.test(u.hostname)||/\.(local|internal|localhost|lan|home|test|invalid|onion)$/i.test(u.hostname))throw Error();
    link.href=u.href;link.hidden=false;status.textContent=info.source||u.hostname;
    document.getElementById("fn-article-title").textContent=typeof info.title==="string"?info.title.slice(0,500):"";
    const reader=document.getElementById("fn-reader"),frame=document.getElementById("fn-publisher-frame");
    frame.src=u.href;reader.hidden=false;
    const back=document.getElementById("fn-back");
    if(typeof info.back==="string"&&/^\/news(?:\?|$)/.test(info.back))back.href=info.back;
    try{const previous=new URL(document.referrer);if(previous.origin===location.origin&&previous.pathname==="/news")back.addEventListener("click",e=>{e.preventDefault();history.back();});}catch{}
    history.replaceState(null,"",location.pathname);
  }catch{status.textContent="Odkaz na původní článek není dostupný. Vrať se do feedu.";return;}
  if(info.click)link.addEventListener("click",()=>fetch("/api/news/click",{method:"POST",keepalive:true,headers:{"Content-Type":"application/json"},body:JSON.stringify({token:info.click})}).catch(()=>{}));
  if(root.dataset.ai!=="1"||root.dataset.auth!=="1"||typeof info.token!=="string"||!info.token)return;
  document.getElementById("fn-article-ai").hidden=false;
  const translate=document.getElementById("fn-translate"),ask=document.getElementById("fn-ask"),output=document.getElementById("fn-ai-output"),state=document.getElementById("fn-ai-status"),q=document.getElementById("fn-question");
  translate.hidden=!info.article;
  async function run(kind){
    if(kind==="question"&&!q.value.trim()){state.textContent="Napiš otázku.";return;}
    if(!confirm("Spustit AI zpracování za kredity?"))return;
    ask.disabled=translate.disabled=true;state.textContent="Zpracovávám…";output.textContent="";
    try{
      const r=await fetch("/api/news/article",{method:"POST",cache:"no-store",headers:{"Content-Type":"application/json","X-CSRF-Token":root.dataset.csrf},body:JSON.stringify({kind,token:info.token,question:q.value.trim()})});
      const d=await r.json();if(!r.ok||!d.ok)throw Error(d.error||"AI není dostupná.");
      output.textContent=d.output;state.textContent=d.source+" · "+d.scope+" · "+Number(d.credits_charged||0).toLocaleString("cs-CZ",{maximumFractionDigits:4})+" kreditů";
    }catch(e){state.textContent=e.message;}finally{ask.disabled=translate.disabled=false;}
  }
  translate.addEventListener("click",()=>run("article"));ask.addEventListener("click",()=>run("question"));
})();