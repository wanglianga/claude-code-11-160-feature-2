"""聚合视图：拍摄日看板、部门待办、故事顺序衔接回看。"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import continuity as cy
from . import serializers as ser
from .models import (
    Scene,
    ShootDay,
    Shot,
    Take,
    User,
)


def get_active_day(db: Session) -> ShootDay:
    day = db.scalar(
        select(ShootDay).where(ShootDay.status == "active").order_by(ShootDay.id.desc())
    )
    if day is None:
        day = db.scalar(select(ShootDay).order_by(ShootDay.id.desc()))
    if day is None:
        raise ValueError("尚无拍摄日，请先初始化种子数据")
    return day


def list_days(db: Session) -> list[ShootDay]:
    return list(db.scalars(select(ShootDay).order_by(ShootDay.id.desc())).all())


def build_board(db: Session, day_id: int, shot_id: int | None = None) -> dict:
    day = db.get(ShootDay, day_id)
    if day is None:
        raise KeyError("拍摄日不存在")

    shot_stmt = select(Shot).order_by(Shot.planned_order, Shot.id)
    shots = list(db.scalars(shot_stmt).all())
    if shot_id:
        shots = [s for s in shots if s.id == shot_id]

    shot_cards = [ser.shot_out(s, db, day_id) for s in shots]

    # 冲突项与待复核条次
    disputed = []
    all_reqs = []
    for s in shots:
        for it in cy.evaluate_shot(db, day_id, s)["items"]:
            req = it["requirement"]
            all_reqs.append(req)
            if it["state"]["status"] == cy.ST_DISPUTED:
                disputed.append({
                    "requirement": ser.requirement_out(req, db, day_id),
                    "shot_ids": [x.id for x in shots if x.scene_id == req.scene_id and x.state_id == req.state_id],
                })

    pending_takes = list(db.scalars(
        select(Take).where(Take.day_id == day_id, Take.review_status == "pending_review")
        .order_by(Take.id)
    ).all())
    recording = cy.open_take_of_day(db, day_id)

    # 部门待办：当天所有非 confirmed 要求（按责任部门）+ 场记复核待办
    req_todos = []
    seen = set()
    for req in all_reqs:
        if req.id in seen:
            continue
        seen.add(req.id)
        st = cy.requirement_state(db, day_id, req)
        if st["status"] != cy.ST_CONFIRMED:
            req_todos.append({
                "requirement_id": req.id,
                "code": req.code,
                "title": req.title,
                "category": req.category,
                "owner_dept": req.owner_dept,
                "scene_code": db.get(Scene, req.scene_id).code,
                "state_label": _state_label(db, req.state_id),
                "status": st["status"],
                "status_label": st["status_label"],
            })

    return {
        "day": ser.day_out(day),
        "shots": shot_cards,
        "disputed": disputed,
        "pending_takes": [ser.take_out(t, db) for t in pending_takes],
        "recording_take": ser.take_out(recording, db) if recording else None,
        "requirement_todos": req_todos,
        "stats": {
            "shot_count": len(shots),
            "take_count": len(list(db.scalars(select(Take).where(Take.day_id == day_id)).all())),
            "recording_count": 1 if recording else 0,
            "pending_review_count": len(pending_takes),
            "disputed_count": len({d["requirement"]["id"] for d in disputed}),
            "todo_count": len(req_todos),
        },
    }


def _state_label(db: Session, state_id: int) -> str:
    from .models import StoryState

    st = db.get(StoryState, state_id)
    return st.label if st else ""


def todos_for_user(db: Session, day_id: int, user: User) -> dict:
    board = build_board(db, day_id)
    if user.role in ("ad", "director"):
        req_todos = board["requirement_todos"]
    else:
        req_todos = [t for t in board["requirement_todos"] if t["owner_dept"] == user.role]
    review_todos = board["pending_takes"] if user.role in ("script", "ad", "director") else []
    return {
        "user": ser.user_out(user),
        "requirement_todos": req_todos,
        "review_todos": review_todos,
        "recording_take": board["recording_take"],
        "counts": {
            "requirement": len(req_todos),
            "review": len(review_todos),
        },
    }


def build_review(db: Session, day_id: int) -> dict:
    """按故事顺序组织 场次→剧情状态→镜头→条次，并给出衔接判定；另附实际拍摄顺序。"""
    scenes = list(db.scalars(select(Scene).order_by(Scene.story_order)).all())
    nodes = []
    for scene in scenes:
        states = sorted(scene.states, key=lambda x: x.story_order)
        for state in states:
            shots = list(db.scalars(
                select(Shot)
                .where(Shot.scene_id == scene.id, Shot.state_id == state.id)
                .order_by(Shot.planned_order, Shot.id)
            ).all())
            shot_nodes = []
            node_best = None
            for shot in shots:
                takes = list(db.scalars(
                    select(Take).where(Take.shot_id == shot.id, Take.day_id == day_id)
                    .order_by(Take.take_no, Take.id)
                ).all())
                take_outs = [ser.take_out(t, db) for t in takes]
                usable = [
                    t for t in takes
                    if t.status == "stopped" and t.review_status in ("normal", "cleared")
                    and t.verdict in ("usable", "recorded")
                ]
                has_pending = any(t.review_status == "pending_review" for t in takes)
                has_failed = any(t.verdict == "failed" for t in takes)
                has_exception = any(t.exception_snapshot for t in takes)
                if usable:
                    node_best = usable[-1]
                shot_nodes.append({
                    "shot": ser.shot_out(shot),
                    "takes": take_outs,
                    "usable_count": len(usable),
                    "has_pending": has_pending,
                    "has_failed": has_failed,
                    "has_exception": has_exception,
                })
            if not shots:
                continue
            node_has_pending = any(
                t["review_status"] == "pending_review"
                for sn in shot_nodes for t in sn["takes"]
            )
            if node_best is None:
                chain_status = "missing"  # 尚无可用条次
            elif node_has_pending:
                chain_status = "review"
            else:
                chain_status = "connected"
            nodes.append({
                "scene_id": scene.id,
                "scene_code": scene.code,
                "scene_title": scene.title,
                "story_order": scene.story_order,
                "location": scene.location,
                "time_label": scene.time_label,
                "reference_image": scene.reference_image,
                "state_id": state.id,
                "state_code": state.code,
                "state_label": state.label,
                "state_description": state.description,
                "chain_status": chain_status,
                "shots": shot_nodes,
            })

    # 实际拍摄顺序（按开机时间），标注其故事位置，直观体现倒序拍摄
    day_takes = list(db.scalars(
        select(Take).where(Take.day_id == day_id).order_by(Take.started_at, Take.id)
    ).all())
    shoot_order = [ser.take_out(t, db) for t in day_takes]

    connected = sum(1 for n in nodes if n["chain_status"] == "connected")
    review = sum(1 for n in nodes if n["chain_status"] == "review")
    missing = sum(1 for n in nodes if n["chain_status"] == "missing")
    return {
        "day_id": day_id,
        "story_nodes": nodes,
        "shoot_order": shoot_order,
        "summary": {
            "node_count": len(nodes),
            "connected": connected,
            "review": review,
            "missing": missing,
            "take_count": len(day_takes),
            "pending_count": sum(1 for t in day_takes if t.review_status == "pending_review"),
            "failed_count": sum(1 for t in day_takes if t.verdict == "failed"),
        },
    }
