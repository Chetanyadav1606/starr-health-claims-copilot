"""Password hashing (scrypt) and signed session tokens (HMAC-SHA256). Standard library only."""
import base64
import hashlib
import hmac
import json
import os
import secrets
import time

from fastapi import Depends, HTTPException, Request

from .config import get_settings

_ephemeral = secrets.token_hex(32)


def _key() -> bytes:
    k = get_settings().secret_key
    if not k:
        if get_settings().env == "production":
            raise RuntimeError("STARR_SECRET_KEY must be set in production")
        k = _ephemeral  # development: sessions end when the server restarts
    return k.encode()


def hash_password(pw: str) -> str:
    salt = os.urandom(16)
    return f"{salt.hex()}${hashlib.scrypt(pw.encode(), salt=salt, n=2**14, r=8, p=1).hex()}"


def verify_password(pw: str, stored: str) -> bool:
    salt, h = stored.split("$")
    return hmac.compare_digest(hashlib.scrypt(pw.encode(), salt=bytes.fromhex(salt), n=2**14, r=8, p=1).hex(), h)


def make_token(username: str, role: str) -> str:
    body = base64.urlsafe_b64encode(json.dumps(
        {"u": username, "r": role, "e": int(time.time()) + get_settings().session_hours * 3600}).encode()).decode()
    return f"{body}.{hmac.new(_key(), body.encode(), hashlib.sha256).hexdigest()}"


def read_token(token: str) -> dict | None:
    try:
        body, sig = token.split(".")
        if not hmac.compare_digest(sig, hmac.new(_key(), body.encode(), hashlib.sha256).hexdigest()):
            return None
        d = json.loads(base64.urlsafe_b64decode(body))
        return d if d["e"] > time.time() else None
    except (ValueError, KeyError):
        return None


COOKIE = "starr_session"


def current_user(request: Request) -> dict:
    d = read_token(request.cookies.get(COOKIE, "")) or read_token(request.headers.get("authorization", "").removeprefix("Bearer "))
    if not d:
        raise HTTPException(401, "Sign in to continue")
    if d["r"] == "viewer" and not viewer_may(request.method, request.url.path):
        raise HTTPException(403, "The demo account can only look")
    return {"username": d["u"], "role": d["r"]}


def viewer_may(method: str, path: str) -> bool:
    """The demo login is public, so it reads the screens and asks the assistant. It changes nothing and takes no bulk copies."""
    if method == "GET":
        return not path.endswith(("/original", "/export.csv"))
    return method == "POST" and path.endswith("/assistant")


def supervisor(user: dict = Depends(current_user)) -> dict:
    if user["role"] != "supervisor":
        raise HTTPException(403, "Only a supervisor can do this")
    return user
