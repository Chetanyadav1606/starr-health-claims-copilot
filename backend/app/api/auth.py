import time
from collections import defaultdict, deque

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.config import get_settings
from ..core.db import get_db
from ..core.security import COOKIE, current_user, hash_password, make_token, verify_password
from ..models import User
from ..services import audit

router = APIRouter(prefix="/api/auth", tags=["auth"])
_attempts: dict[str, deque] = defaultdict(deque)
_DUMMY = hash_password("not-a-real-password")


class Login(BaseModel):
    username: str
    password: str


@router.post("/login")
def login(body: Login, request: Request, response: Response, db: Session = Depends(get_db)):
    key = f"{request.client.host if request.client else ''}|{body.username.lower()}"
    q = _attempts[key]
    while q and q[0] < time.time() - 300:
        q.popleft()
    if len(q) >= 8:
        raise HTTPException(429, "Too many attempts. Wait five minutes and try again.")
    u = db.scalar(select(User).where(User.username == body.username.strip().lower()))
    if not verify_password(body.password, u.password_hash if u else _DUMMY) or not u:
        q.append(time.time())
        audit.record("login_failed", actor=body.username[:60])
        raise HTTPException(401, "Username or password is wrong")
    q.clear()
    s = get_settings()
    response.set_cookie(COOKIE, make_token(u.username, u.role), max_age=s.session_hours * 3600, httponly=True,
                        samesite="strict", secure=s.env == "production")
    audit.record("login", actor=u.username)
    return {"username": u.username, "role": u.role}


@router.post("/logout")
def logout(response: Response):
    response.delete_cookie(COOKIE)
    return {"ok": True}


@router.get("/me")
def me(user: dict = Depends(current_user)):
    return user


def _demo() -> tuple[str, str] | None:
    name, _, pw = get_settings().demo_login.partition(":")
    return (name.strip().lower(), pw.strip()) if name.strip() and pw.strip() else None


@router.get("/demo")
def demo(db: Session = Depends(get_db)):
    """The public look-only login for the sign-in page. Never returns an account that can change anything."""
    d = _demo()
    u = db.scalar(select(User).where(User.username == d[0])) if d else None
    if not u or u.role != "viewer":
        return {"username": None, "password": None}
    return {"username": d[0], "password": d[1]}


def bootstrap(db: Session):
    """Create the first accounts from STARR_BOOTSTRAP_USERS=user:password:role,... Existing users are untouched."""
    for spec in filter(None, get_settings().bootstrap_users.split(",")):
        name, pw, role = (spec.strip().split(":") + ["officer"])[:3]
        if role not in ("officer", "supervisor") or len(pw) < 10:
            raise RuntimeError(f"Bootstrap user {name}: role must be officer/supervisor and the password at least 10 characters")
        if not db.scalar(select(User).where(User.username == name.lower())):
            db.add(User(username=name.lower(), password_hash=hash_password(pw), role=role))
    if d := _demo():
        u = db.scalar(select(User).where(User.username == d[0]))
        if not u:
            db.add(User(username=d[0], password_hash=hash_password(d[1]), role="viewer"))
        elif u.role == "viewer" and not verify_password(d[1], u.password_hash):
            u.password_hash = hash_password(d[1])  # the setting is what the page shows, so the account follows it
    db.commit()
