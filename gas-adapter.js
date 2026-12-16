/*!
 * gas-adapter.js  v1.0.0
 * MY AI OFFICE (PWA) <-> Google Apps Script 웹앱 어댑터
 *
 * [사용법]
 *   <script src="gas-adapter.js"></script>
 *   <script>
 *     GASAdapter.configure({ webAppUrl: "https://script.google.com/macros/s/…/exec" });
 *   </script>
 *   → 이후 기존 코드의 fetch("api/refresh"), fetch("api/pipe")가 수정 없이 GAS로 갑니다.
 *
 * [주소를 저장소에 올리고 싶지 않을 때]
 *   GASAdapter.configure({ persist: true });   // 저장된 설정 사용 (없으면 아래 한 줄로 입력 창 열기)
 *   GASAdapter.ensureConfigured();             // 주소가 없으면 '연결 설정' 창을 띄움 → 이 기기 localStorage에만 저장
 *
 * [서비스워커(sw.js)에서 GAS 응답을 캐시하지 않기] — fetch 핸들러 맨 위에 추가
 *   self.addEventListener("fetch", function (event) {
 *     var u = new URL(event.request.url);
 *     if (event.request.method !== "GET" ||
 *         u.hostname === "script.google.com" ||
 *         u.hostname.indexOf("googleusercontent.com") !== -1 ||
 *         /\/api\/(refresh|pipe)$/.test(u.pathname)) { return; }   // 브라우저가 네트워크로 직행
 *     // … 기존 캐시 전략 …
 *   });
 *
 * [원칙]
 *  - ES5 문법만 사용 (var / function / Promise 체인). 외부 라이브러리 없음.
 *  - 웹앱 URL·토큰은 configure()로만 주입. 로그에 URL·시트ID·업무 내용을 남기지 않음.
 *  - DOM 삽입은 textContent만 사용 (XSS 방지).
 *  - 모든 공개 함수는 reject 하지 않고 { ok:false, error, errorKind }로 resolve 합니다.
 *  - token은 서버(Code.gs)가 검증해야 의미가 있습니다. (정적 사이트에 들어가는 값이라 '비밀'은 아닙니다)
 */
(function (global) {
  "use strict";

  if (global.GASAdapter && global.GASAdapter.__loaded) { return; } // 중복 로드 방지

  var VERSION = "1.0.0";
  var DOC = global.document;

  // ───────────────────────────── 설정 / 상수 ─────────────────────────────

  var config = {
    webAppUrl: "",          // https://script.google.com/macros/s/…/exec  (configure로만 주입)
    token: "",              // 선택. 서버가 검증할 때만 사용
    timeoutMs: 15000,       // 요청 1회 타임아웃
    retries: 1,             // 읽기/수정 자동 재시도 횟수
    retryDelayMs: 700,
    throttleMs: 3000,       // 이 시간 안의 연속 refresh는 직전 결과를 재사용(throttled:true)
    staleAfter: 1200,       // 저장본 응답에 넣을 staleAfter(초)
    wrapFetch: true,        // fetch("api/refresh"|"api/pipe") 가로채기
    hydrateFirst: true,     // 첫 호출은 저장본을 즉시 돌려주고 뒤에서 갱신 (이벤트로 알림)
    storagePrefix: "gasAdapter.",
    chatUrls: { grok: "https://grok.com", muse: "https://muse.ai" },
    maxCellChars: 45000     // 구글 시트 셀 한도(50,000자) 보호
  };

  var CONFIG_KEYS = ["webAppUrl", "token", "timeoutMs", "retries", "retryDelayMs",
    "throttleMs", "staleAfter", "wrapFetch", "hydrateFirst", "storagePrefix"];

  var KEY_TASKS = "tasks.v1";
  var KEY_PIPE = "pipe.v1";
  var KEY_CFG = "config.v1";

  // Code.gs의 TASK_FIELDS와 동일한 순서/이름 (화이트리스트로 사용)
  var TASK_FIELDS = [
    "id", "registeredAt", "field", "title", "detail", "ai", "status",
    "approval", "resultLink", "note", "priority", "dueDate", "reviewNote",
    "doneAt", "error", "mode", "aiResults", "aiSummary"
  ];

  // Code.gs create_task의 기본값과 동일 (로컬 저장본이 시트와 어긋나지 않게)
  var TASK_DEFAULTS = {
    field: "사무업무", ai: "피클", status: "대기", approval: "대기",
    priority: "보통", mode: "비용 절약"
  };

  var rawFetchRef = (typeof global.fetch === "function") ? global.fetch : null;
  var rawFetch = rawFetchRef ? rawFetchRef.bind(global) : null;
  var wrapper = null;
  var fetchWrapped = false;

  var inflight = { refresh: null, pipe: null };
  var lastLive = { refresh: null, refreshAt: 0, pipe: null, pipeAt: 0 };
  var firstServed = { refresh: false, pipe: false };
  var currentDialog = null;
  var styleInjected = false;

  // ───────────────────────────── 공용 유틸 ─────────────────────────────

  function isArray(v) { return Object.prototype.toString.call(v) === "[object Array]"; }
  function has(o, k) { return Object.prototype.hasOwnProperty.call(o, k); }
  function nowMs() { return new Date().getTime(); }
  function pad2(n) { return (n < 10 ? "0" : "") + n; }
  function trim(s) { return String(s === null || s === undefined ? "" : s).replace(/^\s+|\s+$/g, ""); }

  function assign(target) {
    var i, k, src;
    for (i = 1; i < arguments.length; i++) {
      src = arguments[i];
      if (!src) { continue; }
      for (k in src) { if (has(src, k)) { target[k] = src[k]; } }
    }
    return target;
  }

  // 밀리초 → "yyyy-MM-ddTHH:mm:ss+09:00" (기기 로컬 시간대 기준)
  function isoFromMs(ms) {
    var d = new Date(ms);
    var off = -d.getTimezoneOffset();
    var sign = off >= 0 ? "+" : "-";
    var a = Math.abs(off);
    return d.getFullYear() + "-" + pad2(d.getMonth() + 1) + "-" + pad2(d.getDate()) +
      "T" + pad2(d.getHours()) + ":" + pad2(d.getMinutes()) + ":" + pad2(d.getSeconds()) +
      sign + pad2(Math.floor(a / 60)) + ":" + pad2(a % 60);
  }

  // "yyyy-MM-dd HH:mm" (시트 표기와 동일)
  function stampLocal() {
    var d = new Date();
    return d.getFullYear() + "-" + pad2(d.getMonth() + 1) + "-" + pad2(d.getDate()) +
      " " + pad2(d.getHours()) + ":" + pad2(d.getMinutes());
  }

  // 클라이언트 생성 ID: 분 단위 충돌을 피하려고 초 + 난수를 붙임
  function makeId() {
    var d = new Date();
    var yy = String(d.getFullYear()).slice(2);
    var rnd = Math.floor(Math.random() * 46656).toString(36).toUpperCase();
    while (rnd.length < 3) { rnd = "0" + rnd; }
    return "UP-" + yy + pad2(d.getMonth() + 1) + pad2(d.getDate()) +
      pad2(d.getHours()) + pad2(d.getMinutes()) + pad2(d.getSeconds()) + "-" + rnd;
  }

  function delay(ms) {
    return new Promise(function (resolve) { global.setTimeout(resolve, ms); });
  }

  function warn(msg) {
    // URL·시트ID·업무 내용은 절대 로그에 넣지 않는다 (고정 문구만)
    try { if (global.console && global.console.warn) { global.console.warn("[GASAdapter] " + msg); } } catch (e) {}
  }

  function emit(name, detail) {
    try {
      var ev;
      if (typeof global.CustomEvent === "function") {
        ev = new global.CustomEvent(name, { detail: detail });
      } else {
        ev = DOC.createEvent("CustomEvent");
        ev.initCustomEvent(name, false, false, detail);
      }
      global.dispatchEvent(ev);
    } catch (e) {}
  }

  function safeCall(fn, a, b) { try { if (typeof fn === "function") { fn(a, b); } } catch (e) {} }

  // ───────────────────────────── localStorage ─────────────────────────────

  function lsGet(key) { try { return global.localStorage.getItem(config.storagePrefix + key); } catch (e) { return null; } }
  function lsSet(key, val) { try { global.localStorage.setItem(config.storagePrefix + key, val); return true; } catch (e) { return false; } }
  function lsDel(key) { try { global.localStorage.removeItem(config.storagePrefix + key); } catch (e) {} }
  function loadJson(key) {
    var s = lsGet(key);
    if (!s) { return null; }
    try { return JSON.parse(s); } catch (e) { return null; }
  }
  function saveJson(key, obj) {
    try { return lsSet(key, JSON.stringify(obj)); } catch (e) { return false; }
  }

  // ───────────────────────────── 전송 계층 ─────────────────────────────

  function buildGetUrl(action) {
    var u = config.webAppUrl;
    var q = "action=" + encodeURIComponent(action) + "&_=" + nowMs(); // _ : 중간 캐시 방지
    if (config.token) { q += "&token=" + encodeURIComponent(config.token); }
    return u + (u.indexOf("?") >= 0 ? "&" : "?") + q;
  }

  // 원시 응답 → { ok, data } 또는 { ok:false, error, errorKind }
  function parseRaw(raw) {
    var data;
    try {
      data = JSON.parse(raw.text);
    } catch (e) {
      if (raw.status >= 400) { return { ok: false, errorKind: "http", error: "서버 응답 오류 (HTTP " + raw.status + ")" }; }
      // 로그인 페이지·오류 HTML 등 JSON이 아닌 응답
      return { ok: false, errorKind: "parse", error: "JSON이 아닌 응답입니다. (웹앱 접근 권한/배포 주소를 확인하세요)" };
    }
    if (raw.status >= 400) { return { ok: false, errorKind: "http", error: "서버 응답 오류 (HTTP " + raw.status + ")" }; }
    if (!data || typeof data !== "object" || isArray(data)) {
      return { ok: false, errorKind: "parse", error: "예상하지 못한 응답 형식입니다." };
    }
    if (data.ok === false) {
      return { ok: false, errorKind: "server", error: String(data.error || "서버가 오류를 반환했습니다."), data: data };
    }
    return { ok: true, data: data };
  }

  // 요청 1회 (타임아웃은 헤더 수신 + 본문 읽기까지 전체에 적용). 절대 reject 하지 않음
  function transportOnce(url, init) {
    return new Promise(function (resolve) {
      var finished = false;
      var ctrl = null;
      var timer = null;
      function finish(r) {
        if (finished) { return; }
        finished = true;
        if (timer) { global.clearTimeout(timer); }
        resolve(r);
      }
      if (typeof global.AbortController === "function") {
        try { ctrl = new global.AbortController(); init.signal = ctrl.signal; } catch (e0) { ctrl = null; }
      }
      timer = global.setTimeout(function () {
        if (ctrl) { try { ctrl.abort(); } catch (e1) {} }
        finish({ ok: false, errorKind: "timeout", error: "응답 시간 초과 (" + Math.round(config.timeoutMs / 1000) + "초)" });
      }, config.timeoutMs);

      rawFetch(url, init).then(function (res) {
        return res.text().then(function (text) { return { status: res.status, text: text }; });
      }).then(function (raw) {
        finish(parseRaw(raw));
      }, function () {
        finish({ ok: false, errorKind: "network", error: "네트워크에 연결할 수 없습니다." });
      });
    });
  }

  // method: "GET"(action 사용) | "POST"(body 사용). retries 횟수만큼 재시도(서버 응답 오류는 재시도 안 함)
  function request(method, action, body, retries) {
    if (!config.webAppUrl) {
      return Promise.resolve({ ok: false, errorKind: "config", error: "연결 주소가 설정되지 않았습니다. GASAdapter.configure()를 먼저 호출하세요." });
    }
    if (!rawFetch) {
      return Promise.resolve({ ok: false, errorKind: "unsupported", error: "이 브라우저는 fetch를 지원하지 않습니다." });
    }
    var n = 0;
    function once() {
      var url, init;
      if (method === "GET") {
        url = buildGetUrl(action);
        init = { method: "GET", redirect: "follow", credentials: "omit", cache: "no-store" };
      } else {
        url = config.webAppUrl;
        init = {
          method: "POST",
          redirect: "follow",
          credentials: "omit",
          // text/plain → CORS preflight(OPTIONS) 회피. GAS가 OPTIONS를 처리하지 못함
          headers: { "Content-Type": "text/plain;charset=utf-8" },
          body: JSON.stringify(body)
        };
      }
      return transportOnce(url, init).then(function (r) {
        if (r.ok || r.errorKind === "server" || n >= retries) { return r; }
        n += 1;
        return delay(config.retryDelayMs).then(once);
      });
    }
    return once();
  }

  // ───────────────────────────── 응답 정규화 / 저장본 ─────────────────────────────

  function normalizeRefresh(d) {
    var out = assign({}, d);
    var now = isoFromMs(nowMs());
    var tasks = isArray(d.tasks) ? d.tasks : [];
    var pipeline = isArray(d.pipeline) ? d.pipeline : [];
    out.ok = true;
    out.tasks = tasks;
    out.pipeline = pipeline;
    out.count = (typeof d.count === "number") ? d.count : tasks.length;
    out.pipelineCount = (typeof d.pipelineCount === "number") ? d.pipelineCount : pipeline.length;
    out.stale = d.stale === true;
    out.source = d.source || "live";
    out.dataKind = d.dataKind || "live";
    out.isLive = d.isLive !== false;
    out.syncedAt = d.syncedAt || now;
    out.fetchedAt = d.fetchedAt || now;
    out.ageSeconds = (typeof d.ageSeconds === "number") ? d.ageSeconds : 0;
    out.staleAfter = (typeof d.staleAfter === "number") ? d.staleAfter : config.staleAfter;
    out.error = d.error || null;
    out.errorKind = d.errorKind || null;
    out.throttled = d.throttled === true;
    out.refreshing = d.refreshing === true;
    return out;
  }

  function normalizePipe(d) {
    var out = assign({}, d);
    out.ok = true;
    out.pipeline = isArray(d.pipeline) ? d.pipeline : [];
    out.pipeFetchedAt = d.pipeFetchedAt || isoFromMs(nowMs());
    out.source = d.source || "live";
    out.pipeAge = (typeof d.pipeAge === "number") ? d.pipeAge : 0;
    return out;
  }

  function storeRefresh(data) {
    var ts = nowMs();
    saveJson(KEY_TASKS, { v: 1, savedAt: ts, syncedAt: data.syncedAt, tasks: data.tasks, pipeline: data.pipeline });
    saveJson(KEY_PIPE, { v: 1, savedAt: ts, fetchedAt: data.fetchedAt, pipeline: data.pipeline });
    lastLive.refresh = data;
    lastLive.refreshAt = ts;
  }

  function storePipe(data) {
    var ts = nowMs();
    saveJson(KEY_PIPE, { v: 1, savedAt: ts, fetchedAt: data.pipeFetchedAt, pipeline: data.pipeline });
    lastLive.pipe = data;
    lastLive.pipeAt = ts;
  }

  // 저장본 → refresh 응답 형태. failure가 null이면 hydrate(오류 아님)
  function staleRefresh(c, failure) {
    var tasks = isArray(c.tasks) ? c.tasks : [];
    var pipeline = isArray(c.pipeline) ? c.pipeline : [];
    return {
      ok: true,
      tasks: tasks,
      pipeline: pipeline,
      count: tasks.length,
      pipelineCount: pipeline.length,
      stale: true,
      source: "cache",
      dataKind: "cache",
      isLive: false,
      syncedAt: c.syncedAt || isoFromMs(c.savedAt),
      fetchedAt: isoFromMs(c.savedAt),
      ageSeconds: Math.max(0, Math.round((nowMs() - c.savedAt) / 1000)),
      staleAfter: config.staleAfter,
      error: failure ? failure.error : null,
      errorKind: failure ? failure.errorKind : null,
      throttled: false,
      refreshing: false,
      serverNow: Math.floor(nowMs() / 1000)
    };
  }

  function refreshFallback(failure) {
    var c = loadJson(KEY_TASKS);
    if (c && isArray(c.tasks)) { return staleRefresh(c, failure); }
    return {
      ok: false, tasks: [], pipeline: [], count: 0, pipelineCount: 0,
      stale: true, source: "none", dataKind: "none", isLive: false,
      syncedAt: null, fetchedAt: isoFromMs(nowMs()), ageSeconds: 0,
      staleAfter: config.staleAfter,
      error: failure.error, errorKind: failure.errorKind,
      throttled: false, refreshing: false, serverNow: Math.floor(nowMs() / 1000)
    };
  }

  function pipeFallback(failure) {
    var c = loadJson(KEY_PIPE);
    var t;
    if (c && isArray(c.pipeline)) {
      return {
        ok: true, pipeline: c.pipeline, pipeFetchedAt: isoFromMs(c.savedAt),
        source: "cache", pipeAge: Math.max(0, Math.round((nowMs() - c.savedAt) / 1000)),
        stale: true, error: failure.error, errorKind: failure.errorKind
      };
    }
    t = loadJson(KEY_TASKS);
    if (t && isArray(t.pipeline)) {
      return {
        ok: true, pipeline: t.pipeline, pipeFetchedAt: isoFromMs(t.savedAt),
        source: "cache", pipeAge: Math.max(0, Math.round((nowMs() - t.savedAt) / 1000)),
        stale: true, error: failure.error, errorKind: failure.errorKind
      };
    }
    return {
      ok: false, pipeline: [], pipeFetchedAt: isoFromMs(nowMs()), source: "none", pipeAge: 0,
      stale: true, error: failure.error, errorKind: failure.errorKind
    };
  }

  // ───────────────────────────── 읽기 API ─────────────────────────────

  // 업무대장 + 파이프라인. opts.force=true 이면 throttle 무시
  function refresh(opts) {
    opts = opts || {};
    var p, clear;
    if (inflight.refresh) { return inflight.refresh; }
    if (!opts.force && lastLive.refresh && (nowMs() - lastLive.refreshAt) < config.throttleMs) {
      return Promise.resolve(assign({}, lastLive.refresh, {
        throttled: true,
        ageSeconds: Math.round((nowMs() - lastLive.refreshAt) / 1000)
      }));
    }
    p = request("GET", "refresh", null, config.retries).then(function (r) {
      var data;
      if (r.ok) {
        data = normalizeRefresh(r.data);
        storeRefresh(data);
      } else {
        data = refreshFallback(r);
      }
      emit("gasadapter:data", { route: "refresh", data: data });
      return data;
    });
    inflight.refresh = p;
    clear = function () { if (inflight.refresh === p) { inflight.refresh = null; } };
    p.then(clear, clear);
    return p;
  }

  // 숏츠 파이프라인
  function pipe(opts) {
    opts = opts || {};
    var p, clear;
    if (inflight.pipe) { return inflight.pipe; }
    if (!opts.force && lastLive.pipe && (nowMs() - lastLive.pipeAt) < config.throttleMs) {
      return Promise.resolve(assign({}, lastLive.pipe, {
        pipeAge: Math.round((nowMs() - lastLive.pipeAt) / 1000)
      }));
    }
    p = request("GET", "pipe", null, config.retries).then(function (r) {
      var data;
      if (r.ok) {
        data = normalizePipe(r.data);
        storePipe(data);
      } else {
        data = pipeFallback(r);
      }
      emit("gasadapter:data", { route: "pipe", data: data });
      return data;
    });
    inflight.pipe = p;
    clear = function () { if (inflight.pipe === p) { inflight.pipe = null; } };
    p.then(clear, clear);
    return p;
  }

  function health() {
    return request("GET", "health", null, 0).then(function (r) {
      return r.ok ? assign({ ok: true }, r.data) : { ok: false, error: r.error, errorKind: r.errorKind };
    });
  }

  // 저장본만 즉시 반환(동기). 없으면 null
  function hydrate() {
    var c = loadJson(KEY_TASKS);
    return (c && isArray(c.tasks)) ? staleRefresh(c, null) : null;
  }

  function hydratePipe() {
    var c = loadJson(KEY_PIPE);
    if (c && isArray(c.pipeline)) {
      return {
        ok: true, pipeline: c.pipeline, pipeFetchedAt: isoFromMs(c.savedAt), source: "cache",
        pipeAge: Math.max(0, Math.round((nowMs() - c.savedAt) / 1000)), stale: true, error: null, errorKind: null
      };
    }
    return null;
  }

  // 저장본 먼저 → 백그라운드 갱신. cb(data, "cache" | "live")
  function hydrateThenRefresh(cb) {
    var c = hydrate();
    if (c) { safeCall(cb, c, "cache"); }
    return refresh({ force: true }).then(function (d) { safeCall(cb, d, "live"); return d; });
  }

  // ───────────────────────────── fetch 래핑 ─────────────────────────────

  function matchRoute(input, init) {
    var url = "";
    var method = "GET";
    var path, q, idx;
    try {
      if (typeof input === "string") { url = input; }
      else if (input && typeof input.url === "string") { url = input.url; }
      else if (input) { url = String(input); }
      method = String((init && init.method) || (input && input.method) || "GET").toUpperCase();
    } catch (e) { return null; }
    if (!url || method !== "GET") { return null; }
    if (config.webAppUrl && url.indexOf(config.webAppUrl) === 0) { return null; } // 어댑터 자신의 요청
    idx = url.indexOf("#");
    if (idx >= 0) { url = url.slice(0, idx); }
    idx = url.indexOf("?");
    path = idx >= 0 ? url.slice(0, idx) : url;
    q = idx >= 0 ? url.slice(idx + 1) : "";
    if (/(^|\/)api\/refresh$/.test(path)) { return { route: "refresh", force: /(^|&)force=1(&|$)/.test(q) }; }
    if (/(^|\/)api\/pipe$/.test(path)) { return { route: "pipe", force: /(^|&)force=1(&|$)/.test(q) }; }
    return null;
  }

  function toResponse(obj) {
    var text = JSON.stringify(obj);
    if (typeof global.Response === "function") {
      try {
        return new global.Response(text, { status: 200, headers: { "Content-Type": "application/json; charset=utf-8" } });
      } catch (e) {}
    }
    // Response 생성자를 쓸 수 없는 환경용 최소 구현
    return {
      ok: true, status: 200, statusText: "OK", url: "",
      headers: { get: function () { return "application/json; charset=utf-8"; } },
      json: function () { return Promise.resolve(JSON.parse(text)); },
      text: function () { return Promise.resolve(text); },
      clone: function () { return toResponse(obj); }
    };
  }

  // 래핑된 fetch가 호출될 때 실제 처리. 절대 reject 하지 않음
  function serveRoute(hit) {
    var c, hydrated;
    if (hit.route === "refresh") {
      if (config.hydrateFirst && !firstServed.refresh && !hit.force) {
        firstServed.refresh = true;
        c = loadJson(KEY_TASKS);
        if (c && isArray(c.tasks)) {
          refresh({ force: true }); // 백그라운드 갱신 → 'gasadapter:data' 이벤트로 알림
          return Promise.resolve(staleRefresh(c, null));
        }
      }
      firstServed.refresh = true;
      return refresh({ force: hit.force });
    }
    if (config.hydrateFirst && !firstServed.pipe && !hit.force) {
      firstServed.pipe = true;
      hydrated = hydratePipe();
      if (hydrated) {
        pipe({ force: true }); // 백그라운드 갱신
        return Promise.resolve(hydrated);
      }
    }
    firstServed.pipe = true;
    return pipe({ force: hit.force });
  }

  function installFetchWrap() {
    if (fetchWrapped || !rawFetch) { return fetchWrapped; }
    wrapper = function (input, init) {
      var hit = matchRoute(input, init);
      if (!hit || !config.webAppUrl) { return rawFetch(input, init); }
      return serveRoute(hit).then(toResponse);
    };
    try {
      global.fetch = wrapper;
      fetchWrapped = (global.fetch === wrapper);
    } catch (e) {
      fetchWrapped = false;
    }
    if (!fetchWrapped) { warn("fetch를 래핑하지 못했습니다. GASAdapter.refresh()/pipe()를 직접 사용하세요."); }
    return fetchWrapped;
  }

  function restoreFetch() {
    if (fetchWrapped && rawFetchRef && global.fetch === wrapper) {
      try { global.fetch = rawFetchRef; } catch (e) {}
    }
    fetchWrapped = false;
  }

  function isGasRequest(url) {
    var u = String(url || "");
    if (config.webAppUrl && u.indexOf(config.webAppUrl) === 0) { return true; }
    return /^https:\/\/script\.google\.com\//.test(u) || /^https:\/\/[^\/]*googleusercontent\.com\//.test(u);
  }

  // ───────────────────────────── 쓰기 API ─────────────────────────────

  function clampCell(s) {
    if (s.length > config.maxCellChars) { return s.slice(0, config.maxCellChars) + "\n…(길이 제한으로 잘림)"; }
    return s;
  }

  // 화이트리스트 필드만 문자열로 추출
  function pickFields(src, excludeId) {
    var out = {};
    var i, f;
    if (!src) { return out; }
    for (i = 0; i < TASK_FIELDS.length; i++) {
      f = TASK_FIELDS[i];
      if (excludeId && f === "id") { continue; }
      if (has(src, f) && src[f] !== null && src[f] !== undefined) { out[f] = clampCell(String(src[f])); }
    }
    return out;
  }

  function fullTask(body, registeredAt) {
    var t = {};
    var i, f;
    for (i = 0; i < TASK_FIELDS.length; i++) {
      f = TASK_FIELDS[i];
      t[f] = (has(body, f) && body[f] !== "") ? body[f] : (has(TASK_DEFAULTS, f) ? TASK_DEFAULTS[f] : "");
    }
    t.registeredAt = registeredAt || stampLocal();
    return t;
  }

  function failOf(r) {
    return { ok: false, error: r.error || "요청에 실패했습니다.", errorKind: r.errorKind || "unknown" };
  }

  function cacheAddTask(task) {
    var c = loadJson(KEY_TASKS);
    var i;
    if (!c || !isArray(c.tasks)) { return; }
    for (i = 0; i < c.tasks.length; i++) {
      if (String(c.tasks[i].id) === String(task.id)) { c.tasks[i] = task; saveJson(KEY_TASKS, c); return; }
    }
    c.tasks.push(task);
    saveJson(KEY_TASKS, c);
  }

  function cachePatchTask(id, patch) {
    var c = loadJson(KEY_TASKS);
    var i;
    if (!c || !isArray(c.tasks)) { return; }
    for (i = 0; i < c.tasks.length; i++) {
      if (String(c.tasks[i].id) === String(id)) { assign(c.tasks[i], patch); saveJson(KEY_TASKS, c); return; }
    }
  }

  function findCachedTask(id) {
    var c = loadJson(KEY_TASKS);
    var i;
    if (!c || !isArray(c.tasks)) { return null; }
    for (i = 0; i < c.tasks.length; i++) {
      if (String(c.tasks[i].id) === String(id)) { return c.tasks[i]; }
    }
    return null;
  }

  function hasId(list, id) {
    var i;
    if (!isArray(list)) { return false; }
    for (i = 0; i < list.length; i++) { if (list[i] && String(list[i].id) === String(id)) { return true; } }
    return false;
  }

  function finishCreate(body, data, recovered) {
    var id = trim(data && data.id);
    var task;
    if (!id) {
      return { ok: false, errorKind: "validation", error: "서버 응답에 업무 번호(id)가 없습니다. 새로고침해서 등록 여부를 확인하세요." };
    }
    task = fullTask(body, (data && data.registeredAt) || null);
    task.id = id;
    cacheAddTask(task);
    lastLive.refreshAt = 0; // 다음 refresh는 throttle 없이 실제 조회
    emit("gasadapter:task", { type: "create", id: id });
    return { ok: true, id: id, registeredAt: task.registeredAt, task: task, recovered: recovered === true };
  }

  // 전송 결과가 불확실할 때(타임아웃 등) 서버에 이미 등록됐는지 확인 → 없을 때만 1회 재전송
  function sendCreate(body, tried) {
    return request("POST", "", body, 0).then(function (r) {
      var f;
      if (r.ok) { return finishCreate(body, r.data, false); }
      f = failOf(r);
      if (r.errorKind === "server" || r.errorKind === "config" || r.errorKind === "unsupported" || tried >= 1) { return f; }
      return request("GET", "refresh", null, 0).then(function (v) {
        var live;
        if (v.ok) {
          live = normalizeRefresh(v.data);
          storeRefresh(live);
          if (hasId(live.tasks, body.id)) { return finishCreate(body, { id: body.id }, true); }
          return sendCreate(body, tried + 1);
        }
        f.error = f.error + " (서버 등록 여부를 확인하지 못했습니다. 새로고침 후 목록을 확인하세요.)";
        return f;
      });
    });
  }

  function createTask(obj) {
    var body = pickFields(obj || {}, false);
    if (!trim(body.title)) {
      return Promise.resolve({ ok: false, errorKind: "validation", error: "업무 제목을 입력하세요." });
    }
    if (!trim(body.id)) { body.id = makeId(); }
    body.action = "create_task";
    if (config.token) { body.token = config.token; }
    return sendCreate(body, 0);
  }

  function updateTask(id, patch) {
    var tid = trim(id);
    var body, keys;
    if (!tid) { return Promise.resolve({ ok: false, errorKind: "validation", error: "업무 번호(id)가 필요합니다." }); }
    body = pickFields(patch || {}, true);
    keys = Object.keys(body);
    if (!keys.length) { return Promise.resolve({ ok: false, errorKind: "validation", error: "수정할 항목이 없습니다." }); }
    // 완료 처리 시 완료 시각을 자동 기록 (patch에서 직접 주면 그 값을 사용)
    if (body.status === "완료" && !has(body, "doneAt")) { body.doneAt = stampLocal(); }
    var sent = assign({}, body);
    body.action = "update_task";
    body.id = tid;
    if (config.token) { body.token = config.token; }
    return request("POST", "", body, config.retries).then(function (r) {
      if (!r.ok) { return failOf(r); }
      if (trim(r.data && r.data.id) !== tid) {
        return { ok: false, errorKind: "validation", error: "서버 응답의 업무 번호가 요청과 다릅니다." };
      }
      cachePatchTask(tid, sent);
      lastLive.refreshAt = 0;
      emit("gasadapter:task", { type: "update", id: tid });
      return { ok: true, id: tid, patch: sent };
    });
  }

  // ───────────────────────────── 그록·뮤즈 반자동 브리지 ─────────────────────────────

  function buildInstruction(task) {
    var t = task || {};
    var L = [];
    L.push("[업무 지시] 아래 업무를 처리해 주세요.");
    L.push("");
    L.push("업무번호: " + (t.id || "-"));
    L.push("분야: " + (t.field || "-"));
    L.push("제목: " + (t.title || "-"));
    L.push("상세 내용: " + (t.detail || "-"));
    if (t.priority) { L.push("우선순위: " + t.priority); }
    if (t.dueDate) { L.push("마감일: " + t.dueDate); }
    if (t.mode) { L.push("진행 방식: " + t.mode); }
    if (t.note) { L.push("참고 메모: " + t.note); }
    L.push("");
    L.push("[답변 형식]");
    L.push("1) 한 줄 요약 (80자 이내)");
    L.push("2) 상세 결과");
    L.push("3) 확인이 필요한 점 / 불확실한 부분");
    L.push("");
    L.push("한국어로 답해 주세요. 사실이 불확실하면 추측하지 말고 '불확실'이라고 표시해 주세요.");
    return L.join("\n");
  }

  function copyText(text) {
    return new Promise(function (resolve) {
      function fallback() {
        var ok = false;
        var prev = DOC.activeElement;
        var ta = DOC.createElement("textarea");
        try {
          ta.value = text;
          ta.setAttribute("readonly", "readonly");
          ta.style.cssText = "position:fixed;left:-9999px;top:0;opacity:0";
          DOC.body.appendChild(ta);
          ta.focus();
          ta.select();
          try { ta.setSelectionRange(0, text.length); } catch (e1) {}
          ok = DOC.execCommand("copy");
        } catch (e2) { ok = false; }
        if (ta.parentNode) { ta.parentNode.removeChild(ta); }
        try { if (prev && prev.focus) { prev.focus(); } } catch (e3) {}
        resolve({ ok: ok, method: "textarea", error: ok ? null : "복사에 실패했습니다. 지시문을 직접 선택해서 복사하세요." });
      }
      var nav = global.navigator;
      if (nav && nav.clipboard && typeof nav.clipboard.writeText === "function" && global.isSecureContext !== false) {
        nav.clipboard.writeText(text).then(function () {
          resolve({ ok: true, method: "clipboard", error: null });
        }, fallback);
      } else {
        fallback();
      }
    });
  }

  function resolveTask(taskOrId) {
    if (taskOrId && typeof taskOrId === "object") { return taskOrId; }
    var id = trim(taskOrId);
    return findCachedTask(id) || { id: id };
  }

  function copyInstruction(task) {
    var t = resolveTask(task);
    var text = buildInstruction(t);
    return copyText(text).then(function (r) { r.text = text; return r; });
  }

  function chatKey(which) {
    var w = String(which || "").toLowerCase();
    if (w === "grok" || w === "그록") { return "grok"; }
    if (w === "muse" || w === "뮤즈") { return "muse"; }
    return "";
  }

  function openChat(which) {
    var key = chatKey(which);
    var url = key ? config.chatUrls[key] : "";
    var a;
    if (!url || !/^https:\/\//.test(url)) { return false; }
    a = DOC.createElement("a");
    a.href = url;
    a.target = "_blank";
    a.rel = "noopener noreferrer";
    a.style.display = "none";
    DOC.body.appendChild(a);
    a.click(); // 반드시 사용자 클릭 핸들러 안에서 호출해야 팝업 차단을 피함
    DOC.body.removeChild(a);
    return true;
  }

  function autoSummary(text) {
    var lines = String(text).split(/\r?\n/);
    var out = [];
    var i, s;
    for (i = 0; i < lines.length && out.length < 2; i++) {
      s = trim(lines[i]).replace(/^[#>*\-\s]+/, "").replace(/^\d+[\)\.]\s*/, "");
      if (s) { out.push(s); }
    }
    s = out.join(" ");
    return s.length > 140 ? s.slice(0, 140) + "…" : s;
  }

  // ───────────────────────────── 최소 UI (JS 주입, 크림 다이어리 톤) ─────────────────────────────

  function injectStyle() {
    if (styleInjected || !DOC) { return; }
    var css = [
      ".gasa-overlay{position:fixed;left:0;top:0;right:0;bottom:0;z-index:2147483000;background:rgba(59,50,40,.45);display:flex;align-items:center;justify-content:center;padding:12px;box-sizing:border-box}",
      ".gasa-card{background:#FAF6EF;color:#3B3228;border:1px solid #E4D9C6;border-radius:14px;box-shadow:0 1px 3px rgba(59,50,40,.15);width:100%;max-width:520px;max-height:90vh;overflow:auto;padding:16px;box-sizing:border-box;font:14px/1.55 'Noto Sans KR','Apple SD Gothic Neo','Malgun Gothic',sans-serif}",
      ".gasa-title{margin:0 0 4px;font-size:16px;font-weight:700}",
      ".gasa-sub{margin:0 0 12px;font-size:12px;color:#6F6150;word-break:break-all}",
      ".gasa-step{margin:0 0 6px;font-size:13px;font-weight:700}",
      ".gasa-row{display:flex;flex-wrap:wrap;gap:8px;margin:0 0 14px}",
      ".gasa-btn{border:1px solid #D9CCB6;background:#FFFDF8;color:#3B3228;border-radius:10px;padding:8px 12px;font:inherit;cursor:pointer;min-height:40px}",
      ".gasa-btn:hover{background:#F3EBDD}",
      ".gasa-btn-main{background:#4F5D3A;border-color:#4F5D3A;color:#FFFDF8}",
      ".gasa-btn-main:hover{background:#43502F}",
      ".gasa-btn[disabled]{opacity:.55;cursor:default}",
      ".gasa-btn:focus-visible,.gasa-field:focus-visible,.gasa-card summary:focus-visible{outline:2px solid #4F5D3A;outline-offset:2px}",
      ".gasa-field{display:block;width:100%;box-sizing:border-box;border:1px solid #D9CCB6;border-radius:10px;background:#FFFDF8;color:inherit;padding:8px 10px;font:inherit;font-size:16px;margin:0 0 10px}",
      "textarea.gasa-field{resize:vertical;min-height:120px}",
      ".gasa-note{margin:0 0 10px;font-size:12px;color:#6F6150}",
      ".gasa-status{min-height:20px;margin:8px 0 0;font-size:13px}",
      ".gasa-status.gasa-err{color:#A23B2A}",
      ".gasa-pre{white-space:pre-wrap;word-break:break-word;font-size:12px;line-height:1.5;background:#FFFDF8;border:1px solid #E4D9C6;border-radius:10px;padding:8px 10px;margin:6px 0 14px;max-height:160px;overflow:auto}"
    ].join("");
    var st = DOC.createElement("style");
    st.id = "gas-adapter-style";
    st.textContent = css;
    (DOC.head || DOC.documentElement).appendChild(st);
    styleInjected = true;
  }

  function el(tag, cls, text) {
    var n = DOC.createElement(tag);
    if (cls) { n.className = cls; }
    if (text !== undefined && text !== null) { n.textContent = text; } // textContent만 사용
    return n;
  }

  function mkBtn(label, cls, onClick) {
    var b = el("button", "gasa-btn" + (cls ? " " + cls : ""), label);
    b.type = "button";
    b.addEventListener("click", onClick);
    return b;
  }

  function closeDialog() { if (currentDialog) { currentDialog.close(); } }

  function makeDialog(titleText) {
    injectStyle();
    closeDialog();
    var prevFocus = DOC.activeElement;
    var overlay = el("div", "gasa-overlay");
    var card = el("div", "gasa-card");
    var h = el("h2", "gasa-title", titleText);
    var status = el("p", "gasa-status");
    var dlg = { overlay: overlay, card: card, status: status, isDirty: function () { return false; } };

    h.id = "gasa-title";
    card.setAttribute("role", "dialog");
    card.setAttribute("aria-modal", "true");
    card.setAttribute("aria-labelledby", "gasa-title");
    status.setAttribute("aria-live", "polite");
    card.appendChild(h);
    overlay.appendChild(card);

    dlg.setStatus = function (msg, isErr) {
      status.textContent = msg;
      status.className = "gasa-status" + (isErr ? " gasa-err" : "");
    };

    function onKey(e) {
      var k = e.key || "";
      var kc = e.keyCode;
      var items, list, i, first, last;
      if (k === "Escape" || kc === 27) {
        if (dlg.isDirty()) { dlg.setStatus("입력한 내용이 있어 닫지 않았습니다. '닫기' 버튼을 누르면 닫힙니다.", true); }
        else { dlg.close(); }
        return;
      }
      if (k === "Tab" || kc === 9) { // 포커스를 창 안에 가둠
        items = card.querySelectorAll("button, textarea, input, summary");
        list = [];
        for (i = 0; i < items.length; i++) { if (!items[i].disabled) { list.push(items[i]); } }
        if (!list.length) { return; }
        first = list[0];
        last = list[list.length - 1];
        if (e.shiftKey && DOC.activeElement === first) { last.focus(); e.preventDefault(); }
        else if (!e.shiftKey && DOC.activeElement === last) { first.focus(); e.preventDefault(); }
      }
    }

    dlg.close = function () {
      DOC.removeEventListener("keydown", onKey, true);
      if (overlay.parentNode) { overlay.parentNode.removeChild(overlay); }
      if (currentDialog === dlg) { currentDialog = null; }
      try { if (prevFocus && prevFocus.focus) { prevFocus.focus(); } } catch (e) {}
    };

    // 바깥 클릭으로는 닫지 않음 (붙여넣은 긴 결과를 실수로 잃지 않도록)
    DOC.addEventListener("keydown", onKey, true);
    DOC.body.appendChild(overlay);
    currentDialog = dlg;
    return dlg;
  }

  // 결과 붙여넣기 모달 (지시문 복사 → 채팅 열기 → 결과 붙여넣기 → 저장)
  function openPasteModal(taskOrId) {
    var task = resolveTask(taskOrId);
    var dlg = makeDialog("그록·뮤즈 작업 브리지");
    var card = dlg.card;
    var saved = false;
    var instruction = buildInstruction(task);

    card.appendChild(el("p", "gasa-sub", (task.id || "번호 없음") + (task.title ? " · " + task.title : "")));

    card.appendChild(el("p", "gasa-step", "1. 지시문 복사"));
    var det = el("details");
    det.appendChild(el("summary", "", "지시문 미리보기"));
    det.appendChild(el("pre", "gasa-pre", instruction));
    var row1 = el("div", "gasa-row");
    row1.appendChild(mkBtn("지시문 복사", "gasa-btn-main", function () {
      copyText(instruction).then(function (r) {
        dlg.setStatus(r.ok ? "지시문을 복사했습니다. 아래에서 채팅을 열어 붙여넣으세요." : r.error, !r.ok);
      });
    }));
    card.appendChild(row1);
    card.appendChild(det);

    card.appendChild(el("p", "gasa-step", "2. 채팅 열기"));
    var row2 = el("div", "gasa-row");
    row2.appendChild(mkBtn("그록 열기", "", function () { openChat("grok"); }));
    row2.appendChild(mkBtn("뮤즈 열기", "", function () { openChat("muse"); }));
    card.appendChild(row2);

    card.appendChild(el("p", "gasa-step", "3. 결과 붙여넣기"));
    var ta = el("textarea", "gasa-field");
    ta.setAttribute("aria-label", "AI 결과");
    ta.placeholder = "AI가 준 답변을 여기에 붙여넣으세요";
    var sum = el("input", "gasa-field");
    sum.type = "text";
    sum.setAttribute("aria-label", "한 줄 요약");
    sum.placeholder = "한 줄 요약 (비워두면 자동 생성)";
    card.appendChild(ta);
    card.appendChild(sum);
    card.appendChild(el("p", "gasa-note", "고객 정보·개인정보는 지시문에도 결과에도 넣지 마세요."));

    var row3 = el("div", "gasa-row");
    var saveBtn = mkBtn("저장하고 검토필요로 변경", "gasa-btn-main", function () {
      var text = trim(ta.value);
      var summary;
      if (!text) { dlg.setStatus("붙여넣은 결과가 없습니다.", true); ta.focus(); return; }
      if (!task.id) { dlg.setStatus("업무 번호가 없어 저장할 수 없습니다.", true); return; }
      summary = trim(sum.value) || autoSummary(text);
      saveBtn.disabled = true;
      dlg.setStatus("저장 중…", false);
      updateTask(task.id, { aiResults: text, aiSummary: summary, status: "검토필요" }).then(function (r) {
        saveBtn.disabled = false;
        if (r.ok) {
          saved = true;
          dlg.setStatus("저장했습니다. 상태가 '검토필요'로 바뀌었습니다.", false);
          refresh({ force: true }); // 화면이 이벤트로 갱신되도록 백그라운드 동기화
          global.setTimeout(function () { if (currentDialog === dlg) { dlg.close(); } }, 900);
        } else {
          dlg.setStatus("저장 실패: " + r.error + " 붙여넣은 내용은 그대로 남아 있으니 다시 시도하세요.", true);
        }
      });
    });
    row3.appendChild(saveBtn);
    row3.appendChild(mkBtn("닫기", "", function () { dlg.close(); }));
    card.appendChild(row3);
    card.appendChild(dlg.status);

    dlg.isDirty = function () { return !saved && trim(ta.value).length > 0; };
    row1.firstChild.focus();
    return dlg;
  }

  // 연결 설정 창: 주소를 코드/저장소에 넣지 않고 이 기기에만 저장
  function openSetup(onDone) {
    var dlg = makeDialog("연결 설정");
    var card = dlg.card;
    card.appendChild(el("p", "gasa-sub", "Apps Script 웹앱 주소(/exec로 끝남)를 입력하세요. 이 기기의 브라우저에만 저장되고 저장소에는 올라가지 않습니다."));
    var url = el("input", "gasa-field");
    url.type = "url";
    url.autocomplete = "off";
    url.setAttribute("aria-label", "웹앱 주소");
    url.placeholder = "https://script.google.com/macros/s/…/exec";
    var tok = el("input", "gasa-field");
    tok.type = "password";
    tok.autocomplete = "off";
    tok.setAttribute("aria-label", "접근 토큰");
    tok.placeholder = "접근 토큰 (서버에서 검증할 때만)";
    card.appendChild(url);
    card.appendChild(tok);
    var row = el("div", "gasa-row");
    row.appendChild(mkBtn("저장", "gasa-btn-main", function () {
      var u = trim(url.value);
      if (!/^https:\/\/.+\/exec$/.test(u)) { dlg.setStatus("주소가 https://…/exec 형식이어야 합니다.", true); url.focus(); return; }
      configure({ webAppUrl: u, token: trim(tok.value), persist: true });
      dlg.setStatus("저장했습니다.", false);
      dlg.close();
      refresh({ force: true });
      safeCall(onDone, true);
    }));
    row.appendChild(mkBtn("닫기", "", function () { dlg.close(); safeCall(onDone, false); }));
    card.appendChild(row);
    card.appendChild(dlg.status);
    dlg.isDirty = function () { return trim(url.value).length > 0; };
    url.focus();
    return dlg;
  }

  // ───────────────────────────── configure / 관리 ─────────────────────────────

  function configure(opts) {
    opts = opts || {};
    var i, k, saved;
    for (i = 0; i < CONFIG_KEYS.length; i++) {
      k = CONFIG_KEYS[i];
      if (has(opts, k) && opts[k] !== undefined) { config[k] = opts[k]; }
    }
    if (opts.chatUrls) { assign(config.chatUrls, opts.chatUrls); }
    config.webAppUrl = trim(config.webAppUrl);
    config.token = trim(config.token);

    if (!config.webAppUrl) { // 직접 주입이 없으면 이 기기에 저장된 설정 사용
      saved = loadJson(KEY_CFG);
      if (saved && saved.webAppUrl) {
        config.webAppUrl = trim(saved.webAppUrl);
        if (!config.token && saved.token) { config.token = trim(saved.token); }
      }
    }
    if (config.webAppUrl) {
      if (!/^https:\/\//.test(config.webAppUrl)) { warn("웹앱 주소는 https:// 로 시작해야 합니다."); }
      if (/\/dev(\?.*)?$/.test(config.webAppUrl)) { warn("/dev 주소는 로그인이 필요합니다. 배포 후 /exec 주소를 사용하세요."); }
      else if (!/\/exec(\?.*)?$/.test(config.webAppUrl)) { warn("웹앱 주소가 /exec 로 끝나지 않습니다."); }
    }
    if (opts.persist && config.webAppUrl) { saveJson(KEY_CFG, { webAppUrl: config.webAppUrl, token: config.token }); }

    if (config.wrapFetch && config.webAppUrl) { installFetchWrap(); }
    else if (!config.wrapFetch) { restoreFetch(); }
    return api;
  }

  // 주소가 없으면 '연결 설정' 창을 띄움. 있으면 true 반환
  function ensureConfigured(onDone) {
    if (!config.webAppUrl) { configure({}); }
    if (config.webAppUrl) { safeCall(onDone, true); return true; }
    openSetup(onDone);
    return false;
  }

  function clearCache() {
    lsDel(KEY_TASKS);
    lsDel(KEY_PIPE);
    lastLive.refresh = null; lastLive.refreshAt = 0;
    lastLive.pipe = null; lastLive.pipeAt = 0;
  }

  function forgetConfig() {
    lsDel(KEY_CFG);
    config.webAppUrl = "";
    config.token = "";
  }

  // ───────────────────────────── 공개 API ─────────────────────────────

  var api = {
    __loaded: true,
    version: VERSION,
    configure: configure,
    ensureConfigured: ensureConfigured,
    openSetup: openSetup,
    // 읽기
    refresh: refresh,
    pipe: pipe,
    health: health,
    hydrate: hydrate,
    hydratePipe: hydratePipe,
    hydrateThenRefresh: hydrateThenRefresh,
    // 쓰기
    createTask: createTask,
    updateTask: updateTask,
    // 그록·뮤즈 브리지
    buildInstruction: buildInstruction,
    copyInstruction: copyInstruction,
    openChat: openChat,
    openPasteModal: openPasteModal,
    openBridge: openPasteModal,
    // 기타
    isGasRequest: isGasRequest,
    isWrapped: function () { return fetchWrapped; },
    restoreFetch: restoreFetch,
    clearCache: clearCache,
    forgetConfig: forgetConfig
  };

  global.GASAdapter = api;
})(typeof window !== "undefined" ? window : this);
