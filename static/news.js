(() => {
  "use strict";
  const root = document.querySelector("#fresh-news[data-view]");
  if (!root) return;
  const logged = root.dataset.auth === "1";
  const csrf = root.dataset.csrf;
  const view = root.dataset.view;
  const list = document.getElementById("fn-list");
  const status = document.getElementById("fn-status");
  const more = document.getElementById("fn-more");
  let page = Number(root.dataset.page || 0), busy = false;
  const seen = new Set(), saved = new Set(), favorites = new Map(), headlines = new Map();
  let translationGeneration=0, translationChain=Promise.resolve();
  function queueTranslations(batches,generation){
    if(!Array.isArray(batches)||!batches.length)return;
    translationChain=translationChain.then(async()=>{
      for(const batch of batches){
        if(generation!==translationGeneration)return;
        try{
          const r=await fetch("/api/news/headlines",{method:"POST",credentials:"same-origin",cache:"no-store",
            headers:{"Content-Type":"application/json"},body:JSON.stringify({batch})});
          if(!r.ok)return;
          const d=await r.json();
          if(generation!==translationGeneration)return;
          for(const result of d.items||[]){
            const h=headlines.get(result.url);
            if(!h||h.item.title!==result.title||typeof result.title_cs!=="string"||!result.title_cs.trim())continue;
            h.item.title_cs=result.title_cs;
            h.title.textContent=result.title_cs;
            h.note.textContent="Překlad titulku · "+h.item.title;
            h.thumb.setAttribute("aria-label",result.title_cs);
          }
          if(d.state==="unavailable"||d.state==="disabled"||d.state==="busy"){
            if(status&&!status.textContent)status.textContent="Některé překlady jsou dočasně nedostupné. Zobrazeny jsou originální titulky.";
            return;
          }
        }catch{
          if(status&&!status.textContent)status.textContent="Překlady se nepodařilo načíst. Zobrazeny jsou originální titulky.";
          return;
        }
      }
    });
  }
  async function write(path, data) {
    if (!logged) { location.href = "/account/register"; return false; }
    const response = await fetch(path, {method:"POST", credentials:"same-origin", cache:"no-store",
      headers:{"Content-Type":"application/json","X-CSRF-Token":csrf}, body:JSON.stringify(data)});
    if (!response.ok) throw new Error("Změnu se nepodařilo uložit.");
    return true;
  }
  function el(tag, text, cls) {
    const node = document.createElement(tag);
    if (text !== undefined) node.textContent = text;
    if (cls) node.className = cls;
    return node;
  }
  function safeLink(value) {
    try {const u = new URL(value);return u.protocol==="https:"&&!u.username&&!u.password?u.href:null;} catch {return null;}
  }
  function publisherLink(anchor,address,clickToken) {
    // Ordinary publisher navigation, independent of AI or frame permissions.
    // Keep the feed open; installed PWAs delegate external navigation to the OS.
    anchor.href=address;
    anchor.target="_blank";
    anchor.rel="noopener noreferrer";
    if(clickToken){
      const record=()=>{void fetch("/api/news/click",{method:"POST",keepalive:true,headers:{"Content-Type":"application/json"},body:JSON.stringify({token:clickToken})}).catch(()=>{});};
      anchor.addEventListener("click",record);
      anchor.addEventListener("auxclick",e=>{if(e.button===1)record();});
    }
  }
  function button(label, fn) {
    const b = el("button",label,"fn-action"); b.type="button";
    b.addEventListener("click", async () => {
      b.disabled=true;
      try { await fn(b); } catch (e) { window.alert(e.message || "Akci se nepodařilo dokončit."); } finally {b.disabled=false;}
    });
    return b;
  }
  function card(item) {
    const address = safeLink(item.url);
    if (!address || seen.has(address)) return;
    seen.add(address);
    const article = el("article",undefined,"fn-item");
    const date = item.date && new Date(item.date);
    const when = date && !Number.isNaN(date.getTime()) ? date.toLocaleString("cs-CZ",{dateStyle:"short",timeStyle:"short"}) : "";
    const body=el("div",undefined,"fn-card-body");
    body.append(el("small",[item.source,item.country,when].filter(Boolean).join(" · ")));
    const foreign = String(item.language||"").toLowerCase().split("-")[0] !== "cs";
    const title = el("a",item.title_cs||item.title,"fn-title");
    publisherLink(title,address,item.click_token);
    body.append(title);
    const note=foreign?el("small",item.title_cs?"Překlad titulku · "+item.title:"Originální titulek · "+String(item.language||"").toUpperCase()):null;
    if(note)body.append(note);
    const thumb=el("a",undefined,"fn-thumb");
    publisherLink(thumb,address,item.click_token);thumb.setAttribute("aria-label",item.title_cs||item.title);
    if(note)headlines.set(item.url,{item,title,note,thumb});
    const placeholder=el("span","Bez obrázku","fn-thumb-placeholder");
    thumb.append(placeholder);
    const image=safeLink(item.image);
    if(image){
      const img=document.createElement("img");img.alt="";img.loading="lazy";img.decoding="async";img.referrerPolicy="no-referrer";
      img.addEventListener("load",()=>{placeholder.hidden=true;},{once:true});
      img.addEventListener("error",()=>{img.remove();placeholder.hidden=false;},{once:true});
      img.src=image;thumb.append(img);
    }
    article.classList.add("fn-with-thumb");article.append(thumb,body);
    const actions=el("div",undefined,"fn-actions");
    const save=button(saved.has(address)?"Odebrat záložku":"Uložit",async b=>{
      const enabled=!saved.has(address);
      if(await write("/api/news/bookmark",{url:address,source:item.source,enabled})){
        enabled?saved.add(address):saved.delete(address);
        b.textContent=enabled?"Odebrat záložku":"Uložit";b.setAttribute("aria-pressed",String(enabled));
      }
    });
    save.setAttribute("aria-pressed",String(saved.has(address)));
    const fav=button(favorites.get(item.media)?"♥ Médium":"♡ Médium",async b=>{
      const enabled=!favorites.get(item.media);
      if(await write("/api/news/favorite",{media:item.media,enabled})){
        favorites.set(item.media,enabled);
        root.querySelectorAll("button[data-favorite]").forEach(n=>{
          if(n.dataset.favorite===item.media){n.textContent=n.closest(".fn-item")?(enabled?"♥ Médium":"♡ Médium"):(enabled?"♥":"♡");n.setAttribute("aria-pressed",String(enabled));}
        });
      }
    });
    fav.dataset.favorite=item.media;fav.setAttribute("aria-pressed",String(!!favorites.get(item.media)));
    actions.append(fav,save,button("Zeptat se",async()=>{location.href=logged?"/news/article#"+encodeURIComponent(JSON.stringify({url:address,token:item.article_token,click:item.click_token,article:item.article_allowed,title:item.title_cs||item.title,source:item.source,back:location.pathname+location.search,ask:true})):"/account/register";}),button("Sdílet",async ()=>{
      if(navigator.share){try{await navigator.share({title:item.title,url:address});}catch(e){if(e.name!=="AbortError")throw e;}}
      else if(navigator.clipboard){await navigator.clipboard.writeText(address);window.alert("Odkaz zkopírován.");}
      else window.prompt("Zkopíruj odkaz:",address);
    }));
    body.append(actions);list.append(article);
  }
  async function load(reset=false) {
    if(!list||busy)return;
    busy=true;more.disabled=true;
    if(reset){translationGeneration++;page=0;list.replaceChildren();seen.clear();headlines.clear();}
    status.textContent="Načítám aktuální zdroje…";
    try{
      const q=new URLSearchParams({category:root.dataset.category,view,page:String(page),media:root.dataset.media||""});
      const r=await fetch("/api/news/feed?"+q,{credentials:"same-origin",cache:"no-store"});
      if(!r.ok)throw Error("Zdroje jsou dočasně nedostupné.");
      const d=await r.json();d.items.forEach(card);
      status.textContent=d.unavailable?"Některé zdroje se nepodařilo načíst.":(!list.childElementCount?"Pro tento výběr nejsou dostupné zprávy.":"");
      more.hidden=!d.more;page++;
      queueTranslations(d.translation_batches,translationGeneration);
    }catch(e){status.textContent=e.message||"Načítání selhalo.";}finally{busy=false;more.disabled=false;}
  }
  root.querySelectorAll("button[data-favorite]").forEach(b=>{
    favorites.set(b.dataset.favorite,b.getAttribute("aria-pressed")==="true");
    b.addEventListener("click",async()=>{
      b.disabled=true;const enabled=b.getAttribute("aria-pressed")!=="true";
      try{if(await write("/api/news/favorite",{media:b.dataset.favorite,enabled})){location.reload();}}
      catch(e){window.alert(e.message);}finally{b.disabled=false;}
    });
  });
  root.querySelectorAll("[data-remove]").forEach(b=>b.addEventListener("click",async()=>{
    b.disabled=true;try{if(await write("/api/news/bookmark",{url:b.dataset.remove,enabled:false}))b.closest("article").remove();}
    catch(e){window.alert(e.message);}finally{b.disabled=false;}
  }));
  async function init(){
    if(logged&&list){
      try{
        const r=await fetch("/api/news/bookmarks",{cache:"no-store"});
        if(r.ok){const d=await r.json();d.urls.forEach(u=>saved.add(u));(d.favorites||[]).forEach(k=>favorites.set(k,true));}
      }catch{}
    }
    if(list){more.addEventListener("click",()=>load());document.getElementById("fn-reload").addEventListener("click",()=>load(true));load();}
  }
  init();
})();