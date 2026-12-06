"""拍摄日看板、部门确认、变化登记、连续性例外。"""
from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import serializers as ser
from .. import services, views
from ..db import get_db
from ..deps import current_user, require_roles
from ..models import (
    Confirmation,
    ContinuityException,
    ContinuityRequirement,
    SetupChange,
    ShootDay,
    Shot,
    User,
)

router = APIRouter(prefix="/api", tags=["board"])


def _parse_dt(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        raise HTTPException(422, f"时间格式非法：{value}（需 ISO 格式）")


# ---------------- 看板 / 待办 / 回看 ----------------
@router.get("/board")
def board(day_id: int | None = None, shot_id: int | None = None,
          db: Session = Depends(get_db), _: User = Depends(current_user)):
    day = db.get(ShootDay, day_id) if day_id else views.get_active_day(db)
    if day is None:
        raise HTTPException(404, "拍摄日不存在")
    return views.build_board(db, day.id, shot_id)


@router.get("/todos")
def todos(day_id: int | None = None, db: Session = Depends(get_db),
          user: User = Depends(current_user)):
    day = db.get(ShootDay, day_id) if day_id else views.get_active_day(db)
    return views.todos_for_user(db, day.id, user)


@router.get("/review")
def review(day_id: int | None = None, db: Session = Depends(get_db),
           _: User = Depends(current_user)):
    day = db.get(ShootDay, day_id) if day_id else views.get_active_day(db)
    return views.build_review(db, day.id)


# ---------------- 部门逐项确认 ----------------
class ConfirmIn(BaseModel):
    day_id: int
    requirement_id: int
    result: str  # confirmed / mismatch
    note: str = ""
    image_url: str | None = None


@router.post("/confirmations")
def create_confirmation(body: ConfirmIn, db: Session = Depends(get_db),
                       user: User = Depends(current_user)):
    day = db.get(ShootDay, body.day_id)
    req = db.get(ContinuityRequirement, body.requirement_id)
    if not day or not req:
        raise HTTPException(404, "拍摄日或连续性要求不存在")
    if body.result not in ("confirmed", "mismatch"):
        raise HTTPException(422, "result 仅支持 confirmed / mismatch")
    # 部门权限：只能确认本部门负责的要求；导演助理可代各部门协调确认；导演只读+例外。
    if user.role not in ("ad",) and req.owner_dept != user.role:
        raise HTTPException(
            403,
            f"该要求责任部门为「{req.owner_dept}」，当前账号角色「{user.role}」不能提交确认；"
            "导演可通过例外流程处理。",
        )
    c = services.add_confirmation(db, day, req, user, body.result, body.note, body.image_url)
    db.commit()
    db.refresh(c)
    return {
        "confirmation": ser.confirmation_out(c, db),
        "requirement_state": ser.requirement_out(req, db, day.id)["state"],
    }


@router.get("/confirmations")
def list_confirmations(day_id: int, requirement_id: int | None = None,
                       db: Session = Depends(get_db), _: User = Depends(current_user)):
    stmt = select(Confirmation).where(Confirmation.day_id == day_id)
    if requirement_id:
        stmt = stmt.where(Confirmation.requirement_id == requirement_id)
    rows = db.scalars(
        stmt.order_by(Confirmation.created_at.desc(), Confirmation.id.desc())
    ).all()
    return [ser.confirmation_out(c, db) for c in rows]


# ---------------- 变化登记 ----------------
class ChangeIn(BaseModel):
    day_id: int
    kind: str = "adjust"
    title: str = Field(min_length=2)
    description: str = ""
    before_desc: str = ""
    after_desc: str = ""
    asset_id: int | None = None
    requirement_id: int | None = None
    occurred_at: str | None = None
    registered_at: str | None = None
    reported_late: bool = False
    found_note: str = ""


@router.post("/changes")
def create_change(body: ChangeIn, db: Session = Depends(get_db),
                  user: User = Depends(current_user)):
    day = db.get(ShootDay, body.day_id)
    if not day:
        raise HTTPException(404, "拍摄日不存在")
    if not body.asset_id and not body.requirement_id:
        raise HTTPException(422, "变化必须关联实物资产(asset_id)或具体要求(requirement_id)，以便传播")
    # 变化登记由部门（道具/服装/场记）或助理发起
    if user.role not in ("ad", "props", "wardrobe", "script"):
        raise HTTPException(403, "当前角色不能登记现场变化")
    try:
        result = services.register_change(
            db, day, user,
            kind=body.kind, title=body.title, description=body.description,
            before_desc=body.before_desc, after_desc=body.after_desc,
            asset_id=body.asset_id, requirement_id=body.requirement_id,
            occurred_at=_parse_dt(body.occurred_at), registered_at=_parse_dt(body.registered_at),
            reported_late=body.reported_late, found_note=body.found_note,
        )
        db.commit()
    except services.ServiceError as e:
        db.rollback()
        raise HTTPException(status_code=e.status_code, detail=e.detail)
    ch = result["change"]
    return {
        "change": ser.change_out(ch, db),
        "affected_requirement_ids": result["affected_requirement_ids"],
        "affected_shot_ids": result["affected_shot_ids"],
        "flagged_take_ids": result["flagged_take_ids"],
    }


@router.get("/changes")
def list_changes(day_id: int, db: Session = Depends(get_db), _: User = Depends(current_user)):
    rows = db.scalars(
        select(SetupChange).where(SetupChange.day_id == day_id)
        .order_by(SetupChange.registered_at.desc(), SetupChange.id.desc())
    ).all()
    return [ser.change_out(c, db) for c in rows]


# ---------------- 导演有限例外 ----------------
class ExceptionIn(BaseModel):
    shot_id: int
    requirement_id: int
    reason: str = Field(min_length=10)
    scope_note: str = ""


@router.post("/exceptions")
def create_exception(body: ExceptionIn, db: Session = Depends(get_db),
                     director: User = Depends(require_roles("director"))):
    shot = db.get(Shot, body.shot_id)
    req = db.get(ContinuityRequirement, body.requirement_id)
    if not shot or not req:
        raise HTTPException(404, "镜头或要求不存在")
    if shot.scene_id != req.scene_id or shot.state_id != req.state_id:
        raise HTTPException(
            422,
            "例外只能批准给该镜头当前所属场次/状态下的要求；镜头改场后旧例外自动失效，需重新批准。",
        )
    ex = services.approve_exception(db, shot, req, director, body.reason, body.scope_note)
    db.commit()
    db.refresh(ex)
    return ser.exception_out(ex, db)


@router.get("/exceptions")
def list_exceptions(day_id: int | None = None, db: Session = Depends(get_db),
                    _: User = Depends(current_user)):
    rows = list(db.scalars(select(ContinuityException).order_by(ContinuityException.id.desc())).all())
    return [ser.exception_out(e, db) for e in rows]


class RevokeIn(BaseModel):
    reason: str = ""


@router.post("/exceptions/{ex_id}/revoke")
def revoke_exception(ex_id: int, body: RevokeIn, db: Session = Depends(get_db),
                     user: User = Depends(require_roles("director", "ad"))):
    ex = db.get(ContinuityException, ex_id)
    if not ex:
        raise HTTPException(404, "例外不存在")
    if ex.status != "active":
        raise HTTPException(409, "该例外已撤销")
    services.revoke_exception(db, ex, user, body.reason)
    db.commit()
    return ser.exception_out(ex, db)
