import { api, connectEvents } from "./api.js";
import { buildForm, markParamsSpec, refreshWidgets } from "./forms.js";
import { Workspace, isTyping } from "./workspace.js";
import { t, initLanguage, translateDom } from "./i18n.js";
import { CrossPicker } from "./picker.js";
import { applyIcons, icon } from "./icons.js";

const $ = (sel) => document.querySelector(sel);

const state = {
  config: null,
  doc: { items: [], revision: -1 },
  geometry: new Map(),
  preview: null,
  previewRevision: null,
  laser: { state: "idle" },
  connected: false,
  stagesDone: new Set(),     // stages finished on the current board (cleared by New / Import / Open)
  activeStage: null,         // stage shown on the workspace (its layer highlighted, its toolpaths drawn)
};

// ------------------------------------------------- names of server values
const opName = (op) => ({
  clear: t("Clear copper"), isolation: t("Isolation"), drills: t("Drills"), outline: t("Board outline"),
  mask: t("Solder mask"),
  "calibration labels": t("calibration labels"),
}[op] ?? op);
const stateName = (st) => ({
  idle: t("idle"), connecting: t("connecting"), framing: t("framing"), running: t("running"), error: t("error"),
}[st] ?? st);
function statusMessage(msg) {
  if (!msg) return "";
  const m = msg.match(/^(.+) pass (\d+)\/(\d+)$/);
  if (m) return t("{op} pass {n}/{total}", { op: opName(m[1]), n: m[2], total: m[3] });
  return ({
    connecting: t("connecting"), connected: t("connected"), "connect failed": t("connect failed"),
    disconnected: t("disconnected"), framing: t("framing"), "framing stopped": t("framing stopped"),
    "framing failed": t("framing failed"), starting: t("starting"), aborted: t("aborted"),
    finished: t("finished"), "job failed": t("job failed"), done: t("done"),
  })[msg] ?? msg;
}

// ------------------------------------------------------------------ toast
let toastTimer;
function toast(msg, isError = false) {
  const el = $("#toast");
  el.textContent = msg;
  el.className = `show${isError ? " error" : ""}`;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => (el.className = ""), isError ? 6000 : 2500);
}
async function guard(fn) {
  try { return await fn(); } catch (e) { toast(t(e.message || String(e)), true); }
}

// -------------------------------------------------------------- workspace
const ws = new Workspace($("#ws"), {
  onSelect: (id) => renderSelection(id),
  onMove: (id, pos) => patchItem(id, pos),
  onRotate: (id, rotation) => patchItem(id, { rotation }),
  onCursor: (x, y) => ($("#cursor-pos").textContent = `X ${x.toFixed(2)}  Y ${y.toFixed(2)} mm`),
});

function getGeometry(id) {
  if (!state.geometry.has(id)) state.geometry.set(id, api.get(`/api/items/${id}/geometry`));
  return state.geometry.get(id);
}

async function loadDocument({ fit = false } = {}) {
  const d = await api.get("/api/document");
  const firstLoad = state.doc.revision < 0;
  state.doc = d;
  ws.setField(d.field_size);
  ws.setItems(d.items, getGeometry);
  renderItemList();
  renderSelection(ws.selected);
  if (fit || (firstLoad && d.items.length)) ws.fit();
  if ($("#show-toolpaths").checked || state.activeStage) refreshPreview();
  if (state.activeStage === "copper") showZones();
}

async function patchItem(id, changes) {
  await guard(async () => {
    const s = await api.patch(`/api/items/${id}`, changes);
    ws.updateItemLocal(id, s);
  });
}

// -------------------------------------------------------------- item list
function renderItemList() {
  const ul = $("#item-list");
  ul.innerHTML = "";
  for (const it of state.doc.items) {
    const li = document.createElement("li");
    li.classList.toggle("selected", it.id === ws.selected);
    const vis = document.createElement("input");
    vis.type = "checkbox"; vis.checked = it.visible; vis.title = t("Visible / included in job");
    vis.onclick = (e) => { e.stopPropagation(); patchItem(it.id, { visible: vis.checked }); };
    const name = document.createElement("span");
    name.className = "name"; name.textContent = it.name;
    const side = document.createElement("span");
    side.className = "side";
    const sideName = { top: t("top side"), bottom: t("bottom side") }[it.side] ?? it.side;
    side.textContent = `${sideName}${it.mirror ? ` · ${t("mirrored")}` : ""}${it.locked ? " · 🔒" : ""}`;
    li.append(vis, name, side);
    li.onclick = () => ws.select(it.id);
    ul.appendChild(li);
  }
}

const propsSpec = [
  { key: "name", label: "Name", type: "text" },
  { key: "side", label: "Copper side", type: "select", options: [["top", "Top"], ["bottom", "Bottom"]] },
  { key: "x", label: "X (mm)", step: 0.1 },
  { key: "y", label: "Y (mm)", step: 0.1 },
  { key: "rotation", label: "Rotation (°)", step: 1 },
  { key: "mirror", label: "Mirror", type: "checkbox" },
  { key: "locked", label: "Locked", type: "checkbox" },
];

function renderSelection(id) {
  renderItemList();
  renderScope();
  const it = state.doc.items.find((i) => i.id === id);
  $("#props").classList.toggle("hidden", !it);
  if (!it) return;
  const obj = { ...it };
  buildForm($("#props-form"), propsSpec, obj, ([key], value) => {
    const change = { [key]: value };
    // Bottom side copper is normally lasered with the board flipped: mirror follows side.
    if (key === "side") change.mirror = value === "bottom";
    patchItem(id, change);
  });
  const size = it.meta?.size ? `${it.meta.size[0].toFixed(2)} × ${it.meta.size[1].toFixed(2)} mm` : "";
  $("#props-meta").textContent =
    `${t("Size")}: ${size}\n${t("Drills")}: ${it.meta?.drill_count ?? 0}\n${t("Source")}: ${it.source}\n` +
    `${t("Files")}: ${JSON.stringify(it.meta?.files ?? {}, null, 1)}`;
}

function selectedItem() {
  return state.doc.items.find((i) => i.id === ws.selected);
}

// ----------------------------------------------------------------- import
$("#import-files").addEventListener("change", async (e) => {
  const files = [...e.target.files];
  e.target.value = "";
  if (!files.length) return;
  const fd = new FormData();
  for (const f of files) fd.append("files", f, f.name);
  toast(t("Importing {n} file(s)…", { n: files.length }));
  await guard(async () => {
    const s = await api.upload("/api/import/files", fd);
    newBoard();
    showPanelTab("items");
    toast(t("Imported {name}", { name: s.name }));
    await loadDocument({ fit: true });
    ws.select(s.id);
  });
});

$("#btn-import-path").onclick = async () => {
  const path = prompt(t("Folder or zip with Gerber files (path on this computer):"));
  if (!path) return;
  await guard(async () => {
    const s = await api.post("/api/import/path", { path: path.replace(/^"|"$/g, "") });
    newBoard();
    showPanelTab("items");
    toast(t("Imported {name}", { name: s.name }));
    await loadDocument({ fit: true });
    ws.select(s.id);
  });
};

$("#btn-new").onclick = async () => {
  if (!confirm(t("Remove all items from the workspace?"))) return;
  await guard(async () => { await api.post("/api/project/new"); newBoard(); });
};

$("#open-project").addEventListener("change", async (e) => {
  const f = e.target.files[0];
  e.target.value = "";
  if (!f) return;
  const fd = new FormData();
  fd.append("file", f, f.name);
  await guard(async () => {
    await api.upload("/api/project/upload", fd);
    newBoard();
    state.geometry.clear();
    await loadDocument({ fit: true });
  });
});

// ------------------------------------------------------------ item actions
$("#btn-center").onclick = () => { const it = selectedItem(); if (it) patchItem(it.id, { x: 0, y: 0 }); };
$("#btn-rot").onclick = () => rotateSelected(90);
$("#btn-mirror").onclick = () => { const it = selectedItem(); if (it) patchItem(it.id, { mirror: !it.mirror }); };
$("#btn-del").onclick = () => deleteSelected();
$("#btn-dup").onclick = () => duplicateSelected(
  Number($("#dup-dx").value), Number($("#dup-dy").value), Number($("#dup-n").value));

function rotateSelected(deg) {
  const it = selectedItem();
  if (it && !it.locked) patchItem(it.id, { rotation: (((it.rotation + deg) % 360) + 360) % 360 });
}
async function deleteSelected() {
  const it = selectedItem();
  if (!it || it.locked) return;
  await guard(() => api.del(`/api/items/${it.id}`));
}
async function duplicateSelected(dx, dy, count = 1) {
  const it = selectedItem();
  if (!it) return;
  if (!dx && !dy) dx = (it.local_bounds[2] - it.local_bounds[0]) + 2;  // side by side with 2 mm gap
  await guard(async () => {
    const created = await api.post(`/api/items/${it.id}/duplicate`, { dx, dy, count });
    await loadDocument();
    ws.select(created[created.length - 1].id);
  });
}
function nudge(dx, dy) {
  const it = selectedItem();
  if (!it || it.locked) return;
  const x = Math.round((it.x + dx) * 1000) / 1000, y = Math.round((it.y + dy) * 1000) / 1000;
  ws.updateItemLocal(it.id, { x, y });
  patchItem(it.id, { x, y });
}

// ------------------------------------------------------------- keyboard
window.addEventListener("keydown", (e) => {
  if (e.key === "Escape") { stopLaser(); return; }   // always works, even in inputs
  if (isTyping(e)) return;
  const step = e.shiftKey ? 1 : 0.1;
  switch (e.key) {
    case "ArrowLeft": nudge(-step, 0); break;
    case "ArrowRight": nudge(step, 0); break;
    case "ArrowUp": nudge(0, step); break;
    case "ArrowDown": nudge(0, -step); break;
    case "r": case "R": rotateSelected(e.shiftKey ? -90 : 90); break;
    case "m": case "M": $("#btn-mirror").click(); break;
    case "f": case "F": ws.fit(); break;
    case "Delete": deleteSelected(); break;
    case "d": case "D": if (e.ctrlKey) duplicateSelected(0, 0); else return; break;
    default: return;
  }
  e.preventDefault();
});
$("#btn-fit").onclick = () => ws.fit();

// --------------------------------------------------------------------- CAM
const wobbleSpec = [
  { key: "enabled", label: "Wobble", type: "checkbox",
    title: "The beam circles along the path: wider kerf, the material gets out of the groove. The path is moved by the wobble radius, the cut edge stays in place" },
  { key: "diameter", label: "Wobble Ø (mm)", step: 0.05, min: 0.01,
    title: "Kerf width = wobble Ø + spot" },
  { key: "step", label: "Step (mm)", step: 0.01, min: 0.005,
    title: "Path advance per circle: smaller is denser and slower" },
];
const zoneSpec = [
  { key: "passes", label: "Passes (%)", step: 5, min: 0, title: "Share of the clear passes" },
  { key: "power", label: "Power (%)", step: 5, min: 0, title: "Share of the clear power (at most 100 % in total)" },
];
function camSpec() {
  return [
  { key: "spot_size", label: "Spot size (mm)", step: 0.005, min: 0.005,
    title: "Effective beam diameter on copper" },
  { group: "laminate", label: "Laminate", fields: [
    { key: "thickness_um", label: "Copper thickness (µm)", step: 1, min: 1, max: 500,
      title: "Copper foil: 18 µm = 0.5 oz, 35 µm = 1 oz, 70 µm = 2 oz" },
    { key: "auto_passes", label: "Auto passes (clear + isolation)", type: "checkbox" },
    { key: "margin", label: "Extra depth (0.15 = +15%)", step: 0.05, min: 0, max: 2 },
  ] },
  { group: "clear", label: "Clear copper (hatch)", fields: [
    { key: "enabled", label: "Use in stage 2 (copper)", type: "checkbox",
      title: "Off: stage 2 makes only the isolation contours" },
    { key: "mode", label: "Mode", type: "select",
      options: [["band", "Band around copper"], ["full", "Whole board"]] },
    { key: "band_width", label: "Band width (mm)", step: 0.1, min: 0 },
    { key: "spacing", label: "Line pitch (mm)", step: 0.005, min: 0.005 },
    { key: "angle", label: "Angle (°)", step: 5 },
    { key: "cross_hatch", label: "Cross hatch", type: "checkbox" },
    { key: "angle_step", label: "Angle step / pass (°)", step: 1,
      title: "Rotate the hatch on every pass for even copper removal (e.g. 37°)" },
    { key: "removal_um", label: "Copper removed / pass (µm)", step: 0.1, min: 0.1,
      title: "From the calibration test; used for auto passes" },
    { group: "params", label: "Laser", fields: penSpec("clear") },
    { key: "clean_every", label: "Cleaning pass every N passes", step: 1, min: 0, integer: true,
      title: "0 = off. One pass over the whole area with its own settings (e.g. another frequency)" },
    { group: "clean_params", label: "Cleaning pass laser", fields: penSpec("clean") },
    { group: "zones", label: "Heat map (zones by width)", fields: [
      { key: "enabled", label: "Use the zones", type: "checkbox",
        title: "Large areas heat up more and lose more copper per pass: give each zone its own passes and power" },
      { key: "narrow_width", label: "Narrow below (mm)", step: 0.1, min: 0 },
      { key: "wide_width", label: "Wide from (mm)", step: 0.5, min: 0,
        title: "Areas that fit a circle of this diameter" },
      { group: "narrow", label: "Narrow gaps", fields: zoneSpec },
      { group: "medium", label: "Medium areas", fields: zoneSpec },
      { group: "wide", label: "Wide areas", fields: zoneSpec },
    ] },
  ] },
  { group: "isolation", label: "Isolation contours", fields: [
    { key: "enabled", label: "Use in stage 2 (copper)", type: "checkbox",
      title: "Off: stage 2 only clears the copper (hatch)" },
    { key: "contours", label: "Contours", step: 1, min: 0, integer: true },
    { key: "overlap", label: "Overlap (0-0.9)", step: 0.05, min: 0, max: 0.9 },
    { key: "removal_um", label: "Copper removed / pass (µm)", step: 0.1, min: 0.1 },
    { group: "params", label: "Laser", fields: penSpec("isolation") },
  ] },
  { group: "drills", label: "Drills", fields: [
    { key: "enabled", label: "In \"All stages\"", type: "checkbox",
      title: "Off: \"All stages\" skips the holes; the stage 1 button always runs them" },
    { key: "mode", label: "Mode", type: "select", options: [["mark", "Mark centres"], ["cut", "Cut holes"]] },
    { key: "mark_diameter", label: "Mark Ø (mm)", step: 0.05, min: 0 },
    { key: "min_diameter", label: "Skip below Ø (mm)", step: 0.05, min: 0 },
    { group: "params", label: "Laser", fields: penSpec("drills") },
    { group: "wobble", label: "Wobble (Cut holes mode)", fields: wobbleSpec },
  ] },
  { group: "outline", label: "Board outline cut", fields: [
    { key: "enabled", label: "In \"All stages\"", type: "checkbox",
      title: "Off: \"All stages\" skips the outline; the stage 3 button always cuts it" },
    { key: "offset", label: "Extra offset (mm)", step: 0.05 },
    { group: "params", label: "Laser", fields: penSpec("outline") },
    { group: "wobble", label: "Wobble", fields: wobbleSpec },
  ] },
  { group: "mask", label: "Solder mask off the pads (stage 4)", fields: [
    { key: "enabled", label: "In \"All stages\"", type: "checkbox",
      title: "Off: stage 4 runs only from its own button, after the mask is applied" },
    { key: "offset", label: "Grow openings (mm)", step: 0.01,
      title: "Negative values shrink the openings" },
    { key: "spacing", label: "Line pitch (mm)", step: 0.005, min: 0.005 },
    { key: "angle", label: "Angle (°)", step: 5 },
    { key: "cross_hatch", label: "Cross hatch", type: "checkbox" },
    { key: "contour", label: "Trace the opening edge", type: "checkbox" },
    { group: "params", label: "Laser", fields: penSpec("mask") },
  ] },
];
}

// ------------------------------------------------------------- pulse view
// Pen fields limited by the laser source, followed by a drawing of the pulses on the copper.
function penSpec(op) {
  return [...markParamsSpec(liveConfig().laser.source), { widget: (el, p) => drawPulses(el, p, op) }];
}

function liveConfig() {
  return state.formConfig || state.config;
}

// Distance between the hatch lines / contours of an operation (µm), null for single lines.
function linePitch(op) {
  const cam = liveConfig().cam;
  const spot = cam.spot_size * 1000;
  switch (op) {
    case "clear": case "clean": return cam.clear.spacing * 1000;
    case "mask": return cam.mask.spacing * 1000;
    case "isolation": return cam.isolation.contours > 1 ? spot * (1 - cam.isolation.overlap) : null;
    default: return null;
  }
}

function pulseNumbers(p, spotUm, pitchUm, source) {
  const spacing = p.speed / Math.max(p.frequency, 1e-6);               // µm between pulses
  const energy = (source.power * p.power / 100) / Math.max(p.frequency, 1e-6);   // W / kHz = mJ
  const r = spotUm / 2 * 1e-4;                                          // cm
  const out = {
    spacing, energy,
    overlap: 1 - spacing / spotUm,
    fluence: energy / 1000 / (Math.PI * r * r),                        // J/cm²
    lineOverlap: pitchUm ? 1 - pitchUm / spotUm : null,
    // Average power over the area swept by one pass: W / (mm/s · mm) = J/mm².
    areaEnergy: pitchUm ? (source.power * p.power / 100) / (p.speed * pitchUm / 1000) : null,
    peakKw: source.kind === "mopa" && p.pulse_width ? energy / 1000 / (p.pulse_width * 1e-9) / 1000 : null,
    freqOk: p.frequency >= source.freq_min - 1e-9 && p.frequency <= source.freq_max + 1e-9,
  };
  return out;
}

function drawPulses(el, p, op) {
  const src = liveConfig().laser.source;
  const spot = liveConfig().cam.spot_size * 1000;
  const pitch = linePitch(op);
  const n = pulseNumbers(p, spot, pitch, src);
  el.className = "widget pulses";
  // Drawing: a few spot diameters of 1..3 lines, every pulse a translucent circle (overlaps look darker).
  const rows = pitch ? 3 : 1;
  const len = Math.max(spot * 6, n.spacing * 5);
  const height = spot + (rows - 1) * (pitch || 0);
  const k = Math.min(300 / len, 70 / height);
  const w = len * k, h = height * k + 8, rad = spot / 2 * k;
  const perRow = Math.ceil(len / n.spacing) + 2;
  let shapes = "";
  for (let r = 0; r < rows; r++) {
    const y = 4 + rad + r * (pitch || 0) * k;
    shapes += `<line x1="0" y1="${y}" x2="${w}" y2="${y}" class="scan"/>`;
    if (perRow > 400) {           // pulses closer than the drawing can show: a continuous track
      shapes += `<rect x="0" y="${y - rad}" width="${w}" height="${2 * rad}" class="spot"/>`;
      continue;
    }
    for (let i = -1; i < perRow; i++) {
      shapes += `<circle cx="${(i * n.spacing * k).toFixed(2)}" cy="${y.toFixed(2)}" r="${rad.toFixed(2)}" class="spot"/>`;
    }
  }
  const pct = (v) => `${Math.round(v * 100)} %`;
  const um = (v) => v < 10 ? v.toFixed(1) : v.toFixed(0);
  const lines = [
    n.overlap >= 0
      ? t("Pulse spacing {s} µm · spot overlap {o}", { s: um(n.spacing), o: pct(n.overlap) })
      : t("Pulse spacing {s} µm · gaps of {g} µm between spots", { s: um(n.spacing), g: um(n.spacing - spot) }),
  ];
  if (pitch) {
    lines.push(n.lineOverlap >= 0
      ? t("Line pitch {p} µm · line overlap {o}", { p: um(pitch), o: pct(n.lineOverlap) })
      : t("Line pitch {p} µm · gaps of {g} µm between lines", { p: um(pitch), g: um(pitch - spot) }));
  }
  let energy = t("Pulse energy {e} mJ · fluence {f} J/cm²",
                 { e: n.energy.toFixed(n.energy < 0.1 ? 3 : 2), f: n.fluence.toFixed(0) });
  if (n.peakKw) energy += ` · ${t("peak {k} kW", { k: n.peakKw.toFixed(1) })}`;
  lines.push(energy);
  if (n.areaEnergy !== null) lines.push(t("Energy per pass {j} J/mm²", { j: n.areaEnergy.toFixed(2) }));
  const warn = n.freqOk ? "" : `<div class="warn">${t("Frequency outside the source range {a}–{b} kHz: marking is refused",
                                                      { a: src.freq_min, b: src.freq_max })}</div>`;
  el.innerHTML = `<svg viewBox="0 0 ${w.toFixed(1)} ${h.toFixed(1)}" width="${w.toFixed(0)}" height="${h.toFixed(0)}">` +
    `${shapes}</svg><div class="pulse-info">${lines.map((x) => `<div>${x}</div>`).join("")}` +
    `<div class="muted">${t("Spot Ø {d} µm (Profile → General), {w} W source", { d: um(spot), w: src.power })}</div></div>${warn}`;
}

// Form changes go to the server shortly after the last keystroke; patches of different
// groups made in that time are sent together.
let saveTimer, pendingPatch = null;
function saveConfigSoon(patch) {
  pendingPatch = { ...(pendingPatch || {}), ...patch };
  clearTimeout(saveTimer);
  saveTimer = setTimeout(() => guard(flushConfig), 300);
}
async function flushConfig() {
  clearTimeout(saveTimer);
  const patch = pendingPatch;
  pendingPatch = null;
  if (!patch) return;
  state.config = await api.put("/api/config", patch);
  if (patch.cam && state.activeStage) { restoreToolpaths(); showZones(); }
}

// --------------------------------------------------------------- profiles
// A profile is a named set of every CAM setting (one laminate, e.g. FR4-35um). The forms edit
// the settings in use; "Save" writes them into the active profile, "Save as" makes a new one.
const CUSTOM = "Custom";
const profileLabel = (name) => (name === CUSTOM ? t("Custom") : name);

function autoPasses(t, rate, margin) {
  return rate > 0 ? Math.max(1, Math.ceil((t * (1 + Math.max(margin, 0))) / rate - 1e-9)) : 1;
}

function activeProfile(cam = liveConfig().cam) {
  return cam.profiles.find((p) => p.name === cam.profile);
}

// Unsaved changes: the settings in use differ from the stored profile (same key order on both sides).
function profileModified(cam = liveConfig().cam) {
  const p = activeProfile(cam);
  if (!p) return true;
  const { profile, profiles, test_mark, ...settings } = cam;
  return JSON.stringify(settings) !== JSON.stringify(p.settings);
}

function renderProfiles() {
  const cam = liveConfig().cam;
  const dirty = profileModified(cam);
  const prof = activeProfile(cam);
  for (const sel of [$("#prof-select"), $("#laser-profile")]) {
    sel.innerHTML = "";
    for (const p of cam.profiles) {
      const o = document.createElement("option");
      o.value = p.name;
      o.textContent = `${profileLabel(p.name)}${p.calibrated ? " ✓" : ""}${p.name === cam.profile && dirty ? " *" : ""}`;
      sel.appendChild(o);
    }
    sel.value = cam.profile;
  }
  $("#profile-name").textContent = profileLabel(cam.profile);
  $("#profile-dirty").classList.toggle("hidden", !dirty);
  $("#prof-save").disabled = !dirty;
  $("#prof-revert").disabled = !dirty;
  $("#prof-rename").disabled = $("#prof-delete").disabled = cam.profile === CUSTOM;
  const status = $("#prof-status");
  status.className = `grow prof-status${dirty ? " warn" : prof?.calibrated ? " ok" : ""}`;
  status.textContent = dirty ? t("unsaved changes")
    : prof?.calibrated ? t("calibrated") + (prof.note ? ` ${prof.note}` : "") : t("not calibrated");
  status.title = dirty ? t("Save keeps them in the profile; switching the profile drops them") : "";
  $("#calib-profile-line").textContent = t("Active profile: {name} ({t} µm copper)",
                                           { name: profileLabel(cam.profile), t: cam.laminate.thickness_um });
  renderCamInfo();
}

function renderCamInfo() {
  const cam = liveConfig().cam;
  const lam = cam.laminate;
  const line = (name, op, extra) => {
    const p = op.params;
    const passes = lam.auto_passes ? autoPasses(lam.thickness_um, op.removal_um, lam.margin) : p.passes;
    const pulse = p.speed / Math.max(p.frequency, 1e-6);
    return `<div><b>${name}</b>: ${t("{n} passes", { n: passes })}${lam.auto_passes ? ` ${t("(auto)")}` : ""} · ` +
      `${p.power}% · ${p.frequency} kHz · ${p.speed} mm/s · ${t("pulse spacing")} ${pulse.toFixed(1)} µm${extra}</div>`;
  };
  $("#cam-info").innerHTML = line(t("Clear copper"), cam.clear,
    ` · ${t("line pitch")} ${(cam.clear.spacing * 1000).toFixed(0)} µm`) + line(t("Isolation"), cam.isolation, "");
}

async function profileAction(path, body, message) {
  await guard(async () => {
    await flushConfig();        // the server must have the last edits before it saves or switches
    state.config = await api.post(path, body);
    renderConfigForms();
    if (state.activeStage) { restoreToolpaths(); showZones(); }
    if (message) toast(message());
  });
}

function selectProfile(name) {
  const cam = liveConfig().cam;
  if (name === cam.profile) return;
  if (profileModified(cam) &&
      !confirm(t("The profile {name} has unsaved changes. Drop them?", { name: profileLabel(cam.profile) }))) {
    renderProfiles();           // put the select back
    return;
  }
  profileAction("/api/cam/profile/select", { name },
                () => t("Profile {name} loaded", { name: profileLabel(name) }));
}
$("#prof-select").onchange = (e) => selectProfile(e.target.value);
$("#laser-profile").onchange = (e) => selectProfile(e.target.value);

$("#prof-save").onclick = () => profileAction("/api/cam/profile/save", {},
  () => t("Saved into the profile {name}", { name: profileLabel(state.config.cam.profile) }));

$("#prof-save-as").onclick = () => {
  const cam = liveConfig().cam;
  const suggestion = cam.profile === CUSTOM ? `FR4-${cam.laminate.thickness_um}um` : `${cam.profile} 2`;
  const name = prompt(t("Name of the new profile:"), suggestion)?.trim();
  if (!name) return;
  if (name === CUSTOM || name === t("Custom")) { toast(t("Choose another name: Custom is the scratch profile"), true); return; }
  if (cam.profiles.some((p) => p.name === name) &&
      !confirm(t("A profile named {name} exists. Overwrite it?", { name }))) return;
  profileAction("/api/cam/profile/save", { name }, () => t("Saved as the profile {name}", { name }));
};

$("#prof-revert").onclick = () => {
  const cam = liveConfig().cam;
  if (!confirm(t("Drop the unsaved changes of {name}?", { name: profileLabel(cam.profile) }))) return;
  profileAction("/api/cam/profile/select", { name: cam.profile }, () => t("Changes dropped"));
};
// Reloading the active profile is how "drop the changes" works: the select endpoint allows it.

$("#prof-rename").onclick = () => {
  const cam = liveConfig().cam;
  const name = prompt(t("New name of the profile {name}:", { name: cam.profile }), cam.profile)?.trim();
  if (!name || name === cam.profile) return;
  profileAction("/api/cam/profile/rename", { name: cam.profile, new_name: name });
};

$("#prof-delete").onclick = () => {
  const cam = liveConfig().cam;
  if (!confirm(t("Delete the profile {name}? The Custom profile is loaded instead.", { name: cam.profile }))) return;
  profileAction("/api/cam/profile/delete", { name: cam.profile }, () => t("Profile deleted"));
};

// The panel at the left of the workspace (View → Profile panel, or the profile button).
function showProfilePanel(on) {
  $("#profile-panel").classList.toggle("hidden", !on);
  $("#show-profile").checked = on;
  $("#btn-profile").classList.toggle("active", on);
  localStorage.setItem("profile-panel", on ? "1" : "");
}
$("#show-profile").onchange = (e) => showProfilePanel(e.target.checked);
$("#btn-profile").onclick = () => { closeMenus(); showProfilePanel($("#profile-panel").classList.contains("hidden")); };
$("#prof-close").onclick = () => showProfilePanel(false);

// Every form that holds a laser pen: rebuilt when the source limits change.
function renderPenForms(c) {
  const camChanged = () => { renderProfiles(); renderStages(); saveConfigSoon({ cam: c.cam }); };
  // Profile panel: one tab per operation, "general" holds the beam and laminate settings.
  const all = camSpec();
  for (const pane of ["general", "clear", "isolation", "drills", "outline", "mask"]) {
    const spec = pane === "general" ? all.filter((f) => !f.group || f.group === "laminate")
                                    : all.filter((f) => f.group === pane);
    buildForm($(`#cam-form-${pane}`), spec, c.cam, camChanged);
  }
  buildForm($("#sq-params"), penSpec(null), c.cam.test_mark, () => saveConfigSoon({ cam: c.cam }));
  buildForm($("#camcal-pen"), penSpec(null), c.camera.cal_mark, () => saveConfigSoon({ camera: c.camera }));
}

function renderConfigForms() {
  const c = state.config;
  state.formConfig = c;     // the objects the forms edit (state.config is replaced by every save)
  renderPenForms(c);
  renderProfiles();
  renderStages();
  buildForm($("#calib-form"), calibSpecForm, calib.spec, () => { calib.picked = null; renderCalibGrid(); });
  const saveGroup = ([group]) => {
    if (group === "ui") {   // rebuild the page in the new language
      guard(async () => { await api.put("/api/config", { ui: c.ui }); location.reload(); });
    } else {
      saveConfigSoon({ [group]: c[group] });
      if (group === "laser") renderPenForms(c);    // source limits and type
      if (group === "server") setTimeout(() => guard(renderAuth), 600);   // logout button follows "Require login"
    }
  };
  buildForm($("#settings-ui-form"), settingsSpec.filter((g) => g.group === "ui"), c, saveGroup);
  buildForm($("#settings-laser-form"), settingsSpec.filter((g) => g.group === "laser"), c, saveGroup);
  buildForm($("#server-form"), serverSpec, c, saveGroup);
  buildForm($("#cam-options-form"), camOptionsSpec, c.camera, () => saveConfigSoon({ camera: c.camera }));
  $("#cam-opacity").value = c.camera.opacity ?? 0.6;
  renderResolutions();
  $("#board-opacity").value = c.ui.board_opacity ?? 1;
  ws.setBoardOpacity(c.ui.board_opacity ?? 1);
  buildForm($("#camcal-cross-form"), crossSpec, c.camera, () => saveConfigSoon({ camera: c.camera }));
  renderCamCalInfo();
  buildForm($("#camcal-form"), camCalSpec, c.camera, () => {
    saveConfigSoon({ camera: c.camera });
    ws.setCamera(camImg(), c.camera); placePipImage();
  });
}

async function refreshPreview() {
  if (state.activeStage) return showStagePreview();
  if (state.previewRevision === previewKey()) return;
  const key = previewKey();
  $("#cam-stats").textContent = t("Computing…");
  await guard(async () => {
    const p = await api.get("/api/cam/preview");
    state.preview = p;
    state.previewRevision = key;
    if ($("#show-toolpaths").checked) ws.setToolpaths(p);
    renderStats(p.stats, p.operations);
  });
}
function previewKey() { return `${state.doc.revision}|${JSON.stringify(state.config?.cam)}`; }

function renderStats(stats, ops) {
  $("#cam-stats").innerHTML = statsTable(stats, ops);
}
const zoneName = (z) => z === "cleaning" ? t("cleaning pass")
  : z.split("+").map((n) => ({ narrow: t("narrow"), medium: t("medium"), wide: t("wide") })[n] ?? n).join(" + ");
function statsTable(stats, ops) {
  // Pass-by-pass toolpaths (heat map, cleaning) are summed per operation and zones.
  const groups = new Map();
  stats.operations.forEach((o, i) => {
    const key = `${o.operation}|${o.zone ?? ""}`;
    const g = groups.get(key) ?? { ...o, mark_length_mm: 0, passes: 0, estimate_s: 0, stride: ops[i].stride };
    g.mark_length_mm += o.mark_length_mm * (o.passes || 1);
    g.passes += o.passes; g.estimate_s += o.estimate_s;
    groups.set(key, g);
  });
  const rows = [...groups.values()].map((o) =>
    `<tr><td>${opName(o.operation)}${o.zone ? ` <span class="hint">(${zoneName(o.zone)})</span>` : ""}</td><td>${o.polylines}` +
    `${o.stride > 1 ? ` ${t("(1/{n} shown)", { n: o.stride })}` : ""}</td>` +
    `<td>${(o.mark_length_mm / 1000).toFixed(2)} m</td><td>${o.passes}</td><td>${fmtTime(o.estimate_s)}</td></tr>`);
  return `<table><tr><th>${t("Operation")}</th><th>${t("Paths")}</th><th>${t("Length")}</th><th>${t("Passes")}</th>` +
    `<th>${t("Time")}</th></tr>${rows.join("")}<tr><th>${t("Total")}</th><th></th><th></th><th></th><th>${fmtTime(stats.estimate_s)}</th></tr></table>`;
}
function fmtTime(s) {
  if (s == null) return "";
  const m = Math.floor(s / 60), sec = Math.round(s % 60);
  return m ? `${m} min ${sec} s` : `${sec} s`;
}

$("#btn-preview").onclick = () => {
  $("#show-toolpaths").checked = true;
  state.previewRevision = null;
  refreshPreview();
};
$("#show-toolpaths").onchange = (e) => {
  if (e.target.checked) { state.previewRevision = null; refreshPreview(); } else if (!state.activeStage) ws.setToolpaths(null);
};
// Back to the normal toolpath view (after a stage preview or the run dialog).
function restoreToolpaths() {
  state.previewRevision = null;
  if (state.activeStage || $("#show-toolpaths").checked) refreshPreview(); else ws.setToolpaths(null);
}

// ------------------------------------------------------------------- laser
function renderLaser(l) {
  state.laser = l;
  const st = l.status?.state ?? l.state;
  const status = l.status ?? l;
  const badge = $("#laser-badge");
  badge.className = `badge ${st === "idle" && l.connected ? "connected" : st}`;
  $("#laser-dot").className = st === "idle" && l.connected ? "connected" : st;
  badge.textContent = `${t("laser")}: ${stateName(st)}${l.connected ? "" : st === "idle" ? ` ${t("(offline)")}` : ""}`;
  if (l.driver) $("#laser-driver").textContent = l.driver;
  if (l.connected !== undefined) $("#laser-conn").textContent = l.connected ? t("connected") : t("disconnected");
  $("#laser-state").textContent = stateName(st);
  $("#laser-msg").textContent = statusMessage(status.message);
  $("#laser-progress").style.width = `${(status.progress || 0) * 100}%`;
  $("#laser-error").textContent = status.error || "";
  $("#laser-time").textContent = status.elapsed != null ? t("Elapsed {time}", { time: fmtTime(status.elapsed) }) : "";
  ws.setHead(status.head);
  // Framing (red pointer) is replaced by the next command, so it does not lock the buttons.
  const busy = st === "running" || st === "connecting";
  for (const b of document.querySelectorAll(".laser-action")) b.disabled = busy;
  if (st === "idle" && status.message === "finished" && STAGES.some((x) => x.id === status.job)) {
    if (!state.stagesDone.has(status.job)) { state.stagesDone.add(status.job); renderStages(); }
  }
}

async function refreshLaser() { await guard(async () => renderLaser(await api.get("/api/laser"))); }

function stopLaser() {
  api.post("/api/laser/stop")
    .then(() => toast(t("STOP sent")))
    .catch((e) => toast(`${t("STOP failed")}: ${e.message || e}`, true));
}
$("#btn-stop").onclick = stopLaser;
$("#btn-stop2").onclick = stopLaser;
$("#btn-connect").onclick = () => guard(() => api.post("/api/laser/connect"));
$("#btn-disconnect").onclick = () => guard(async () => { await api.post("/api/laser/disconnect"); refreshLaser(); });
$("#btn-frame-bbox").onclick = () => guard(() => api.post("/api/laser/frame", { mode: "bbox", item_ids: scopeIds() }));
$("#btn-frame-outline").onclick = () => guard(() => api.post("/api/laser/frame", { mode: "outline", item_ids: scopeIds() }));
$("#btn-run").onclick = () => confirmRun(null);

// ------------------------------------------------------------ work stages
// Holes first (high power, the copper still covers the board), then the copper, the outline cut last.
const STAGES = [
  { id: "drills", label: "Holes" },
  { id: "copper", label: "Copper (traces)" },
  { id: "outline", label: "Cut the board out" },
  { id: "mask", label: "Solder mask off the pads" },
];
const stageName = (id) => t(STAGES.find((x) => x.id === id)?.label ?? id);

function newBoard() {
  state.stagesDone.clear();
  renderStages();
}

function pen(p, passes = p.passes) {
  return `${t("{n} passes", { n: passes })} · ${p.power}% · ${p.frequency} kHz · ${p.speed} mm/s`;
}

function stageInfo(id) {
  const cam = state.config.cam;
  const lam = cam.laminate;
  const passes = (op) => lam.auto_passes ? autoPasses(lam.thickness_um, op.removal_um, lam.margin) : op.params.passes;
  if (id === "drills") {
    const mode = cam.drills.mode === "cut" ? t("Cut holes") : t("Mark centres");
    const wob = cam.drills.mode === "cut" && cam.drills.wobble.enabled ? ` · ${wobbleInfo(cam.drills.wobble)}` : "";
    return `${mode} · ${pen(cam.drills.params)}${wob}`;
  }
  if (id === "copper") {
    const parts = [];
    if (cam.clear.enabled) parts.push(`${t("Clear copper")} ${t("{n} passes", { n: passes(cam.clear) })}`);
    if (cam.isolation.enabled) parts.push(`${t("Isolation")} ${t("{n} passes", { n: passes(cam.isolation) })}`);
    if (cam.clear.enabled && cam.clear.zones.enabled) parts.push(t("heat map"));
    if (cam.clear.enabled && cam.clear.clean_every > 0) parts.push(t("cleaning every {n}", { n: cam.clear.clean_every }));
    return parts.length ? parts.join(" + ") : t("Copper removal and isolation are both off in the profile");
  }
  if (id === "mask") return `${t("After the mask is applied")} · ${pen(cam.mask.params)}`;
  return pen(cam.outline.params) + (cam.outline.wobble.enabled ? ` · ${wobbleInfo(cam.outline.wobble)}` : "");
}

function wobbleInfo(w) {
  return t("wobble Ø{d} mm", { d: w.diameter });
}

function renderStages() {
  if (!state.config) return;
  const ol = $("#stages");
  ol.innerHTML = "";
  // Stage 0: the boards as imported, nothing faded, to check the placement with the camera.
  const view = document.createElement("li");
  view.className = "preview";
  view.classList.toggle("active", !state.activeStage);
  view.title = t("The boards alone, without toolpaths or the heat map: check the placement with the camera");
  view.onclick = () => showStage(null);
  view.append(
    Object.assign(document.createElement("span"), { className: "num", textContent: "0" }),
    Object.assign(document.createElement("span"), { className: "name", textContent: t("Preview") }),
    Object.assign(document.createElement("span"), { className: "info", textContent: t("Board as imported · camera check") }));
  ol.appendChild(view);
  STAGES.forEach((st, i) => {
    const li = document.createElement("li");
    li.classList.toggle("done", state.stagesDone.has(st.id));
    li.classList.toggle("active", state.activeStage === st.id);
    li.title = t("Click to show only this stage on the workspace");
    li.onclick = () => showStage(st.id);
    const num = Object.assign(document.createElement("span"),
      { className: "num", textContent: state.stagesDone.has(st.id) ? "✓" : i + 1 });
    const name = Object.assign(document.createElement("span"), { className: "name", textContent: t(st.label) });
    const info = Object.assign(document.createElement("span"), { className: "info", textContent: stageInfo(st.id) });
    const b = Object.assign(document.createElement("button"),
      { className: `laser-action${i === nextStage() ? " primary" : ""}` });
    b.innerHTML = icon(st.id === "outline" ? "scissors" : "flame");
    b.append(st.id === "outline" ? t("Cut…") : t("Burn…"));
    b.disabled = state.laser.state === "running" || state.laser.state === "connecting";
    b.onclick = (e) => { e.stopPropagation(); confirmRun(st.id); };
    li.append(num, name, b, info);
    ol.appendChild(li);
  });
  $("#two-layer-hint").classList.toggle("hidden", !twoLayers());
}
// Show one stage on the workspace: its layer highlighted and only its toolpaths.
function showStage(stage) {
  state.activeStage = stage;
  ws.setStage(stage);
  renderStages();
  restoreToolpaths();
  showZones();
}
// Heat map of the copper stage, with the area of every zone.
let zonesSeq = 0;
async function showZones() {
  const seq = ++zonesSeq;
  const legend = $("#zone-legend");
  if (state.activeStage !== "copper") { ws.setZones(null); legend.classList.add("hidden"); return; }
  await guard(async () => {
    const ids = scopeIds();
    const list = await api.get(`/api/cam/zones${ids ? `?items=${ids.join(",")}` : ""}`);
    if (seq !== zonesSeq || state.activeStage !== "copper") return;
    ws.setZones(list);
    const sum = (n) => list.reduce((a, x) => a + (x.area_mm2[n] ?? 0), 0);
    const z = state.config.cam.clear.zones;
    legend.innerHTML = ["narrow", "medium", "wide"].map((n) =>
      `<span><i class="chip ${n}"></i>${zoneName(n)} ${Math.round(sum(n))} mm²` +
      (z.enabled ? ` · ${z[n].passes}% / ${z[n].power}%` : "") + "</span>").join("") +
      (z.enabled ? "" : `<span>${t("(zones off: Profile → Copper removal → Use the zones)")}</span>`);
    legend.classList.remove("hidden");
  });
}
let stagePreviewSeq = 0;
async function showStagePreview() {
  const stage = state.activeStage;
  const seq = ++stagePreviewSeq;
  await guard(async () => {
    let p;
    try { p = await stagePreview(stage); } catch (e) { ws.setToolpaths(null); throw e; }
    if (seq === stagePreviewSeq && state.activeStage === stage) ws.setToolpaths(p);
  });
}
function stagePreview(stage) {
  const ids = scopeIds();
  const query = new URLSearchParams();
  if (stage) query.set("stage", stage);
  if (ids) query.set("items", ids.join(","));
  return api.get(`/api/cam/preview?${query}`);
}

function nextStage() {
  const i = STAGES.findIndex((x) => !state.stagesDone.has(x.id));
  return i < 0 ? -1 : i;
}

// Items the laser works on: every visible item, or the selected one.
function scopeItems() {
  if ($("#laser-scope").value === "selected") {
    const it = selectedItem();
    if (!it) throw new Error(t("Select an item first"));
    return [it];
  }
  return state.doc.items.filter((i) => i.visible);
}
function scopeIds() {
  return $("#laser-scope").value === "selected" ? scopeItems().map((i) => i.id) : null;
}
function renderScope() {
  const it = selectedItem();
  const opt = $("#laser-scope option[value=selected]");
  opt.textContent = it ? `${t("Selected item")}: ${it.name}` : t("Selected item");
  renderStages();
  if (state.activeStage && $("#laser-scope").value === "selected") { restoreToolpaths(); showZones(); }
}
$("#laser-scope").onchange = () => { renderStages(); if (state.activeStage) { restoreToolpaths(); showZones(); } };

function twoLayers() {
  let items;
  try { items = scopeItems(); } catch { items = []; }
  return items.some((i) => i.roles?.includes("top_copper") && i.roles?.includes("bottom_copper"));
}

async function confirmRun(stage) {
  await guard(async () => {
    const ids = scopeIds();
    if (stage === "mask" && !scopeItems().some((i) => i.roles?.some((r) => r.endsWith("_mask")))) {
      throw new Error(t("No solder mask layer in the imported Gerber files"));
    }
    if (stage) showStage(stage);
    toast(t("Computing…"));
    const p = await stagePreview(stage);
    if (!p.stats.operations.length) throw new Error(t("Nothing to mark"));
    // Show on the workspace what this stage will mark.
    ws.setToolpaths(p);
    const scope = ids ? selectedItem().name : t("all visible items ({n})", { n: scopeItems().length });
    const idx = STAGES.findIndex((x) => x.id === stage);
    $("#dlg-run-title").textContent = stage
      ? t("Stage {n}: {name}", { n: idx + 1, name: stageName(stage) }) : t("All stages");
    let warn = "";
    const undone = STAGES.slice(0, Math.max(idx, 0)).filter((x) => !state.stagesDone.has(x.id));
    if (stage && undone.length) {
      warn += `<p class="warn">${t("Not done yet in this session: {stages}.", { stages: undone.map((x) => stageName(x.id)).join(", ") })}</p>`;
    }
    if ((stage === "outline" || (!stage && state.config.cam.outline.enabled)) && twoLayers()) {
      warn += `<p class="warn">${t("Two copper layers: cut the outline only after both sides are done (the board stays in the flip jig).")}</p>`;
    }
    $("#dlg-run-body").innerHTML = statsTable(p.stats, p.operations) +
      `<p>${t("Items")}: <b>${scope}</b><br>${t("Driver")}: <b>${state.config.laser.driver}</b>, ` +
      `${t("field {size} mm", { size: state.config.laser.field_size })}</p>` + warn;
    const dlg = $("#dlg-run");
    dlg.returnValue = "";
    dlg.showModal();
    dlg.addEventListener("close", async () => {
      restoreToolpaths();
      if (dlg.returnValue === "ok") {
        await guard(() => api.post("/api/laser/run", { confirm: true, stage, item_ids: ids }));
      }
    }, { once: true });
  });
}

// --------------------------------------------------------- scale calibration
function renderScaleInfo() {
  const l = state.config.laser;
  $("#scale-info").textContent =
    t("Current scale X {sx}, Y {sy} · offset {ox}, {oy} mm · rotation {rot}°.",
      { sx: l.scale_x.toFixed(4), sy: l.scale_y.toFixed(4), ox: l.offset_x, oy: l.offset_y, rot: l.rotation }) + " " +
    t("Measure along the workspace X / Y axes. Verify with a real mark: the red pointer can differ slightly from the marking beam.");
}
$("#btn-sq-frame").onclick = () => guard(() =>
  api.post("/api/laser/test-square", { size: Number($("#sq-size").value), mark: false }));
$("#btn-sq-mark").onclick = () => {
  const size = Number($("#sq-size").value);
  const p = state.config.cam.test_mark;
  if (!confirm(t("Mark a {size} mm square ({speed} mm/s, {power}%, {freq} kHz, passes: {passes})?",
                 { size, speed: p.speed, power: p.power, freq: p.frequency, passes: p.passes }) + "\n" +
               t("The laser will fire. Use a scrap piece and safety glasses."))) return;
  guard(() => api.post("/api/laser/test-square", { size, mark: true, confirm: true }));
};
// ------------------------------------------------------------ lens wizard
// Letters on the drawing = the distances to measure (node pairs as in protpcb/laser/lens.py).
const LENS_MEASURES = [
  { key: "top", letter: "A", label: "Top side" }, { key: "bottom", letter: "B", label: "Bottom side" },
  { key: "left", letter: "C", label: "Left side" }, { key: "right", letter: "D", label: "Right side" },
  { key: "diag1", letter: "E", label: "Diagonal top left – bottom right" },
  { key: "diag2", letter: "F", label: "Diagonal top right – bottom left" },
  { key: "mid_h", letter: "G", label: "Middle line, horizontal" }, { key: "mid_v", letter: "H", label: "Middle line, vertical" },
];
const lensState = { fit: null };
const lensSize = () => Number($("#lens-size").value) || 100;

function lensNominal(name, size) {
  return name.startsWith("diag") ? size * Math.SQRT2 : size;
}

function renderLensWizard() {
  const size = lensSize();
  // Drawing: square 100 units, letters next to what they name.
  const h = 50, lbl = (x, y, txt, cls = "") => `<text x="${x}" y="${y}" class="${cls}">${txt}</text>`;
  $("#lens-drawing").innerHTML =
    `<rect x="${-h}" y="${-h}" width="${2 * h}" height="${2 * h}" class="pat"/>` +
    `<path d="M${-h} 0H${h}M0 ${-h}V${h}" class="pat"/>` +
    `<path d="M${-h} ${-h}L${h} ${h}M${h} ${-h}L${-h} ${h}" class="diag"/>` +
    `<path d="M0 -53V-64M-3 -60 0 -64 3 -60M53 0H64M60 -3 64 0 60 3" class="arrow"/>` +
    lbl(-26, -54, "A") + lbl(-26, 62, "B") + lbl(-62, -24, "C") + lbl(55, -24, "D") +
    lbl(-30, -30, "E", "d") + lbl(24, -30, "F", "d") + lbl(-30, -4, "G", "m") + lbl(4, 30, "H", "m") +
    lbl(6, -62, "+Y", "ax") + lbl(56, 12, "+X", "ax");
  const box = $("#lens-inputs");
  const old = Object.fromEntries([...box.querySelectorAll("input")].map((i) => [i.dataset.key, i.value]));
  box.innerHTML = "";
  for (const { key, letter, label: text } of LENS_MEASURES) {
    const label = document.createElement("label");
    const span = document.createElement("span");
    span.innerHTML = `<b class="letter">${letter}</b> ${t(text)}`;
    const input = Object.assign(document.createElement("input"),
      { type: "number", step: "0.01", placeholder: lensNominal(key, size).toFixed(2), value: old[key] ?? "" });
    input.dataset.key = key;
    input.oninput = () => { lensState.fit = null; $("#btn-lens-apply").disabled = true; };
    label.append(span, input);
    box.appendChild(label);
  }
}
$("#lens-size").onchange = () => { lensState.fit = null; $("#btn-lens-apply").disabled = true; renderLensWizard(); };

function lensMeasurements() {
  const out = {};
  for (const i of $("#lens-inputs").querySelectorAll("input")) {
    const v = String(i.value).replace(",", ".").trim();
    if (v) out[i.dataset.key] = Number(v);
  }
  return out;
}

$("#btn-lens-frame").onclick = () => guard(() => api.post("/api/laser/lens-test", { size: lensSize(), mark: false }));
$("#btn-lens-mark").onclick = () => {
  const size = lensSize();
  const p = state.config.cam.test_mark;
  if (!confirm(t("Mark the {size} mm lens pattern ({speed} mm/s, {power}%, {freq} kHz, passes: {passes})?",
                 { size, speed: p.speed, power: p.power, freq: p.frequency, passes: p.passes }) + "\n" +
               t("The laser will fire. Use a scrap piece and safety glasses."))) return;
  guard(async () => {
    await api.post("/api/laser/lens-test", { size, mark: true, confirm: true });
    for (const i of $("#lens-inputs").querySelectorAll("input")) i.value = "";
    $("#lens-result").innerHTML = "";
    toast(t("Marking the pattern. Then measure the distances A–H."));
  });
};

function renderLensResult(r) {
  const e = r.errors;
  const mm = (v) => `${v >= 0 ? "+" : ""}${v.toFixed(2)} mm`;
  const items = [
    [t("Scale X / Y"), `${e.scale_x_pct >= 0 ? "+" : ""}${e.scale_x_pct.toFixed(2)} % / ${e.scale_y_pct >= 0 ? "+" : ""}${e.scale_y_pct.toFixed(2)} %`],
    [t("Top longer than bottom (trapezoid)"), mm(e.top_minus_bottom)],
    [t("Right longer than left (trapezoid)"), mm(e.right_minus_left)],
    [t("Diagonal E longer than F (slanted sides)"), mm(e.diag1_minus_diag2)],
    [t("Bow of the sides X / Y (bulge)"), `${mm(e.bow_x)} / ${mm(e.bow_y)}`],
  ];
  const names = { scale_x: "Scale X", scale_y: "Scale Y", bulge_1: "Bulge galvo 1", bulge_2: "Bulge galvo 2",
                  skew_1: "Skew galvo 1", skew_2: "Skew galvo 2", trapezoid_1: "Trapezoid galvo 1", trapezoid_2: "Trapezoid galvo 2" };
  const rows = Object.keys(names).map((k) =>
    `<tr><td>${t(names[k])}</td><td>${r.old_params[k].toFixed(5)}</td><td>→</td><td><b>${r.params[k].toFixed(5)}</b></td></tr>`);
  const quality = r.rms_before < 0.05
    ? `<p class="ok-text">${t("The pattern is already accurate (error {e} mm): no correction needed.", { e: r.rms_before.toFixed(3) })}</p>`
    : "";
  $("#lens-result").innerHTML =
    `<table class="lens-table">${items.map(([a, b]) => `<tr><td>${a}</td><td colspan="3">${b}</td></tr>`).join("")}</table>` +
    `<p class="hint">${t("Average error {e} mm; the model explains the measurements to {f} mm.",
                         { e: r.rms_before.toFixed(3), f: r.rms_fit.toFixed(3) })}` +
    (r.rms_fit > 0.1 ? ` <span class="warn">${t("Check the measurements: they do not fit together well.")}</span>` : "") +
    (r.marked_here ? "" : ` <span class="warn">${t("The pattern was not marked in this session: the current laser settings are assumed.")}</span>`) +
    `</p>${quality}<table class="lens-table">${rows.join("")}</table>` +
    (r.applied ? `<p class="ok-text">${t("Correction applied and switched on. Mark the pattern again to check.")}</p>` : "");
}

$("#btn-lens-solve").onclick = () => guard(async () => {
  const r = await api.post("/api/laser/lens-solve", { size: lensSize(), measurements: lensMeasurements() });
  lensState.fit = r;
  renderLensResult(r);
  $("#btn-lens-apply").disabled = r.rms_before < 0.05;
});
$("#btn-lens-apply").onclick = () => guard(async () => {
  const r = await api.post("/api/laser/lens-solve", { size: lensSize(), measurements: lensMeasurements(), apply: true });
  state.config = await api.get("/api/config");
  renderConfigForms();
  renderScaleInfo();
  renderLensResult(r);
  $("#btn-lens-apply").disabled = true;
  toast(t("Lens correction saved"));
});

const gridSpec = () => ({ size: Number($("#grid-size").value), divisions: Math.round(Number($("#grid-div").value)) });
$("#btn-grid-frame").onclick = () => guard(() => api.post("/api/laser/test-grid", { ...gridSpec(), mark: false }));
$("#btn-grid-mark").onclick = () => {
  const g = gridSpec();
  const p = state.config.cam.test_mark;
  const l = state.config.laser;
  if (!confirm(t("Mark a {size} mm grid of {n}×{n} cells ({speed} mm/s, {power}%, {freq} kHz, passes: {passes})?",
                 { size: g.size, n: g.divisions, speed: p.speed, power: p.power, freq: p.frequency, passes: p.passes }) +
               "\n" + (l.distortion ? t("Lens distortion correction: ON") : t("Lens distortion correction: OFF")) + "\n" +
               t("The laser will fire. Use a scrap piece and safety glasses."))) return;
  guard(async () => {
    const r = await api.post("/api/laser/test-grid", { ...g, mark: true, confirm: true });
    $("#grid-info").textContent = t("Estimated marking time {time}.", { time: fmtTime(r.stats.estimate_s) });
  });
};
$("#btn-sq-apply").onclick = () => guard(async () => {
  const mx = Number(String($("#sq-mx").value).replace(",", "."));
  const myRaw = $("#sq-my").value;
  if (!mx) throw new Error(t("Enter the measured X size"));
  const r = await api.post("/api/laser/scale", {
    size: Number($("#sq-size").value), measured_x: mx, measured_y: myRaw ? Number(myRaw) : null });
  state.config = await api.get("/api/config");
  renderConfigForms();
  renderScaleInfo();
  $("#sq-mx").value = ""; $("#sq-my").value = "";
  toast(t("Scale saved: X {sx}, Y {sy}. Frame the square again to verify.",
    { sx: r.scale_x.toFixed(4), sy: r.scale_y.toFixed(4) }));
});

// ------------------------------------------------------------------ camera
// The camera picture sits in a box that clips it to the laser field once the camera is calibrated.
function camImg() {
  let img = $("#cam-img");
  if (!img) {
    const clip = document.createElement("div");
    clip.id = "cam-clip";
    img = document.createElement("img");
    img.id = "cam-img";
    clip.appendChild(img);
    $("#workspace-wrap").prepend(clip);
  }
  return img;
}

const camCalSpec = [
  { key: "view_x0", label: "Left X", step: 0.5 },
  { key: "view_x1", label: "Right X", step: 0.5 },
  { key: "view_y0", label: "Bottom Y", step: 0.5 },
  { key: "view_y1", label: "Top Y", step: 0.5 },
  { key: "rotation", label: "Rotation (°)", step: 0.5 },
  { key: "mirror_x", label: "Mirror X", type: "checkbox" },
  { key: "mirror_y", label: "Mirror Y", type: "checkbox" },
];

const camOptionsSpec = [
  { key: "auto_open", label: "Open camera on start", type: "checkbox" },
];

function showCamera(on) {
  const img = camImg();
  $("#show-camera").checked = on;
  if (on) {
    img.src = `/api/camera/stream?t=${Date.now()}`;
    img.style.display = "block";
    img.parentElement.style.display = "block";
    img.style.opacity = state.config.camera.opacity ?? 0.6;
    ws.setCamera(img, state.config.camera);
  } else {
    img.removeAttribute("src");
    img.style.display = "none";
    img.parentElement.style.display = "none";
  }
  showPip();
}

// Small window with the whole camera picture (View menu); click = full screen.
function showPip() {
  const want = $("#show-cam-pip").checked && $("#show-camera").checked;
  const box = $("#cam-pip"), img = $("#cam-pip-img");
  box.classList.toggle("hidden", !want);
  if (want && !img.getAttribute("src")) img.src = `/api/camera/stream?t=${Date.now()}`;
  if (want) placePipImage();
  if (!want) {
    img.removeAttribute("src");
    if (document.fullscreenElement === box) document.exitFullscreen();
  }
}
// The preview follows the camera rotation and mirror from the settings, like the workspace overlay.
function placePipImage() {
  const c = state.config ? liveConfig().camera : null;
  const view = $("#cam-pip .pip-view"), img = $("#cam-pip-img");
  if (!c || !view.clientWidth) return;
  const rot = (((c.rotation || 0) % 360) + 360) % 360;
  const quarter = Math.round(rot / 90) % 2 === 1;
  // The window takes the shape of the turned picture (portrait after 90°).
  const nw = img.naturalWidth || c.width || 16, nh = img.naturalHeight || c.height || 9;
  view.style.aspectRatio = document.fullscreenElement ? "" : (quarter ? `${nh} / ${nw}` : `${nw} / ${nh}`);
  // Turned by about 90° / 270°: the picture box gets the view's height as width and vice versa.
  const w = quarter ? view.clientHeight : view.clientWidth;
  const h = quarter ? view.clientWidth : view.clientHeight;
  img.style.width = `${w}px`; img.style.height = `${h}px`;
  img.style.transform = `translate(-50%, -50%) rotate(${-rot}deg) scale(${c.mirror_x ? -1 : 1}, ${c.mirror_y ? -1 : 1})`;
}
new ResizeObserver(placePipImage).observe($("#cam-pip .pip-view"));
$("#cam-pip-img").addEventListener("load", placePipImage);
document.addEventListener("fullscreenchange", placePipImage);

function togglePipFullscreen() {
  const box = $("#cam-pip");
  if (document.fullscreenElement) document.exitFullscreen();
  else box.requestFullscreen?.();
}
$("#show-cam-pip").checked = localStorage.getItem("cam-pip") === "1";
$("#show-cam-pip").onchange = (e) => {
  localStorage.setItem("cam-pip", e.target.checked ? "1" : "0");
  if (e.target.checked && !$("#show-camera").checked) toast(t("Turn the camera on to see the preview"));
  showPip();
};
$("#cam-pip-img").onclick = togglePipFullscreen;
$("#pip-full").onclick = togglePipFullscreen;
$("#pip-close").onclick = () => { $("#show-cam-pip").checked = false; $("#show-cam-pip").onchange({ target: $("#show-cam-pip") }); };
document.addEventListener("fullscreenchange", () =>
  $("#pip-full").innerHTML = icon(document.fullscreenElement ? "minimize" : "maximize"));

// ------------------------------------------------------------------ login
async function logout() {
  await api.post("/api/logout");
  location.href = "/login";
}
$("#btn-logout").onclick = () => guard(logout);
$("#btn-auth-logout").onclick = () => guard(logout);
async function renderAuth() {
  const a = await api.get("/api/auth");
  $("#auth-user").value = a.username;
  $("#btn-logout").classList.toggle("hidden", !a.required);
  $("#auth-info").textContent = a.default_password ? t("The default password pcb is still set: change it") : "";
  $("#auth-info").classList.toggle("warn", a.default_password);
}
$("#btn-auth-save").onclick = () => guard(async () => {
  const pw = $("#auth-new").value;
  if (!pw) throw new Error(t("Enter the new password"));
  if (pw !== $("#auth-repeat").value) throw new Error(t("The new passwords differ"));
  await api.put("/api/auth", { current_password: $("#auth-current").value, username: $("#auth-user").value, password: pw });
  for (const id of ["#auth-current", "#auth-new", "#auth-repeat"]) $(id).value = "";
  await renderAuth();
  toast(t("Login changed"));
});

async function openCamera(index = null) {
  toast(t("Opening camera…"));
  await api.post("/api/camera/open", { index });
  showCamera(true);
  showActualSize();
}

// ------------------------------------------------------- camera resolution
let resolutions = [];
function renderResolutions() {
  const c = state.config.camera;
  const sel = $("#cam-res");
  const list = [...resolutions];
  if (!list.some((r) => r.width === c.width && r.height === c.height)) list.push({ width: c.width, height: c.height });
  list.sort((a, b) => a.width * a.height - b.width * b.height);
  sel.innerHTML = "";
  for (const r of list) {
    const o = document.createElement("option");
    o.value = `${r.width}x${r.height}`;
    o.textContent = `${r.width} × ${r.height}`;
    sel.appendChild(o);
  }
  sel.value = `${c.width}x${c.height}`;
}
// What the camera really delivers (it falls back to the nearest size it supports).
async function showActualSize() {
  for (let i = 0; i < 15; i++) {
    const info = await api.get("/api/camera");
    if (!info.running) { $("#cam-actual").textContent = ""; return; }
    if (info.width) {
      const c = state.config.camera;
      const same = info.width === c.width && info.height === c.height;
      $("#cam-actual").textContent = t("The camera delivers {w} × {h}", { w: info.width, h: info.height }) +
        (same ? "" : ` (${t("not the chosen size: it does not support it")})`);
      return;
    }
    await new Promise((res) => setTimeout(res, 300));
  }
}
$("#cam-res").onchange = (e) => guard(async () => {
  const [width, height] = e.target.value.split("x").map(Number);
  const c = state.config.camera;
  // Another aspect ratio can crop the sensor differently: the calibration may no longer fit.
  if (c.homography && Math.abs(width / height - c.width / c.height) > 0.01 &&
      !confirm(t("Another aspect ratio can change what the camera sees. Calibrate the camera again afterwards. Continue?"))) {
    renderResolutions();
    return;
  }
  state.config = await api.put("/api/config", { camera: { ...c, width, height } });
  if ((await api.get("/api/camera")).running) await openCamera(state.config.camera.index);
  else toast(t("Resolution {w} × {h} saved", { w: width, h: height }));
});
$("#btn-cam-res-probe").onclick = () => guard(async () => {
  toast(t("Checking the camera…"));
  resolutions = await api.get(`/api/camera/resolutions?probe=true&index=${state.config.camera.index}`);
  renderResolutions();
  toast(t("The camera accepts {n} sizes", { n: resolutions.length }));
  showActualSize();
});

// Top bar switch: in work mode the camera opens and closes with the overlay.
$("#show-camera").onchange = (e) => guard(async () => {
  if (!e.target.checked) { showCamera(false); await api.post("/api/camera/close"); return; }
  e.target.checked = false;             // stays off until the camera really runs
  const info = await api.get("/api/camera");
  if (info.running) showCamera(true); else await openCamera();
});
$("#board-opacity").oninput = (e) => {
  const v = Number(e.target.value);
  if (state.activeStage) showStage(null);   // the slider works in the preview (stage 0) only
  ws.setBoardOpacity(v);
  state.config.ui.board_opacity = v;
  saveConfigSoon({ ui: state.config.ui });
};
$("#cam-opacity").oninput = (e) => {
  const v = Number(e.target.value);
  camImg().style.opacity = v;
  state.config.camera.opacity = v;
  saveConfigSoon({ camera: state.config.camera });
};

async function listCameras() {
  toast(t("Searching cameras…"));
  const devs = await api.get("/api/camera/devices");
  const sel = $("#cam-devices");
  sel.innerHTML = devs.length ? "" : `<option value="">${t("no cameras found")}</option>`;
  for (const d of devs) {
    const o = document.createElement("option");
    o.value = d.index; o.textContent = `${t("Camera")} ${d.index} (${d.width}×${d.height})`;
    sel.appendChild(o);
  }
  if (devs.some((d) => d.index === state.config.camera.index)) sel.value = state.config.camera.index;
}
function showSavedCamera() {
  // Without scanning (slow) show the remembered camera in the list.
  const sel = $("#cam-devices");
  const i = state.config.camera.index;
  sel.innerHTML = `<option value="${i}">${t("Camera")} ${i}</option>`;
  sel.value = i;
}
$("#btn-cam-refresh").onclick = () => guard(listCameras);
// Choosing a camera saves it at once (and switches a running camera).
$("#cam-devices").onchange = (e) => guard(async () => {
  if (e.target.value === "") return;
  const index = Number(e.target.value);
  state.config = await api.put("/api/config", { camera: { ...state.config.camera, index } });
  toast(t("Camera {n} saved", { n: index }));
  if ($("#show-camera").checked) await openCamera(index);
});
$("#btn-cam-open").onclick = () => guard(() => openCamera(Number($("#cam-devices").value || state.config.camera.index)));
$("#btn-cam-close").onclick = () => guard(async () => {
  await api.post("/api/camera/close");
  showCamera(false);
});

// ------------------------------------------------- camera calibration
const crossSpec = [
  { key: "cal_cols", label: "Crosses across", step: 1, min: 2, max: 6, integer: true },
  { key: "cal_rows", label: "Crosses down", step: 1, min: 2, max: 6, integer: true },
  { key: "cal_spread_x", label: "Spread X (mm)", step: 5, min: 10, title: "Distance between the outer crosses" },
  { key: "cal_spread_y", label: "Spread Y (mm)", step: 5, min: 10 },
  { key: "cal_center_x", label: "Centre X (mm)", step: 1 },
  { key: "cal_center_y", label: "Centre Y (mm)", step: 1 },
  { key: "cal_cross", label: "Cross size (mm)", step: 0.5, min: 1 },
  { key: "cal_labels", label: "Engrave numbers", type: "checkbox" },
];

function renderCamCalInfo() {
  const c = state.config.camera;
  $("#camcal-info").textContent = c.homography
    ? t("Camera calibrated with crosses: error {rms} mm.", { rms: (c.homography_rms ?? 0).toFixed(2) })
    : t("Not calibrated: the camera picture uses the rectangle from Settings.");
}

$("#btn-cc-frame").onclick = () => guard(() => api.post("/api/camera/calibration/frame"));
$("#btn-cc-mark").onclick = () => guard(async () => {
  const p = state.config.camera.cal_mark;
  const n = state.config.camera.cal_cols * state.config.camera.cal_rows;
  if (!confirm(t("Mark {n} crosses ({speed} mm/s, {power}%, {freq} kHz, passes: {passes})?",
                 { n, speed: p.speed, power: p.power, freq: p.frequency, passes: p.passes }) + "\n" +
               t("The laser will fire. Use a scrap piece and safety glasses."))) return;
  await api.post("/api/camera/calibration/mark", { confirm: true });
});
$("#btn-cc-reset").onclick = () => guard(async () => {
  if (!confirm(t("Remove the camera calibration?"))) return;
  await api.del("/api/camera/calibration");
});

const picker = new CrossPicker($("#picker-canvas"), (pk) => {
  const i = pk.current;
  const done = pk.points.filter((p) => p).length;
  $("#picker-msg").textContent = i === null
    ? t("All crosses done ({n} points). Check them and press Calculate.", { n: done })
    : t("Click the centre of cross {n} of {total}", { n: i + 1, total: pk.points.length });
  $("#pk-solve").disabled = done < 4;
});

async function cameraPicture() {
  if (!(await api.get("/api/camera")).running) {
    await api.post("/api/camera/open", { index: null });
    showCamera(true);
  }
  for (let i = 0; i < 30; i++) {      // the first frame can take a moment
    const r = await fetch(`/api/camera/snapshot?t=${Date.now()}`, { cache: "no-store" });
    if (r.ok) return createImageBitmap(await r.blob());
    await new Promise((res) => setTimeout(res, 200));
  }
  throw new Error(t("No picture from the camera"));
}

// Camera picture (normalised) -> workspace mm from the simple placement in Settings:
// rectangle, rotation and mirroring, exactly as the uncalibrated overlay draws it.
function roughHomography(c) {
  const bw = c.view_x1 - c.view_x0, bh = c.view_y1 - c.view_y0;
  const cx = (c.view_x0 + c.view_x1) / 2, cy = (c.view_y0 + c.view_y1) / 2;
  const r = (-c.rotation * Math.PI) / 180, co = Math.cos(r), si = Math.sin(r);
  const B = [[bw, 0, -bw / 2], [0, bh, -bh / 2], [0, 0, 1]];
  const S = [[c.mirror_x ? -1 : 1, 0, 0], [0, c.mirror_y ? -1 : 1, 0], [0, 0, 1]];
  const R = [[co, -si, 0], [si, co, 0], [0, 0, 1]];          // screen (y down)
  const F = [[1, 0, cx], [0, -1, cy], [0, 0, 1]];            // screen -> workspace (y up)
  return mul3(F, mul3(R, mul3(S, B)));
}

// Where the crosses should be in the picture: from the last calibration, else from the simple placement.
function expectedCrosses(markers) {
  const c = state.config.camera;
  const inv = invert3(c.homography ?? roughHomography(c));
  return markers.map(({ x, y }) => {
    const w = inv[2][0] * x + inv[2][1] * y + inv[2][2];
    return [(inv[0][0] * x + inv[0][1] * y + inv[0][2]) / w, (inv[1][0] * x + inv[1][1] * y + inv[1][2]) / w];
  });
}

$("#btn-cc-pick").onclick = () => guard(async () => {
  toast(t("Taking a picture…"));
  const [img, markers] = await Promise.all([cameraPicture(), api.get("/api/camera/calibration/markers")]);
  openWindow(null);
  showProfilePanel(false);
  $("#picker").classList.remove("hidden");
  pickerMarkers = markers;
  const c = state.config.camera;
  picker.setOrientation(c.rotation, c.mirror_x, c.mirror_y);
  picker.start(img, markers.length, expectedCrosses(markers));
});
let pickerMarkers = [];
// Orientation buttons: the picture turns at once and the camera settings remember it.
async function turnPicker(change) {
  const c = { ...state.config.camera, ...change(state.config.camera) };
  state.config = await api.put("/api/config", { camera: c });
  picker.setOrientation(c.rotation, c.mirror_x, c.mirror_y);
  picker.ghosts = expectedCrosses(pickerMarkers);
  picker.draw();
  renderConfigForms();
  if ($("#show-camera").checked) ws.setCamera(camImg(), state.config.camera); placePipImage();
}
$("#pk-rotate").onclick = () => guard(() => turnPicker((c) => ({ rotation: (((c.rotation - 90) % 360) + 360) % 360 })));
$("#pk-mirror").onclick = () => guard(() => turnPicker((c) => ({ mirror_x: !c.mirror_x })));
$("#pk-undo").onclick = () => picker.undo();
$("#pk-skip").onclick = () => picker.skip();
$("#pk-fit").onclick = () => picker.fit();
$("#pk-photo").onclick = () => guard(async () => picker.setImage(await cameraPicture()));
$("#pk-cancel").onclick = () => { $("#picker").classList.add("hidden"); openWindow("settings"); };
$("#pk-solve").onclick = () => guard(async () => {
  const points = picker.points.map((p) => p ?? null);
  const r = await api.post("/api/camera/calibration/solve", { points });
  state.config = await api.get("/api/config");
  ws.setCamera(camImg(), state.config.camera); placePipImage();
  renderCamCalInfo();
  $("#picker").classList.add("hidden");
  openWindow("settings");
  toast(t("Camera calibrated: error {rms} mm (largest {max} mm, {n} points).",
          { rms: r.rms_mm.toFixed(2), max: r.max_mm.toFixed(2), n: r.points }), r.max_mm > 1);
});

function mul3(a, b) {
  return a.map((row) => [0, 1, 2].map((j) => row[0] * b[0][j] + row[1] * b[1][j] + row[2] * b[2][j]));
}

function invert3(m) {
  const [[a, b, c], [d, e, f], [g, h, i]] = m;
  const A = e * i - f * h, B = -(d * i - f * g), C = d * h - e * g;
  const det = a * A + b * B + c * C;
  return [[A / det, -(b * i - c * h) / det, (b * f - c * e) / det],
          [B / det, (a * i - c * g) / det, -(a * f - c * d) / det],
          [C / det, -(a * h - b * g) / det, (a * e - b * d) / det]];
}

// ---------------------------------------------------------------- settings
const languageField = { key: "language", label: "Language", type: "select", options: [["auto", "Automatic (browser)"]] };
const settingsSpec = [
  { group: "ui", label: "User interface", fields: [languageField] },
  { group: "laser", label: "Laser", fields: [
    { key: "driver", label: "Driver", type: "select",
      options: [["mock", "Simulator (no hardware)"], ["jcz", "JCZ / EzCad2 LMC (USB)"]] },
    { key: "auto_connect", label: "Connect to the laser on start", type: "checkbox" },
    { key: "field_size", label: "Field size (mm)", step: 1, min: 10 },
    { key: "jump_speed", label: "Jump speed (mm/s)", step: 100, min: 100 },
    { key: "frame_speed", label: "Framing speed (mm/s)", step: 100, min: 100 },
    { key: "scale_x", label: "Scale X", step: 0.0001, title: "Set by the scale calibration in the Laser tab" },
    { key: "scale_y", label: "Scale Y", step: 0.0001 },
    { key: "offset_x", label: "Offset X (mm)", step: 0.05 },
    { key: "offset_y", label: "Offset Y (mm)", step: 0.05 },
    { key: "rotation", label: "Rotation (°)", step: 0.05 },
    { key: "swap_xy", label: "Swap X/Y", type: "checkbox" },
    { key: "flip_x", label: "Flip X", type: "checkbox" },
    { key: "flip_y", label: "Flip Y", type: "checkbox" },
    { key: "distortion", label: "Lens distortion correction", type: "checkbox",
      title: "Bulge, skew and trapezoid from the factory correction sheet (EzCad lens parameters). Check it with the test grid in Calibrate → Scale" },
    { key: "bulge_1", label: "Bulge galvo 1", step: 0.001, title: "EzCad / LightBurn value, 1 = none" },
    { key: "bulge_2", label: "Bulge galvo 2", step: 0.001 },
    { key: "skew_1", label: "Skew galvo 1", step: 0.001 },
    { key: "skew_2", label: "Skew galvo 2", step: 0.001 },
    { key: "trapezoid_1", label: "Trapezoid galvo 1", step: 0.001 },
    { key: "trapezoid_2", label: "Trapezoid galvo 2", step: 0.001 },
    { key: "pointer_offset_x", label: "Pointer offset X (mm)", step: 0.05,
      title: "Red pointer correction (EzCad red light offset): moves only the framing, not the marking" },
    { key: "pointer_offset_y", label: "Pointer offset Y (mm)", step: 0.05 },
    { key: "pointer_scale_x", label: "Pointer scale X", step: 0.001 },
    { key: "pointer_scale_y", label: "Pointer scale Y", step: 0.001 },
    { key: "cor_file", label: "Correction file (.cor)", type: "text" },
    { key: "machine_index", label: "Board index", step: 1, min: 0, integer: true },
    { key: "sim_speed", label: "Simulator speed-up", step: 1, min: 1 },
    { group: "source", label: "Source", fields: [
      { key: "kind", label: "Type", type: "select",
        options: [["qswitch", "Q-switched (pulse width fixed)"], ["mopa", "MOPA (adjustable pulse width)"]] },
      { key: "power", label: "Rated power (W)", step: 1, min: 1 },
      { key: "freq_min", label: "Frequency min (kHz)", step: 1, min: 1,
        title: "From the source datasheet. Q-switched sources can be damaged below their minimum" },
      { key: "freq_max", label: "Frequency max (kHz)", step: 1, min: 1 },
      { key: "pulse_width_min", label: "Pulse width min (ns)", step: 1, min: 1 },
      { key: "pulse_width_max", label: "Pulse width max (ns)", step: 1, min: 1 },
    ] },
  ] },
];
const serverSpec = [
  { group: "server", label: "Server (restart to apply)", fields: [
    { key: "host", label: "Host", type: "text", title: "0.0.0.0 exposes laser control to your network" },
    { key: "port", label: "Port", step: 1, integer: true },
    { key: "open_browser", label: "Open browser on start", type: "checkbox" },
    { key: "auth", label: "Require login", type: "checkbox",
      title: "Applies at once. Keep it on when the host is 0.0.0.0: anyone on the network could fire the laser" },
  ] },
];

// -------------------------------------------------------------- calibration
const calib = {
  spec: { operation: "clear", row_param: "power", row_values: [60, 80, 100], pass_start: 2, pass_step: 2,
          columns: 8, cell: 4, gap: 1.5, x: 0, y: 0, labels: true },
  preview: null,
  picked: null,
};
const calibSpecForm = [
  { key: "operation", label: "Test parameters of", type: "select",
    options: [["clear", "Copper removal (hatch)"], ["isolation", "Isolation"]] },
  { key: "row_param", label: "Rows vary", type: "select",
    options: [["power", "Power (%)"], ["frequency", "Frequency (kHz)"], ["speed", "Speed (mm/s)"],
              ["spacing", "Line pitch (mm)"], ["none", "Nothing (one row)"]] },
  { key: "row_values", label: "Row values", type: "list" },
  { key: "pass_start", label: "Passes from", step: 1, min: 1, integer: true },
  { key: "pass_step", label: "Passes step", step: 1, min: 1, integer: true },
  { key: "columns", label: "Columns", step: 1, min: 1, max: 30, integer: true },
  { key: "cell", label: "Square (mm)", step: 0.5, min: 1 },
  { key: "gap", label: "Gap (mm)", step: 0.5, min: 0.5 },
  { key: "x", label: "Centre X (mm)", step: 1 },
  { key: "y", label: "Centre Y (mm)", step: 1 },
  { key: "labels", label: "Engrave labels", type: "checkbox" },
];

async function calibPreview() {
  const p = await api.post("/api/calibration/preview", { spec: calib.spec });
  if (state.activeStage) showStage(null);
  calib.preview = p;
  $("#show-toolpaths").checked = true;
  state.previewRevision = null;          // document preview must be recomputed later
  ws.setToolpaths(p);
  renderCalibGrid();
  $("#calib-result").textContent = t("Estimated marking time {time}.", { time: fmtTime(p.stats.estimate_s) });
  return p;
}

function renderCalibGrid() {
  const p = calib.preview;
  const box = $("#calib-grid");
  if (!p) { box.innerHTML = ""; return; }
  const rows = [...new Set(p.cells.map((c) => c.row))];
  const cols = [...new Set(p.cells.map((c) => c.col))];
  const unit = { power: "%", frequency: "kHz", speed: "mm/s", spacing: "mm", none: "" }[p.spec.row_param];
  const table = document.createElement("table");
  const head = table.insertRow();
  head.appendChild(Object.assign(document.createElement("th"), { textContent: t("passes →") }));
  for (const c of cols) {
    head.appendChild(Object.assign(document.createElement("th"),
      { textContent: p.cells.find((x) => x.col === c).passes }));
  }
  for (const r of rows) {
    const tr = table.insertRow();
    const v = p.cells.find((x) => x.row === r).value;
    tr.appendChild(Object.assign(document.createElement("th"), { textContent: v == null ? "" : `${v} ${unit}` }));
    for (const c of cols) {
      const cell = p.cells.find((x) => x.row === r && x.col === c);
      const b = document.createElement("button");
      b.textContent = cell.passes;
      b.title = t("First square with copper fully removed");
      if (calib.picked && calib.picked.row === r && calib.picked.col === c) b.classList.add("picked");
      b.onclick = () => pickCalib(cell);
      tr.insertCell().appendChild(b);
    }
  }
  box.innerHTML = "";
  box.appendChild(table);
}

async function pickCalib(cell) {
  calib.picked = cell;
  renderCalibGrid();
  const rowName = { power: t("power"), frequency: t("frequency"), speed: t("speed"), spacing: t("line pitch") };
  const param = calib.preview.spec.row_param;
  const what = cell.value == null ? "" : ` (${rowName[param] ?? param} ${cell.value})`;
  if (!confirm(t("Square: {n} passes", { n: cell.passes }) + `${what}.\n` +
               t("Save into the profile {name}?", { name: profileLabel(state.config.cam.profile) }))) return;
  await guard(async () => {
    const res = await api.post("/api/calibration/apply",
      { spec: calib.preview.spec, row: cell.row, col: cell.col, note: new Date().toLocaleDateString() });
    state.config = await api.get("/api/config");
    renderConfigForms();
    $("#calib-result").textContent =
      t("Saved: {um} µm per pass", { um: res.removal_um }) + `${what}. ` +
      t("With +{margin}% margin the job will use {n} passes.", {
        margin: Math.round(state.config.cam.laminate.margin * 100),
        n: autoPasses(state.config.cam.laminate.thickness_um, res.removal_um, state.config.cam.laminate.margin) });
  });
}

$("#btn-calib-preview").onclick = () => guard(calibPreview);
$("#btn-calib-dxf").onclick = () => guard(async () => {
  const res = await fetch("/api/calibration/dxf", { method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ spec: calib.spec }) });
  if (!res.ok) throw new Error((await res.json()).detail);
  const a = Object.assign(document.createElement("a"),
    { href: URL.createObjectURL(await res.blob()), download: "calibration.dxf" });
  a.click();
});
$("#btn-calib-run").onclick = () => guard(async () => {
  const p = await calibPreview();
  $("#dlg-run-body").innerHTML =
    `<p>${t("Calibration test: {n} squares, estimated {time}.", { n: p.cells.length, time: fmtTime(p.stats.estimate_s) })}</p>` +
    `<p>${t("Use a scrap of the same laminate ({t} µm copper).", { t: state.config.cam.laminate.thickness_um })}</p>`;
  const dlg = $("#dlg-run");
  dlg.returnValue = "";
  dlg.showModal();
  dlg.addEventListener("close", async () => {
    if (dlg.returnValue === "ok") await guard(() => api.post("/api/calibration/run", { spec: calib.spec, confirm: true }));
  }, { once: true });
});

// ---------------------------------------------------------------- windows
// Settings opens in the middle over the dimmed program.
function openWindow(name) {
  let modal = false;
  for (const w of document.querySelectorAll(".window")) {
    const show = w.id === `win-${name}`;
    w.classList.toggle("hidden", !show);
    if (show) modal = w.classList.contains("center");
  }
  $("#win-backdrop").classList.toggle("hidden", !modal);
  for (const b of document.querySelectorAll("#topbar [data-win]")) b.classList.toggle("active", b.dataset.win === name);
  history.replaceState(null, "", name ? `#${name}` : location.pathname);
}
for (const b of document.querySelectorAll("#topbar [data-win]")) {
  b.onclick = () => { closeMenus(); openWindow(b.classList.contains("active") ? null : b.dataset.win); };
}
for (const w of document.querySelectorAll(".window")) w.querySelector(".win-close").onclick = () => openWindow(null);
$("#win-backdrop").onclick = () => openWindow(null);

// Tabs inside a window or the profile panel; the chosen tab is remembered per window.
for (const w of document.querySelectorAll(".window, #profile-panel")) {
  const buttons = [...w.querySelectorAll(".subtabs button")];
  const show = (pane) => {
    buttons.forEach((b) => b.classList.toggle("active", b.dataset.pane === pane));
    w.querySelectorAll(".pane").forEach((p) => p.classList.toggle("active", p.dataset.pane === pane));
    localStorage.setItem(`pane-${w.id}`, pane);
  };
  buttons.forEach((b) => (b.onclick = () => show(b.dataset.pane)));
  const saved = localStorage.getItem(`pane-${w.id}`);
  show(buttons.some((b) => b.dataset.pane === saved) ? saved : buttons[0].dataset.pane);
}
// Folding sections of Settings → Calibration: the open ones are remembered.
for (const d of document.querySelectorAll(".calib-sec")) {
  d.open = localStorage.getItem(`calib-sec-${d.dataset.sec}`) === "1";
  d.addEventListener("toggle", () => localStorage.setItem(`calib-sec-${d.dataset.sec}`, d.open ? "1" : ""));
}
// Open the window named in the address (e.g. #settings), so it survives a reload.
if (document.querySelector(`#win-${CSS.escape(location.hash.slice(1) || "none")}`)) openWindow(location.hash.slice(1));

// Drop-down menus of the top bar: click opens, hovering moves to the neighbour, any click elsewhere closes.
function closeMenus() { document.querySelectorAll(".menu.open").forEach((m) => m.classList.remove("open")); }
for (const m of document.querySelectorAll(".menu")) {
  m.querySelector(".menu-btn").onclick = (e) => {
    e.stopPropagation();
    const open = m.classList.contains("open");
    closeMenus();
    if (!open) m.classList.add("open");
  };
  m.addEventListener("mouseenter", () => {
    if (document.querySelector(".menu.open") && !m.classList.contains("open")) { closeMenus(); m.classList.add("open"); }
  });
  // Commands close the menu; the checkbox stays open so it can be seen to change.
  m.querySelectorAll(".menu-item").forEach((it) => it.addEventListener("click", (e) => {
    if (e.target.type !== "checkbox" && !it.querySelector("input[type=checkbox]")) closeMenus();
  }));
}
document.addEventListener("click", (e) => { if (!e.target.closest(".menu")) closeMenus(); });

// Side panel tabs: items | laser (remembered).
function showPanelTab(name) {
  document.querySelectorAll(".tabs [data-ptab]").forEach((b) => b.classList.toggle("active", b.dataset.ptab === name));
  $("#tab-items").classList.toggle("active", name === "items");
  $("#laser-dock").classList.toggle("active", name === "laser");
  localStorage.setItem("panel-tab", name);
}
document.querySelectorAll(".tabs [data-ptab]").forEach((b) => (b.onclick = () => showPanelTab(b.dataset.ptab)));
showPanelTab(localStorage.getItem("panel-tab") === "items" ? "items" : "laser");

// ------------------------------------------------------------------ events
connectEvents((ev) => {
  if (ev.type === "document") {
    if (ev.revision !== state.doc.revision) loadDocument();
  } else if (ev.type === "laser") {
    renderLaser({ ...state.laser, status: ev, state: ev.state });
    if (ev.state !== "running") refreshLaser();
  } else if (ev.type === "config") {
    api.get("/api/config").then((c) => {
      const fieldChanged = c.laser.field_size !== state.config.laser.field_size;
      const camChanged = JSON.stringify(c.cam) !== JSON.stringify(state.config.cam);
      const viewChanged = JSON.stringify(c.camera.homography) !== JSON.stringify(state.config.camera.homography);
      state.config = c;
      if (viewChanged) { ws.setCamera(camImg(), c.camera); placePipImage(); renderCamCalInfo(); }
      renderScaleInfo();
      if (camChanged && !document.activeElement?.closest?.("#tab-cam, #tab-settings")) renderConfigForms();
      if (fieldChanged) loadDocument();
      refreshLaser();
    });
  } else if (ev.type === "camera") {
    if (ev.running && !$("#show-camera").checked) showCamera(true);   // opened at start-up
  } else if (ev.type === "hello") {
    renderLaser(ev.laser);
    if (ev.revision !== state.doc.revision) loadDocument();
  }
}, (up) => { if (!up) toast(t("Connection to server lost, reconnecting…"), true); });

// -------------------------------------------------------------------- init
(async function init() {
  await guard(async () => {
    const [info, config, languages, res] = await Promise.all(
      [api.get("/api/info"), api.get("/api/config"), api.get("/api/languages"), api.get("/api/camera/resolutions")]);
    resolutions = res;
    state.config = config;
    await initLanguage(config.ui?.language, languages);
    languageField.options = [["auto", "Automatic (browser)"], ...languages.map((l) => [l.code, l.name])];
    translateDom();
    applyIcons();
    renderAuth();
    renderLensWizard();
    $("#version").textContent = `ProtPCBMaker ${info.version}`;
    renderConfigForms();
    showProfilePanel(localStorage.getItem("profile-panel") === "1");
    renderScaleInfo();
    await loadDocument();
    if (!state.doc.items.length) ws.fit();
    renderLaser(info.laser);
    showSavedCamera();
    if ((await api.get("/api/camera")).running) { showCamera(true); showActualSize(); }
  });
})();
