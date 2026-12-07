const DATA = __DATA__;

const COLORS = {
  skill: '#35e6ff', memory: '#b98bff', user: '#7d8fff', project: '#ffb347',
  artifact: '#c98a3a', removed: '#c2607c', service: '#48f5c0', cron: '#ff6b8f', profile: '#6fa8ff'
};
const KINDNAME = {
  skill: 'skill', memory: 'memory', user: 'user profile', project: 'project dir',
  artifact: 'artifact', removed: 'removed (ghost)', service: 'service', cron: 'cron job', profile: 'profile'
};
// [colour, alpha, inferred]
const EDGE = {
  similar: ['#8f7bff', .5, true], refs: ['#3fa9d8', .26, false], uses: ['#ffb347', .3, false],
  about: ['#b98bff', .3, true], topic: ['#ffb347', .2, true]
};
const LENSES = ['all', 'disabled', 'dormant', 'uncharted', 'removed'];

const cv = document.getElementById('c'), ctx = cv.getContext('2d'), stage = document.getElementById('stage');
let HUD_TOP = 150;
let W = 0, H = 0, DPR = 1;
const view = { x: 0, y: 0, k: 1 };

let hover = null, locked = null, activeLens = 'all', query = '', showEdges = true, labelMode = 1;
const META = DATA.meta || {};
const DATES = META.dates || [META.today];
let dateIdx = DATES.length - 1;

const dayDiff = (a, b) => Math.round((Date.parse(a) - Date.parse(b)) / 86400000);

/* ---------------- model ---------------- */
const nodes = DATA.nodes.map(n => ({
  ...n, x: 0, y: 0, vx: 0, vy: 0, fx: 0, fy: 0, deg: 0,
  r: n.kind === 'skill' ? 3.4 + Math.min(12, Math.sqrt(n.uses || 0) * 2.2)
    : n.kind === 'project' ? 5 : n.kind === 'service' || n.kind === 'cron' ? 4.4 : 3.9,
  color: n.enabled === false ? '#3f5365' : (COLORS[n.kind] || '#8fa8bd'),
  off: n.enabled === false,
  lens: n.lens || ['live'],
  events: n.events || []
}));
// a small map has room for every label; a dense one would turn into a word cloud
if (nodes.length <= 40) labelMode = 2;
const byId = {};
nodes.forEach(n => { byId[n.id] = n; });

const edges = (DATA.edges || [])
  .map(e => ({ s: byId[e.s], t: byId[e.t], k: e.k, w: e.w || 1, evidence: e.evidence, prov: e.provenance || [] }))
  .filter(e => e.s && e.t);
const LEN = { similar: 80, refs: 64, uses: 96, about: 104, topic: 96 };
edges.forEach(e => { e.len = LEN[e.k] || 86; e.s.deg++; e.t.deg++; });

const neigh = new Map();
nodes.forEach(n => neigh.set(n, new Set()));
edges.forEach(e => { neigh.get(e.s).add(e.t); neigh.get(e.t).add(e.s); });

const islandOf = {};
(DATA.islands || []).forEach(i => { islandOf[i.cat] = i; });
const FALLBACK = { cx: 480, cy: 430, rad: 60, nx: 0.5, ny: 0.55 };
const isl = n => islandOf[n.cat] || FALLBACK;
// anchors arrive normalised (0..1) so the map fits any viewport; satellites carry their
// own, placed near the skills they relate to
const anchorOf = n => {
  if (n.anchor && n.anchor.length === 2) return [n.anchor[0] * W, n.anchor[1] * H];
  const c = isl(n);
  return [(c.nx !== undefined ? c.nx : c.cx / 960) * W, (c.ny !== undefined ? c.ny : c.cy / 780) * H];
};
const islandAnchor = c => [(c.nx !== undefined ? c.nx : c.cx / 960) * W, (c.ny !== undefined ? c.ny : c.cy / 780) * H];
// A small map drawn from island anchors lands as two lobes with a hole in the middle, because
// the ring was sized for a bigger graph. Pull the anchors in toward their own centre so the
// cluster reads as one thing; a dense map is left alone.
if (nodes.length <= 40) {
  const norm = n => n.anchor && n.anchor.length === 2
    ? n.anchor : [(isl(n).nx ?? isl(n).cx / 960), (isl(n).ny ?? isl(n).cy / 780)];
  const pairs = nodes.map(norm);
  const mx = pairs.reduce((a, p) => a + p[0], 0) / pairs.length;
  const my = pairs.reduce((a, p) => a + p[1], 0) / pairs.length;
  const squish = (v, m) => m + (v - m) * 0.5;
  nodes.forEach((n, i) => {
    n.anchor = [squish(pairs[i][0], mx), squish(pairs[i][1], my)];
  });
  Object.values(islandOf).forEach(i => {
    const nx = i.nx !== undefined ? i.nx : i.cx / 960;
    const ny = i.ny !== undefined ? i.ny : i.cy / 780;
    i.nx = squish(nx, mx);
    i.ny = squish(ny, my);
  });
}

/* ---------------- time + lens ---------------- */
const currentDate = () => DATES[dateIdx];
function visible(n) {
  if (activeLens !== 'all' && !(n.lens || []).includes(activeLens)) return false;
  if (n.date_known && n.first_seen && n.first_seen > currentDate()) return false;
  return true;
}
function timeOpacity(n) {
  if (!n.date_known || !n.events.length) return 0.85;
  if (n.events.includes(currentDate())) return 1;
  const past = n.events.filter(e => e <= currentDate());
  if (!past.length) return 0.5;
  return Math.abs(dayDiff(currentDate(), past[past.length - 1])) > 7 ? 0.42 : 0.8;
}

/* ---------------- layout ---------------- */
function layoutInit() {
  const groups = {};
  nodes.forEach(n => { (groups[n.cat] = groups[n.cat] || []).push(n); });
  Object.entries(groups).forEach(([cat, list]) => {
    const c = islandOf[cat] || FALLBACK;
    const [cx, cy] = islandAnchor(c);
    const radius = (c.rad || 60) * (list.length > 2 ? 1 : 0.7) * Math.min(1.4, W / 960 + 0.35);
    list.forEach((n, j) => {
      const a = j * 2.399963, rr = radius * Math.sqrt((j + 0.6) / list.length);
      n.x = cx + Math.cos(a) * rr;
      n.y = cy + Math.sin(a) * rr;
      n.vx = n.vy = 0;
    });
  });
  nodes.forEach((n, i) => {          // satellites and any stragglers start at their anchor
    if (n.kind === 'skill') return;
    const [ax, ay] = anchorOf(n);
    n.x = ax + Math.cos(i * 2.399963) * 14;
    n.y = ay + Math.sin(i * 2.399963) * 14;
    n.vx = n.vy = 0;
  });

  if (nodes.length <= 40) {
    // a small map seeded from island anchors lands as two lobes with a hole between them;
    // compact it around its own centre so it reads as one cluster
    const mx = nodes.reduce((a, n) => a + n.x, 0) / nodes.length;
    const my = nodes.reduce((a, n) => a + n.y, 0) / nodes.length;
    const pull = 0.45;
    nodes.forEach(n => { n.x = mx + (n.x - mx) * pull; n.y = my + (n.y - my) * pull; });
  }
}

function step() {
  nodes.forEach(n => { n.fx = 0; n.fy = 0; });
  for (let i = 0; i < nodes.length; i++) {
    const a = nodes[i];
    if (!visible(a)) continue;
    for (let j = i + 1; j < nodes.length; j++) {
      const b = nodes[j];
      if (!visible(b)) continue;
      let dx = b.x - a.x, dy = b.y - a.y, d2 = dx * dx + dy * dy;
      if (d2 > 160000) continue;
      if (d2 < 0.01) { dx = 0.3; dy = 0.3; d2 = 0.18; }
      const d = Math.sqrt(d2);
      const hub = 1 + Math.min(1.4, (a.deg + b.deg) * 0.03);   // hubs open space instead of packing
      const f = Math.min(3.4, (900 / (d2 + 40)) * hub);
      const ux = dx / d, uy = dy / d;
      a.fx -= ux * f; a.fy -= uy * f; b.fx += ux * f; b.fy += uy * f;
      const minD = a.r + b.r + 9;
      if (d < minD) {
        const push = (minD - d) * 0.28;
        a.fx -= ux * push; a.fy -= uy * push; b.fx += ux * push; b.fy += uy * push;
      }
    }
  }
  edges.forEach(e => {
    if (!visible(e.s) || !visible(e.t)) return;
    const dx = e.t.x - e.s.x, dy = e.t.y - e.s.y, d = Math.hypot(dx, dy) || 1;
    const f = Math.min(2.6, (d - e.len) * 0.0055), ux = dx / d, uy = dy / d;
    e.s.fx += ux * f; e.s.fy += uy * f; e.t.fx -= ux * f; e.t.fy -= uy * f;
  });
  nodes.forEach(n => {
    if (n.pin || !visible(n)) return;
    const [ax, ay] = anchorOf(n);
    const pull = n.kind === 'skill' ? 0.018 : 0.030;   // loose for islands, tight for satellites
    n.fx += (ax - n.x) * pull;
    n.fy += (ay - n.y) * pull;
    n.vx = (n.vx + n.fx) * 0.76;
    n.vy = (n.vy + n.fy) * 0.76;
    const sp = Math.hypot(n.vx, n.vy);
    if (sp > 9) { n.vx *= 9 / sp; n.vy *= 9 / sp; }
    n.x += n.vx; n.y += n.vy;
    // soft walls: a hard clamp lines nodes up along the frame edge
    const M = 30, TOP = HUD_TOP, BOT = H - 96;
    if (n.x < M) n.fx += (M - n.x) * 0.3;
    if (n.x > W - M) n.fx -= (n.x - (W - M)) * 0.3;
    if (n.y < TOP) n.fy += (TOP - n.y) * 0.3;
    if (n.y > BOT) n.fy -= (n.y - BOT) * 0.3;
  });
}

/* ---------------- draw ---------------- */
const rgba = (hex, a) => {
  const v = parseInt(hex.slice(1), 16);
  return `rgba(${(v >> 16) & 255},${(v >> 8) & 255},${v & 255},${a})`;
};

function backdrop() {
  const cx = W / 2 + view.x, cy = H / 2 + view.y;
  ctx.save();
  for (let r = 120; r < Math.max(W, H) * 1.3; r += 120) {
    ctx.strokeStyle = 'rgba(64,150,200,.05)';
    ctx.lineWidth = 1;
    ctx.beginPath(); ctx.arc(cx, cy, r * view.k, 0, 7); ctx.stroke();
  }
  ctx.strokeStyle = 'rgba(64,150,200,.035)';
  for (let a = 0; a < 12; a++) {
    const t = a * Math.PI / 6;
    ctx.beginPath();
    ctx.moveTo(cx, cy);
    ctx.lineTo(cx + Math.cos(t) * 2400 * view.k, cy + Math.sin(t) * 2400 * view.k);
    ctx.stroke();
  }
  ctx.restore();
}

function highlightSet() {
  const anchor = locked || hover;
  if (!anchor) return null;
  const s = new Set(neigh.get(anchor) || []);
  s.add(anchor);
  return s;
}

// deterministic per-edge curvature: uniform bending reads as a wireframe, not a map
function bendOf(e) {
  const key = e.s.id + '|' + e.t.id;
  let h = 0;
  for (let i = 0; i < key.length; i++) h = (h * 31 + key.charCodeAt(i)) % 9973;
  return (0.16 + 0.30 * ((h % 100) / 100)) * (h % 2 ? 1 : -1);
}

const labelOk = (n, hi) => {
  if (labelMode === 0) return false;
  if (n === locked || n === hover) return true;
  if (hi && hi.has(n)) return true;
  if (labelMode === 2) return true;
  return n.r > 6.2 || n.deg >= 4 || ['service', 'project', 'cron'].includes(n.kind);
};

function draw() {
  ctx.setTransform(DPR, 0, 0, DPR, 0, 0);
  ctx.clearRect(0, 0, W, H);
  backdrop();
  ctx.save();
  ctx.translate(view.x + W / 2, view.y + H / 2);
  ctx.scale(view.k, view.k);
  ctx.translate(-W / 2, -H / 2);

  const hi = highlightSet();
  const q = query.trim().toLowerCase();

  if (showEdges) {
    edges.forEach(e => {
      if (!visible(e.s) || !visible(e.t)) return;
      const [col, alpha, inferred] = EDGE[e.k] || ['#5a7f99', .22, false];
      const anchor = locked || hover;
      const active = anchor && (e.s === anchor || e.t === anchor);
      ctx.strokeStyle = rgba(col, active ? .85 : alpha * (hi ? .3 : 1));
      ctx.lineWidth = (active ? 1.5 : (inferred ? .7 : .95)) / Math.max(.6, view.k);
      ctx.setLineDash(inferred ? [4, 5] : []);
      const mx = (e.s.x + e.t.x) / 2, my = (e.s.y + e.t.y) / 2;
      const bend = bendOf(e);
      const nx = -(e.t.y - e.s.y) * bend, ny = (e.t.x - e.s.x) * bend;
      ctx.beginPath();
      ctx.moveTo(e.s.x, e.s.y);
      ctx.quadraticCurveTo(mx + nx, my + ny, e.t.x, e.t.y);
      ctx.stroke();
    });
    ctx.setLineDash([]);
  }

  const labels = [];
  nodes.forEach(n => {
    if (!visible(n)) return;
    const isH = n === hover, isL = n === locked, isN = hi && hi.has(n);
    const match = !q || (n.label + ' ' + n.kind + ' ' + (n.desc || '')).toLowerCase().includes(q);
    const dimmed = (hi && !isH && !isL && !isN) || !match;
    const col = n.color;

    ctx.save();
    ctx.globalAlpha = (dimmed ? .12 : 1) * timeOpacity(n);
    ctx.shadowColor = rgba(col, n.off ? .2 : .8);
    ctx.shadowBlur = isH || isL ? 24 : (isN ? 12 : (n.off ? 3 : 8 + Math.min(8, n.uses || 0)));
    ctx.fillStyle = n.off ? rgba(col, .5) : rgba(col, .92);
    ctx.beginPath(); ctx.arc(n.x, n.y, n.r * .52, 0, 7); ctx.fill();
    ctx.shadowBlur = 0;
    ctx.strokeStyle = rgba(col, n.off ? .3 : .45);
    ctx.lineWidth = (isH ? 1.5 : .9) / Math.max(.6, view.k);
    ctx.beginPath(); ctx.arc(n.x, n.y, n.r + (isH ? 2.5 : 1.4), 0, 7); ctx.stroke();
    ctx.restore();

    if (isL) {
      ctx.save();
      ctx.globalAlpha = .9;
      ctx.strokeStyle = rgba(col, .85);
      ctx.lineWidth = 1.4 / Math.max(.6, view.k);
      ctx.beginPath(); ctx.arc(n.x, n.y, n.r + 8, 0, 7); ctx.stroke();
      ctx.setLineDash([2, 4]);
      ctx.beginPath(); ctx.arc(n.x, n.y, n.r + 12, 0, 7); ctx.stroke();
      ctx.restore();
    }
    if (!dimmed && labelOk(n, hi)) labels.push([n, isH || isL || isN]);
  });

  const boxes = [];
  nodes.forEach(n => { if (visible(n)) boxes.push([n.x - n.r - 1.5, n.y - n.r - 1.5, 2 * n.r + 3, 2 * n.r + 3]); });
  const fs = 10.2 / Math.max(.75, view.k * .95);   // ~10.7px on screen at any zoom
  ctx.font = `400 ${fs}px ui-monospace,Menlo,monospace`;
  const placed = [];
  labels.filter(([, strong]) => !strong).sort((a, b) => b[0].r - a[0].r).forEach(([n]) => {
    const t = n.label.length > 24 ? n.label.slice(0, 23) + '…' : n.label;
    const w = ctx.measureText(t).width;
    const cand = [
      [n.x + n.r + 6, n.y + 3.2],
      [n.x - n.r - 6 - w, n.y + 3.2],
      [n.x - w / 2, n.y - n.r - fs - 3],
      [n.x - w / 2, n.y + n.r + fs + 4]
    ];
    for (const [x, y] of cand) {
      const b = [x - 1.5, y - fs, w + 3, fs + 4];
      if (b[0] < 22 || b[0] + b[2] > W - 14 || b[1] < HUD_TOP || b[1] + b[3] > H - 96) continue;
      let hit = false;
      for (const o of boxes) {
        if (b[0] < o[0] + o[2] && b[0] + b[2] > o[0] && b[1] < o[1] + o[3] && b[1] + b[3] > o[1]) { hit = true; break; }
      }
      if (hit) continue;
      boxes.push(b);
      placed.push([t, x, y]);
      break;
    }
  });
  ctx.save();
  ctx.shadowColor = 'rgba(0,0,0,.98)';
  ctx.shadowBlur = 5;
  // a dark stroke behind the glyphs, so a label stays readable over the grid and scanlines
  ctx.lineWidth = 1.6;
  ctx.strokeStyle = 'rgba(2,7,12,.75)';
  ctx.lineJoin = 'round';
  ctx.globalAlpha = .92;            // labels never inherit the node layer's fade
  ctx.fillStyle = '#c3d8e8';
  placed.forEach(([t, x, y]) => { ctx.strokeText(t, x, y); ctx.fillText(t, x, y); });
  ctx.restore();

  const strong = locked || hover;
  if (strong) {
    const t = strong.label;
    const w = ctx.measureText(t).width;
    const x = strong.x + strong.r + 8, y = strong.y + 3.4;
    ctx.save();
    ctx.fillStyle = 'rgba(3,9,16,.9)';
    ctx.fillRect(x - 5, y - fs - 3, w + 10, fs + 7);
    ctx.strokeStyle = rgba(strong.color, .4);
    ctx.lineWidth = .8;
    ctx.strokeRect(x - 5, y - fs - 3, w + 10, fs + 7);
    ctx.font = `600 ${fs}px ui-monospace,Menlo,monospace`;
    ctx.fillStyle = '#fff';
    ctx.fillText(t, x, y);
    ctx.restore();
  }
  ctx.restore();
  paintReadout();
}

/* ---------------- interaction ---------------- */
const toWorld = (px, py) => ({
  x: (px - view.x - W / 2) / view.k + W / 2,
  y: (py - view.y - H / 2) / view.k + H / 2
});

function pick(px, py) {
  const p = toWorld(px, py);
  let best = null, bd = 1e9;
  nodes.forEach(n => {
    if (!visible(n)) return;
    const d = Math.hypot(n.x - p.x, n.y - p.y);
    if (d < n.r + 8 && d < bd) { bd = d; best = n; }
  });
  return best;
}

let dragNode = null, panning = false, lastXY = { x: 0, y: 0 };

/* ---------------- interaction (pointer events: mouse, pen and touch) ---------------- */
const pointers = new Map();
let pinchStart = 0, pinchK = 1, lastTapAt = 0, lastTapNode = null;

const pointerPos = ev => {
  const r = cv.getBoundingClientRect();
  return { x: ev.clientX - r.left, y: ev.clientY - r.top };
};

function applyZoom(k, px, py) {
  const before = toWorld(px, py);
  userMovedView = true;
  view.k = Math.max(.4, Math.min(3.4, k));
  const after = toWorld(px, py);
  view.x += (after.x - before.x) * view.k;
  view.y += (after.y - before.y) * view.k;
  draw();
}

cv.addEventListener('dblclick', ev => {
  const p = pointerPos(ev);
  const hit = pick(p.x, p.y);
  if (hit) { locked = hit; openPanel(hit); draw(); }
});

cv.addEventListener('pointerdown', ev => {
  const p = pointerPos(ev);
  pointers.set(ev.pointerId, p);
  try { cv.setPointerCapture(ev.pointerId); } catch (e) { /* ignore */ }

  if (pointers.size === 2) {                       // second finger: start a pinch
    const [a, b] = [...pointers.values()];
    pinchStart = Math.hypot(a.x - b.x, a.y - b.y);
    pinchK = view.k;
    if (dragNode) { dragNode.pin = false; dragNode = null; }
    panning = false;
    return;
  }

  const hit = pick(p.x, p.y);
  const now = Date.now();
  if (hit) {
    dragNode = hit;
    hit.pin = true;
    openPanel(hit);
    if (ev.pointerType === 'touch' && lastTapNode === hit && now - lastTapAt < 340) {
      locked = hit;                                  // double-tap locks on touch
    }
    lastTapNode = hit;
    lastTapAt = now;
  } else {
    panning = true;
    lastXY = p;
    if (locked) { locked = null; draw(); }
    document.getElementById('panel').classList.remove('open');
  }
});

cv.addEventListener('pointermove', ev => {
  const p = pointerPos(ev);
  if (pointers.has(ev.pointerId)) pointers.set(ev.pointerId, p);

  if (pointers.size === 2) {
    const [a, b] = [...pointers.values()];
    const d = Math.hypot(a.x - b.x, a.y - b.y);
    if (pinchStart > 0 && d > 0) applyZoom(pinchK * d / pinchStart, (a.x + b.x) / 2, (a.y + b.y) / 2);
    return;
  }
  if (dragNode) {
    const w = toWorld(p.x, p.y);
    dragNode.x = w.x;
    dragNode.y = w.y;
    dragNode.vx = dragNode.vy = 0;
    draw();
    return;
  }
  if (panning) {
    view.x += p.x - lastXY.x;
    view.y += p.y - lastXY.y;
    lastXY = p;
    draw();
    return;
  }
  const h = pick(p.x, p.y);
  if (h !== hover) { hover = h; cv.style.cursor = h ? 'pointer' : 'crosshair'; draw(); }
});

function endPointer(ev) {
  pointers.delete(ev.pointerId);
  if (pointers.size < 2) pinchStart = 0;
  if (dragNode) { dragNode.pin = false; dragNode = null; }
  if (!pointers.size) panning = false;
}
cv.addEventListener('pointerup', endPointer);
cv.addEventListener('pointercancel', endPointer);
cv.addEventListener('pointerleave', ev => { if (!dragNode && !panning) return; });

cv.addEventListener('wheel', ev => {
  ev.preventDefault();
  const p = pointerPos(ev);
  applyZoom(view.k * (ev.deltaY < 0 ? 1.12 : 0.892), p.x, p.y);
}, { passive: false });

/* ---------------- panel ---------------- */
const esc = s => String(s).replace(/[&<>]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;' }[c]));

function openPanel(n) {
  const rows = [];
  const badge = n.enabled === false ? '<span class="badge off">off</span>' : '';
  if (['skill', 'cron', 'removed'].includes(n.kind)) rows.push(['used', (n.uses || 0) + '×']);
  if (n.last_used) rows.push(['last used', n.last_used]);
  if (n.first_seen) rows.push(['first seen', n.first_seen]);
  if ((n.events || []).length) rows.push(['changes', n.events.length + ' day(s)']);
  rows.push(['lens', (n.lens || []).join(' · ')]);
  rows.push(['links', String((neigh.get(n) || new Set()).size)]);
  if (['service', 'cron', 'profile'].includes(n.kind) && n.desc) rows.push(['state', n.desc]);

  const prov = edges
    .filter(e => (e.s === n || e.t === n) && e.evidence === 'measured' && e.prov.length)
    .slice(0, 5)
    .map(e => {
      const other = e.s === n ? e.t : e.s;
      return `<div class="prov"><b>${esc(other.label)}</b><span>${esc(e.prov[0].snippet)}</span></div>`;
    }).join('');

  document.getElementById('pbody').innerHTML =
    `<h3>${esc(n.label)}${badge}</h3>`
    + `<div class="kind">${KINDNAME[n.kind] || n.kind}${n.kind === 'skill' ? ' · ' + esc(n.cat) : ''}</div>`
    + rows.map(([k, v]) => `<div class="row"><u>${k}</u><span>${esc(v)}</span></div>`).join('')
    + (n.desc && ['memory', 'user', 'skill'].includes(n.kind) ? `<div class="desc">${esc(n.desc)}</div>` : '')
    + (prov ? `<div class="provbox"><div class="provhead">why this link exists</div>${prov}</div>` : '')
    + (n.path ? `<div class="path">${esc(n.path)}</div>` : '');
  document.getElementById('panel').classList.add('open');
}
document.getElementById('px').onclick = () => document.getElementById('panel').classList.remove('open');

/* ---------------- chrome ---------------- */
function paintReadout() {
  const date = currentDate();
  const shown = nodes.filter(visible);
  const byLens = {};
  shown.forEach(n => (n.lens || []).forEach(t => { byLens[t] = (byLens[t] || 0) + 1; }));
  const inferred = edges.filter(e => e.evidence === 'inferred').length;
  const assumed = date < (META.state_known_from || '');
  document.getElementById('stats').innerHTML =
    `<div><b>${shown.length}</b> nodes · <b>${edges.length}</b> links</div>`
    + `<div><b>${byLens.live || 0}</b> live · <b>${byLens.disabled || 0}</b> disabled · `
    + `<b>${byLens.dormant || 0}</b> dormant · <b>${byLens.uncharted || 0}</b> uncharted</div>`
    + `<div><b>${inferred}</b> inferred${assumed ? ' · <span class="assumed">state assumed</span>' : ''}</div>`;
  document.getElementById('dateLabel').textContent = date;
  const changed = nodes.filter(n => (n.events || []).includes(date)).length;
  document.getElementById('dateSub').textContent = changed ? `${changed} changed this day` : 'no recorded change';
}

function paintLenses() {
  const counts = { all: nodes.filter(visible).length };
  LENSES.slice(1).forEach(l => { counts[l] = nodes.filter(n => (n.lens || []).includes(l)).length; });
  document.getElementById('lenses').innerHTML = LENSES.map(l =>
    `<button class="btn lens${l === activeLens ? ' on' : ''}" data-lens="${l}">${l}<i>${counts[l]}</i></button>`
  ).join('');
  document.querySelectorAll('.lens').forEach(b => {
    b.onclick = () => {
      activeLens = b.dataset.lens;
      layoutInit();
      warm(160);
      paintLenses();
      draw();
    };
  });
}

document.getElementById('bEdge').onclick = e => {
  showEdges = !showEdges;
  e.currentTarget.classList.toggle('on', showEdges);
  draw();
};
document.getElementById('bLab').textContent = ['labels: off', 'labels: key', 'labels: all'][labelMode];
document.getElementById('bLab').onclick = e => {
  labelMode = (labelMode + 1) % 3;
  e.currentTarget.textContent = ['labels: off', 'labels: key', 'labels: all'][labelMode];
  e.currentTarget.classList.toggle('on', labelMode > 0);
  draw();
};
document.getElementById('bSim').onclick = () => {
  frozen = false; layoutInit(); warm(260); userMovedView = false; fitView();
  setTimeout(() => { frozen = true; if (!userMovedView) { fitView(); draw(); } }, 700);
  draw();
};

const qInput = document.getElementById('q');
qInput.oninput = () => { query = qInput.value; draw(); };

const slider = document.getElementById('slider');
slider.max = String(DATES.length - 1);
slider.value = String(dateIdx);
slider.oninput = () => { dateIdx = Number(slider.value); draw(); };
document.getElementById('bToday').onclick = () => {
  dateIdx = DATES.length - 1;
  slider.value = String(dateIdx);
  draw();
};

function resize() {
  const r = stage.getBoundingClientRect();
  const prevW = W, prevH = H;
  DPR = Math.min(2, window.devicePixelRatio || 1);
  W = r.width;
  H = r.height;
  cv.width = W * DPR;
  cv.height = H * DPR;
  cv.style.width = W + 'px';
  cv.style.height = H + 'px';
  const lenses = document.getElementById('lenses');
  HUD_TOP = Math.max(120, (lenses ? lenses.getBoundingClientRect().bottom - r.top : 0) + 12);
  if (prevW && prevH) {                       // keep the settled shape, scaled
    const sx = W / prevW, sy = H / prevH;
    nodes.forEach(n => { n.x *= sx; n.y *= sy; n.vx = n.vy = 0; });
  }
  if (!userMovedView) fitView();
  draw();
}
function warm(n) { for (let i = 0; i < n; i++) step(); }
// Fit the settled graph to the frame. Anchors normalise to 0..1 but a 17-node map uses only
// part of that box, and at k=1 it floats in the middle with most of the canvas empty. Called
// after the first settle and after a re-layout, never after the user has moved the view.
let userMovedView = false;
let frozen = false;
const median = a => { const s = [...a].sort((p, q) => p - q); return s.length ? s[s.length >> 1] : 0; };
function fitView(maxK = 2.4) {
  const vis = nodes.filter(visible);
  if (!vis.length) return;
  let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
  vis.forEach(n => {
    x0 = Math.min(x0, n.x - n.r); x1 = Math.max(x1, n.x + n.r);
    y0 = Math.min(y0, n.y - n.r); y1 = Math.max(y1, n.y + n.r);
  });
  const padX = 56, top = HUD_TOP + 42, bottom = H - 116;   // keep clear of the pills
  const k = Math.max(0.5, Math.min(maxK,
    (W - 2 * padX) / Math.max(1, x1 - x0),
    (bottom - top) / Math.max(1, y1 - y0)));
  view.k = k;
  // The draw transform is translate(view + W/2) * scale(k) * translate(-W/2), so a world point
  // lands at (p - W/2) * k + view + W/2. Centre the mass of nodes through that, not through
  // p * k, or the whole graph sits half a canvas off to the upper left.
  const cx = vis.reduce((a, n) => a + n.x, 0) / vis.length;
  const cy = vis.reduce((a, n) => a + n.y, 0) / vis.length;
  view.x = -(cx - W / 2) * k;
  view.y = (top + bottom) / 2 - H / 2 - (cy - H / 2) * k;
}


const legend = {};
nodes.forEach(n => { legend[n.kind] = (legend[n.kind] || 0) + 1; });
document.getElementById('legend').innerHTML = Object.keys(COLORS).filter(k => legend[k])
  .map(k => `<span style="color:${COLORS[k]}"><i></i><span style="color:#7f9cb8">${KINDNAME[k]} ${legend[k]}</span></span>`)
  .join('');

if (window.self === window.top) document.body.classList.add('standalone');
let started = false;
new ResizeObserver(() => {
  const w = stage.getBoundingClientRect().width;
  const h = stage.getBoundingClientRect().height;
  if (Math.abs(w - W) > 2 || Math.abs(h - H) > 2 || !started) {
    resize();
    started = true;
    if (!W) return;
    layoutInit();
    warm(280);
    paintLenses();
    draw();
  }
}).observe(stage);

resize();
layoutInit();
warm(280);
fitView();
// the sim keeps nudging nodes for another second or so; refit once it has settled
// Layout settles late in a browser: the standalone class lands after the first script run,
// fonts arrive, a scrollbar appears. Refit a few times while nobody has taken the view over,
// instead of trusting the size we happened to measure on the first tick.
const refit = () => { if (!userMovedView) { fitView(); draw(); } };
setTimeout(() => { frozen = true; refit(); }, 1400);
setTimeout(refit, 3000);
if (document.fonts && document.fonts.ready) document.fonts.ready.then(refit);
paintLenses();
draw();

let lastT = 0;
function anim(t) {
  if (t - lastT > 26) { lastT = t; if (!frozen) step(); draw(); }
  requestAnimationFrame(anim);
}
requestAnimationFrame(anim);

/* test hook: lets the verification harness assert on state the canvas cannot be read for */
window.__parallax = {
  get locked() { return locked; },
  get hover() { return hover; },
  get lens() { return activeLens; },
  get date() { return currentDate(); },
  visibleCount: () => nodes.filter(visible).length,
  byLabel: label => nodes.find(n => n.label === label) || null
};
