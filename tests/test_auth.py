import pytest
from fastapi.testclient import TestClient

from protpcb.config import AppConfig
from protpcb.server import AppState, create_app
from protpcb.server.auth import COOKIE, AuthStore

pytestmark = pytest.mark.with_login


@pytest.fixture()
def client(tmp_path):
    state = AppState(config=AppConfig(), persist_config=False)
    with TestClient(create_app(state, AuthStore(tmp_path / "auth.json"))) as c:
        yield c


def test_login_required(client):
    assert client.get("/api/config").status_code == 401
    r = client.get("/", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/login"
    assert "pcb-canvas" in client.get("/login").text           # the login page itself is public
    assert client.get("/api/login/info").json()["required"] is True
    with pytest.raises(Exception):
        with client.websocket_connect("/api/ws"):
            pass


def test_login_default_and_change(client, tmp_path):
    assert client.post("/api/login", json={"username": "pcb", "password": "nope"}).status_code == 401
    r = client.post("/api/login", json={"username": "pcb", "password": "pcb"})
    assert r.status_code == 200 and COOKIE in r.cookies
    assert client.get("/api/config").status_code == 200
    cfg = client.get("/api/config").json()
    assert "password" not in str(cfg) and "secret" not in str(cfg)      # credentials never reach the page
    with client.websocket_connect("/api/ws") as ws:
        assert ws.receive_json()["type"] == "hello"
    assert client.get("/api/auth").json() == {"username": "pcb", "default_password": True, "required": True}

    assert client.put("/api/auth", json={"current_password": "bad", "username": "a", "password": "b"}).status_code == 400
    old = client.cookies.get(COOKIE)
    assert client.put("/api/auth", json={"current_password": "pcb", "username": "maker",
                                         "password": "s3cret"}).status_code == 200
    store = AuthStore(tmp_path / "auth.json")
    assert store.check("maker", "s3cret") and not store.check("pcb", "pcb")
    assert not store.valid(old)                         # old sessions end with the password change
    assert client.get("/api/config").status_code == 200  # this browser got a new one

    client.post("/api/logout")
    client.cookies.clear()
    assert client.get("/api/config").status_code == 401


def test_login_can_be_switched_off(client):
    client.post("/api/login", json={"username": "pcb", "password": "pcb"})
    client.put("/api/config", json={"server": {"auth": False}})
    client.cookies.clear()
    assert client.get("/api/config").status_code == 200
    assert client.get("/login", follow_redirects=False).status_code == 303


def test_tampered_token(tmp_path):
    store = AuthStore(tmp_path / "a.json")
    tok = store.token()
    assert store.valid(tok)
    user, exp, sig = tok.split("|")
    assert not store.valid(f"{user}|{int(exp) + 1000}|{sig}")
    assert not store.valid("pcb|1|" + sig) and not store.valid("") and not store.valid(None)
