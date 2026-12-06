"""连续性复核协议（采用“绑定复用 + 变化失效”协议）。

协议要点（系统内唯一执行的协议）：
1. 每条连续性要求绑定 场次 × 剧情状态 × 实物资产；部门对“本拍摄日实际布置”逐项确认，
   确认是当天的现场断言，不跨拍摄日沿用——不拿“昨天最后一次布置”猜今天。
2. 部门先登记变化(SetupChange)；变化按 Asset 传播到所有绑定该资产的要求
   （同一道具跨场共用也会一起失效），变化登记时间之后的确认才是当前有效确认。
3. 同一要求取每位部门成员“最新一条有效确认”；多人最新表态互相矛盾 → disputed（冲突）。
4. 开拍前对镜头适用的全部要求逐一求值：confirmed，或存在精确到 镜头×要求 的有效例外，
   才允许开拍。复用的是“仍有效的绑定确认”，不是旧照片/旧观察；没有新确认就不计新观察。
5. 漏报变化被发现后，受影响已拍条次列 pending_review 并补现场说明；原条次记录保留，
   补拍一律新建 Take。系统不会因为绿灯反证实物没动。
"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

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

# 要求状态
ST_PENDING = "pending"        # 当天尚无有效确认
ST_CONFIRMED = "confirmed"     # 所有相关部门最新表态一致为符合
ST_MISMATCH = "mismatch"      # 最新表态一致为不符
ST_DISPUTED = "disputed"      # 两人/多人对同一要求给出相反最新确认
ST_STALE = "stale"            # 有确认但被之后登记的变化失效，尚未重新确认

STATUS_LABELS = {
    ST_PENDING: "待确认",
    ST_CONFIRMED: "已确认",
    ST_MISMATCH: "部门报不符",
    ST_DISPUTED: "确认冲突",
    ST_STALE: "变化后待核",
}


def log_event(db: Session, action: str, detail: str = "", actor_id: int | None = None,
              day_id: int | None = None, payload: dict | None = None) -> None:
    from .models import EventLog

    db.add(EventLog(
        action=action, detail=detail, actor_id=actor_id, day_id=day_id,
        payload=payload or {},
    ))


def changes_affecting_requirement(db: Session, day_id: int, req: ContinuityRequirement):
    """返回本拍摄日内传播到该要求的变化登记（直接指向要求，或指向其绑定资产）。"""
    stmt = select(SetupChange).where(SetupChange.day_id == day_id)
    changes = list(db.scalars(stmt.order_by(SetupChange.registered_at, SetupChange.id)).all())
    result = []
    for ch in changes:
        if ch.requirement_id == req.id:
            result.append(ch)
        elif ch.asset_id is not None and req.asset_id is not None and ch.asset_id == req.asset_id:
            result.append(ch)
    return result


def latest_change_cutoff(db: Session, day_id: int, req: ContinuityRequirement) -> datetime | None:
    changes = changes_affecting_requirement(db, day_id, req)
    if not changes:
        return None
    return max(ch.registered_at for ch in changes)


def requirement_state(db: Session, day_id: int, req: ContinuityRequirement) -> dict:
    """计算某要求在某拍摄日的当前确认状态与有效确认明细。"""
    cutoff = latest_change_cutoff(db, day_id, req)
    confirmations = list(db.scalars(
        select(Confirmation)
        .where(Confirmation.day_id == day_id, Confirmation.requirement_id == req.id)
        .order_by(Confirmation.created_at, Confirmation.id)
    ).all())

    valid = [c for c in confirmations if cutoff is None or c.created_at >= cutoff]
    superseded = len(confirmations) - len(valid)

    # 每位用户只取其最新一条“有效窗口内”确认作为当前表态
    latest_by_user: dict[int, Confirmation] = {}
    for c in valid:
        latest_by_user[c.user_id] = c  # 已按时间升序，后者覆盖

    people = []
    for uid, c in latest_by_user.items():
        u = db.get(User, uid)
        people.append({
            "user_id": uid,
            "user_name": u.display_name if u else f"用户{uid}",
            "username": u.username if u else "",
            "role": u.role if u else "",
            "dept": u.dept if u else None,
            "result": c.result,
            "note": c.note,
            "image_url": c.image_url,
            "evidence_kind": c.evidence_kind,
            "created_at": c.created_at.isoformat(),
            "id": c.id,
        })

    results = {p["result"] for p in people}
    if not people:
        status = ST_STALE if cutoff is not None and confirmations else ST_PENDING
    elif len(results) == 1:
        status = ST_CONFIRMED if "confirmed" in results else ST_MISMATCH
    else:
        status = ST_DISPUTED

    return {
        "requirement_id": req.id,
        "status": status,
        "status_label": STATUS_LABELS[status],
        "cutoff": cutoff.isoformat() if cutoff else None,
        "valid_count": len(valid),
        "superseded_count": superseded,
        "people": people,
        "change_count": len(changes_affecting_requirement(db, day_id, req)),
    }


def applicable_exception(db: Session, shot: Shot, req: ContinuityRequirement) -> ContinuityException | None:
    """例外仅在 同一镜头 × 同一要求 且镜头当前仍属于该要求的场次/状态 时有效。

    镜头改场后，旧例外因为场次/状态不再匹配而自动失效——例外不能跟着镜头漂到别的场次。
    """
    ex = db.scalar(
        select(ContinuityException)
        .where(
            ContinuityException.shot_id == shot.id,
            ContinuityException.requirement_id == req.id,
            ContinuityException.status == "active",
        )
        .order_by(ContinuityException.id.desc())
    )
    if ex is None:
        return None
    if shot.scene_id != req.scene_id or shot.state_id != req.state_id:
        return None
    return ex


def shot_requirements(db: Session, shot: Shot) -> list[ContinuityRequirement]:
    return list(db.scalars(
        select(ContinuityRequirement)
        .where(
            ContinuityRequirement.scene_id == shot.scene_id,
            ContinuityRequirement.state_id == shot.state_id,
            ContinuityRequirement.active.is_(True),
        )
        .order_by(ContinuityRequirement.sort_order, ContinuityRequirement.id)
    ).all())


def evaluate_shot(db: Session, day_id: int, shot: Shot) -> dict:
    """开拍许可求值：全部适用要求当前有效，或被精确例外覆盖。"""
    items = []
    blockers = []
    exception_count = 0
    for req in shot_requirements(db, shot):
        state = requirement_state(db, day_id, req)
        ex = applicable_exception(db, shot, req)
        covered_by_exception = ex is not None
        ok = state["status"] == ST_CONFIRMED or covered_by_exception
        if covered_by_exception:
            exception_count += 1
        item = {
            "requirement": req,
            "state": state,
            "exception": ex,
            "covered": ok,
            "covered_by_exception": covered_by_exception,
        }
        items.append(item)
        if not ok:
            blockers.append({
                "requirement_id": req.id,
                "code": req.code,
                "title": req.title,
                "category": req.category,
                "owner_dept": req.owner_dept,
                "status": state["status"],
                "status_label": state["status_label"],
            })
    return {
        "shot_id": shot.id,
        "can_start": len(blockers) == 0,
        "required_count": len(items),
        "confirmed_count": sum(
            1 for it in items if it["state"]["status"] == ST_CONFIRMED and not it["covered_by_exception"]
        ),
        "exception_count": exception_count,
        "blockers": blockers,
        "items": items,
    }


def affected_requirement_ids(db: Session, change: SetupChange) -> list[int]:
    """变化传播：直接目标 + 同资产绑定的全部要求（跨场次/跨状态）。"""
    ids: set[int] = set()
    if change.requirement_id:
        ids.add(change.requirement_id)
    if change.asset_id:
        for req in db.scalars(
            select(ContinuityRequirement).where(ContinuityRequirement.asset_id == change.asset_id)
        ).all():
            ids.add(req.id)
    return sorted(ids)


def affected_shot_ids(db: Session, req_ids: list[int]) -> list[int]:
    """这些要求当前所属 场次×状态 下的镜头。"""
    if not req_ids:
        return []
    reqs = list(db.scalars(
        select(ContinuityRequirement).where(ContinuityRequirement.id.in_(req_ids))
    ).all())
    keys = {(r.scene_id, r.state_id) for r in reqs}
    shot_ids: set[int] = set()
    for scene_id, state_id in keys:
        for shot in db.scalars(
            select(Shot).where(Shot.scene_id == scene_id, Shot.state_id == state_id)
        ).all():
            shot_ids.add(shot.id)
    return sorted(shot_ids)


def open_take_of_day(db: Session, day_id: int) -> Take | None:
    return db.scalar(
        select(Take).where(Take.day_id == day_id, Take.status == "recording").order_by(Take.id.desc())
    )


def takes_overlapping_change(db: Session, day_id: int, change: SetupChange, shot_ids: list[int]) -> list[Take]:
    """拍摄时间与变化实际发生时间重叠、且镜头受影响的条次（含正在开拍的条次）。"""
    if not shot_ids:
        return []
    takes = list(db.scalars(
        select(Take).where(Take.day_id == day_id, Take.shot_id.in_(shot_ids))
    ).all())
    hit = []
    for t in takes:
        end = t.stopped_at or datetime.max
        start = t.started_at
        # 区间重叠：[start, end] 与变化发生时刻附近（取 occurred_at 单点 + 登记时刻兜底）
        for moment in (change.occurred_at, change.registered_at):
            if start <= moment <= end:
                hit.append(t)
                break
    return hit


def add_field_note(db: Session, day_id: int, take_id: int | None, author_id: int,
                   kind: str, content: str) -> None:
    from .models import FieldNote

    db.add(FieldNote(day_id=day_id, take_id=take_id, author_id=author_id,
                     kind=kind, content=content))


def mark_take_pending(db: Session, take: Take, note: str, kind: str = "late_report",
                      author_id: int | None = None) -> None:
    """把条次列入待复核并追加现场说明；不改动任何已记录的表演/偏差内容。"""
    if take.review_status == "normal":
        take.review_status = "pending_review"
    take.review_note = (take.review_note + "\n" if take.review_note else "") + note
    add_field_note(db, take.day_id, take.id, author_id or take.operator_id or 1, kind, note)
