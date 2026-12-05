/** Shared render-only normalization. No raw HTML is ever mounted in chat messages. */
export function safeHref(href?:string,origin?:string):string|null{
  try{if(!href||/[\u0000-\u0020\\]/.test(href))return null;const u=origin&&href.startsWith("/")&&!href.startsWith("//")?new URL(href,origin):new URL(href);return ["https:","http:"].includes(u.protocol)&&!u.username&&!u.password?u.href:null;}catch{return null;}
}
function entities(value:string):string{
  return value.replace(/&(?:amp|lt|gt|quot|apos|#\d{1,7}|#x[0-9a-f]{1,6});/gi,match=>{
    const token=match.slice(1,-1).toLowerCase();
    const names:Record<string,string>={amp:"&",lt:"<",gt:">",quot:'"',apos:"'"};
    if(names[token])return names[token];
    const code=token.startsWith("#x")?parseInt(token.slice(2),16):parseInt(token.slice(1),10);
    return Number.isFinite(code)&&code>31&&code<=0x10ffff&&!(code>=0xd800&&code<=0xdfff)?String.fromCodePoint(code):"";
  });
}
export function linkDestination(href:string|undefined,origin:string,framed=false){
  const url=safeHref(href,origin);
  if(!url)return null;
  const internal=new URL(url).origin===new URL(origin).origin;
  return {href:url,target:internal?(framed?"_top":"_self"):"_blank",rel:internal?undefined:"noopener noreferrer"};
}
export function normalizeChatLinks(content:string,origin?:string):string{
  // Preserve code fences/inline code verbatim. Convert only complete quoted anchors.
  return content.split(/(\x60{3,}[\s\S]*?\x60{3,}|\x60[^\x60\n]*\x60)/g).map((part,i)=>{
    if(i%2)return part;
    return part.replace(/<a\b([^>]{0,2048})>([\s\S]{0,2048}?)<\/a\s*>/gi,(_all,attrs:string,body:string)=>{
      const match=attrs.match(/(?:^|\s)href\s*=\s*(["'])(.*?)\1/i);
      const label=entities(body.replace(/<[^>]*>/g,"")).replace(/[\r\n]+/g," ").trim().replace(/[\\[\]*_\x60<>]/g,"\\$&");
      const url=safeHref(match?entities(match[2]):"",origin);
      if(!url)return label;
      return "["+(label||url.replace(/[\\[\]]/g,"\\$&"))+"](<"+url.replace(/</g,"%3C").replace(/>/g,"%3E")+">)";
    });
  }).join("");
}
