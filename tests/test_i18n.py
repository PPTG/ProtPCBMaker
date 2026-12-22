"""UI translation catalogs."""

import json
import re

from fastapi.testclient import TestClient

from protpcb import i18n
from protpcb.config import AppConfig
from protpcb.server import AppState, create_app

PLACEHOLDER = re.compile(r"\{\w+\}")


def test_languages_listed():
    codes = [lang["code"] for lang in i18n.available()]
    assert codes[0] == "en" and "pl" in codes


def test_every_catalog_is_complete_and_keeps_placeholders():
    for lang in i18n.available()[1:]:
        missing, obsolete = i18n.check(lang["code"])
        assert not missing, f"{lang['code']}: untranslated {missing}"
        assert not obsolete, f"{lang['code']}: obsolete {obsolete}"
        data = json.loads((i18n.I18N_DIR / f"{lang['code']}.json").read_text(encoding="utf-8"))
        for key, text in data.items():
            if key != i18n.META_KEY:
                assert sorted(PLACEHOLDER.findall(key)) == sorted(PLACEHOLDER.findall(text)), key


def test_translator_fallback_and_values():
    tr = i18n.Translator("pl")
    assert tr("Quit") == "Zakończ"
    assert tr("Imported {name}", name="x") == "Zaimportowano x"
    assert tr("not a key") == "not a key"
    assert i18n.Translator("xx").code == "en"


def test_language_endpoint_and_config():
    state = AppState(config=AppConfig(), persist_config=False)
    with TestClient(create_app(state)) as c:
        assert any(lang["code"] == "pl" for lang in c.get("/api/languages").json())
        assert c.put("/api/config", json={"ui": {"language": "pl"}}).json()["ui"]["language"] == "pl"
        assert c.get("/static/i18n/pl.json").json()["_meta"]["name"] == "Polski"


def test_ui_files_are_versioned_and_typed():
    state = AppState(config=AppConfig(), persist_config=False)
    with TestClient(create_app(state)) as c:
        page = c.get("/").text
        m = re.search(r'src="(/static/[0-9a-f]{10}/app\.js)"', page)
        assert m, "app.js must be loaded from a build-specific URL"
        r = c.get(m.group(1))
        assert r.headers["content-type"].startswith("text/javascript") and "utf-8" in r.headers["content-type"]
        assert r.headers["cache-control"] == "no-cache"
