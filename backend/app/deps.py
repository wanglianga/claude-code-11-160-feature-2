"""FastAPI 认证与角色依赖。"""
from __future__ import annotations

from datetime import datetime, timedelta

from fastapi import Depends, Header, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import settings
from .db import get_db
from .models import AuthToken, User
from .security import new_token


def create_token(db: Session, user: User) -> str:
    token = new_token()
    db.add(
        AuthToken(
            token=token,
            user_id=user.id,
            expires_at=datetime.now() + timedelta(days=settings.token_ttl_days),
        )
    )
    db.commit()
    return token


def current_user(
    authorization: str | None = Header(default=None),
    x_auth_token: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> User:
    token = ""
    if authorization and authorization.startswith("Bearer "):
        token = authorization[len("Bearer ") :].strip()
    elif x_auth_token:
        token = x_auth_token.strip()
    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="未登录")
    row = db.get(AuthToken, token)
    if row is None or row.expires_at < datetime.now():
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="登录已失效，请重新登录")
    user = db.get(User, row.user_id)
    if user is None or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="账号不可用")
    return user


def require_roles(*roles: str):
    def checker(user: User = Depends(current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"当前角色「{user.role}」无权执行此操作，需要：{ '/'.join(roles) }",
            )
        return user

    return checker


def authenticate(db: Session, username: str, password: str) -> User | None:
    from .security import verify_password

    user = db.scalar(select(User).where(User.username == username.strip()))
    if user is None:
        return None
    if not verify_password(password, user.password_salt, user.password_hash):
        return None
    return user
