#!/usr/bin/env python3
"""MY AI OFFICE v9.0 — D4: build index.html (v9) from the v8.4 app shell.

What is kept (UI shell, untouched behaviour):
  - head + CSS of the v8.4 app (work panels: 현황판 · 업무 지시 · AI 직원 · 구축현황)
  - body markup of the work panels, pending bar, toast
  - the work-UI script block (helpers · data · pending action · status line · KPI ·
    filters · task list · pipeline · roadmap · refresh/GAS · order draft · duplicate
    guard) — line 1866..3144 of the v8.4 file, verbatim
  - bind()/showPanel() wiring    — line 9722..9889 of the v8.4 file
What is replaced:
  - the 2.5D office stage (5 background JPEGs, DOM actors, occluders, mask canvas,
    motion/mtest/dev panels) -> one canvas driven by engine/ + app/office.js
  - the graphics script (emotion, 18 motions, 54 masks, CV_SEATS/CV_SEAT_CAL,
    life-sim choreography, sprite atlases) -> removed; only 5 bridge functions
    (offSync · offSummary · offEmoSignal · offEmoTaskDiff · offOrderPing) remain,
    each delegating to OfficeView.
Source of the shell: `git show archive/v8.4:index.html` (kept read-only there).
Run: python3 tools/build_index_v9.py
"""
import os
import re
import subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = subprocess.run(["git", "show", "archive/v8.4:index.html"], cwd=ROOT,
                     capture_output=True, text=True, check=True).stdout.splitlines(keepends=True)

def L(a, b):
    """1-indexed inclusive line range"""
    return "".join(SRC[a - 1:b])

head = L(1, 1403)          # <!DOCTYPE .. </style> + blank
body = L(1404, 1865)       # <body> .. toast markup

# ---------------------------------------------------------------- markup edits
def must_replace(text, old, new, label):
    if old not in text:
        raise SystemExit(f"markup anchor not found: {label}")
    return text.replace(old, new, 1)

stage_old = """        <div class="office-stage" id="office-stage">
          <div class="office-inner" id="office-inner">
            <img class="office-bg" id="bg-b" src="bg-am.jpg" alt="" draggable="false" aria-hidden="true">
            <img class="office-bg on" id="bg-a" src="bg-am.jpg" alt="MY AI OFFICE — 대표실, 탕비실, AI 사무실, 정원이 있는 3D 클레이 오피스" draggable="false">
            <div class="tod-glow" id="tod-glow" aria-hidden="true">
              <i class="tg-in tg-ceil"></i><i class="tg-in tg-ceil2"></i><i class="tg-in tg-desk"></i>
              <i class="tg-in tg-lounge"></i><i class="tg-in tg-food"></i><i class="tg-win"></i>
              <i class="tg-in tg-garden"></i>
              <i class="tg-lamp tg-lamp1"></i><i class="tg-lamp tg-lamp2"></i><i class="tg-lamp tg-lamp3"></i>
            </div>
            <canvas id="office-canvas" aria-hidden="true"></canvas>
            <div class="actors" id="actors"></div>
            <div class="occluders" id="occluders"></div>
            <div class="office-fx" id="office-fx" aria-hidden="true"></div>
          </div>
        </div>"""
stage_new = """        <div class="office-stage" id="office-stage">
          <div class="office-inner" id="office-inner">
            <canvas id="office-canvas" width="1200" height="800" role="img"
                    aria-label="MY AI OFFICE — 대표실 2석과 AI 사무실 6석, 여덟 명이 근무하는 2:1 클레이 오피스"></canvas>
            <div class="v9-loading" id="office-loading">사무실을 준비하고 있어요…</div>
          </div>
        </div>"""
body = must_replace(body, stage_old, stage_new, "office stage")

# motion bar: keep ON/OFF + speed, drop the legacy dev/test fold
mb_old = """          <details class="devfold" id="devfold">
            <summary>개발·테스트 도구 (모션 테스트 · 개발자 모드)</summary>
            <div class="foldrow">
              <button class="obtn" id="mtest-toggle" type="button" aria-pressed="false">🧪 모션 테스트</button>
              <button class="obtn" id="dev-toggle" type="button" aria-pressed="false" title="착석 기준점·경로·충돌·가림 마스크·깊이 순서를 화면에 표시">🛠 개발자 모드</button>
            </div>
            <span class="motion-hint">걷기·계단·앉기·타이핑·대화·휴식 등 18종 · 감정 6종 × 6인</span>
          </details>"""
body = must_replace(body, mb_old,
                    """          <span class="motion-hint">idle · walk · sit 3동작 · 상태 배지로 표시</span>""", "motion bar")

# remove the whole mtest panel (legacy dev screen)
i0 = body.index('        <div class="mtest" id="mtest" hidden>')
i1 = body.index('        <div class="office-detail" id="office-detail" hidden></div>')
body = body[:i0] + body[i1:]

# copy button in the office bar
bar_old = """          <button class="obtn" id="demo-report" type="button">✅ 완료보고 보기</button>"""
body = must_replace(body, bar_old, bar_old +
                    """
          <button class="obtn" id="v76-copy-btn" type="button" title="현재 시각·날씨/모드·역할표·업무 현황·지시 템플릿을 복사해 뮤즈에게 붙여넣을 수 있게 합니다">📋 현재 상태 복사</button>""",
                    "copy button")

# legend wording (no more rest/coffee choreography)
body = body.replace('<span class="office-legend"><i class="d work"></i>근무 중&nbsp;<i class="d rest"></i>휴식·산책&nbsp;<i class="d idle"></i>대기</span>',
                    '<span class="office-legend"><i class="d work"></i>작업·검토&nbsp;<i class="d rest"></i>확인 필요&nbsp;<i class="d idle"></i>대기</span>')

# staff portraits: v4 thumbnails -> v9 actor sheets
for slug in ["pickle", "muse", "gemini", "gpt", "claude", "grok"]:
    body = body.replace(f'src="v4/{slug}-idle.webp"', f'src="assets/v9/actors/{slug}/idle.png"')

# ---------------------------------------------------------------- work script
work = L(1867, 3144)       # "(function () {" .. guardOrderSend end
share = L(9722, 9890)      # showPanel + bind (closing brace included)

BRIDGE = r'''
  /* =====================================================================
     v9 OfficeView 경계 (D4)
     업무 UI 는 아래 5개 함수만 통해 그래픽을 부른다. 엔진은 업무 API 를
     모르고, 업무 store 는 Canvas 를 모른다. 레거시 감정·모션·마스크·좌석
     보정 호출은 전부 제거했고, 이 다리만 남는다.
     ===================================================================== */
  var offReady = false;

  function offView() { return window.OfficeView || null; }

  function offSummary() {
    var box = $("office-sum");
    if (!box) return;
    var v = offView();
    var c = v && v.ready ? v.summary() : { work: 0, waiting: 0, rest: 0, done: 0 };
    var live = state.source === "live";
    box.innerHTML = '<span class="os"><i class="d work"></i>작업 ' + c.work + '</span>'
      + '<span class="os"><i class="d idle"></i>대기 ' + c.waiting + '</span>'
      + '<span class="os">' + (live ? "🟢 실시간" : "🟡 저장본") + '</span>';
  }

  function offSync(tasks) {
    var v = offView();
    if (v && v.ready) v.setTasks(tasks);
    offSummary();
  }

  function offEmoSignal(kind, data) {
    var v = offView();
    if (v && v.ready) v.signal(kind, data || {});
  }

  function offEmoTaskDiff(prev, next) {
    var v = offView();
    if (v && v.ready) v.taskDiff(prev, next);
  }

  function offOrderPing() {
    var v = offView();
    if (v && v.ready) v.signal("order", { ai: draft && draft.ai, title: draft && draft.title });
  }

  /* ----- 시간·날씨 (상태 복사용) ----- */
  function offKstNow() {
    return new Date(Date.now() + (9 * 60 + new Date().getTimezoneOffset()) * 60000);
  }
  var BG_LABEL = { am: "오전", pm: "오후", night: "밤", rain: "비", snow: "눈" };
  function offWeatherKindOf(code) {
    if (code == null || code === "" || !isFinite(Number(code))) return "";
    code = Number(code);
    if ((code >= 51 && code <= 67) || (code >= 80 && code <= 82) || (code >= 95 && code <= 99)) return "rain";
    if ((code >= 71 && code <= 77) || code === 85 || code === 86) return "snow";
    return "clear";
  }
  function offWeatherCache() {
    try {
      var o = JSON.parse(localStorage.getItem("office_weather_v1") || "null");
      if (o && typeof o.code === "number") return o;
    } catch (e) {}
    return null;
  }

  /* ----- 수다모드 ----- */
  function offChatSet(on, silent) {
    var v = offView();
    if (v && v.ready) v.setChatMode(on);
    if (silent) return;
    toast(on ? "수다모드 ON — 캐릭터들이 이야기해요" : "수다모드 OFF");
  }

  /* ----- 피클 총괄 비서 카드 ----- */
  function offPicklePop() {
    var box = $("pickle-pop");
    if (!box) return;
    var tasks = state.tasks || [];
    var open = tasks.filter(function (t) {
      var k = roadStatusKey(t.status);
      return k === "todo" || k === "in_progress";
    });
    var counts = { run: 0, wait: 0, done: 0 };
    tasks.forEach(function (t) {
      var k = roadStatusKey(t.status);
      if (k === "done") counts.done++;
      else if (k === "in_progress") counts.run++;
      else counts.wait++;
    });
    $("pkpop-when").textContent = state.fetchedAt ? agoText(state.fetchedAt) + " 기준" : "확인 전";
    $("pkpop-note").textContent = state.source === "live"
      ? "업무대장을 실시간으로 읽었어요. 진행 중인 일부터 정리해 두었습니다."
      : "지금은 저장본을 보여드려요. 새로고침하면 시트 최신 상태를 다시 읽습니다.";
    $("pkpop-nums").innerHTML = "<span><b>" + counts.run + "</b>진행</span><span><b>" + counts.wait + "</b>대기</span><span><b>" + counts.done + "</b>완료</span>";
    var list = $("pkpop-list");
    list.innerHTML = open.slice(0, 4).map(function (t) {
      var cls = roadStatusKey(t.status) === "in_progress" ? "run" : "wait";
      return '<li><span class="st ' + cls + '">' + esc(t.status || "대기") + "</span><span>" + esc(t.title || "") + "</span></li>";
    }).join("");
    $("pkpop-empty").hidden = open.length > 0;
    $("pkpop-empty").textContent = open.length ? "" : "지금은 열려 있는 업무가 없어요.";
    box.hidden = false;
  }

  /* ----- 현재 상태 복사 (뮤즈 바통) ----- */
  function v76CopyStateText() {
    var k = offKstNow();
    var wk = ["일", "월", "화", "수", "목", "금", "토"][k.getDay()];
    var pad = function (n) { return (n < 10 ? "0" : "") + n; };
    var dateStr = k.getFullYear() + "-" + pad(k.getMonth() + 1) + "-" + pad(k.getDate()) + " (" + wk + ") "
      + pad(k.getHours()) + ":" + pad(k.getMinutes()) + " KST";
    var v = offView();
    var tod = (v && v.ready) ? v.getPreset() : "am";
    var w = offWeatherCache();
    var wKind = w ? offWeatherKindOf(w.code) : "";
    var wLabel = !wKind ? "" : wKind === "rain" ? "비" : wKind === "snow" ? "눈" : ((w.code >= 1 && w.code <= 48) ? "흐림" : "맑음");
    var modeLabel = "배경 " + (BG_LABEL[tod] || tod) + (wLabel ? " · 날씨 " + wLabel : "");
    var tasks = Array.isArray(state.tasks) ? state.tasks.slice() : [];
    var counts = { wait: 0, run: 0, done: 0 };
    tasks.forEach(function (t) {
      var key = roadStatusKey(t.status);
      if (key === "done") counts.done++; else if (key === "in_progress") counts.run++; else counts.wait++;
    });
    var connLabel = state.source === "stale" ? "저장본" : (state.source === "live" ? "실시간" : (state.source || "확인 전"));
    var lines = [];
    lines.push("📋 MY AI OFFICE 현재 상태");
    lines.push("");
    lines.push("① 현재 시각·날씨/모드");
    lines.push("- 날짜·시간: " + dateStr);
    lines.push("- 화면 모드: " + modeLabel);
    lines.push("- 업무대장 연결: " + connLabel + (state.fetchedAt ? " · 마지막 확인 " + agoText(state.fetchedAt) : ""));
    lines.push("");
    lines.push("② AI 직원 역할표");
    lines.push("- 피클: 총괄 (업무 접수·배분·진행 점검·보고)");
    lines.push("- 뮤즈: 부총괄 (피클 백업 / 기획·지시 정리)");
    lines.push("- 클로드: 코드·문서 구조화");
    lines.push("- 지피티(GPT): 기획·글쓰기·디자인");
    lines.push("- 제미나이: 조사·요약·검수");
    lines.push("- 그록: 정보·분석·검수");
    lines.push("- 윤찌 대표 · 은진: 사무실 주인");
    lines.push("");
    lines.push("③ 현재 불러온 업무 목록 (총 " + tasks.length + "건 · 대기 " + counts.wait + " · 진행 " + counts.run + " · 완료 " + counts.done + ")");
    if (!tasks.length) {
      lines.push("- 지금 불러온 업무가 없습니다. 업무대장을 새로고침하거나, 이어서 지시할 업무를 아래에 적어 주세요.");
    } else {
      var sorted = tasks.slice().sort(function (a, b) {
        var rank = { in_progress: 0, todo: 1, done: 2 };
        return (rank[roadStatusKey(a.status)] ?? 3) - (rank[roadStatusKey(b.status)] ?? 3);
      });
      sorted.slice(0, 20).forEach(function (t) {
        var extra = [];
        if (t.ai) extra.push("담당 " + t.ai);
        if (t.priority) extra.push("우선순위 " + t.priority);
        if (t.dueDate) extra.push("마감 " + t.dueDate);
        lines.push("- [" + (t.status || "대기") + "] " + t.id + " " + t.title + (extra.length ? " (" + extra.join(" · ") + ")" : ""));
      });
      if (sorted.length > 20) lines.push("- … 외 " + (sorted.length - 20) + "건 (전체는 현황판에서 확인)");
    }
    lines.push("");
    lines.push("④ 이어서 지시할 프롬프트 템플릿 (뮤즈에게)");
    lines.push("위 현재 상태를 이어받아 주세요. 피클 대신 부총괄 뮤즈로서 다음을 진행해 주세요:");
    lines.push("1) 먼저 위 업무 현황을 확인하고, 아래에 이어서 지시하는 업무를 정리해 주세요.");
    lines.push("2) 필요하면 클로드(코드)·지피티(디자인)·제미나이·그록(검수)에게 역할을 나눠 맡겨 주세요.");
    lines.push("3) 결과는 업무대장과 현황판에 남겨 주세요.");
    lines.push("");
    lines.push("▶ 이어서 지시: (여기에 하고 싶은 일을 적어 주세요)");
    return lines.join("\n");
  }

  function v76CopyTextFallback(text) {
    try {
      var ta = document.createElement("textarea");
      ta.value = text;
      ta.setAttribute("readonly", "");
      ta.style.position = "fixed";
      ta.style.left = "-9999px";
      document.body.appendChild(ta);
      ta.focus();
      ta.select();
      var ok = false;
      try { ok = document.execCommand("copy"); } catch (e) { ok = false; }
      document.body.removeChild(ta);
      return ok;
    } catch (e) { return false; }
  }

  function v76CopyManual(text) {
    var box = $("v76-copy-manual");
    if (!box) {
      box = document.createElement("div");
      box.id = "v76-copy-manual";
      box.setAttribute("role", "dialog");
      box.setAttribute("aria-label", "현재 상태 직접 복사");
      box.style.cssText = "position:fixed;inset:0;z-index:9999;background:rgba(40,25,10,.45);display:flex;align-items:center;justify-content:center;padding:16px";
      box.innerHTML = '<div style="background:#FFFDF6;border:1.5px solid #E7D5B6;border-radius:14px;padding:12px;width:min(520px,100%)">'
        + '<div style="display:flex;align-items:center;gap:8px;margin-bottom:8px"><b style="font-size:13px;color:#4A3016">📋 직접 복사</b>'
        + '<span style="font-size:10.5px;color:#7A6244">아래 내용을 길게 눌러 전체 선택 후 복사해 주세요.</span>'
        + '<button type="button" id="v76-copy-manual-x" style="margin-left:auto;border:0;background:transparent;font-size:14px;cursor:pointer">✕</button></div>'
        + '<textarea id="v76-copy-manual-ta" readonly style="width:100%;height:240px;font-size:16px;line-height:1.45;border:1.5px solid #E7D5B6;border-radius:10px;padding:8px;color:#4A3016;background:#fff"></textarea></div>';
      document.body.appendChild(box);
      box.addEventListener("click", function (ev) {
        if (ev.target === box || ev.target.id === "v76-copy-manual-x") box.hidden = true;
      });
    }
    box.hidden = false;
    var ta = $("v76-copy-manual-ta");
    if (ta) { ta.value = text; ta.focus(); ta.select(); }
  }

  function v76CopyState() {
    var text = v76CopyStateText();
    var done = function (ok) {
      if (ok) toast("현재 상태 복사 완료! 뮤즈에 붙여넣어 지시를 이어가세요.");
      else toast("복사에 실패했어요. 다시 눌러 주세요.");
    };
    var fallback = function () {
      if (v76CopyTextFallback(text)) done(true);
      else { v76CopyManual(text); toast("복사가 막혀 직접 복사 창을 열었어요."); }
    };
    try {
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(text).then(function () { done(true); }, fallback);
      } else fallback();
    } catch (e) { fallback(); }
  }

  /* ----- 기념일 ----- */
  var ANNIV_KEY = "office_anniv_v75";
  function offAnnivList() {
    try {
      var raw = JSON.parse(localStorage.getItem(ANNIV_KEY) || "[]");
      return Array.isArray(raw) ? raw : [];
    } catch (e) { return []; }
  }
  function offAnnivRender() {
    var list = $("anniv-list");
    var count = $("anniv-count");
    var items = offAnnivList();
    if (count) count.textContent = String(items.length);
    if (!list) return;
    list.innerHTML = items.map(function (it, i) {
      return '<li><span>' + esc(it.date) + "</span> " + esc(it.label)
        + ' <button type="button" class="obtn" data-anniv-del="' + i + '">삭제</button></li>';
    }).join("");
  }
  function offAnnivAdd() {
    var d = $("anniv-date"), l = $("anniv-label");
    if (!d || !l || !d.value) { toast("날짜를 먼저 골라 주세요"); return; }
    var items = offAnnivList();
    items.push({ date: d.value.slice(5), label: l.value || "기념일", savedAt: new Date().toISOString() });
    try { localStorage.setItem(ANNIV_KEY, JSON.stringify(items)); } catch (e) {}
    d.value = ""; l.value = "";
    offAnnivRender();
    toast("기념일을 저장했어요");
  }

  /* ----- 사무실 UI 배선 ----- */
  function offBindOffice() {
    /* the v9 office module speaks to the shell through these two helpers only */
    window.toast = toast;
    window.esc = esc;
    var copy = $("v76-copy-btn");
    if (copy) copy.addEventListener("click", v76CopyState);
    var pk = $("pickle-pop");
    var more = $("pkpop-more");
    if (more) more.addEventListener("click", function () { showPanel("dash"); if (pk) pk.hidden = true; });
    var pkc = $("pkpop-x");
    if (pkc) pkc.addEventListener("click", function () { if (pk) pk.hidden = true; });
    var demo = $("demo-assign");
    if (demo) demo.addEventListener("click", function () { showPanel("order"); });
    var rep = $("demo-report");
    if (rep) rep.addEventListener("click", function () {
      var done = (state.tasks || []).filter(function (t) { return roadStatusKey(t.status) === "done"; });
      toast(done.length ? "완료 업무 " + done.length + "건 — 업무 목록에서 확인하세요" : "아직 완료된 업무가 없어요");
      var v = offView();
      if (v && v.ready) v.say("pickle", done.length ? "완료 " + done.length + "건 보고드릴게요 🥒" : "완료된 업무는 아직 없어요", 3600);
      if (done.length) showPanel("dash");
    });
    var annivAdd = $("anniv-add");
    if (annivAdd) annivAdd.addEventListener("click", offAnnivAdd);
    var annivList = $("anniv-list");
    if (annivList) annivList.addEventListener("click", function (ev) {
      var b = ev.target.closest("button[data-anniv-del]");
      if (!b) return;
      var items = offAnnivList();
      items.splice(Number(b.getAttribute("data-anniv-del")), 1);
      try { localStorage.setItem(ANNIV_KEY, JSON.stringify(items)); } catch (e) {}
      offAnnivRender();
    });
    offAnnivRender();
    var saved = "0";
    try { saved = localStorage.getItem("office_chat_mode") || "0"; } catch (e) {}
    offChatSet(saved === "1", true);
  }

  window.MYAIOFFICE_V9 = {
    version: "9.0",
    /* 검증용 — 실제 시트에 쓰지 않고 화면이 받은 것과 같은 모양의 업무 목록을 넣는다 */
    simulate: function (tasks, opts) {
      opts = opts || {};
      applyData({
        tasks: tasks || [],
        pipeline: state.pipeline,
        roadmap: state.roadmap,
        multiai: state.multiai,
        source: opts.source || "live",
        fetchedAt: opts.fetchedAt || "2026-12-17 16:00:00",
        version: "sim-" + Date.now()
      });
      renderAll();
      renderStatus();
      return { tasks: state.tasks.length, source: state.source };
    },
    tasks: function () { return state.tasks; },
    office: function () { return offView(); },
    copyText: v76CopyStateText,
    picklePop: offPicklePop,
    setPreset: function (id) { var v = offView(); return v ? v.setPreset(id) : null; }
  };

'''

START = r'''
  /* ---------------- start ---------------- */
  var DOW = ["일요일", "월요일", "화요일", "수요일", "목요일", "금요일", "토요일"];

  function renderDiaryDate() {
    var box = $("diary-date");
    if (!box) return;
    var now = new Date();
    var mm = now.getMonth() + 1, dd = now.getDate();
    $("diary-date-num").textContent = (mm < 10 ? "0" + mm : mm) + "." + (dd < 10 ? "0" + dd : dd);
    $("diary-date-dow").textContent = DOW[now.getDay()];
    box.setAttribute("aria-label", mm + "월 " + dd + "일 " + DOW[now.getDay()]);
  }

  function start() {
    var initialOk = initial && typeof initial === "object"
      && Array.isArray(initial.roadmap) && initial.roadmap.length > 0;
    if (initialOk) {
      applyData(initial);
    } else {
      var cached = readLastGood();
      if (cached) {
        cached.source = "stale";
        cached.stale = true;
        cached.fromCache = true;
        cached.error = cached.error || "백엔드 응답 없음 · 마지막 저장값을 보여드려요";
        applyData(cached);
        state.fromCache = true;
      } else if (initial && typeof initial === "object") {
        applyData(initial);
      }
    }
    if (initial && initial.fetchedAt) state.fetchedAt = str(initial.fetchedAt);
    state.lastRefreshAt = Date.now();
    state.pending = readPending();
    renderDiaryDate();
    restoreDraft();
    bind();
    offBindOffice();
    renderAll();
    renderPending();
    offReady = true;
    offSummary();
    if (state.source !== "live") setTimeout(function () { fetchFresh(true); }, 1200);
    setTimeout(function () {
      if (!state.pipeline.length || !state.pipeFetchedAt) fetchPipe(true);
    }, 5000);
    setInterval(function () { try { renderStatus(); } catch (e) {} }, 30000);
    setInterval(function () { try { autoRefreshTick(); } catch (e) {} }, 90000);
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", start);
  } else {
    start();
  }
})();
'''

V9CSS = """
  /* ===== v9.0 engine (D4) ===== */
  .v9-loading{position:absolute;inset:0;display:flex;align-items:center;justify-content:center;
    font-size:12px;font-weight:800;color:#8A6B44;background:linear-gradient(180deg,#FFFCF3,#FBF2E1);z-index:3}
  .v9-loading[hidden]{display:none}
  #office-canvas{position:absolute;inset:0;width:100%;height:100%;display:block;
    pointer-events:auto;touch-action:manipulation;image-rendering:auto}
  .office.is-imm{position:fixed;inset:0;z-index:9000;max-width:none;margin:0;border-radius:0;
    display:flex;flex-direction:column;justify-content:center;background:#1b140c}
  .office.is-imm .office-stage{aspect-ratio:auto;flex:1 1 auto;border-radius:0}
  .imm-exit[hidden]{display:none}
  .imm-exit{position:fixed;left:50%;bottom:14px;transform:translateX(-50%);z-index:9100;display:flex;
    align-items:center;gap:10px;padding:7px 12px;border-radius:999px;background:rgba(28,22,16,.82);color:#FFF4DE;
    font-size:11px;font-weight:800}
  .imm-exit button{appearance:none;border:1.5px solid rgba(255,244,222,.5);background:transparent;color:#FFF4DE;
    border-radius:999px;padding:4px 10px;font:inherit;font-size:11px;font-weight:800;cursor:pointer}
  .motion-bar{display:flex;align-items:center;gap:6px;flex-wrap:wrap;margin-top:7px}
  .mspeed{display:inline-flex;border:1.5px solid var(--line-2);border-radius:999px;overflow:hidden;background:var(--card)}
  .mspeed button{appearance:none;border:0;background:transparent;font:inherit;font-size:10.5px;font-weight:800;color:var(--muted);padding:5px 9px;cursor:pointer;line-height:1.2}
  .mspeed button[aria-checked="true"]{background:#FCE7A2;color:#7A5211}
  .motion-hint{font-size:9.5px;font-weight:800;color:var(--muted);margin-left:auto}
  .agent .avatar img{width:100%;height:100%;object-fit:contain}
"""

def cut(text, a, b):
    i = text.find(a)
    j = text.find(b)
    if i < 0 or j < 0 or j <= i:
        raise SystemExit(f"css cut anchor missing: {a[:40]}")
    return text[:i] + text[j:]

# drop the legacy office CSS: background tint overlay, canvas/mask rules, DOM actor
# rig + motion keyframes, props, occluder layers, motion-test panel, heart/stairs fx
head = cut(head, "  /* ---- 밤: 실내조명 + 정원 가로등 점등 글로우 (배경 위 오버레이) ---- */",
           "  /* ---- V6.1 Canvas 2D:")
head = cut(head, "  /* ---- V6.1 Canvas 2D:", "  /* ---- 가구 앞 레이어(오클루더):")
head = cut(head, "  /* ---- 가구 앞 레이어(오클루더):", "  /* ---- 시트 연결 상태 칩 ---- */")
head = cut(head, "  /* ---- 작은 하트 효과 ---- */", "  /* ---- 계단 오르내리기 · 도착 감속 ---- */")
head = cut(head, "  /* ---- 계단 오르내리기 · 도착 감속 ---- */", "  /* ---- V7.1 개발자 검증 정보 ---- */")

head_v9 = head.replace("</style>", V9CSS + "</style>")
head_v9 = head_v9.replace("<!doctype html>\n<!-- V7.4 · 감정표현 6종 × 피클·제미나이·클로드 (2026-12-05) -->",
                          "<!doctype html>\n<!-- MY AI OFFICE v9.0 — D4 레거시 제거 + 새 엔진 8인·8석 통합 (2026-12-17) -->")

html = (
    head_v9 + body + "\n"
    + "<script>\n"
    + work
    + BRIDGE
    + share
    + START
    + "</script>\n"
    + '<script type="module" src="app/office.js"></script>\n'
    + """<script>
if ('serviceWorker' in navigator) {
  window.addEventListener('load', function () {
    navigator.serviceWorker.register('./sw.js').catch(function () {});
  });
}
</script>
</body>
</html>
"""
)

with open(os.path.join(ROOT, "index.html"), "w") as fh:
    fh.write(html)
print("wrote index.html", len(html), "bytes")
