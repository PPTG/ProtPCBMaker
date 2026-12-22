// Point picker on a camera picture: the user clicks the laser-marked crosses in order.
//
// Points are normalised image coordinates [u, v] (0..1, origin top-left).
// points[i] === undefined: not clicked yet, null: skipped (cross not visible).
// Wheel zooms around the cursor, right / middle drag pans, a clicked point can be dragged.
// The picture is shown turned like the workspace (camera rotation / mirroring), so the
// crosses appear in their numbered order and their numbers read upright.

const HIT_PX = 10;

export class CrossPicker {
  constructor(canvas, onChange) {
    this.canvas = canvas;
    this.ctx = canvas.getContext("2d");
    this.onChange = onChange;
    this.img = null;
    this.points = [];
    this.ghosts = [];       // expected positions from an earlier calibration (hint only)
    this.history = [];
    this.scale = 1; this.ox = 0; this.oy = 0;   // screen = O·(image px − centre) * scale + offset
    this.setOrientation(0, false, false);
    this._drag = null;
    new ResizeObserver(() => { this._resize(); this.draw(); }).observe(canvas);
    canvas.addEventListener("contextmenu", (e) => e.preventDefault());
    canvas.addEventListener("wheel", (e) => this._wheel(e), { passive: false });
    canvas.addEventListener("pointerdown", (e) => this._down(e));
    canvas.addEventListener("pointermove", (e) => this._move(e));
    canvas.addEventListener("pointerup", () => { this._drag = null; });
  }

  start(img, count, ghosts = []) {
    this.img = img;
    this.points = new Array(count).fill(undefined);
    this.ghosts = ghosts;
    this.history = [];
    this._resize();
    this.fit();
    this._changed();
  }

  /** Turn the view: rotation (°, like the workspace overlay) and mirroring of the camera picture. */
  setOrientation(rotation, mirrorX, mirrorY) {
    const r = (-rotation * Math.PI) / 180;           // the overlay draws rotate(-rotation)
    const c = Math.cos(r), sn = Math.sin(r), mx = mirrorX ? -1 : 1, my = mirrorY ? -1 : 1;
    this.O = [[c * mx, -sn * my], [sn * mx, c * my]];
    const det = this.O[0][0] * this.O[1][1] - this.O[0][1] * this.O[1][0];
    this.Oi = [[this.O[1][1] / det, -this.O[0][1] / det], [-this.O[1][0] / det, this.O[0][0] / det]];
    if (this.img) this.fit();
  }

  setImage(img) {
    this.img = img;
    this.draw();
  }

  get current() {
    const i = this.points.findIndex((p) => p === undefined);
    return i < 0 ? null : i;
  }

  undo() {
    const i = this.history.pop();
    if (i !== undefined) { this.points[i] = undefined; this._changed(); }
  }

  skip() {
    const i = this.current;
    if (i !== null) { this.points[i] = null; this.history.push(i); this._changed(); }
  }

  fit() {
    if (!this.img) return;
    const { width: W, height: H } = this.canvas;
    // Size of the turned picture.
    const w = this.img.width / 2, h = this.img.height / 2;
    const ext = (row) => Math.abs(row[0]) * w + Math.abs(row[1]) * h;
    const bw = 2 * ext(this.O[0]), bh = 2 * ext(this.O[1]);
    this.scale = Math.min(W / bw, H / bh) * 0.98;
    this.ox = W / 2; this.oy = H / 2;
    this.draw();
  }

  // ------------------------------------------------------------ internals
  _resize() {
    const r = this.canvas.getBoundingClientRect();
    this.canvas.width = Math.max(1, Math.round(r.width));
    this.canvas.height = Math.max(1, Math.round(r.height));
  }

  _changed() {
    this.draw();
    this.onChange?.(this);
  }

  _toScreen([u, v]) {
    const x = (u - 0.5) * this.img.width, y = (v - 0.5) * this.img.height;
    return [(this.O[0][0] * x + this.O[0][1] * y) * this.scale + this.ox,
            (this.O[1][0] * x + this.O[1][1] * y) * this.scale + this.oy];
  }

  _toImage(sx, sy) {
    const x = (sx - this.ox) / this.scale, y = (sy - this.oy) / this.scale;
    return [(this.Oi[0][0] * x + this.Oi[0][1] * y) / this.img.width + 0.5,
            (this.Oi[1][0] * x + this.Oi[1][1] * y) / this.img.height + 0.5];
  }

  _local(e) {
    const r = this.canvas.getBoundingClientRect();
    return [e.clientX - r.left, e.clientY - r.top];
  }

  _wheel(e) {
    e.preventDefault();
    const [x, y] = this._local(e);
    const k = Math.exp(-e.deltaY * 0.0015);
    const s = Math.min(40, Math.max(0.05, this.scale * k));
    this.ox = x - (x - this.ox) * (s / this.scale);
    this.oy = y - (y - this.oy) * (s / this.scale);
    this.scale = s;
    this.draw();
  }

  _down(e) {
    if (!this.img) return;
    const [x, y] = this._local(e);
    this.canvas.setPointerCapture(e.pointerId);
    if (e.button === 1 || e.button === 2) {
      this._drag = { mode: "pan", x, y, ox: this.ox, oy: this.oy };
      return;
    }
    if (e.button !== 0) return;
    // Grab an existing point to correct it.
    let best = null, bestD = HIT_PX;
    this.points.forEach((p, i) => {
      if (!p) return;
      const [sx, sy] = this._toScreen(p);
      const d = Math.hypot(sx - x, sy - y);
      if (d < bestD) { best = i; bestD = d; }
    });
    if (best !== null) { this._drag = { mode: "point", i: best }; return; }
    const i = this.current;
    if (i === null) return;
    const p = this._toImage(x, y);
    if (p[0] < 0 || p[0] > 1 || p[1] < 0 || p[1] > 1) return;
    this.points[i] = p;
    this.history.push(i);
    this._drag = { mode: "point", i };
    this._changed();
  }

  _move(e) {
    const d = this._drag;
    if (!d) return;
    const [x, y] = this._local(e);
    if (d.mode === "pan") {
      this.ox = d.ox + x - d.x; this.oy = d.oy + y - d.y;
      this.draw();
    } else {
      const p = this._toImage(x, y);
      this.points[d.i] = [Math.min(1, Math.max(0, p[0])), Math.min(1, Math.max(0, p[1]))];
      this._changed();
    }
  }

  draw() {
    const c = this.ctx;
    c.setTransform(1, 0, 0, 1, 0, 0);
    c.fillStyle = "#0e0f12";
    c.fillRect(0, 0, this.canvas.width, this.canvas.height);
    if (!this.img) return;
    c.imageSmoothingEnabled = this.scale < 2;     // sharp pixels when zoomed in
    const [[a, b], [d, e]] = this.O, s = this.scale;
    c.setTransform(a * s, d * s, b * s, e * s, this.ox, this.oy);
    c.drawImage(this.img, -this.img.width / 2, -this.img.height / 2);
    c.setTransform(1, 0, 0, 1, 0, 0);
    c.font = "bold 14px system-ui, sans-serif";
    c.lineWidth = 1.5;
    const cur = this.current;
    this.ghosts.forEach((g, i) => {
      if (!g || this.points[i]) return;
      const [x, y] = this._toScreen(g);
      c.strokeStyle = i === cur ? "rgba(255,225,77,.9)" : "rgba(255,255,255,.35)";
      c.setLineDash([4, 4]);
      c.beginPath(); c.arc(x, y, 16, 0, Math.PI * 2); c.stroke();
      c.setLineDash([]);
    });
    this.points.forEach((p, i) => {
      if (!p) return;
      const [x, y] = this._toScreen(p);
      c.strokeStyle = "#ff3b3b";
      c.beginPath();
      c.moveTo(x - 14, y); c.lineTo(x - 3, y); c.moveTo(x + 3, y); c.lineTo(x + 14, y);
      c.moveTo(x, y - 14); c.lineTo(x, y - 3); c.moveTo(x, y + 3); c.lineTo(x, y + 14);
      c.stroke();
      c.beginPath(); c.arc(x, y, 9, 0, Math.PI * 2); c.stroke();
      c.fillStyle = "#000";
      c.fillText(String(i + 1), x + 12, y - 10);
      c.fillStyle = "#ffe14d";
      c.fillText(String(i + 1), x + 11, y - 11);
    });
  }
}
