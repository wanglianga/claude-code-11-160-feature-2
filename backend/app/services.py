"""业务操作层：路由与一键演示编排共用，保证演示走的是真实协议逻辑。"""
from __future__ import annotations

from datetime import datetime

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import continuity as cy
from .models import (
    Confirmation,
    ContinuityException,
    ContinuityRequirement,
    SetupChange,
    ShootDay,
    Shot,
    Take,
    User,
)


class ServiceError(HTTPException):
    def __init__(self, status_code: int, detail: str, payload: dict | None = None):
        super().__init__(status_code=status_code, detail=detail)
        self.payload = payload or {}


def add_confirmation(
    db: Session,
    day: ShootDay,
    req: ContinuityRequirement,
    user: User,
    result: str,
    note: str = "",
    image_url: str | None = None,
    when: datetime | None = None,
) -> Confirmation:
    if result not in ("confirmed", "mismatch"):
        raise ServiceError(422, "确认结果必须是 confirmed 或 mismatch")
    c = Confirmation(
        day_id=day.id,
        requirement_id=req.id,
        user_id=user.id,
        result=result,
        note=note or "",
        image_url=image_url,
        evidence_kind="on_site",
    )
    if when is not None:
        c.created_at = when
    db.add(c)
    db.flush()
    cy.log_event(
        db, "confirmation",
        f"{user.display_name} 对 {req.code}《{req.title}》提交 {result}",
        actor_id=user.id, day_id=day.id,
        payload={"requirement_id": req.id, "result": result},
    )
    return c


def register_change(
    db: Session,
    day: ShootDay,
    actor: User,
    *,
    kind: str,
    title: str,
    description: str = "",
    before_desc: str = "",
    after_desc: str = "",
    asset_id: int | None = None,
    requirement_id: int | None = None,
    occurred_at: datetime | None = None,
    registered_at: datetime | None = None,
    reported_late: bool = False,
    found_note: str = "",
) -> dict:
    reg_at = registered_at or datetime.now()
    occ_at = occurred_at or reg_at
    ch = SetupChange(
        day_id=day.id,
        asset_id=asset_id,
        requirement_id=requirement_id,
        registered_by=actor.id,
        kind=kind,
        title=title,
        description=description,
        before_desc=before_desc,
        after_desc=after_desc,
        occurred_at=occ_at,
        registered_at=reg_at,
        reported_late=reported_late,
        found_note=found_note,
    )
    db.add(ch)
    db.flush()

    req_ids = cy.affected_requirement_ids(db, ch)
    shot_ids = cy.affected_shot_ids(db, req_ids)

    flagged_take_ids: list[int] = []
    if reported_late:
        # 漏报补登：登记时刻之前已经开拍的受影响条次全部列待复核（含已停机），并补现场说明。
        for take in list(db.scalars(
            select(Take).where(Take.day_id == day.id, Take.shot_id.in_(shot_ids))
        ).all() if shot_ids else []):
            if take.started_at <= reg_at:
                note = found_note or (
                    f"发现漏报变化「{title}」（实际发生 {occ_at:%H:%M}，补登 {reg_at:%H:%M}）；"
                    f"该条次受影响，需复核连续性并补现场说明。"
                )
                cy.mark_take_pending(db, take, note, kind="late_report", author_id=actor.id)
                flagged_take_ids.append(take.id)
    else:
        # 预先登记/正常登记：与变化时间重叠的在拍条次立即列待复核。
        for take in cy.takes_overlapping_change(db, day.id, ch, shot_ids):
            note = (
                f"拍摄期间发生变化「{title}」（{before_desc or '旧布置'} → {after_desc or '新布置'}），"
                f"条次画面可能包含变化，需复核。"
            )
            cy.mark_take_pending(db, take, note, kind="on_site", author_id=actor.id)
            flagged_take_ids.append(take.id)

    cy.log_event(
        db, "setup_change",
        f"{actor.display_name} 登记变化「{title}」，传播影响要求 {len(req_ids)} 项、镜头 {len(shot_ids)} 个",
        actor_id=actor.id, day_id=day.id,
        payload={
            "change_id": ch.id, "affected_requirement_ids": req_ids,
            "affected_shot_ids": shot_ids, "flagged_take_ids": flagged_take_ids,
            "reported_late": reported_late,
        },
    )
    db.flush()
    return {
        "change": ch,
        "affected_requirement_ids": req_ids,
        "affected_shot_ids": shot_ids,
        "flagged_take_ids": flagged_take_ids,
    }


def start_take(db: Session, shot: Shot, day: ShootDay, user: User,
               started_at: datetime | None = None) -> Take:
    open_take = cy.open_take_of_day(db, day.id)
    if open_take is not None:
        raise ServiceError(
            409,
            f"拍摄日已有未停机条次 {open_take.code}（开机于 {open_take.started_at:%H:%M}）；"
            "请先停机并记录，再开下一条。未停机条次不会自动算成功。",
            payload={"open_take_id": open_take.id},
        )

    evaluation = cy.evaluate_shot(db, day.id, shot)
    if not evaluation["can_start"]:
        raise ServiceError(
            409,
            "开拍许可未通过：仍有必需连续性项无当前有效确认，且无覆盖该镜头的精确例外。",
            payload={"evaluation": evaluation},
        )

    existing = list(db.scalars(
        select(Take).where(Take.shot_id == shot.id)
    ).all())
    take_no = len(existing) + 1
    used_exceptions = [
        {
            "requirement_id": it["requirement"].id,
            "requirement_code": it["requirement"].code,
            "requirement_title": it["requirement"].title,
            "exception_id": it["exception"].id,
            "exception_reason": it["exception"].reason,
        }
        for it in evaluation["items"] if it["covered_by_exception"]
    ]
    take = Take(
        shot_id=shot.id,
        day_id=day.id,
        take_no=take_no,
        code=f"{shot.code}-T{take_no}",
        operator_id=user.id,
        started_at=started_at or datetime.now(),
        status="recording",
        exception_snapshot=used_exceptions,
    )
    db.add(take)
    db.flush()
    cy.log_event(
        db, "take_start", f"{user.display_name} 开机 {take.code}",
        actor_id=user.id, day_id=day.id,
        payload={"take_id": take.id, "exceptions": used_exceptions},
    )
    return take


def stop_take(db: Session, take: Take, user: User, *,
              actual_performance: str = "", usable_range: str = "",
              deviation: str = "", verdict: str = "recorded",
              stopped_at: datetime | None = None) -> Take:
    if take.status != "recording":
        raise ServiceError(409, f"条次 {take.code} 已停机，记录不可覆盖；如需重拍请新建条次。")
    if verdict not in ("recorded", "usable", "retake", "failed"):
        raise ServiceError(422, "verdict 非法")
    take.stopped_at = stopped_at or datetime.now()
    take.status = "stopped"
    take.actual_performance = actual_performance
    take.usable_range = usable_range
    take.deviation = deviation
    take.verdict = verdict

    # 停机时再做一次变化时间窗核对：拍摄区间内若有影响本镜头的变化，自动转待复核。
    shot = db.get(Shot, take.shot_id)
    if shot is not None:
        req_ids = [r.id for r in cy.shot_requirements(db, shot)]
        for ch in list(db.scalars(
            select(SetupChange).where(SetupChange.day_id == take.day_id)
        ).all()):
            affected = set(cy.affected_requirement_ids(db, ch))
            if affected & set(req_ids):
                hit_window = take.started_at <= (ch.occurred_at or ch.registered_at) <= take.stopped_at
                if hit_window and take.review_status == "normal":
                    note = f"停机核对：拍摄区间内登记/发生变化「{ch.title}」，条次转待复核。"
                    cy.mark_take_pending(db, take, note, kind="system", author_id=user.id)
                    break

    cy.add_field_note(
        db, take.day_id, take.id, user.id, "on_site",
        f"场记记录｜实际表演：{actual_performance or '（未填写）'}；"
        f"可用范围：{usable_range or '（未填写）'}；偏差：{deviation or '无'}；判定：{verdict}。",
    )
    cy.log_event(
        db, "take_stop", f"{user.display_name} 停机 {take.code}（判定 {verdict}）",
        actor_id=user.id, day_id=take.day_id, payload={"take_id": take.id, "verdict": verdict},
    )
    return take


def add_take_note(db: Session, take: Take, user: User, content: str, kind: str = "on_site") -> None:
    if not content.strip():
        raise ServiceError(422, "现场说明内容不能为空")
    cy.add_field_note(db, take.day_id, take.id, user.id, kind, content.strip())
    cy.log_event(db, "take_note", f"{user.display_name} 为 {take.code} 补充现场说明",
                 actor_id=user.id, day_id=take.day_id, payload={"take_id": take.id})


def review_take(db: Session, take: Take, user: User, action: str, note: str = "") -> Take:
    if action == "clear":
        take.review_status = "cleared"
        label = "复核通过"
    elif action == "reshoot":
        take.review_status = "reshoot"
        take.verdict = "retake"
        label = "决定补拍（原条次保留）"
    else:
        raise ServiceError(422, "复核动作必须是 clear 或 reshoot")
    text = f"连续性复核（{user.display_name}）：{label}。{note or ''}".strip()
    take.review_note = (take.review_note + "\n" if take.review_note else "") + text
    cy.add_field_note(db, take.day_id, take.id, user.id, "review", text)
    cy.log_event(db, "take_review", f"{take.code} → {label}",
                 actor_id=user.id, day_id=take.day_id, payload={"take_id": take.id, "action": action})
    return take


def approve_exception(db: Session, shot: Shot, req: ContinuityRequirement,
                       director: User, reason: str, scope_note: str = "") -> ContinuityException:
    reason = (reason or "").strip()
    if len(reason) < 10:
        raise ServiceError(422, "例外必须写明具体理由（至少 10 个字），且仅限指定镜头与要求。")
    ex = ContinuityException(
        shot_id=shot.id,
        requirement_id=req.id,
        director_id=director.id,
        reason=reason,
        scope_note=scope_note or f"仅覆盖镜头 {shot.code} 的要求 {req.code}，不延伸至其他镜头/场次。",
    )
    db.add(ex)
    db.flush()
    cy.log_event(
        db, "exception_approve",
        f"{director.display_name} 批准有限例外：{shot.code} × {req.code}；理由：{reason}",
        actor_id=director.id, day_id=None,
        payload={"exception_id": ex.id, "shot_id": shot.id, "requirement_id": req.id},
    )
    return ex


def revoke_exception(db: Session, ex: ContinuityException, user: User, reason: str = "") -> None:
    ex.status = "revoked"
    ex.revoked_at = datetime.now()
    ex.revoke_reason = reason or "导演/助理撤销"
    cy.log_event(db, "exception_revoke", f"撤销例外 #{ex.id}（{ex.shot_id}×{ex.requirement_id}）",
                 actor_id=user.id, payload={"exception_id": ex.id})


def move_shot(db: Session, shot: Shot, scene_id: int, state_id: int, user: User) -> Shot:
    from .models import Scene, StoryState

    scene = db.get(Scene, scene_id)
    state = db.get(StoryState, state_id)
    if scene is None or state is None or state.scene_id != scene_id:
        raise ServiceError(422, "目标场次/剧情状态不存在或不匹配")
    old = (shot.scene_id, shot.state_id)
    shot.scene_id = scene_id
    shot.state_id = state_id
    cy.log_event(
        db, "shot_move",
        f"{user.display_name} 将镜头 {shot.code} 从 场次{old[0]}/状态{old[1]} 改到 {scene.code}/{state.code}",
        actor_id=user.id,
        payload={"shot_id": shot.id, "old": list(old), "new": [scene_id, state_id]},
    )
    return shot
