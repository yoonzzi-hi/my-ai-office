"""one-off: new mask asset must be precached and the app must run offline."""
import os, sys, subprocess, time, json
os.environ.setdefault('LD_LIBRARY_PATH','/workspace/.chromium-libs/usr/lib/x86_64-linux-gnu')
from playwright.sync_api import sync_playwright
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PORT=8168
srv=subprocess.Popen([sys.executable,'-m','http.server',str(PORT),'--bind','127.0.0.1'],cwd=ROOT,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
time.sleep(1.2)
out={}
try:
    with sync_playwright() as p:
        b=p.chromium.launch(args=['--no-sandbox'])
        ctx=b.new_context(viewport={'width':1280,'height':1000})
        pg=ctx.new_page()
        errs=[]
        pg.on('pageerror', lambda e: errs.append(str(e)))
        pg.goto(f'http://127.0.0.1:{PORT}/index.html', wait_until='load')
        pg.wait_for_function('window.__V9__ && window.__V9__.ready===true', timeout=40000)
        pg.wait_for_timeout(3000)
        out['sw']=pg.evaluate("""async () => {
          const reg = await navigator.serviceWorker.getRegistration();
          const keys = await caches.keys();
          const mine = keys.filter(k => k.startsWith('my-ai-office-pwa-v9-'));
          const c = await caches.open(mine[0]);
          const reqs = await c.keys();
          return { active: !!(reg && reg.active), keys, cached: reqs.length,
                   hasMask: reqs.some(r => r.url.includes('window-glass-mask.png')),
                   build: (await (await fetch('data/v9/cache-manifest.json', {cache:'no-store'})).json()).build };
        }""")
        ctx.set_offline(True)
        pg.reload(wait_until='load')
        pg.wait_for_function('window.__V9__ && window.__V9__.ready===true', timeout=40000)
        pg.wait_for_timeout(2500)
        out['offline']=pg.evaluate("""() => {
          const v=window.OfficeView, b=v.renderer.lastBuild;
          return { ready: !!v.ready, actors: b.units.filter(u=>u.kind==='actor').length,
                   boxes: (v.renderer.lastHudBoxes||[]).length };
        }""")
        ctx.set_offline(False)
        pg.reload(wait_until='load')
        pg.wait_for_function('window.__V9__ && window.__V9__.ready===true', timeout=40000)
        out['backOnline']=pg.evaluate("() => !!window.OfficeView.ready")
        out['errors']=errs
        b.close()
finally:
    srv.terminate()
print(json.dumps(out, ensure_ascii=False, indent=1))
