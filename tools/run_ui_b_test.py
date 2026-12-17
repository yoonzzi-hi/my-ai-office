#!/usr/bin/env python3
"""MY AI OFFICE v9.0 — B안(타이쿤 HUD) UI 적용 검증 (headless Chromium).

검사 항목
 1. 부팅: 콘솔 오류 0 · 페이지 오류 0 · 8인 렌더 · 8석 착석
 2. 타이포: font-family 1종(Pretendard) · 렌더 글씨 크기 ⊆ {11,13,14,18} · 9px 이하 0
 3. 레이아웃: 가로 스크롤 0 · 페이지 오버플로 0 · 글자 넘침/잘림 0
 4. 기능: 독 4탭 전환 · 더보기 시트 · 모션/날씨/상태복사 · 필터 · 담당 팝오버 ·
          캐릭터 탭 상세 시트 · 8인 착석·되돌아가기(2사이클) · 격자 왕복
결과 -> qa/ui-b-test-results.json, 스크린샷 -> qa/evidence/ui-b-*.png
"""
import json
import os
import socket
import subprocess
import sys
import time

from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EVID = os.path.join(ROOT, "qa/evidence")
os.makedirs(EVID, exist_ok=True)
PORT = 8161
URL = f"http://127.0.0.1:{PORT}/index.html"
CHROMIUM_LIBS = "/workspace/.chromium-libs/usr/lib/x86_64-linux-gnu"

TYPO_JS = r"""
() => {
  const allowed = {11:1,13:1,14:1,18:1};
  const fams = {}, sizes = {}, small = [], big = [];
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  const nodes = [];
  while (walker.nextNode()) {
    const n = walker.currentNode;
    if (!n.nodeValue || !n.nodeValue.trim()) continue;
    const el = n.parentElement;
    if (!el) continue;
    const cs = getComputedStyle(el);
    if (cs.display === 'none' || cs.visibility === 'hidden') continue;
    const r = el.getBoundingClientRect();
    if (r.width < 1 || r.height < 1) continue;
    const px = parseFloat(cs.fontSize);
    sizes[px] = (sizes[px] || 0) + 1;
    fams[cs.fontFamily.split(',')[0].replace(/["']/g, '')] = 1;
    if (px <= 9) small.push({ t: n.nodeValue.trim().slice(0, 24), px, cls: el.className });
    if (!allowed[Math.round(px)]) big.push({ t: n.nodeValue.trim().slice(0, 24), px, cls: el.className,
                                             id: el.id });
  }
  // input placeholder / value text
  document.querySelectorAll('input,textarea,select').forEach(el => {
    const cs = getComputedStyle(el);
    if (cs.display === 'none') return;
    const px = parseFloat(cs.fontSize);
    sizes[px] = (sizes[px] || 0) + 1;
    if (px <= 9) small.push({ t: 'input', px, cls: el.className });
    if (!allowed[Math.round(px)]) big.push({ t: 'input', px, cls: el.className, id: el.id });
  });
  return { sizes, fams: Object.keys(fams), small, offTier: big };
}
"""

LAYOUT_JS = r"""
() => {
  const docW = document.documentElement.scrollWidth;
  const vw = window.innerWidth;
  const out = { docW, vw, hOverflowPx: Math.max(0, docW - vw), docH: document.documentElement.scrollHeight,
                vh: window.innerHeight };
  // text that overflows its own box
  const over = [], clip = [];
  document.querySelectorAll('body *').forEach(el => {
    if (!el.childNodes || !el.childNodes.length) return;
    const cs = getComputedStyle(el);
    if (cs.display === 'none' || cs.visibility === 'hidden') return;
    const hasText = Array.from(el.childNodes).some(n => n.nodeType === 3 && n.nodeValue.trim());
    if (!hasText) return;
    const r = el.getBoundingClientRect();
    if (r.width < 1 || r.height < 1) return;
    if (el.scrollWidth > el.clientWidth + 1 && cs.overflowX !== 'visible') {
      over.push({ id: el.id, cls: String(el.className).slice(0, 40),
                  sw: el.scrollWidth, cw: el.clientWidth, t: el.textContent.trim().slice(0, 24) });
    }
    // clipped by an ancestor with overflow hidden
    let p = el.parentElement;
    while (p && p !== document.body) {
      const pcs = getComputedStyle(p);
      if (pcs.overflowX === 'hidden' || pcs.overflow === 'hidden') {
        const pr = p.getBoundingClientRect();
        if (r.left < pr.left - 2 || r.right > pr.right + 2) {
          clip.push({ id: el.id || p.id, cls: String(el.className).slice(0, 30),
                      t: el.textContent.trim().slice(0, 24),
                      dLeft: +(pr.left - r.left).toFixed(1), dRight: +(r.right - pr.right).toFixed(1) });
          break;
        }
      }
      p = p.parentElement;
    }
  });
  out.over = over; out.clip = clip;
  const cols = ['res-seat','res-run','res-done','res-weather'].map(id => {
    const el = document.getElementById(id); if (!el) return null;
    const r = el.getBoundingClientRect();
    return { id, x: +r.left.toFixed(1), y: +r.top.toFixed(1), w: +r.width.toFixed(1), h: +r.height.toFixed(1),
             text: el.textContent.replace(/\s+/g,' ').trim() };
  });
  out.resChips = cols.filter(Boolean);
  const stage = document.getElementById('office-stage').getBoundingClientRect();
  const inner = document.getElementById('office-inner').getBoundingClientRect();
  out.stage = { w: +stage.width.toFixed(1), h: +stage.height.toFixed(1), top: +stage.top.toFixed(1) };
  out.inner = { w: +inner.width.toFixed(1), h: +inner.height.toFixed(1) };
  const dock = document.querySelector('.dock').getBoundingClientRect();
  const drawer = document.querySelector('.drawer').getBoundingClientRect();
  out.dock = { top: +dock.top.toFixed(1), h: +dock.height.toFixed(1) };
  out.drawer = { top: +drawer.top.toFixed(1), bottom: +drawer.bottom.toFixed(1) };
  out.fontLoaded = document.fonts ? Array.from(document.fonts).map(f => f.family + ':' + f.status) : [];
  return out;
}
"""


def wait_ready(page, ms=40000):
    t0 = time.time()
    while time.time() - t0 < ms / 1000:
        if page.evaluate("() => !!(window.__V9__ && window.__V9__.ready)"):
            return True
        page.wait_for_timeout(300)
    return False


def probe(browser, label, viewport, dpr, mobile):
    ctx = browser.new_context(viewport=viewport, device_scale_factor=dpr, is_mobile=mobile, has_touch=mobile)
    page = ctx.new_page()
    errors = []
    page.on("console", lambda m: errors.append({"type": m.type, "text": m.text[:240]})
            if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append({"type": "pageerror", "text": str(e)[:240]}))
    page.goto(URL, wait_until="load", timeout=60000)
    ready = wait_ready(page)
    page.wait_for_timeout(5200)          # 8명 입장(0.35 + 0.42*7 ≈ 3.3s) + 여유

    out = {"label": label, "ready": ready, "viewport": viewport, "dpr": dpr, "mobile": mobile}

    # ---- 1. 부팅 상태
    boot = page.evaluate("""() => {
      const v = window.__V9__ || {}, view = v.view, s = view ? view.getSummary() : null;
      return { error: v.error || null, actors: s ? s.actors.length : 0,
               seated: s ? s.actors.filter(a => a.mode === 'seated').length : 0,
               fps: s ? s.fps : null, preset: view ? view.getPreset() : null,
               compactHud: view ? !!view.renderer.lastHudCompact : null,
               hudBoxes: view ? (view.renderer.lastHudBoxes || []).length : null,
               canvas: (() => { const c = document.getElementById('office-canvas');
                                const r = c.getBoundingClientRect();
                                return [+r.width.toFixed(1), +r.height.toFixed(1)]; })() };
    }""")
    out["boot"] = boot

    # ---- 2. 타이포 / 3. 레이아웃 (실제 업무 카드가 보이는 상태로 측정)
    sim = page.evaluate("""() => window.MYAIOFFICE_V9.simulate([
      { id:'UP-2612171', title:'12월 조합원 안내문 초안', field:'축협', ai:'피클', status:'진행중',
        priority:'높음(오늘)', dueDate:'2026-12-17', mode:'비용 절약', registeredAt:'2026-12-17 09:10',
        detail:'12월 조합원 대상 금리·상품 안내문 초안을 작성하고 표는 3줄로 정리' },
      { id:'UP-2612172', title:'숏츠 9단계 대본 검토', field:'숏츠', ai:'클로드', status:'검토필요',
        priority:'보통(이번 주)', dueDate:'2026-12-18', mode:'정밀 검토', registeredAt:'2026-12-17 10:20' },
      { id:'UP-2612173', title:'주간 회의록 정리', field:'축협', ai:'제미나이', status:'완료',
        priority:'보통(이번 주)', dueDate:'2026-12-17', doneAt:'2026-12-17 14:02', registeredAt:'2026-12-17 13:40' },
      { id:'UP-2612174', title:'금리 동향 자료 조사', field:'축협', ai:'GPT', status:'진행중',
        priority:'높음(오늘)', dueDate:'2026-12-18', mode:'비용 절약', registeredAt:'2026-12-17 11:05' },
      { id:'UP-2612175', title:'릴스 썸네일 후보 정리', field:'숏츠', ai:'그록', status:'대기',
        priority:'낮음(여유될 때)', registeredAt:'2026-12-17 11:30' },
      { id:'UP-2612176', title:'연말 정산 서류 확인', field:'개인', ai:'피클', status:'대기',
        priority:'보통(이번 주)', dueDate:'2026-12-24', registeredAt:'2026-12-17 12:00' },
      { id:'UP-2612177', title:'블루클럽 회식 장소 정리', field:'개인', ai:'뮤즈', status:'완료',
        doneAt:'2026-12-17 15:30', registeredAt:'2026-12-16 18:20' },
      { id:'UP-2612178', title:'금요일 회의록 템플릿 점검', field:'축협', ai:'클로드', status:'승인대기',
        priority:'보통(이번 주)', dueDate:'2026-12-18', registeredAt:'2026-12-17 08:40' }
    ])""")
    page.wait_for_timeout(600)
    out["simulate"] = sim
    out["typo"] = page.evaluate(TYPO_JS)
    out["layout"] = page.evaluate(LAYOUT_JS)

    # ---- 4. 기능 검증
    func = {}
    # 4-1 독 4탭
    tabs = []
    for panel in ["order", "staff", "road", "dash"]:
        page.click(f"#tabbtn-{panel}")
        page.wait_for_timeout(260)
        st = page.evaluate("""(p) => {
          const el = document.getElementById('panel-' + p);
          const tab = document.getElementById('tabbtn-' + p);
          const vis = el && !el.hidden && el.getBoundingClientRect().height > 0;
          return { panel: p, visible: !!vis, selected: tab.getAttribute('aria-selected'),
                   scrollY: Math.round(window.scrollY) };
        }""", panel)
        tabs.append(st)
    func["tabs"] = tabs

    # 4-2 더보기 시트 · 모션 · 날씨 · 상태복사
    page.click("#more-btn")
    page.wait_for_timeout(360)
    sheet = page.evaluate("""() => {
      const s = document.getElementById('sheet');
      const r = s.getBoundingClientRect();
      return { open: s.classList.contains('show'), top: +r.top.toFixed(1),
               bottom: +r.bottom.toFixed(1), ariaHidden: s.getAttribute('aria-hidden'),
               expanded: document.getElementById('more-btn').getAttribute('aria-expanded') };
    }""")
    page.click("#motion-toggle")
    page.wait_for_timeout(200)
    motion = page.evaluate("""() => {
      const v = window.OfficeView;
      return { motion: v.motion, label: document.getElementById('motion-toggle').textContent.trim(),
               pressed: document.getElementById('motion-toggle').getAttribute('aria-pressed') };
    }""")
    page.click("#motion-toggle")
    page.wait_for_timeout(150)
    page.click("#speed-seg button[data-speed='1.5']")
    page.wait_for_timeout(150)
    speed = page.evaluate("() => ({ speed: window.OfficeView.speed, checked: document.querySelector(\"#speed-seg button[data-speed='1.5']\").getAttribute('aria-checked') })")

    # 수다모드 · 배경/날씨 버튼 · 완료보고
    page.click("#chat-toggle")
    page.wait_for_timeout(250)
    chat = page.evaluate("() => ({ on: window.OfficeView.chatMode, label: document.getElementById('chat-state').textContent, pressed: document.getElementById('chat-toggle').getAttribute('aria-pressed') })")
    page.click("#chat-toggle")
    page.wait_for_timeout(200)
    page.click("#tod-bar button[data-tod='night']")
    page.wait_for_timeout(280)
    tod = page.evaluate("() => ({ preset: window.OfficeView.getPreset(), auto: !!window.OfficeView.autoTod, checked: document.querySelector(\"#tod-bar button[data-tod='night']\").getAttribute('aria-checked') })")

    before = page.evaluate("() => ({ preset: window.OfficeView.getPreset(), auto: !!window.OfficeView.autoTod, chip: document.getElementById('res-weather').textContent.replace(/\\s+/g,' ').trim() })")

    page.click("#v76-copy-btn")
    page.wait_for_timeout(500)
    copy = page.evaluate("() => ({ toast: document.getElementById('toast').textContent, shown: document.getElementById('toast').classList.contains('show') })")

    # 완료 보고 — 완료 업무가 있으면 업무 보드로 돌아온다(시트는 닫힘)
    page.click("#demo-report")
    page.wait_for_timeout(360)
    report = page.evaluate("() => ({ toast: document.getElementById('toast').textContent, sheetOpen: document.getElementById('sheet').classList.contains('show'), panel: document.getElementById('panel-dash').hidden ? 'other' : 'dash' })")
    page.click("#more-btn")
    page.wait_for_timeout(360)

    page.click("#sheet-close")
    page.wait_for_timeout(320)
    closed = page.evaluate("() => ({ open: document.getElementById('sheet').classList.contains('show'), ariaHidden: document.getElementById('sheet').getAttribute('aria-hidden') })")

    # 시트를 닫은 뒤 HUD 날씨 칩으로 배경·날씨 전환
    page.click("#res-weather")
    page.wait_for_timeout(320)
    after = page.evaluate("() => ({ preset: window.OfficeView.getPreset(), auto: !!window.OfficeView.autoTod, chip: document.getElementById('res-weather').textContent.replace(/\\s+/g,' ').trim(), toast: document.getElementById('toast').textContent })")
    func["sheet"] = {"open": sheet, "closed": closed, "motion": motion, "speed": speed,
                     "chat": chat, "tod": tod, "report": report,
                     "weather": {"before": before, "after": after}, "copy": copy}

    # 4-3 필터 · 담당 팝오버
    fcounts = {}
    for f in ["진행", "대기", "완료", "전체"]:
        page.click(f".filters .f[data-filter='{f}']")
        page.wait_for_timeout(220)
        fcounts[f] = page.evaluate("""() => ({
          rows: document.querySelectorAll('#task-list .task').length,
          count: document.getElementById('list-count').textContent,
          pressed: Array.from(document.querySelectorAll('.filters .f[data-filter]')).filter(b => b.getAttribute('aria-pressed') === 'true').map(b => b.getAttribute('data-filter'))
        })""")
    page.click("#assign-btn")
    page.wait_for_timeout(250)
    pop = page.evaluate("""() => ({
      open: !document.getElementById('assign-pop').hidden,
      ai: document.querySelectorAll('#ai-chips .chip').length,
      status: document.querySelectorAll('#status-chips .chip').length,
      field: document.querySelectorAll('#field-chips .chip').length,
      expanded: document.getElementById('assign-btn').getAttribute('aria-expanded')
    })""")
    page.click("#ai-chips .chip:nth-child(1)")
    page.wait_for_timeout(250)
    aifilter = page.evaluate("() => ({ rows: document.querySelectorAll('#task-list .task').length, toast: document.getElementById('toast').textContent })")
    page.click("#ai-chips .chip:nth-child(1)")
    page.click("#assign-btn")
    page.wait_for_timeout(200)
    func["filters"] = {"perFilter": fcounts, "assignPop": pop, "aiFilter": aifilter}

    # 4-4 업무 카드 열기 (상세) + 요청 담기
    page.evaluate("() => { const b = document.querySelector('#task-list .task-head'); if (b) b.click(); }")
    page.wait_for_timeout(320)
    opened = page.evaluate("""() => {
      const open = document.querySelector('#task-list .task.open');
      return { open: !!open, detail: !!document.querySelector('#task-list .task.open .detail'),
               acts: document.querySelectorAll('#task-list .task.open .act').length,
               overflowY: (() => { const r = document.getElementById('task-list');
                 return { scrollH: r.scrollHeight, clientH: r.clientHeight }; })() };
    }""")
    page.evaluate("() => { const a = document.querySelector('#task-list .task.open .act'); if (a) a.click(); }")
    page.wait_for_timeout(300)
    pending = page.evaluate("() => ({ bar: document.getElementById('pending-bar').classList.contains('show'), text: document.getElementById('pending-text').textContent.slice(0, 60) })")
    if pending["bar"]:
        page.click("#pending-close")
        page.wait_for_timeout(200)
    page.evaluate("() => { const b = document.querySelector('#task-list .task.open .task-head'); if (b) b.click(); }")
    func["task"] = {"opened": opened, "pending": pending}

    # 4-5 캐릭터 탭 → 상세 시트
    page.evaluate("""() => {
      const v = window.OfficeView;
      v.frozen = true;
      const b = v.renderer.lastBuild;
      const u = b.units.find(x => x.kind === 'actor' && x.actorId === 'gpt');
      const cv = document.getElementById('office-canvas');
      const r = cv.getBoundingClientRect();
      const lx = u.drawRect.x + u.drawRect.w / 2, ly = u.drawRect.y + u.drawRect.h * 0.55;
      window.__pt = { x: r.left + lx * (r.width / 1200), y: r.top + ly * (r.height / 800) };
      v.frozen = false;
    }""")
    pt = page.evaluate("() => window.__pt")
    page.mouse.click(pt["x"], pt["y"])
    page.wait_for_timeout(320)
    detail = page.evaluate("""() => {
      const d = document.getElementById('office-detail');
      const r = d.getBoundingClientRect();
      return { hidden: d.hidden, name: (d.querySelector('.od-top b') || {}).textContent || '',
               status: (d.querySelector('.od-st') || {}).textContent || '',
               bottom: +r.bottom.toFixed(1), top: +r.top.toFixed(1),
               selected: window.OfficeView.selected,
               bubble: Object.keys(window.OfficeView.state.ui.bubbles) };
    }""")
    page.evaluate("() => { const x = document.getElementById('od-close'); if (x) x.click(); }")
    page.wait_for_timeout(200)
    func["characterSheet"] = detail

    # 4-5b 피클 탭 → 총괄 카드
    page.evaluate("""() => {
      const v = window.OfficeView;
      const b = v.renderer.lastBuild;
      const u = b.units.find(x => x.kind === 'actor' && x.actorId === 'pickle');
      const cv = document.getElementById('office-canvas');
      const r = cv.getBoundingClientRect();
      window.__pp = { x: r.left + (u.drawRect.x + u.drawRect.w / 2) * (r.width / 1200),
                      y: r.top + (u.drawRect.y + u.drawRect.h * 0.55) * (r.height / 800) };
    }""")
    pp = page.evaluate("() => window.__pp")
    page.mouse.click(pp["x"], pp["y"])
    page.wait_for_timeout(360)
    func["pickleCard"] = page.evaluate("""() => {
      const p = document.getElementById('pickle-pop');
      const r = p.getBoundingClientRect();
      return { hidden: p.hidden, nums: document.getElementById('pkpop-nums').textContent.replace(/\\s+/g,' ').trim(),
               bottom: +r.bottom.toFixed(1), top: +r.top.toFixed(1),
               detailHidden: document.getElementById('office-detail').hidden };
    }""")
    page.click("#pkpop-x")
    page.wait_for_timeout(200)

    # 4-5c 확대 · 몰입모드
    page.click("#more-btn")
    page.wait_for_timeout(340)
    page.click(".zoomctl button[data-z='in']")
    page.wait_for_timeout(220)
    zoom = page.evaluate("() => ({ t: document.getElementById('office-inner').style.transform })")
    page.click(".zoomctl button[data-z='fs']")
    page.wait_for_timeout(520)
    imm = page.evaluate("""() => ({
      imm: document.getElementById('office').classList.contains('is-imm'),
      exitHidden: document.getElementById('imm-exit').hidden,
      stage: (() => { const r = document.getElementById('office-stage').getBoundingClientRect();
                      return [+r.width.toFixed(0), +r.height.toFixed(0)]; })(),
      inner: (() => { const r = document.getElementById('office-inner').getBoundingClientRect();
                      return [+r.width.toFixed(0), +r.height.toFixed(0)]; })()
    })""")
    page.click("#imm-exit-btn")
    page.wait_for_timeout(520)
    immOff = page.evaluate("() => ({ imm: document.getElementById('office').classList.contains('is-imm'), exitHidden: document.getElementById('imm-exit').hidden })")
    if page.evaluate("() => document.getElementById('sheet').classList.contains('show')"):
        page.click("#sheet-close")
        page.wait_for_timeout(300)
    func["view"] = {"zoom": zoom, "imm": imm, "immOff": immOff}

    # 4-6 8인 착석·되돌아가기 (2 사이클) + 격자 왕복
    seats = page.evaluate("() => { const v = window.OfficeView; const r = v.runSitLeaveTest(2); return { allPass: r.allPass, passCount: r.passCount, total: r.total, aggregate: r.aggregate, gridRoundTrip: r.gridRoundTrip, occupancy: r.occupancy }; }")
    page.wait_for_timeout(600)
    reseat = page.evaluate("() => { const v = window.OfficeView; v.sitAll(); return { seated: Object.values(v.seatCtl.actors).filter(a => a.mode === 'seated').length }; }")
    page.wait_for_timeout(300)
    func["seats"] = {"sitLeave": seats, "after": reseat}

    out["func"] = func

    # 스크린샷 (상태 초기화)
    page.evaluate("""() => {
      const v = window.OfficeView;
      v.sitAll();
      v.setPreset('pm');
      v.say('pickle', '업무 보드 확인했어요 🥒', 60000);
      v.say('claude', '검토 마무리했어요', 60000);
    }""")
    page.wait_for_timeout(2600)
    out["shotFull"] = os.path.join(EVID, f"ui-b-{label}.png")
    page.screenshot(path=out["shotFull"])
    # 업무 카드 펼친 모습
    page.evaluate("() => { const b = document.querySelector('#task-list .task-head'); if (b) b.click(); }")
    page.wait_for_timeout(420)
    out["shotCard"] = os.path.join(EVID, f"ui-b-{label}-card.png")
    page.screenshot(path=out["shotCard"])
    page.evaluate("() => { const b = document.querySelector('#task-list .task.open .task-head'); if (b) b.click(); }")
    page.wait_for_timeout(200)
    out["shotStage"] = os.path.join(EVID, f"ui-b-{label}-stage.png")
    page.locator("#office-canvas").screenshot(path=out["shotStage"])

    # 더보기 시트 스크린샷
    page.click("#more-btn")
    page.wait_for_timeout(420)
    out["shotSheet"] = os.path.join(EVID, f"ui-b-{label}-sheet.png")
    page.screenshot(path=out["shotSheet"])
    page.click("#sheet-close")
    page.wait_for_timeout(260)

    # 지시 탭 스크린샷
    page.click("#tabbtn-order")
    page.wait_for_timeout(320)
    out["shotOrder"] = os.path.join(EVID, f"ui-b-{label}-order.png")
    page.screenshot(path=out["shotOrder"])
    page.click("#tabbtn-dash")
    page.wait_for_timeout(260)

    out["console"] = errors
    out["consoleErrors"] = len([e for e in errors if e["type"] in ("error", "pageerror")])
    ctx.close()
    return out


def main():
    os.environ["LD_LIBRARY_PATH"] = CHROMIUM_LIBS + (":" + os.environ.get("LD_LIBRARY_PATH", "")
                                                    if os.environ.get("LD_LIBRARY_PATH") else "")
    server = subprocess.Popen([sys.executable, "-m", "http.server", str(PORT), "--bind", "127.0.0.1"],
                              cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    t0 = time.time()
    while time.time() - t0 < 8:
        try:
            with socket.create_connection(("127.0.0.1", PORT), timeout=1):
                break
        except OSError:
            time.sleep(0.2)
    out = {"url": URL, "checkedAt": time.strftime("%Y-%m-%d %H:%M:%S")}
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(args=["--no-sandbox"])
            out["mobile"] = probe(b, "mobile", {"width": 390, "height": 844}, 2, True)
            out["desktop"] = probe(b, "desktop", {"width": 1280, "height": 1000}, 1, False)
            b.close()
    finally:
        server.terminate()
    with open(os.path.join(ROOT, "qa/ui-b-test-results.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)

    def brief(o):
        return {
            "ready": o["ready"], "consoleErrors": o["consoleErrors"],
            "actors": o["boot"]["actors"], "seated": o["boot"]["seated"],
            "sizes": o["typo"]["sizes"], "fams": o["typo"]["fams"],
            "small": len(o["typo"]["small"]), "offTier": len(o["typo"]["offTier"]),
            "hOverflow": o["layout"]["hOverflowPx"], "over": len(o["layout"]["over"]),
            "clip": len(o["layout"]["clip"]),
            "tabs": [(t["panel"], t["visible"], t["selected"]) for t in o["func"]["tabs"]],
            "sheetOpen": o["func"]["sheet"]["open"]["open"],
            "motion": o["func"]["sheet"]["motion"], "speed": o["func"]["sheet"]["speed"],
            "weather": o["func"]["sheet"]["weather"],
            "copy": o["func"]["sheet"]["copy"],
            "filters": {k: v["rows"] for k, v in o["func"]["filters"]["perFilter"].items()},
            "assign": o["func"]["filters"]["assignPop"],
            "task": o["func"]["task"], "char": o["func"]["characterSheet"],
            "seats": {"all": o["func"]["seats"]["sitLeave"]["allPass"],
                      "pass": o["func"]["seats"]["sitLeave"]["passCount"],
                      "total": o["func"]["seats"]["sitLeave"]["total"],
                      "agg": o["func"]["seats"]["sitLeave"]["aggregate"],
                      "grid": o["func"]["seats"]["sitLeave"]["gridRoundTrip"]},
            "stage": o["layout"]["stage"], "inner": o["layout"]["inner"],
        }
    print(json.dumps({"mobile": brief(out["mobile"]), "desktop": brief(out["desktop"])},
                     ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
