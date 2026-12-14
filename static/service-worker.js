/* FC_BUILD is injected by /service-worker.js; version changes trigger browser updates.
   No private HTML, API data, attachments, or account information in Cache Storage. */
self.addEventListener("install",event=>event.waitUntil(self.skipWaiting()));
self.addEventListener("activate",event=>event.waitUntil((async()=>{
  for(const key of await caches.keys())if(key.startsWith("fresh-ai-chat-"))await caches.delete(key);
  await self.clients.claim();
})()));
self.addEventListener("fetch",event=>{
  if(event.request.method!=="GET"||event.request.mode!=="navigate"||new URL(event.request.url).origin!==self.location.origin)return;
  event.respondWith(fetch(event.request).catch(()=>new Response('<!doctype html><html lang="cs"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Fresh Chat – offline</title><body style="font:16px system-ui;padding:2rem;color:#31460f"><h1>Fresh Chat je offline</h1><p>Pro soukromé konverzace a AI odpovědi je nutné připojení k internetu.</p><a href="/">Zkusit znovu</a></body></html>',{status:503,headers:{"Content-Type":"text/html; charset=utf-8","Cache-Control":"no-store"}})));
});

self.addEventListener("push",event=>{
  // The actual notification text is only available after authentication.
  event.waitUntil(self.registration.showNotification("Fresh Chat",{body:"Máš nové oznámení.",icon:"/static/brand/icon-192.png",badge:"/static/brand/icon-192.png",tag:"fresh-chat-notice",data:{url:"/account/notifications"}}));
});
self.addEventListener("notificationclick",event=>{
  event.notification.close();
  event.waitUntil((async()=>{
    const target=new URL("/account/notifications",self.location.origin).href;
    for(const client of await self.clients.matchAll({type:"window",includeUncontrolled:true})){
      if(client.url===target&&client.focus){await client.focus();return;}
    }
    await self.clients.openWindow(target);
  })());
});
