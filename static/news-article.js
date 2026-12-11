(() => {
  const link=document.getElementById("fn-original"), status=document.getElementById("fn-article-status");
  try{
    const url=new URL(decodeURIComponent(location.hash.slice(1)));
    if(url.protocol!=="https:"||url.username||url.password)throw Error();
    link.href=url.href;link.hidden=false;status.textContent=url.hostname;
  }catch{status.textContent="Odkaz na původní článek není dostupný.";}
})();