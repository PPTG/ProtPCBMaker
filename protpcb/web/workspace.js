// SVG workspace: millimetre world coordinates, Y up, origin = laser field centre.
//
// Emits callbacks: onSelect(id|null), onMove(id, {x, y}) after a drag,
// onRotate(id, rotation) after a rotate drag, onCursor(x, y).

const NS = "http://www.w3.org/2000/svg";

export function placement(it) {
  // Matches protpcb.core.transform.placement: translate · rotate · mirror(X)
  const r = (it.rotation * Math.PI) / 180;
  const c = Math.cos(r), s = Math.sin(r), m = it.mirror ? -1 : 1;
  return { a: c * m, b: -s, d: s * m, e: c, x: it.x, y: it.y };
}

export function applyPt(t, x, y) {
  return [t.a * x + t.b * y + t.x, t.d * x + t.e * y + t.y];
}

function el(tag, attrs = {}, parent) {
  const e = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
  if (parent) parent.appendChild(e);
  return e;
}

export class Workspace {
  constructor(svg, callbacks) {
    this.svg = svg;
    this.cb = callbacks;
    this.view = svg.querySelector("#view");
    this.layerItems = svg.querySelector("#layer-items");
    this.layerTp = svg.querySelector("#layer-toolpaths");
    this.layerZones = svg.querySelector("#layer-zones");
    this.layerSel = svg.querySelector("#layer-selection");
    this.head = svg.querySelector("#head");
    this.items = new Map();       // id -> {summary, g, geometry}
    this.selected = null;
    this.cx = 0; this.cy = 0; this.scale = 5;   // px per mm
    this.fieldSize = 110;
    this.camImg = null; this.camRect = null;
    this._drag = null;
    this._space = false;
    this._bindEvents();
    new ResizeObserver(() => this.updateView()).observe(svg);
  }

  // ---------------------------------------------------------------- view
  setField(size) {
    this.fieldSize = size;
    const h = size / 2;
    const f = this.svg.querySelector("#field");
    f.setAttribute("x", -h); f.setAttribute("y", -h);
    f.setAttribute("width", size); f.setAttribute("height", size);
    const g = this.svg.querySelector("#grid");
    const G = Math.ceil(size / 20) * 20;
    g.setAttribute("x", -G); g.setAttribute("y", -G);
    g.setAttribute("width", 2 * G); g.setAttribute("height", 2 * G);
    this.svg.querySelector("#axes").setAttribute("d", `M${-G} 0H${G}M0 ${-G}V${G}`);
  }

  updateView() {
    const { width: W, height: H } = this.svg.getBoundingClientRect();
    this.W = W; this.H = H;
    const s = this.scale;
    this.view.setAttribute("transform",
      `matrix(${s} 0 0 ${-s} ${W / 2 - this.cx * s} ${H / 2 + this.cy * s})`);
    this._placeCamera();
    this._drawSelection();
  }

  toWorld(clientX, clientY) {
    const r = this.svg.getBoundingClientRect();
    return [(clientX - r.left - this.W / 2) / this.scale + this.cx,
            -(clientY - r.top - this.H / 2) / this.scale + this.cy];
  }

  toScreen(x, y) {
    return [(x - this.cx) * this.scale + this.W / 2, -(y - this.cy) * this.scale + this.H / 2];
  }

  fit() {
    let b = null;
    for (const { summary } of this.items.values()) {
      if (!summary.visible || !summary.bounds) continue;
      const [x0, y0, x1, y1] = summary.bounds;
      b = b ? [Math.min(b[0], x0), Math.min(b[1], y0), Math.max(b[2], x1), Math.max(b[3], y1)] : [x0, y0, x1, y1];
    }
    const h = this.fieldSize / 2;
    if (!b) b = [-h, -h, h, h];
    const r = this.svg.getBoundingClientRect();
    const pad = 1.15;
    this.cx = (b[0] + b[2]) / 2; this.cy = (b[1] + b[3]) / 2;
    this.scale = Math.min(r.width / ((b[2] - b[0]) * pad || 1), r.height / ((b[3] - b[1]) * pad || 1));
    this.updateView();
  }

  // ---------------------------------------------------------------- items
  setItems(summaries, getGeometry) {
    const seen = new Set();
    summaries.forEach((s, i) => {
      seen.add(s.id);
      let rec = this.items.get(s.id);
      if (!rec) {
        const g = el("g", { class: "item", "data-id": s.id });
        rec = { summary: s, g, geometry: null };
        this.items.set(s.id, rec);
        getGeometry(s.id).then((geo) => { rec.geometry = geo; this._renderItem(rec); });
      }
      rec.summary = s;
      this.layerItems.appendChild(rec.g);   // keeps z-order = document order
      this._renderItem(rec);
    });
    for (const [id, rec] of this.items) {
      if (!seen.has(id)) { rec.g.remove(); this.items.delete(id); }
    }
    if (this.selected && !this.items.has(this.selected)) this.select(null);
    this._drawSelection();
  }

  _renderItem(rec) {
    const s = rec.summary;
    const g = rec.g;
    g.classList.toggle("bottom", s.side === "bottom");
    g.classList.toggle("locked", s.locked);
    g.classList.toggle("hidden-item", !s.visible);
    g.setAttribute("transform",
      `translate(${s.x} ${s.y}) rotate(${s.rotation}) scale(${s.mirror ? -1 : 1} 1)`);
    if (!rec.geometry || rec.built === s.side) return;
    g.innerHTML = "";
    const p = rec.geometry.paths;
    if (p.outline) el("path", { class: "outline", d: p.outline }, g);
    const copper = s.side === "bottom" ? p.bottom_copper : p.top_copper;
    if (copper) el("path", { class: "copper", d: copper }, g);
    if (p.drills) el("path", { class: "drills", d: p.drills }, g);
    const mask = s.side === "bottom" ? p.bottom_mask : p.top_mask;
    if (mask) el("path", { class: "mask", d: mask }, g);
    if (!p.outline) {  // invisible hit area so boards without outline can be picked
      const [x0, y0, x1, y1] = s.local_bounds;
      el("rect", { x: x0, y: y0, width: x1 - x0, height: y1 - y0, fill: "transparent" }, g);
    }
    rec.built = s.side;
  }

  select(id) {
    this.selected = id;
    this._drawSelection();
    this.cb.onSelect?.(id);
  }

  _drawSelection() {
    this.layerSel.innerHTML = "";
    const rec = this.selected && this.items.get(this.selected);
    if (!rec || !rec.summary.local_bounds) return;
    const s = rec.summary;
    const t = placement(s);
    const [x0, y0, x1, y1] = s.local_bounds;
    const pts = [[x0, y0], [x1, y0], [x1, y1], [x0, y1]].map(([x, y]) => applyPt(t, x, y));
    el("polygon", { class: "sel-box", points: pts.map((p) => p.join(",")).join(" ") }, this.layerSel);
    if (s.locked) return;
    // Rotation handle above the local top edge (constant ~24 px away).
    const off = 24 / this.scale;
    const top = applyPt(t, (x0 + x1) / 2, y1);
    const handle = applyPt(t, (x0 + x1) / 2, y1 + off);
    el("line", { class: "rot-stem", x1: top[0], y1: top[1], x2: handle[0], y2: handle[1] }, this.layerSel);
    el("circle", { class: "rot-handle", cx: handle[0], cy: handle[1], r: 6 / this.scale,
                   "data-role": "rotate" }, this.layerSel);
  }

  updateItemLocal(id, changes) {
    const rec = this.items.get(id);
    if (!rec) return;
    Object.assign(rec.summary, changes);
    this._renderItem(rec);
    this._drawSelection();
  }

  /** Opacity of the drawn boards in the preview (lower it to see the camera picture below).
   *  A work stage uses its own fixed fading instead. */
  setBoardOpacity(v) {
    this.boardOpacity = v;
    this.layerItems.style.opacity = this.stage ? 1 : v;
  }

  /** Highlight the layer of one work stage ("drills", "copper", "outline", "mask") or none. */
  setStage(stage) {
    for (const c of [...this.svg.classList]) if (c.startsWith("stage-")) this.svg.classList.remove(c);
    if (stage) this.svg.classList.add(`stage-${stage}`);
    this.stage = stage;
    this.setBoardOpacity(this.boardOpacity ?? 1);
  }

  // ------------------------------------------------------------- toolpaths
  setToolpaths(preview) {
    this.layerTp.innerHTML = "";
    if (!preview) return;
    for (const op of preview.operations) {
      if (!op.d) continue;                      // same lines as an earlier pass
      el("path", { class: `tp ${op.operation}${op.zone === "cleaning" ? " cleaning" : ""}`, d: op.d }, this.layerTp);
    }
  }

  /** Heat map zones: [{zones: {narrow: d, medium: d, wide: d}}] or null. */
  setZones(list) {
    this.layerZones.innerHTML = "";
    for (const item of list ?? []) {
      for (const [name, d] of Object.entries(item.zones)) el("path", { class: `zone ${name}`, d }, this.layerZones);
    }
  }

  setHead(pos) {
    if (!pos) { this.head.setAttribute("visibility", "hidden"); return; }
    this.head.setAttribute("cx", pos[0]); this.head.setAttribute("cy", pos[1]);
    this.head.setAttribute("visibility", "visible");
  }

  // ---------------------------------------------------------------- camera
  setCamera(img, rect) {
    this.camImg = img; this.camRect = rect;
    this._placeCamera();
  }

  _placeCamera() {
    if (!this.camImg || !this.camRect) return;
    const c = this.camRect;
    if (c.homography) { this._placeCameraProjective(c.homography); return; }
    this._setClip(null);
    // Not calibrated: the whole picture, undistorted, in the rectangle from the camera settings.
    this.camImg.style.objectFit = "contain";
    this.camImg.style.transformOrigin = "";
    const [sx0, sy0] = this.toScreen(c.view_x0, c.view_y1);  // top-left on screen
    const [sx1, sy1] = this.toScreen(c.view_x1, c.view_y0);
    const st = this.camImg.style;
    st.left = `${sx0}px`; st.top = `${sy0}px`;
    st.width = `${sx1 - sx0}px`; st.height = `${sy1 - sy0}px`;
    st.transform = `rotate(${-c.rotation}deg) scale(${c.mirror_x ? -1 : 1}, ${c.mirror_y ? -1 : 1})`;
  }

  // Calibrated camera: picture (normalised 0..1) -> workspace mm by the homography H, then mm -> screen.
  // The image box is a fixed 1000 x 1000 px square stretched by the browser, so only the
  // normalised coordinates matter, whatever the camera resolution.
  _placeCameraProjective(H) {
    const B = 1000, s = this.scale;
    // Calibrated: show only the laser field, the rest of the picture is cut off.
    const h = this.fieldSize / 2;
    const [fx, fy] = this.toScreen(-h, h);
    this._setClip([fx, fy, 2 * h * s, 2 * h * s]);
    const N = [[1 / B, 0, 0], [0, 1 / B, 0], [0, 0, 1]];
    const A = [[s, 0, this.W / 2 - this.cx * s - fx], [0, -s, this.H / 2 + this.cy * s - fy], [0, 0, 1]];
    const P = mul3(A, mul3(H, N));
    const st = this.camImg.style;
    st.objectFit = "fill";
    st.left = "0px"; st.top = "0px"; st.width = `${B}px`; st.height = `${B}px`;
    st.transformOrigin = "0 0";
    st.transform = `matrix3d(${P[0][0]},${P[1][0]},0,${P[2][0]},${P[0][1]},${P[1][1]},0,${P[2][1]},` +
                   `0,0,1,0,${P[0][2]},${P[1][2]},0,${P[2][2]})`;
  }

  /** Clipping box of the camera picture in screen px [left, top, width, height], or null = whole view. */
  _setClip(rect) {
    const clip = this.camImg?.parentElement;
    if (!clip || clip.id !== "cam-clip") return;
    const st = clip.style;
    if (!rect) { st.left = "0px"; st.top = "0px"; st.width = "100%"; st.height = "100%"; return; }
    st.left = `${rect[0]}px`; st.top = `${rect[1]}px`; st.width = `${rect[2]}px`; st.height = `${rect[3]}px`;
  }

  // ---------------------------------------------------------------- events
  _bindEvents() {
    const svg = this.svg;
    svg.addEventListener("contextmenu", (e) => e.preventDefault());
    svg.addEventListener("wheel", (e) => {
      e.preventDefault();
      const [wx, wy] = this.toWorld(e.clientX, e.clientY);
      const k = Math.exp(-e.deltaY * 0.0015);
      this.scale = Math.min(400, Math.max(0.5, this.scale * k));
      // keep the point under the cursor fixed
      const [nx, ny] = this.toWorld(e.clientX, e.clientY);
      this.cx += wx - nx; this.cy += wy - ny;
      this.updateView();
    }, { passive: false });

    svg.addEventListener("pointerdown", (e) => this._down(e));
    svg.addEventListener("pointermove", (e) => this._move(e));
    svg.addEventListener("pointerup", (e) => this._up(e));
    svg.addEventListener("pointercancel", (e) => this._up(e));
    window.addEventListener("keydown", (e) => { if (e.code === "Space" && !isTyping(e)) this._space = true; });
    window.addEventListener("keyup", (e) => { if (e.code === "Space") this._space = false; });
  }

  _down(e) {
    const [wx, wy] = this.toWorld(e.clientX, e.clientY);
    if (e.button === 1 || e.button === 2 || (e.button === 0 && this._space)) {
      this._drag = { mode: "pan", sx: e.clientX, sy: e.clientY, cx: this.cx, cy: this.cy };
      this.svg.classList.add("panning");
    } else if (e.button === 0) {
      const target = e.target;
      if (target.dataset?.role === "rotate" && this.selected) {
        const s = this.items.get(this.selected).summary;
        this._drag = { mode: "rotate", id: s.id, start: Math.atan2(wy - s.y, wx - s.x), rot0: s.rotation };
      } else {
        const g = target.closest?.(".item");
        if (g) {
          const id = g.dataset.id;
          this.select(id);
          const s = this.items.get(id).summary;
          if (!s.locked) this._drag = { mode: "move", id, wx, wy, x0: s.x, y0: s.y, moved: false };
        } else {
          this.select(null);
        }
      }
    }
    if (this._drag) this.svg.setPointerCapture(e.pointerId);
  }

  _move(e) {
    const [wx, wy] = this.toWorld(e.clientX, e.clientY);
    this.cb.onCursor?.(wx, wy);
    const d = this._drag;
    if (!d) return;
    if (d.mode === "pan") {
      this.cx = d.cx - (e.clientX - d.sx) / this.scale;
      this.cy = d.cy + (e.clientY - d.sy) / this.scale;
      this.updateView();
    } else if (d.mode === "move") {
      let x = d.x0 + (wx - d.wx), y = d.y0 + (wy - d.wy);
      if (e.altKey) { x = Math.round(x); y = Math.round(y); }   // 1 mm snap
      d.moved = true;
      this.updateItemLocal(d.id, { x: round3(x), y: round3(y) });
    } else if (d.mode === "rotate") {
      const s = this.items.get(d.id).summary;
      let r = d.rot0 + ((Math.atan2(wy - s.y, wx - s.x) - d.start) * 180) / Math.PI;
      r = e.shiftKey ? Math.round(r / 15) * 15 : Math.round(r * 10) / 10;
      r = ((r % 360) + 360) % 360;
      d.moved = true;
      this.updateItemLocal(d.id, { rotation: r });
    }
  }

  _up(e) {
    const d = this._drag;
    this._drag = null;
    this.svg.classList.remove("panning");
    if (!d || !d.moved) return;
    const s = this.items.get(d.id)?.summary;
    if (!s) return;
    if (d.mode === "move") this.cb.onMove?.(d.id, { x: s.x, y: s.y });
    if (d.mode === "rotate") this.cb.onRotate?.(d.id, s.rotation);
  }
}

export function isTyping(e) {
  const t = e.target;
  return t && (t.tagName === "INPUT" || t.tagName === "SELECT" || t.tagName === "TEXTAREA");
}

function round3(v) { return Math.round(v * 1000) / 1000; }

function mul3(a, b) {
  return a.map((row) => [0, 1, 2].map((j) => row[0] * b[0][j] + row[1] * b[1][j] + row[2] * b[2][j]));
}
