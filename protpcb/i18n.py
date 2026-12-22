"""User interface translations.

English is the source language: every user-visible string in the code is written in English and the
English text itself is the translation key.  Each other language is one JSON file in ``web/i18n``:

    {
      "_meta": {"name": "Polski"},
      "Speed (mm/s)": "Prędkość (mm/s)",
      "Imported {name}": "Zaimportowano {name}"
    }

``{name}`` placeholders are filled at run time and must be kept in the translation.  A missing key
falls back to English, so a partial translation is always usable.

Adding a language::

    python -m protpcb.i18n new de Deutsch     # creates web/i18n/de.json with every key to translate
    python -m protpcb.i18n check              # lists missing / obsolete keys of every language

The web UI (``web/i18n.js``) and the tray menu share these files.
"""

from __future__ import annotations

import json
import locale
import re
import sys
from functools import lru_cache
from html.parser import HTMLParser
from pathlib import Path

WEB_DIR = Path(__file__).resolve().parent / "web"
I18N_DIR = WEB_DIR / "i18n"
SOURCE_LANGUAGE = "en"
META_KEY = "_meta"


# ------------------------------------------------------------------ catalogs
def available() -> list[dict[str, str]]:
    """Languages the UI can be shown in: English plus every catalog file."""
    langs = [{"code": SOURCE_LANGUAGE, "name": "English"}]
    for p in sorted(I18N_DIR.glob("*.json")):
        try:
            meta = json.loads(p.read_text(encoding="utf-8")).get(META_KEY, {})
        except (OSError, ValueError):
            continue
        langs.append({"code": p.stem, "name": meta.get("name", p.stem)})
    return langs


@lru_cache(maxsize=None)
def catalog(code: str) -> dict[str, str]:
    """Translations of one language (empty for English or an unknown code)."""
    path = I18N_DIR / f"{code}.json"
    if code == SOURCE_LANGUAGE or not path.is_file():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    return {k: v for k, v in data.items() if k != META_KEY and isinstance(v, str) and v}


def system_language() -> str:
    """Two-letter code of the OS user interface language, best effort."""
    try:
        if sys.platform == "win32":
            import ctypes
            lcid = ctypes.windll.kernel32.GetUserDefaultUILanguage()
            name = locale.windows_locale.get(lcid, "")
        else:
            name = locale.getlocale()[0] or ""
    except Exception:  # noqa: BLE001 - never fail because of locale detection
        name = ""
    return name.split("_")[0].lower() or SOURCE_LANGUAGE


def resolve(code: str | None) -> str:
    """Map a configured language ("auto", "pl", ...) to a code that has a catalog."""
    codes = {lang["code"] for lang in available()}
    if not code or code == "auto":
        code = system_language()
    return code if code in codes else SOURCE_LANGUAGE


class Translator:
    def __init__(self, code: str | None = "auto"):
        self.code = resolve(code)
        self._cat = catalog(self.code)

    def __call__(self, text: str, **values) -> str:
        out = self._cat.get(text, text)
        for k, v in values.items():
            out = out.replace("{" + k + "}", str(v))
        return out


# ---------------------------------------------------------------- extraction
_WS = re.compile(r"\s+")
_JS_PATTERNS = [
    re.compile(r'\bt\(\s*"((?:[^"\\]|\\.)*)"'),                 # t("text", ...)
    re.compile(r'\b(?:label|title|placeholder):\s*"((?:[^"\\]|\\.)*)"'),   # form specs
    re.compile(r'\[\s*"[\w.-]+"\s*,\s*"((?:[^"\\]|\\.)*)"\s*\]'),  # select options ["value", "Text"]
]
_PY_PATTERN = re.compile(r'\btr\(\s*"((?:[^"\\]|\\.)*)"')
_HTML_ATTRS = ("title", "placeholder", "data-empty")   # keep in step with web/i18n.js


def normalize(text: str) -> str:
    return _WS.sub(" ", text).strip()


class _HtmlStrings(HTMLParser):
    """Collects what web/i18n.js translates in index.html (keep the two in step)."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.keys: set[str] = set()
        self._skip = 0           # inside <script>/<style>
        self._whole: list[list[str]] | None = None   # inside a data-i18n element
        self._depth = 0

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        for name in _HTML_ATTRS:
            if a.get(name):
                self.keys.add(normalize(a[name]))
        if tag in ("script", "style"):
            self._skip += 1
        if self._whole is not None:
            self._depth += 1
            self._whole[0].append(self.get_starttag_text())
        elif "data-i18n" in a:
            self._whole, self._depth = [[]], 1

    def handle_startendtag(self, tag, attrs):
        a = dict(attrs)
        for name in _HTML_ATTRS:
            if a.get(name):
                self.keys.add(normalize(a[name]))
        if self._whole is not None:
            self._whole[0].append(self.get_starttag_text())

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self._skip -= 1
        if self._whole is not None:
            self._depth -= 1
            if self._depth == 0:
                self.keys.add(normalize("".join(self._whole[0])))
                self._whole = None
            else:
                self._whole[0].append(f"</{tag}>")

    def handle_data(self, data):
        if self._whole is not None:
            self._whole[0].append(data)
        elif not self._skip and normalize(data) and re.search(r"[A-Za-z]", data):
            self.keys.add(normalize(data))


# Strings that are shown as they are in every language (names, units).
UNTRANSLATED = {"ProtPCBMaker", "STOP", "X", "Y", "dx (mm)", "dy (mm)", "X (mm)", "Y (mm)", "CAM", "DXF", "SVG", "µm", "F"}


def extract_keys() -> set[str]:
    """Every translatable string in the web UI and the tray."""
    keys: set[str] = set()
    for js in WEB_DIR.glob("*.js"):
        if js.name == "i18n.js":
            continue
        src = js.read_text(encoding="utf-8-sig")
        for pat in _JS_PATTERNS:
            keys.update(json.loads(f'"{m}"') for m in pat.findall(src))
    for page in sorted(WEB_DIR.glob("*.html")):
        parser = _HtmlStrings()
        parser.feed(page.read_text(encoding="utf-8-sig"))
        keys |= parser.keys
    for py in (Path(__file__).parent / "tray.py",):
        keys.update(_PY_PATTERN.findall(py.read_text(encoding="utf-8-sig")))
    return {k for k in keys if k and k not in UNTRANSLATED}


def check(code: str) -> tuple[list[str], list[str]]:
    """(missing, obsolete) keys of one language catalog."""
    keys = extract_keys()
    path = I18N_DIR / f"{code}.json"
    data = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    have = {k for k, v in data.items() if k != META_KEY and v}
    return sorted(keys - have), sorted(set(data) - keys - {META_KEY})


def _main(argv: list[str]) -> int:
    if len(argv) >= 3 and argv[0] == "new":
        code, name = argv[1], " ".join(argv[2:])
        path = I18N_DIR / f"{code}.json"
        if path.exists():
            print(f"{path} already exists")
            return 1
        data = {META_KEY: {"name": name}} | {k: "" for k in sorted(extract_keys(), key=str.lower)}
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"Created {path} with {len(data) - 1} strings to translate")
        return 0
    if argv and argv[0] == "check":
        codes = argv[1:] or [lang["code"] for lang in available() if lang["code"] != SOURCE_LANGUAGE]
        bad = 0
        for code in codes:
            missing, obsolete = check(code)
            print(f"[{code}] missing {len(missing)}, obsolete {len(obsolete)}")
            for k in missing:
                print(f"  + {k}")
            for k in obsolete:
                print(f"  - {k}")
            bad += len(missing)
        return 1 if bad else 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(_main(sys.argv[1:]))
