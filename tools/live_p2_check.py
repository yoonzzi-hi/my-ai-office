"""live (GitHub Pages) 확인: 새 빌드·마스크 자산·프리셋 5종·오류 0."""
import json, os, time
os.environ.setdefault('LD_LIBRARY_PATH','/workspace/.chromium-libs/usr/lib/x86_64-linux-gnu')
from playwright.sync_api import sync_playwright
URL='https://yoonzzi-hi.github.io/my-ai-office/'
out={}
with sync_playwright() as p:
    b=p.chromium.launch(args=['--no-sandbox'])
    ctx=b.new_context(viewport={'width':1280,'height':1000})
    pg=ctx.new_page()
    errs={'console':[],'page':[],'request':[]}
    pg.on('console', lambda m: errs['console'].append(m.text) if m.type=='error' else None)
    pg.on('pageerror', lambda e: errs['page'].append(str(e)))
    pg.on('requestfailed', lambda r: errs['request'].append(r.url+' :: '+(r.failure or '')))
    pg.on('response', lambda r: errs['request'].append(f'{r.url} :: HTTP {r.status}') if r.status>=400 else None)
    pg.goto(URL, wait_until='load')
    pg.wait_for_function('window.__V9__ && window.__V9__.ready===true', timeout=60000)
    pg.wait_for_timeout(4000)
    out['boot']=pg.evaluate("""async () => {
      const v=window.OfficeView;
      const man = await (await fetch('data/v9/cache-manifest.json',{cache:'no-store'})).json();
      const reg = await navigator.serviceWorker.getRegistration();
      const keys = await caches.keys();
      return { ready:!!v.ready, build:man.build, files:man.files.length,
               hasMask: man.files.includes('assets/v9/window-glass-mask.png'),
               mask: (v.world.map.weatherAreas[0]||{}).mask||null,
               validation: v.world.validation && v.world.validation.ok,
               sw: !!(reg&&reg.active), caches: keys.filter(k=>k.startsWith('my-ai-office-pwa-v9-')) };
    }""")
    out['presets']={}
    for preset in ['am','pm','night','rain','snow']:
        r=pg.evaluate("""(p)=>{const v=window.OfficeView; v.frozen=true; v.applyPreset(p,true); v.state.clock=3; v.renderer.draw(v.state);
          const b=v.renderer.lastBuild;
          return {actors:b.units.filter(u=>u.kind==='actor').length, parts:b.units.filter(u=>u.kind==='part').length};}""", preset)
        out['presets'][preset]=r
        pg.locator('#office-canvas').screenshot(path=os.path.join('/workspace/work/v90/repo/qa/evidence', f'p2-live-{preset}.png'))
    out['errors']=errs
    b.close()
print(json.dumps(out, ensure_ascii=False, indent=1))
