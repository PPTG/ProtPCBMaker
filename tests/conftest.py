import pytest


@pytest.fixture(autouse=True)
def _isolated(monkeypatch, tmp_path, request):
    """Tests never touch the real config dir; the login is off unless a test asks for it."""
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    if "with_login" not in request.keywords:
        monkeypatch.setattr("protpcb.server.app.auth_required", lambda state: False)
