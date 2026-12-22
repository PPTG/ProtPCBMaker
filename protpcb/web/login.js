// Login page: form + animated PCB traces in the background.
import { t, initLanguage, translateDom } from "./i18n.js";

// ----------------------------------------------------------------- form
const form = document.getElementById("login-form");
const err = document.getElementById("login-error");

async function init() {
  try {
    const info = await (await fetch("/api/login/info")).json();
    if (!info.required) { location.replace("/"); return; }
    await initLanguage(info.language, info.languages);
    translateDom(document.body);
    document.getElementById("login-hint").hidden = !info.default_login;
  } catch { /* the form still works in English */ }
}

form.addEventListener("submit", async (e) => {
  e.preventDefault();
  const btn = document.getElementById("login-btn");
  btn.disabled = true;
  err.hidden = true;
  try {
    const res = await fetch("/api/login", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ username: form.username.value, password: form.password.value }),
    });
    if (res.ok) { location.replace("/"); return; }
    err.textContent = t(res.status === 401 ? "Wrong user name or password" : "Cannot log in");
  } catch {
    err.textContent = t("Cannot log in");
  }
  err.hidden = false;
  btn.disabled = false;
  form.classList.remove("shake");
  void form.offsetWidth;            // restart the animation
  form.classList.add("shake");
  form.password.select();
});

init();

// ------------------------------------------------------------ PCB traces
// Traces grow on a grid from chip pins and vias, turning by 45° like real routing;
// light pulses then run along them. Black and blue only.
const canvas = document.getElementById("pcb-canvas");
const ctx = canvas.getContext("2d");
const CELL = 22;
const DIRS = [[1, 0], [1, 1], [0, 1], [-1, 1], [-1, 0], [-1, -1], [0, -1], [1, -1]];
const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
let W, H, cols, rows, used, traces, chips, pulses, last = 0, grown = 0;

function rnd(n) { return Math.floor(Math.random() * n); }

function setup() {
  const dpr = window.devicePixelRatio || 1;
  W = innerWidth; H = innerHeight;
  canvas.width = W * dpr; canvas.height = H * dpr;
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  cols = Math.ceil(W / CELL) + 1; rows = Math.ceil(H / CELL) + 1;
  used = new Uint8Array(cols * rows);
  traces = []; chips = []; pulses = []; grown = 0;
  // A few chips, away from the centre where the login card is.
  for (let i = 0; i < 40 && chips.length < Math.max(3, Math.round(W * H / 260000)); i++) {
    const w = 3 + rnd(4), h = 2 + rnd(3);
    const x = 1 + rnd(cols - w - 2), y = 1 + rnd(rows - h - 2);
    const cx = (x + w / 2) * CELL, cy = (y + h / 2) * CELL;
    if (Math.abs(cx - W / 2) < 260 && Math.abs(cy - H / 2) < 220) continue;
    if (chips.some((c) => x < c.x + c.w + 3 && c.x < x + w + 3 && y < c.y + c.h + 3 && c.y < y + h + 3)) continue;
    chips.push({ x, y, w, h });
    for (let a = x - 1; a <= x + w; a++) for (let b = y - 1; b <= y + h; b++) mark(a, b);
  }
  const starts = [];
  for (const c of chips) {
    for (let i = 0; i < c.w; i++) { starts.push([c.x + i, c.y - 1, 6]); starts.push([c.x + i, c.y + c.h, 2]); }
    for (let j = 0; j < c.h; j++) { starts.push([c.x - 1, c.y + j, 4]); starts.push([c.x + c.w, c.y + j, 0]); }
  }
  const count = Math.round(W * H / 9000);
  for (let i = 0; i < count; i++) starts.push([rnd(cols), rnd(rows), rnd(8)]);
  for (const [x, y, d] of starts) {
    const tr = route(x, y, d);
    if (tr) traces.push(tr);
  }
  traces.sort(() => Math.random() - 0.5);
}

function mark(x, y) { if (x >= 0 && y >= 0 && x < cols && y < rows) used[y * cols + x] = 1; }
function free(x, y) { return x >= 0 && y >= 0 && x < cols && y < rows && !used[y * cols + x]; }

function route(x, y, dir) {
  if (!free(x, y)) return null;
  const pts = [[x, y]];
  mark(x, y);
  const len = 6 + rnd(28);
  for (let i = 0; i < len; i++) {
    if (Math.random() < 0.18) dir = (dir + (Math.random() < 0.5 ? 1 : 7)) % 8;   // 45° turn
    const [dx, dy] = DIRS[dir];
    const nx = x + dx, ny = y + dy;
    // Diagonal moves must not cross another diagonal.
    if (!free(nx, ny) || (dx && dy && !free(x + dx, y) && !free(x, y + dy))) break;
    x = nx; y = ny; pts.push([x, y]); mark(x, y);
  }
  if (pts.length < 4) return null;
  const px = pts.map(([a, b]) => [a * CELL, b * CELL]);
  let length = 0;
  for (let i = 1; i < px.length; i++) length += Math.hypot(px[i][0] - px[i - 1][0], px[i][1] - px[i - 1][1]);
  return { pts: px, length, width: Math.random() < 0.2 ? 3 : 1.6, end: Math.random() < 0.5 ? "via" : "pad" };
}

function pointAt(tr, d) {
  for (let i = 1; i < tr.pts.length; i++) {
    const [x0, y0] = tr.pts[i - 1], [x1, y1] = tr.pts[i];
    const l = Math.hypot(x1 - x0, y1 - y0);
    if (d <= l) return [x0 + (x1 - x0) * d / l, y0 + (y1 - y0) * d / l];
    d -= l;
  }
  return tr.pts[tr.pts.length - 1];
}

function drawTrace(tr, upto) {
  ctx.beginPath();
  ctx.moveTo(...tr.pts[0]);
  let d = 0;
  for (let i = 1; i < tr.pts.length; i++) {
    const [x0, y0] = tr.pts[i - 1], [x1, y1] = tr.pts[i];
    const l = Math.hypot(x1 - x0, y1 - y0);
    if (d + l >= upto) { const k = (upto - d) / l; ctx.lineTo(x0 + (x1 - x0) * k, y0 + (y1 - y0) * k); break; }
    ctx.lineTo(x1, y1); d += l;
  }
  ctx.lineWidth = tr.width;
  ctx.stroke();
}

function frame(now) {
  const dt = Math.min(64, now - (last || now));
  last = now;
  grown += dt * 0.25;      // px of trace drawn per ms (all traces grow together)
  ctx.fillStyle = "#04070d";
  ctx.fillRect(0, 0, W, H);
  // Grid dots
  ctx.fillStyle = "rgba(40, 80, 140, .18)";
  for (let x = 0; x < W; x += CELL) for (let y = 0; y < H; y += CELL) ctx.fillRect(x - .5, y - .5, 1, 1);
  // Chips
  for (const c of chips) {
    ctx.fillStyle = "#08101f"; ctx.strokeStyle = "#1e3a6e"; ctx.lineWidth = 1.2;
    const x = c.x * CELL - CELL * .35, y = c.y * CELL - CELL * .35;
    const w = (c.w - 1) * CELL + CELL * .7, h = (c.h - 1) * CELL + CELL * .7;
    ctx.fillRect(x, y, w, h); ctx.strokeRect(x, y, w, h);
    ctx.beginPath(); ctx.arc(x + 7, y + 7, 2.5, 0, 7); ctx.stroke();
  }
  // Traces
  ctx.lineCap = "round"; ctx.lineJoin = "round";
  ctx.strokeStyle = "#173a73";
  let done = 0;
  for (const tr of traces) {
    const upto = still ? tr.length : Math.min(tr.length, grown);
    drawTrace(tr, upto);
    if (upto >= tr.length) {
      done++;
      const [ex, ey] = tr.pts[tr.pts.length - 1];
      ctx.beginPath();
      ctx.fillStyle = "#04070d";
      ctx.lineWidth = 1.6;
      if (tr.end === "via") { ctx.arc(ex, ey, 3.6, 0, 7); ctx.fill(); ctx.stroke(); }
      else { ctx.fillStyle = "#1d4ed8"; ctx.rect(ex - 3.5, ey - 3.5, 7, 7); ctx.fill(); }
    }
  }
  // Light pulses running along finished traces
  if (!still && done && pulses.length < Math.max(6, traces.length / 6) && Math.random() < dt / 90) {
    const tr = traces[rnd(traces.length)];
    if (tr.length <= grown) pulses.push({ tr, d: 0, speed: 0.12 + Math.random() * 0.2 });
  }
  ctx.save();
  ctx.globalCompositeOperation = "lighter";
  for (const p of pulses) {
    p.d += dt * p.speed;
    const tail = 70;
    for (let k = 0; k < 8; k++) {
      const d = p.d - k * tail / 8;
      if (d < 0 || d > p.tr.length) continue;
      const [x, y] = pointAt(p.tr, d);
      const a = (1 - k / 8) * 0.9;
      const g = ctx.createRadialGradient(x, y, 0, x, y, 9);
      g.addColorStop(0, `rgba(125, 211, 252, ${a})`);
      g.addColorStop(0.4, `rgba(56, 189, 248, ${a * 0.5})`);
      g.addColorStop(1, "rgba(37, 99, 235, 0)");
      ctx.fillStyle = g;
      ctx.fillRect(x - 9, y - 9, 18, 18);
    }
  }
  ctx.restore();
  pulses = pulses.filter((p) => p.d - 70 < p.tr.length);
  if (!still) requestAnimationFrame(frame);
}

let resizeTimer;
addEventListener("resize", () => {
  clearTimeout(resizeTimer);
  resizeTimer = setTimeout(() => { setup(); if (still) frame(performance.now()); }, 150);
});
setup();
requestAnimationFrame(frame);
