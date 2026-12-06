"""剧本结构与拍摄日：查询 + 导演助理编辑（编场、编镜头、维护要求）。"""
from __future__ import annotations

from datetime import date as date_cls

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import serializers as ser
from .. import continuity as cy
from ..db import get_db
from ..deps import current_user, require_roles
from ..models import (
    Asset,
    Character,
    ContinuityRequirement,
    Scene,
    ShootDay,
    Shot,
    StoryState,
    User,
)
from .. import services

router = APIRouter(prefix="/api/meta", tags=["meta"])


# ---------------- 请求模型 ----------------
class SceneIn(BaseModel):
    code: str
    title: str
    story_order: int
    location: str = ""
    time_label: str = ""
    synopsis: str = ""
    script_text: str = ""
    reference_image: str | None = None


class ScenePatch(BaseModel):
    title: str | None = None
    story_order: int | None = None
    location: str | None = None
    time_label: str | None = None
    synopsis: str | None = None
    script_text: str | None = None
    reference_image: str | None = None


class StateIn(BaseModel):
    code: str
    label: str
    story_order: int = 1
    description: str = ""


class StatePatch(BaseModel):
    label: str | None = None
    story_order: int | None = None
    description: str | None = None


class RequirementIn(BaseModel):
    scene_id: int
    state_id: int
    code: str
    category: str
    title: str
    detail: str = ""
    owner_dept: str
    sort_order: int = 0
    reference_image: str | None = None
    character_id: int | None = None
    asset_id: int | None = None


class RequirementPatch(BaseModel):
    title: str | None = None
    detail: str | None = None
    category: str | None = None
    owner_dept: str | None = None
    sort_order: int | None = None
    active: bool | None = None
    reference_image: str | None = None
    asset_id: int | None = None
    character_id: int | None = None
    state_id: int | None = None


class ShotIn(BaseModel):
    scene_id: int
    state_id: int
    code: str
    seq: int = 1
    shot_size: str = "中景"
    description: str = ""
    planned_order: int = 0


class ShotPatch(BaseModel):
    code: str | None = None
    seq: int | None = None
    shot_size: str | None = None
    description: str | None = None
    planned_order: int | None = None
    status: str | None = None
    scene_id: int | None = None
    state_id: int | None = None


class DayIn(BaseModel):
    date: str | None = None
    label: str
    note: str = ""


# ---------------- 查询 ----------------
@router.get("/script")
def get_script(db: Session = Depends(get_db), _: User = Depends(current_user)):
    scenes = list(db.scalars(select(Scene).order_by(Scene.story_order)).all())
    characters = list(db.scalars(select(Character).order_by(Character.id)).all())
    assets = list(db.scalars(select(Asset).order_by(Asset.id)).all())
    days = list(db.scalars(select(ShootDay).order_by(ShootDay.id.desc())).all())
    return {
        "scenes": [ser.scene_out(s) for s in scenes],
        "characters": [ser.character_out(c) for c in characters],
        "assets": [ser.asset_out(a) for a in assets],
        "days": [ser.day_out(d) for d in days],
    }


@router.get("/days")
def list_days(db: Session = Depends(get_db), _: User = Depends(current_user)):
    return [ser.day_out(d) for d in db.scalars(select(ShootDay).order_by(ShootDay.id.desc())).all()]


# ---------------- 场次 ----------------
@router.post("/scenes")
def create_scene(body: SceneIn, db: Session = Depends(get_db),
                 user: User = Depends(require_roles("ad"))):
    if db.scalar(select(Scene).where(Scene.code == body.code)):
        raise HTTPException(409, f"场次编号 {body.code} 已存在")
    if db.scalar(select(Scene).where(Scene.story_order == body.story_order)):
        raise HTTPException(409, f"故事顺序 {body.story_order} 已被其他场次占用")
    scene = Scene(**body.model_dump())
    db.add(scene)
    db.commit()
    db.refresh(scene)
    return ser.scene_out(scene)


@router.patch("/scenes/{scene_id}")
def patch_scene(scene_id: int, body: ScenePatch, db: Session = Depends(get_db),
                _: User = Depends(require_roles("ad"))):
    scene = db.get(Scene, scene_id)
    if not scene:
        raise HTTPException(404, "场次不存在")
    for k, v in body.model_dump(exclude_none=True).items():
        setattr(scene, k, v)
    db.commit()
    db.refresh(scene)
    return ser.scene_out(scene)


@router.post("/scenes/{scene_id}/states")
def create_state(scene_id: int, body: StateIn, db: Session = Depends(get_db),
                 _: User = Depends(require_roles("ad"))):
    scene = db.get(Scene, scene_id)
    if not scene:
        raise HTTPException(404, "场次不存在")
    if db.scalar(select(StoryState).where(StoryState.scene_id == scene_id, StoryState.code == body.code)):
        raise HTTPException(409, "该场次下已存在同代码剧情状态")
    st = StoryState(scene_id=scene_id, **body.model_dump())
    db.add(st)
    db.commit()
    db.refresh(st)
    return ser.state_out(st)


@router.patch("/states/{state_id}")
def patch_state(state_id: int, body: StatePatch, db: Session = Depends(get_db),
                _: User = Depends(require_roles("ad"))):
    st = db.get(StoryState, state_id)
    if not st:
        raise HTTPException(404, "剧情状态不存在")
    for k, v in body.model_dump(exclude_none=True).items():
        setattr(st, k, v)
    db.commit()
    db.refresh(st)
    return ser.state_out(st)


# ---------------- 连续性要求 ----------------
@router.post("/requirements")
def create_requirement(body: RequirementIn, db: Session = Depends(get_db),
                       _: User = Depends(require_roles("ad"))):
    if not db.get(Scene, body.scene_id) or not db.get(StoryState, body.state_id):
        raise HTTPException(404, "场次或剧情状态不存在")
    if db.scalar(select(ContinuityRequirement).where(
            ContinuityRequirement.scene_id == body.scene_id,
            ContinuityRequirement.state_id == body.state_id,
            ContinuityRequirement.code == body.code)):
        raise HTTPException(409, "该状态下要求编号已存在")
    req = ContinuityRequirement(**body.model_dump())
    db.add(req)
    db.commit()
    db.refresh(req)
    return ser.requirement_out(req)


@router.patch("/requirements/{req_id}")
def patch_requirement(req_id: int, body: RequirementPatch, db: Session = Depends(get_db),
                      user: User = Depends(require_roles("ad"))):
    req = db.get(ContinuityRequirement, req_id)
    if not req:
        raise HTTPException(404, "连续性要求不存在")
    data = body.model_dump(exclude_none=True)
    # 若改状态，必须与目标场次匹配
    if "state_id" in data:
        st = db.get(StoryState, data["state_id"])
        if not st:
            raise HTTPException(404, "目标剧情状态不存在")
        data["scene_id"] = st.scene_id
    for k, v in data.items():
        setattr(req, k, v)
    db.commit()
    db.refresh(req)
    return ser.requirement_out(req)


# ---------------- 镜头 ----------------
@router.post("/shots")
def create_shot(body: ShotIn, db: Session = Depends(get_db),
                _: User = Depends(require_roles("ad"))):
    scene = db.get(Scene, body.scene_id)
    state = db.get(StoryState, body.state_id)
    if not scene or not state or state.scene_id != body.scene_id:
        raise HTTPException(404, "场次/剧情状态不匹配")
    if db.scalar(select(Shot).where(Shot.code == body.code)):
        raise HTTPException(409, f"镜头编号 {body.code} 已存在")
    shot = Shot(**body.model_dump())
    db.add(shot)
    db.commit()
    db.refresh(shot)
    return ser.shot_out(shot)


@router.patch("/shots/{shot_id}")
def patch_shot(shot_id: int, body: ShotPatch, db: Session = Depends(get_db),
               user: User = Depends(require_roles("ad"))):
    shot = db.get(Shot, shot_id)
    if not shot:
        raise HTTPException(404, "镜头不存在")
    data = body.model_dump(exclude_none=True)
    move_scene = data.pop("scene_id", None)
    move_state = data.pop("state_id", None)
    if move_scene is not None or move_state is not None:
        services.move_shot(
            db, shot,
            move_scene if move_scene is not None else shot.scene_id,
            move_state if move_state is not None else shot.state_id,
            user,
        )
    for k, v in data.items():
        setattr(shot, k, v)
    db.commit()
    db.refresh(shot)
    return ser.shot_out(shot, db)


# ---------------- 拍摄日 ----------------
@router.post("/days")
def create_day(body: DayIn, db: Session = Depends(get_db),
               _: User = Depends(require_roles("ad"))):
    day = ShootDay(date=body.date or date_cls.today().isoformat(), label=body.label, note=body.note)
    db.add(day)
    db.commit()
    db.refresh(day)
    return ser.day_out(day)


@router.post("/days/{day_id}/activate")
def activate_day(day_id: int, db: Session = Depends(get_db),
                  _: User = Depends(require_roles("ad"))):
    day = db.get(ShootDay, day_id)
    if not day:
        raise HTTPException(404, "拍摄日不存在")
    for d in db.scalars(select(ShootDay).where(ShootDay.status == "active")).all():
        d.status = "closed"
    day.status = "active"
    db.commit()
    return ser.day_out(day)


@router.post("/days/{day_id}/close")
def close_day(day_id: int, db: Session = Depends(get_db),
              _: User = Depends(require_roles("ad"))):
    day = db.get(ShootDay, day_id)
    if not day:
        raise HTTPException(404, "拍摄日不存在")
    open_take = cy.open_take_of_day(db, day_id)
    if open_take:
        raise HTTPException(409, f"还有未停机条次 {open_take.code}，不能关闭拍摄日；请先停机。")
    day.status = "closed"
    db.commit()
    return ser.day_out(day)
