// MY AI OFFICE v9.0 — loader.js
// Loads data/v9/*.json + referenced images relative to a base URL and validates
// the catalog / map / actor manifest. No legacy asset or network calls.

function join(base, rel) {
  if (/^(https?:)?\//.test(rel)) return rel;
  return base.replace(/\/$/, '') + '/' + rel.replace(/^\//, '');
}

async function fetchJSON(url) {
  const res = await fetch(url, { cache: 'no-store' });
  if (!res.ok) throw new Error(`fetch ${url} -> HTTP ${res.status}`);
  return res.json();
}

function loadImage(url) {
  return new Promise((resolve, reject) => {
    const img = new Image();
    img.onload = () => resolve(img);
    img.onerror = () => reject(new Error(`image failed: ${url}`));
    img.src = url;
  });
}

/** alpha bounding box of an image (pixels with alpha > 16) via offscreen canvas */
export function alphaBounds(img) {
  const c = document.createElement('canvas');
  c.width = img.naturalWidth; c.height = img.naturalHeight;
  const x = c.getContext('2d', { willReadFrequently: true });
  x.drawImage(img, 0, 0);
  const d = x.getImageData(0, 0, c.width, c.height).data;
  let minX = c.width, minY = c.height, maxX = -1, maxY = -1;
  let transparentPx = 0;
  for (let y = 0; y < c.height; y++) {
    for (let xx = 0; xx < c.width; xx++) {
      const a = d[(y * c.width + xx) * 4 + 3];
      if (a < 250) transparentPx++;
      if (a > 16) {
        if (xx < minX) minX = xx;
        if (xx > maxX) maxX = xx;
        if (y < minY) minY = y;
        if (y > maxY) maxY = y;
      }
    }
  }
  if (maxX < 0) return null;
  return { minX, minY, maxX, maxY, transparentPx };
}

export function validateWorld(map, catalog, actors, env, imgInfo) {
  const errors = [];
  const warnings = [];
  const need = (cond, msg) => { if (!cond) errors.push(msg); };

  // 격자 크기는 map.json 이 기준(gridCols/gridRows · projection.cols/rows — 20x20 확장)
  const GRID_COLS = 20, GRID_ROWS = 20;
  const GRID_ORIGIN = [600, 174];

  need(map.schemaVersion === 1, 'map.schemaVersion must be 1');
  need(catalog.schemaVersion === 1, 'catalog.schemaVersion must be 1');
  need(actors.schemaVersion === 1, 'actors.schemaVersion must be 1');
  need(env.schemaVersion === 1, 'environments.schemaVersion must be 1');

  const p = map.projection || {};
  need(p.tileW === 64 && p.tileH === 32, 'projection tile must be 64x32');
  need(p.originX === GRID_ORIGIN[0] && p.originY === GRID_ORIGIN[1], `projection origin must be (${GRID_ORIGIN[0]},${GRID_ORIGIN[1]})`);
  need(p.cols === GRID_COLS && p.rows === GRID_ROWS, `projection grid must be ${GRID_COLS}x${GRID_ROWS}`);
  if (map.gridCols != null || map.gridRows != null) {
    need(map.gridCols === p.cols && map.gridRows === p.rows, 'map.gridCols/gridRows must match projection cols/rows');
  }
  need(p.heightPxPerUnit === 96, 'heightPxPerUnit must be 96');

  const defIds = new Set();
  for (const def of catalog.defs || []) {
    need(!defIds.has(def.id), `duplicate def id ${def.id}`);
    defIds.add(def.id);
    need(!!def.variants && Object.keys(def.variants).length > 0, `def ${def.id} has no variants`);
    for (const [face, v] of Object.entries(def.variants || {})) {
      need(v.footprint && v.footprint.w > 0 && v.footprint.d > 0, `${def.id}/${face} footprint invalid`);
      const partIds = new Set();
      for (const part of v.parts || []) {
        need(!partIds.has(part.id), `${def.id}/${face} duplicate part ${part.id}`);
        partIds.add(part.id);
        need(!!part.src && !!part.anchorPx && !!part.local && !!part.bounds, `${def.id}/${face}/${part.id} missing keys`);
        if (part.bounds) {
          const b = part.bounds;
          need(b.minX <= b.maxX && b.minY <= b.maxY && b.minZ <= b.maxZ, `${def.id}/${face}/${part.id} bounds min>max`);
        }
        if (part.anchorPx) {
          need(part.anchorPx.x >= 0 && part.anchorPx.x <= (part.size?.w || 1e9) &&
               part.anchorPx.y >= 0 && part.anchorPx.y <= (part.size?.h || 1e9), `${def.id}/${face}/${part.id} anchorPx outside image`);
        }
        const info = imgInfo[part.src];
        need(!!info, `missing image ${part.src}`);
        if (info) {
          need(info.width === part.size.w && info.height === part.size.h, `${part.src} size ${info.width}x${info.height} != ${part.size.w}x${part.size.h}`);
          need(info.hasAlpha, `${part.src} has no transparency`);
        }
      }
      const slotIds = new Set();
      for (const slot of v.slots || []) {
        need(!slotIds.has(slot.id), `${def.id}/${face} duplicate slot ${slot.id}`);
        slotIds.add(slot.id);
        need(!!slot.groundLocal && slot.seatHeightPx >= 0 && !!slot.entryLocal && slot.capacity === 1,
             `${def.id}/${face}/${slot.id} slot invalid`);
      }
      const order = v.order || [];
      const seen = new Set();
      for (const o of order) {
        need(!seen.has(o), `${def.id}/${face} order duplicate ${o}`);
        seen.add(o);
        if (o.startsWith('actor:')) need(slotIds.has(o.slice(6)), `${def.id}/${face} order references missing slot ${o}`);
        else need(partIds.has(o), `${def.id}/${face} order references missing part ${o}`);
      }
      for (const pid of partIds) need(seen.has(pid), `${def.id}/${face} part ${pid} missing from order`);
    }
  }

  const seatIds = new Set();
  for (const inst of map.furniture || []) {
    const def = catalog.defs.find(d => d.id === inst.defId);
    need(!!def, `furniture ${inst.id} unknown defId ${inst.defId}`);
    if (!def) continue;
    const v = def.variants[inst.facing];
    need(!!v, `furniture ${inst.id} unsupported facing ${inst.facing}`);
    need(inst.rotation === 0, `furniture ${inst.id} rotation must be 0`);
    if (v) for (const s of v.slots) seatIds.add(`${inst.id}:${s.id}`);
  }
  for (const [actorId, seatId] of Object.entries(map.assignments || {})) {
    need(seatIds.has(seatId), `assignment ${actorId} -> unknown seat ${seatId}`);
  }
  const actorIds = new Set((actors.actors || []).map(a => a.id));
  for (const sp of map.spawns || []) need(actorIds.has(sp.actorId), `spawn unknown actor ${sp.actorId}`);
  need((map.room?.src && imgInfo[map.room.src]?.width === 1200 && imgInfo[map.room.src]?.height === 800),
       'room base image must be 1200x800');

  for (const actor of actors.actors || []) {
    need(actor.scale > 0, `${actor.id} scale invalid`);
    for (const [poseId, dirs] of Object.entries(actor.poses || {})) {
      for (const [dir, pose] of Object.entries(dirs)) {
        const info = imgInfo[pose.src];
        need(!!info, `missing actor image ${pose.src}`);
        if (info) {
          need(info.width === pose.cell[0] * pose.frames && info.height === pose.cell[1],
               `${pose.src} dims ${info.width}x${info.height} != ${pose.cell[0] * pose.frames}x${pose.cell[1]}`);
          need(info.hasAlpha, `${pose.src} no alpha`);
        }
        need(Array.isArray(pose.anchor) && pose.anchor.length === 2, `${pose.src} anchor invalid`);
        // (2026-12-21) 착석 손 전용 시트(sit_hands.png) — v9.0 호환(있을 때만)
        if (pose.hands) {
          const hi = imgInfo[pose.hands];
          need(!!hi, `missing actor hands image ${pose.hands}`);
          if (hi) {
            need(hi.width === pose.cell[0] * pose.frames && hi.height === pose.cell[1],
                 `${pose.hands} dims ${hi.width}x${hi.height} != ${pose.cell[0] * pose.frames}x${pose.cell[1]}`);
            need(hi.hasAlpha, `${pose.hands} no alpha`);
          }
        }
        // (2026-12-21 v9.1) 책상 위 양손 레이어(sit_paws.png) — sit 과 같은 셀·프레임 규격
        if (pose.paws) {
          const pi = imgInfo[pose.paws.src];
          need(!!pi, `missing actor paws image ${pose.paws.src}`);
          if (pi) {
            need(pi.width === pose.cell[0] * pose.frames && pi.height === pose.cell[1],
                 `${pose.paws.src} dims ${pi.width}x${pi.height} != ${pose.cell[0] * pose.frames}x${pose.cell[1]}`);
            need(pi.hasAlpha, `${pose.paws.src} no alpha`);
          }
          need(Array.isArray(pose.paws.anchor) && pose.paws.anchor.length === 2, `${pose.paws.src} anchor invalid`);
        }
      }
    }
  }

  const presetIds = new Set((env.presets || []).map(e => e.id));
  for (const id of ['am', 'pm', 'night', 'rain', 'snow']) need(presetIds.has(id), `missing environment preset ${id}`);

  // window glass mask: the weather clip and the night tint both depend on it
  for (const area of map.weatherAreas || []) {
    if (!area.mask) continue;
    const info = imgInfo[area.mask.src];
    need(!!info, `missing window mask ${area.mask.src}`);
    if (info) {
      need(info.width === area.mask.w && info.height === area.mask.h,
           `window mask ${area.mask.src} is ${info.width}x${info.height}, map says ${area.mask.w}x${area.mask.h}`);
      need(info.hasAlpha, `window mask ${area.mask.src} has no transparency`);
    }
  }

  return { ok: errors.length === 0, errors, warnings };
}

export async function loadWorld(base = '../') {
  const dataBase = join(base, 'data/v9');
  const [map, catalog, actors, environments] = await Promise.all([
    fetchJSON(join(dataBase, 'map.json')),
    fetchJSON(join(dataBase, 'furniture-catalog.json')),
    fetchJSON(join(dataBase, 'actors.json')),
    fetchJSON(join(dataBase, 'environments.json')),
  ]);

  // collect every image src
  const srcs = new Set();
  if (map.room?.src) srcs.add(map.room.src);
  for (const def of catalog.defs || [])
    for (const v of Object.values(def.variants || {}))
      for (const part of v.parts || []) srcs.add(part.src);
  for (const a of actors.actors || [])
    for (const dirs of Object.values(a.poses || {}))
      for (const pose of Object.values(dirs)) {
        srcs.add(pose.src);
        if (pose.hands) srcs.add(pose.hands);   // (2026-12-21) 착석 손 전용 시트
        if (pose.paws) srcs.add(pose.paws.src); // (2026-12-21 v9.1) 책상 위 양손 레이어
      }
  // window glass mask (weather clip + night tint); data/v9/map.json → weatherAreas[].mask.src
  for (const area of map.weatherAreas || []) if (area.mask?.src) srcs.add(area.mask.src);

  const images = {};
  const alpha = {};
  const imgInfo = {};
  const jobs = [...srcs].map(async (src) => {
    const url = join(base, src);
    const img = await loadImage(url);
    images[src] = img;
    alpha[src] = alphaBounds(img);
    const c = document.createElement('canvas');
    c.width = 4; c.height = 4;
    const x = c.getContext('2d');
    x.drawImage(img, 0, 0, 4, 4);
    let hasAlpha = false;
    try {
      const d = x.getImageData(0, 0, 4, 4).data;
      hasAlpha = img.width === 1200 ? false : (alpha[src] !== null);
      // more exact check on full alpha of a downscaled copy is unnecessary: alphaBounds!=full
    } catch (e) { hasAlpha = alpha[src] !== null; }
    imgInfo[src] = { width: img.naturalWidth, height: img.naturalHeight, hasAlpha, url };
  });
  await Promise.all(jobs);

  // exact hasAlpha: any pixel with alpha < 250 (v9.1: 스프라이트가 가장자리에 닿아도 실제 투명 픽셀이 있으면 통과)
  for (const src of srcs) {
    if (src === map.room?.src) { imgInfo[src].hasAlpha = false; continue; }
    const ab = alpha[src];
    imgInfo[src].hasAlpha = !!ab && ab.transparentPx > 0;
  }

  const validation = validateWorld(map, catalog, actors, environments, imgInfo);
  if (!validation.ok) {
    const err = new Error('world validation failed: ' + validation.errors.join('; '));
    err.validation = validation;
    throw err;
  }

  return { map, catalog, actors, environments, images, alpha, imgInfo, validation, base };
}
