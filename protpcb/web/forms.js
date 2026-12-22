// Declarative form builder bound to a plain object.
//
// spec entries:
//   { key, label, type: "number"|"text"|"checkbox"|"select", step, min, max, options, nullable }
//   { group: "key", label, fields: [...] }      nested object rendered as a fieldset
//   { widget: (el, obj) => {} }                 custom drawing, redrawn by refreshWidgets()
// Number inputs are clamped to min/max.
// Labels, titles and option texts are English and translated with t() when rendered.

import { t } from "./i18n.js";

export function buildForm(container, spec, target, onChange) {
  container.innerHTML = "";
  const root = document.createElement("div");
  render(root, spec, target, [], onChange);
  container.appendChild(root);
}

// Live widgets, redrawn after any form change (they may show values of other forms).
const widgets = new Set();

export function refreshWidgets() {
  for (const w of widgets) {
    if (!w.el.isConnected) { widgets.delete(w); continue; }
    w.draw(w.el, w.obj);
  }
}

function render(parent, spec, obj, path, onChange) {
  let grid = null;
  const flushGrid = () => { grid = null; };
  for (const f of spec) {
    if (f.widget) {
      flushGrid();
      const el = document.createElement("div");
      el.className = "widget";
      parent.appendChild(el);
      const w = { el, obj, draw: f.widget };
      widgets.add(w);
      w.draw(el, obj);
      continue;
    }
    if (f.group) {
      flushGrid();
      const fs = document.createElement("fieldset");
      const lg = document.createElement("legend");
      lg.textContent = t(f.label);
      fs.appendChild(lg);
      obj[f.group] ??= {};
      render(fs, f.fields, obj[f.group], [...path, f.group], onChange);
      parent.appendChild(fs);
      continue;
    }
    if (!grid) {
      grid = document.createElement("div");
      grid.className = "form";
      parent.appendChild(grid);
    }
    grid.appendChild(field(f, obj, [...path, f.key], onChange));
  }
}

function field(f, obj, path, onChange) {
  const label = document.createElement("label");
  let input;
  if (f.type === "select") {
    input = document.createElement("select");
    for (const [value, text] of f.options) {
      const o = document.createElement("option");
      o.value = value; o.textContent = t(text);
      input.appendChild(o);
    }
    input.value = obj[f.key];
  } else if (f.type === "list") {
    input = document.createElement("input");
    input.type = "text";
    input.value = (obj[f.key] || []).join(", ");
  } else {
    input = document.createElement("input");
    input.type = f.type || "number";
    if (input.type === "checkbox") {
      input.checked = !!obj[f.key];
      label.classList.add("inline");
    } else {
      input.value = obj[f.key] ?? "";
      for (const a of ["step", "min", "max"]) if (f[a] !== undefined) input[a] = f[a];
      if (f.nullable) input.placeholder = t("auto");
    }
  }
  input.addEventListener("change", () => {
    let v;
    if (f.type === "list") {
      v = input.value.split(/[;,\s]+/).filter(Boolean).map(Number);
      if (v.some(Number.isNaN)) return;
    } else if (input.type === "checkbox") v = input.checked;
    else if (input.type === "number") {
      v = input.value === "" && f.nullable ? null : Number(input.value);
      if (v !== null && Number.isNaN(v)) return;
      if (f.integer && v !== null) v = Math.round(v);
      if (v !== null && f.min !== undefined && v < f.min) v = f.min;
      if (v !== null && f.max !== undefined && v > f.max) v = f.max;
      if (v !== null) input.value = v;
    } else v = f.numeric ? Number(input.value) : input.value;
    obj[f.key] = v;
    onChange(path, v);
    refreshWidgets();
  });
  const text = document.createElement("span");
  text.textContent = t(f.label);
  if (input.type === "checkbox") { label.append(input, text); } else { label.append(text, input); }
  if (f.title) label.title = t(f.title);
  return label;
}

// Laser pen fields, limited by the source (config.laser.source).
// Only MOPA sources take a pulse width.
export function markParamsSpec(source = {}) {
  const spec = [
    { key: "speed", label: "Speed (mm/s)", step: 10, min: 1 },
    { key: "power", label: "Power (%)", step: 1, min: 0, max: 100 },
    { key: "frequency", label: "Frequency (kHz)", step: 1, min: source.freq_min ?? 1, max: source.freq_max,
      title: "Range of the laser source (Settings → Laser → Source)" },
    { key: "passes", label: "Passes", step: 1, min: 1, integer: true },
  ];
  if (source.kind === "mopa") {
    spec.push({ key: "pulse_width", label: "Pulse width (ns)", step: 1, nullable: true,
                min: source.pulse_width_min, max: source.pulse_width_max });
  }
  return spec;
}
