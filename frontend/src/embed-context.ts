// Private host embeds do not keep polling while the browser tab is hidden.
// A visible tab still checks every 30 s; resume/focus/reconnect trigger a check.
// The public Advisor keeps its existing lifecycle. Actual API operations always
// perform their own server-side authorization; this is only an idle heartbeat.
export function watchEmbedContext(check:()=>Promise<unknown>,pauseWhenHidden:boolean,win:Window=window,doc:Document=document):()=>void {
  const run=()=>{if(!pauseWhenHidden||!doc.hidden)void check().catch(()=>{});};
  const visible=()=>{if(!doc.hidden)run();};
  const interval=win.setInterval(run,30000);
  win.addEventListener("focus",run);
  win.addEventListener("online",run);
  doc.addEventListener("visibilitychange",visible);
  return()=>{win.clearInterval(interval);win.removeEventListener("focus",run);win.removeEventListener("online",run);doc.removeEventListener("visibilitychange",visible);};
}
