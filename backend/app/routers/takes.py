"""场记条次：开机（许可校验）、停机记录、现场说明、连续性复核。"""
from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import serializers as ser
from .. import services
from ..db import get_db
from ..deps import current_user, require_roles
from ..models import ShootDay, Shot, Take, User

router = APIRouter(prefix="/api/takes", tags=["takes"])

# 开机/停机仅场记与导演助理可操作（导演可看、可批准例外，不代场记开停机）
OPERATOR_ROLES = ("script", "ad")


def _dt(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        raise HTTPException(422, f"时间格式非法：{value}")


class StartIn(BaseModel):
    day_id: int
    started_at: str | None = None


class StopIn(BaseModel):
    actual_performance: str = ""
    usable_range: str = ""
    deviation: str = ""
    verdict: str = "recorded"
    stopped_at: str | None = None


class NoteIn(BaseModel):
    content: str
    kind: str = "on_site"


class ReviewIn(BaseModel):
    action: str  # clear / reshoot
    note: str = ""


@router.get("")
def list_takes(day_id: int | None = None, shot_id: int | None = None,
               review_status: str | None = None, db: Session = Depends(get_db),
               _: User = Depends(current_user)):
    stmt = select(Take).order_by(Take.started_at.desc(), Take.id.desc())
    if day_id:
        stmt = stmt.where(Take.day_id == day_id)
    if shot_id:
        stmt = stmt.where(Take.shot_id == shot_id)
    if review_status:
        stmt = stmt.where(Take.review_status == review_status)
    return [ser.take_out(t, db) for t in db.scalars(stmt).all()]


@router.get("/{take_id}")
def get_take(take_id: int, db: Session = Depends(get_db), _: User = Depends(current_user)):
    take = db.get(Take, take_id)
    if not take:
        raise HTTPException(404, "条次不存在")
    return ser.take_out(take, db)


@router.post("/shots/{shot_id}/start")
def start_take(shot_id: int, body: StartIn, db: Session = Depends(get_db),
               user: User = Depends(require_roles(*OPERATOR_ROLES))):
    shot = db.get(Shot, shot_id)
    day = db.get(ShootDay, body.day_id)
    if not shot or not day:
        raise HTTPException(404, "镜头或拍摄日不存在")
    try:
        take = services.start_take(db, shot, day, user, started_at=_dt(body.started_at))
        db.commit()
        db.refresh(take)
    except services.ServiceError as e:
        db.rollback()
        # 错误详情中附带与前端看板一致的、已序列化的评估结果（不能直接放 ORM 对象）
        safe_evaluation = None
        try:
            safe_evaluation = ser.shot_out(shot, db, body.day_id)["evaluation"]
        except Exception:  # pragma: no cover
            safe_evaluation = None
        detail = {
            "message": e.detail,
            "evaluation": safe_evaluation,
            "open_take_id": (e.payload or {}).get("open_take_id"),
        }
        raise HTTPException(status_code=e.status_code, detail=detail)
    return ser.take_out(take, db)


@router.post("/{take_id}/stop")
def stop_take(take_id: int, body: StopIn, db: Session = Depends(get_db),
              user: User = Depends(require_roles(*OPERATOR_ROLES))):
    take = db.get(Take, take_id)
    if not take:
        raise HTTPException(404, "条次不存在")
    try:
        take = services.stop_take(
            db, take, user,
            actual_performance=body.actual_performance, usable_range=body.usable_range,
            deviation=body.deviation, verdict=body.verdict, stopped_at=_dt(body.stopped_at),
        )
        db.commit()
        db.refresh(take)
    except services.ServiceError as e:
        db.rollback()
        raise HTTPException(status_code=e.status_code, detail=e.detail)
    return ser.take_out(take, db)


@router.post("/{take_id}/notes")
def add_note(take_id: int, body: NoteIn, db: Session = Depends(get_db),
             user: User = Depends(current_user)):
    take = db.get(Take, take_id)
    if not take:
        raise HTTPException(404, "条次不存在")
    try:
        services.add_take_note(db, take, user, body.content, body.kind)
        db.commit()
        db.refresh(take)
    except services.ServiceError as e:
        db.rollback()
        raise HTTPException(status_code=e.status_code, detail=e.detail)
    return ser.take_out(take, db)


@router.post("/{take_id}/review")
def review_take(take_id: int, body: ReviewIn, db: Session = Depends(get_db),
                user: User = Depends(require_roles("script", "ad", "director"))):
    take = db.get(Take, take_id)
    if not take:
        raise HTTPException(404, "条次不存在")
    try:
        take = services.review_take(db, take, user, body.action, body.note)
        db.commit()
        db.refresh(take)
    except services.ServiceError as e:
        db.rollback()
        raise HTTPException(status_code=e.status_code, detail=e.detail)
    return ser.take_out(take, db)
