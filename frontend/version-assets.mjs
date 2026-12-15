// Standalone HTML addresses real version-specific files, not a query string
// which a proxy/CDN may ignore. Keep the stable names for Advisor/embed.
import { readFileSync,copyFileSync } from "node:fs";
const version=readFileSync(new URL("../app.py",import.meta.url),"utf8").match(/^APP_VERSION = "(\d+\.\d+\.\d+(?:\.\d+)?)"$/m)?.[1];
if(!version)throw Error("Invalid Fresh Chat release version");
for(const [name,ext] of [["entry","js"],["style","css"]]){
  const dir=new URL("../static/fresh-chat-ui/",import.meta.url);
  copyFileSync(new URL(name+"."+ext,dir),new URL(name+"-"+version+"."+ext,dir));
}
console.log("Standalone frontend assets: "+version);
