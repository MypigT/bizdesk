"""登录鉴权：PBKDF2 密码 + 无状态 HMAC Token（单机版够用，不引第三方库）。"""

import base64
import hashlib
import hmac
import json
import secrets
import time

from fastapi import Depends, Header, HTTPException

from . import config, db

_ITER = 200_000


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, _ITER)
    return base64.b64encode(salt).decode() + "$" + base64.b64encode(dk).decode()


def verify_password(password: str, stored: str) -> bool:
    try:
        s, d = stored.split("$")
        dk = hashlib.pbkdf2_hmac("sha256", password.encode(), base64.b64decode(s), _ITER)
        return hmac.compare_digest(dk, base64.b64decode(d))
    except Exception:
        return False


def _sign(payload: str) -> str:
    return hmac.new(config.SECRET.encode(), payload.encode(), hashlib.sha256).hexdigest()


def create_token(user_id: int, username: str, role: str) -> str:
    body = json.dumps({"uid": user_id, "u": username, "r": role, "exp": int(time.time()) + config.TOKEN_TTL})
    b64 = base64.urlsafe_b64encode(body.encode()).decode().rstrip("=")
    return f"{b64}.{_sign(b64)}"


def decode_token(token: str) -> dict:
    try:
        b64, sig = token.split(".")
        if not hmac.compare_digest(sig, _sign(b64)):
            raise ValueError("bad signature")
        data = json.loads(base64.urlsafe_b64decode(b64 + "=" * (-len(b64) % 4)))
        if data.get("exp", 0) < time.time():
            raise ValueError("expired")
        return data
    except Exception:
        raise HTTPException(status_code=401, detail="登录已过期，请重新登录")


def current_user(authorization: str = Header(default="")) -> dict:
    token = authorization.removeprefix("Bearer ").strip()
    if not token:
        raise HTTPException(status_code=401, detail="未登录")
    return decode_token(token)


def require_admin(user: dict = Depends(current_user)) -> dict:
    if user.get("r") != "admin":
        raise HTTPException(status_code=403, detail="需要管理员权限")
    return user


def login(username: str, password: str) -> dict:
    row = db.one("SELECT * FROM users WHERE username=?", (username,))
    if not row or row["status"] != 0 or not verify_password(password, row["password"]):
        raise HTTPException(status_code=400, detail="用户名或密码错误")
    return {
        "token": create_token(row["id"], row["username"], row["role"]),
        "user": {"id": row["id"], "username": row["username"], "nickname": row["nickname"], "role": row["role"]},
    }
