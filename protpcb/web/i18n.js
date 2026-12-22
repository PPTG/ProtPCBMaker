// UI translations. English text is the key; catalogs live in /static/i18n/<code>.json.
// See protpcb/i18n.py for the file format and the tools that find missing strings.
//
//   t("Imported {name}", { name })      translate a string from code
//   translateDom(root)                  translate static text of index.html:
//     - every text node and title / placeholder / data-empty attribute, matched by its whitespace-normalised text
//     - elements with a data-i18n attribute as a whole (their innerHTML), for text with inline markup

let catalog = {};
let current = "en";

const ATTRS = ["title", "placeholder", "data-empty"];   // keep in step with _HTML_ATTRS in i18n.py
const norm = (s) => s.replace(/\s+/g, " ").trim();

export function t(text, values) {
  let out = catalog[text] || text;
  if (values) for (const [k, v] of Object.entries(values)) out = out.replaceAll(`{${k}}`, v);
  return out;
}

export function language() { return current; }

// Pick and load the catalog: configured code, or for "auto" the browser language.
export async function initLanguage(configured, available) {
  const codes = available.map((l) => l.code);
  let code = configured && configured !== "auto" ? configured : (navigator.language || "en").slice(0, 2).toLowerCase();
  if (!codes.includes(code)) code = "en";
  current = code;
  catalog = {};
  if (code !== "en") {
    try {
      const res = await fetch(new URL(`./i18n/${code}.json`, import.meta.url), { cache: "no-cache" });
      if (res.ok) {
        catalog = await res.json();
        delete catalog._meta;
      }
    } catch { /* fall back to English */ }
  }
  document.documentElement.lang = code;
  return code;
}

export function translateDom(root = document.body) {
  for (const el of root.querySelectorAll("[data-i18n]")) {
    const key = norm(el.innerHTML);
    if (catalog[key]) el.innerHTML = catalog[key];
  }
  for (const el of root.querySelectorAll(ATTRS.map((a) => `[${a}]`).join(", "))) {
    for (const a of ATTRS) {
      const v = el.getAttribute(a);
      if (v && catalog[norm(v)]) el.setAttribute(a, catalog[norm(v)]);
    }
  }
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, {
    acceptNode: (n) => (n.parentElement.closest("script, style, [data-i18n]")
      ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT),
  });
  const nodes = [];
  while (walker.nextNode()) nodes.push(walker.currentNode);
  for (const n of nodes) {
    const key = norm(n.nodeValue);
    if (key && catalog[key]) {
      const lead = n.nodeValue.match(/^\s*/)[0], tail = n.nodeValue.match(/\s*$/)[0];
      n.nodeValue = lead + catalog[key] + tail;
    }
  }
  document.title = t(document.title);
}
