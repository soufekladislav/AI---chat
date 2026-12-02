/* First-party pilot: uses the same central launcher as registered worker hosts. */
(() => {
  const element=document.getElementById("fresh-account-drawer-config");
  if(!element||!window.FreshChatConnector)return;
  const config=JSON.parse(element.textContent);
  window.FreshChatConnector.mountDrawer({localPage:config.page,label:"Fresh Chat",parent:document.body});
})();
