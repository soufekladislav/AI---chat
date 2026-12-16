"""Real Czech PCM and Web Audio in Chromium, with no external network.
Requires playwright and Chrome (CI runner; FRESH_TEST_CHROME overrides binary).
Physical mobile/iOS/PWA is a separate acceptance test, not represented here.
"""
import functools, http.server, os, shutil, threading
from pathlib import Path
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1]
class Handler(http.server.SimpleHTTPRequestHandler):
    seen=[]
    def do_GET(self):
        self.seen.append(self.path)
        super().do_GET()
    def log_message(self,*args):pass

def main():
    binary=os.environ.get("FRESH_TEST_CHROME") or shutil.which("google-chrome") or shutil.which("chromium")
    assert binary,"Chrome required"
    server=http.server.ThreadingHTTPServer(('127.0.0.1',0),functools.partial(Handler,directory=str(ROOT)))
    threading.Thread(target=server.serve_forever,daemon=True).start()
    origin=f'http://127.0.0.1:{server.server_port}'
    try:
        with sync_playwright() as p:
            args=['--no-sandbox','--disable-dev-shm-usage']
            if os.environ.get('FRESH_TEST_SINGLE_PROCESS'):args+=['--single-process','--no-zygote']
            browser=p.chromium.launch(executable_path=binary,args=args)
            context=browser.new_context(viewport={'width':390,'height':844},is_mobile=True,has_touch=True)
            external=[]
            def restrict(route):
                if route.request.url.startswith(origin+'/'):route.continue_()
                else:external.append(route.request.url);route.abort()
            context.route('**/*',restrict)
            page=context.new_page();page.set_default_timeout(120000)
            page.goto(origin+'/tests/fresh-voice-browser.html')
            page.wait_for_function('window.voiceReady===true')
            pcm=page.evaluate('''async () => {
              const w=new Worker('/static/fresh-chat-ui/voice/2.0.0/worker.js'); let id=0;
              const read=text=>new Promise((resolve,reject)=>{
                const timeout=setTimeout(()=>reject(Error('voice timeout')),120000);
                w.onmessage=e=>{if(e.data.type==='status')return;clearTimeout(timeout);if(e.data.error)return reject(Error(e.data.error));
                  const a=e.data.pcm;resolve({n:a.length,rate:e.data.sampleRate,peak:a.reduce((m,v)=>Math.max(m,Math.abs(v)),0)});};
                w.onerror=e=>{clearTimeout(timeout);reject(Error(e.message));};w.postMessage({id:++id,text});
              });
              const result=[await read('Ahoj, tady Fresh Voice. Zkouším český hlas.'),await read('Druhý test. Čteme článek bez kreditů.')];w.terminate();return result;
            }''')
            assert all(x['rate']==22050 and x['n']>22050 and 0.01<x['peak']<2 for x in pcm),pcm
            before=Handler.seen.count('/static/fresh-chat-ui/voice/2.0.0/jirka.onnx')
            assert before==1,before
            assert page.evaluate('window.voice.prepare()') is True
            assert page.evaluate('window.voice.getSnapshot().readiness')=='ready'
            assert page.evaluate('window.started')==0,'preparation must be silent'
            assert Handler.seen.count('/static/fresh-chat-ui/voice/2.0.0/jirka.onnx')==before,'warmup should use cached model'
            page.get_by_role('button',name='Přečíst nahlas').click()
            page.wait_for_function('window.started>0 || window.voiceError')
            assert page.evaluate('window.started')==1,page.evaluate('window.voiceError')
            page.get_by_role('button',name='Zastavit předčítání').click()
            page.wait_for_function('window.voice.getSnapshot().activeId===null')
            assert Handler.seen.count('/static/fresh-chat-ui/voice/2.0.0/jirka.onnx')==before,'model fetched again despite cache'
            assert not external,external
            print('Actual Czech PCM, click-to-play, stop, cached model, zero external requests:',pcm)
            browser.close()
    finally:server.shutdown();server.server_close()
if __name__=='__main__':main()
