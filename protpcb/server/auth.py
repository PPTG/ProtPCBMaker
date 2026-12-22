"""Simple login: one user, password hash and session secret in <config dir>/auth.json.

Kept out of config.json on purpose: the configuration is sent to the browser,
the credentials never are. The default user is pcb / pcb.

A session is a signed cookie "user|expiry|signature". The signature covers the
password hash, so changing the password logs every browser out.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import secrets
import time
from pathlib import Path

log = logging.getLogger(__name__)

COOKIE = "protpcb_session"
SESSION_DAYS = 30
DEFAULT_USER = "pcb"
DEFAULT_PASSWORD = "pcb"
_ITERATIONS = 200_000


def _hash(password: str, salt: str) -> str:
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt), _ITERATIONS).hex()


class AuthStore:
    def __init__(self, path: Path):
        self.path = path
        self.data: dict[str, str] = {}
        try:
            self.data = json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            pass
        except (OSError, ValueError) as exc:
            log.error("Cannot read %s (%s): back to the default login", path, exc)
        if not all(self.data.get(k) for k in ("username", "salt", "hash", "secret")):
            self.data = {"secret": secrets.token_hex(32)}
            self._set(DEFAULT_USER, DEFAULT_PASSWORD)

    @property
    def username(self) -> str:
        return self.data["username"]

    @property
    def is_default(self) -> bool:
        return self.check(DEFAULT_USER, DEFAULT_PASSWORD)

    def _set(self, username: str, password: str) -> None:
        salt = secrets.token_hex(16)
        self.data.update(username=username, salt=salt, hash=_hash(password, salt))
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.data, indent=2), encoding="utf-8")
            tmp.replace(self.path)
        except OSError as exc:
            log.error("Cannot save %s: %s", self.path, exc)

    def check(self, username: str, password: str) -> bool:
        ok_user = hmac.compare_digest(username.strip().encode(), self.data["username"].encode())
        ok_pass = hmac.compare_digest(_hash(password, self.data["salt"]), self.data["hash"])
        return ok_user and ok_pass

    def change(self, current_password: str, username: str, password: str) -> None:
        if not self.check(self.username, current_password):
            raise ValueError("The current password is wrong")
        username = username.strip()
        if not username or "|" in username:
            raise ValueError("Invalid user name")
        if not password:
            raise ValueError("The new password is empty")
        self._set(username, password)

    # ---------------------------------------------------------------- sessions
    def _sign(self, payload: str) -> str:
        key = (self.data["secret"] + self.data["hash"]).encode()
        return hmac.new(key, payload.encode(), hashlib.sha256).hexdigest()

    def token(self) -> str:
        payload = f"{self.username}|{int(time.time()) + SESSION_DAYS * 86400}"
        return f"{payload}|{self._sign(payload)}"

    def valid(self, token: str | None) -> bool:
        if not token:
            return False
        payload, _, sig = token.rpartition("|")
        user, _, expiry = payload.partition("|")
        if not (sig and expiry.isdigit()) or int(expiry) < time.time():
            return False
        return user == self.username and hmac.compare_digest(sig, self._sign(payload))
