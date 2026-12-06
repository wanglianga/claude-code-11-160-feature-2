"""认证：本地多账号登录（演示账号均为 123456）。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..deps import authenticate, create_token, current_user
from ..db import get_db
from ..models import User
from .. import serializers as ser

router = APIRouter(prefix="/api/auth", tags=["auth"])


class LoginIn(BaseModel):
    username: str
    password: str


@router.post("/login")
def login(body: LoginIn, db: Session = Depends(get_db)):
    user = authenticate(db, body.username, body.password)
    if user is None:
        raise HTTPException(status_code=401, detail="用户名或密码错误（演示账号密码均为 123456）")
    token = create_token(db, user)
    return {"ok": True, "token": token, "user": ser.user_out(user)}


@router.get("/me")
def me(user: User = Depends(current_user)):
    return ser.user_out(user)
