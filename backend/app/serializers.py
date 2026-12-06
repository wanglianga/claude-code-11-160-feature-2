"""ORM → 前端字典序列化。"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import continuity as cy
from .models import (
    AdrAudition,
    AdrLine,
    AdrRecording,
    AdrSelection,
    AdrSession,
    AdrTask,
    AdrTextApproval,
    AdrWindowApproval,
    Asset,
    Confirmation,
    ContinuityException,
    ContinuityRequirement,
    FieldNote,
    Scene,
    SetupChange,
    ShootDay,
    Shot,
    StoryState,
    Take,
    User,
    Character,
)


def user_out(u: User) -> dict:
    return {
        "id": u.id,
        "username": u.username,
        "display_name": u.display_name,
        "role": u.role,
        "dept": u.dept,
    }


def character_out(c: Character) -> dict:
    return {"id": c.id, "code": c.code, "name": c.name, "profile": c.profile}


def asset_out(a: Asset) -> dict:
    return {
        "id": a.id,
        "code": a.code,
        "name": a.name,
        "kind": a.kind,
        "owner_dept": a.owner_dept,
        "shared": a.shared,
        "description": a.description,
        "reference_image": a.reference_image,
    }


def state_out(s: StoryState) -> dict:
    return {
        "id": s.id,
        "scene_id": s.scene_id,
        "code": s.code,
        "label": s.label,
        "story_order": s.story_order,
        "description": s.description,
    }


def requirement_out(r: ContinuityRequirement, db: Session | None = None, day_id: int | None = None) -> dict:
    data = {
        "id": r.id,
        "scene_id": r.scene_id,
        "state_id": r.state_id,
        "code": r.code,
        "category": r.category,
        "title": r.title,
        "detail": r.detail,
        "owner_dept": r.owner_dept,
        "sort_order": r.sort_order,
        "active": r.active,
        "reference_image": r.reference_image,
        "character_id": r.character_id,
        "asset_id": r.asset_id,
        "asset": asset_out(r.asset) if r.asset else None,
        "character": character_out(r.character) if r.character else None,
    }
    if db is not None and day_id is not None:
        data["state"] = cy.requirement_state(db, day_id, r)
    return data


def scene_out(s: Scene, db: Session | None = None, day_id: int | None = None) -> dict:
    return {
        "id": s.id,
        "code": s.code,
        "title": s.title,
        "story_order": s.story_order,
        "location": s.location,
        "time_label": s.time_label,
        "synopsis": s.synopsis,
        "script_text": s.script_text,
        "reference_image": s.reference_image,
        "states": [state_out(x) for x in sorted(s.states, key=lambda x: x.story_order)],
        "requirements": [
            requirement_out(r, db, day_id)
            for r in sorted(s.requirements, key=lambda x: (x.sort_order, x.id))
        ],
    }


def day_out(d: ShootDay) -> dict:
    return {
        "id": d.id,
        "date": d.date,
        "label": d.label,
        "status": d.status,
        "note": d.note,
        "created_at": d.created_at.isoformat(),
    }


def shot_out(s: Shot, db: Session | None = None, day_id: int | None = None) -> dict:
    data = {
        "id": s.id,
        "scene_id": s.scene_id,
        "state_id": s.state_id,
        "code": s.code,
        "seq": s.seq,
        "shot_size": s.shot_size,
        "description": s.description,
        "planned_order": s.planned_order,
        "status": s.status,
        "created_at": s.created_at.isoformat(),
        "scene_code": s.scene.code if s.scene else None,
        "scene_title": s.scene.title if s.scene else None,
        "scene_story_order": s.scene.story_order if s.scene else None,
        "state_label": s.state.label if s.state else None,
        "state_code": s.state.code if s.state else None,
    }
    if db is not None and day_id is not None:
        ev = cy.evaluate_shot(db, day_id, s)
        # 把评估结果中的 ORM 对象转为纯字典，保证 HTTP JSON 输出稳定
        ev["items"] = [
            {
                "requirement": requirement_out(it["requirement"]),
                "state": it["state"],
                "exception": exception_out(it["exception"], db) if it["exception"] else None,
                "covered": it["covered"],
                "covered_by_exception": it["covered_by_exception"],
            }
            for it in ev["items"]
        ]
        data["evaluation"] = ev
    return data


def confirmation_out(c: Confirmation, db: Session) -> dict:
    u = db.get(User, c.user_id)
    return {
        "id": c.id,
        "day_id": c.day_id,
        "requirement_id": c.requirement_id,
        "user_id": c.user_id,
        "user_name": u.display_name if u else f"用户{c.user_id}",
        "role": u.role if u else "",
        "dept": u.dept if u else None,
        "result": c.result,
        "note": c.note,
        "image_url": c.image_url,
        "evidence_kind": c.evidence_kind,
        "created_at": c.created_at.isoformat(),
    }


def change_out(c: SetupChange, db: Session) -> dict:
    u = db.get(User, c.registered_by)
    asset = db.get(Asset, c.asset_id) if c.asset_id else None
    req = db.get(ContinuityRequirement, c.requirement_id) if c.requirement_id else None
    return {
        "id": c.id,
        "day_id": c.day_id,
        "asset_id": c.asset_id,
        "asset_name": asset.name if asset else None,
        "requirement_id": c.requirement_id,
        "requirement_title": req.title if req else None,
        "registered_by": c.registered_by,
        "registered_by_name": u.display_name if u else f"用户{c.registered_by}",
        "kind": c.kind,
        "title": c.title,
        "description": c.description,
        "before_desc": c.before_desc,
        "after_desc": c.after_desc,
        "occurred_at": c.occurred_at.isoformat(),
        "registered_at": c.registered_at.isoformat(),
        "reported_late": c.reported_late,
        "found_note": c.found_note,
        "affected_requirement_ids": cy.affected_requirement_ids(db, c),
    }


def exception_out(e: ContinuityException, db: Session) -> dict:
    director = db.get(User, e.director_id)
    shot = db.get(Shot, e.shot_id)
    req = db.get(ContinuityRequirement, e.requirement_id)
    applies = False
    if shot and req:
        applies = cy.applicable_exception(db, shot, req) is not None
    return {
        "id": e.id,
        "shot_id": e.shot_id,
        "shot_code": shot.code if shot else None,
        "shot_description": shot.description if shot else None,
        "requirement_id": e.requirement_id,
        "requirement_code": req.code if req else None,
        "requirement_title": req.title if req else None,
        "scene_code": (db.get(Scene, req.scene_id).code if req and db.get(Scene, req.scene_id) else None),
        "director_id": e.director_id,
        "director_name": director.display_name if director else None,
        "reason": e.reason,
        "scope_note": e.scope_note,
        "status": e.status,
        "applies_now": applies and e.status == "active",
        "created_at": e.created_at.isoformat(),
        "revoked_at": e.revoked_at.isoformat() if e.revoked_at else None,
        "revoke_reason": e.revoke_reason,
    }


def note_out(n: FieldNote, db: Session) -> dict:
    u = db.get(User, n.author_id)
    return {
        "id": n.id,
        "day_id": n.day_id,
        "take_id": n.take_id,
        "author_id": n.author_id,
        "author_name": u.display_name if u else f"用户{n.author_id}",
        "kind": n.kind,
        "content": n.content,
        "created_at": n.created_at.isoformat(),
    }


def take_out(t: Take, db: Session) -> dict:
    shot = db.get(Shot, t.shot_id) if t.shot_id else None
    day = db.get(ShootDay, t.day_id)
    op = db.get(User, t.operator_id) if t.operator_id else None
    return {
        "id": t.id,
        "shot_id": t.shot_id,
        "day_id": t.day_id,
        "take_no": t.take_no,
        "code": t.code,
        "operator_id": t.operator_id,
        "operator_name": op.display_name if op else None,
        "started_at": t.started_at.isoformat(),
        "stopped_at": t.stopped_at.isoformat() if t.stopped_at else None,
        "status": t.status,
        "actual_performance": t.actual_performance,
        "usable_range": t.usable_range,
        "deviation": t.deviation,
        "verdict": t.verdict,
        "review_status": t.review_status,
        "review_note": t.review_note,
        "exception_snapshot": t.exception_snapshot or [],
        "created_at": t.created_at.isoformat(),
        "shot_code": shot.code if shot else None,
        "shot_description": shot.description if shot else None,
        "shot_size": shot.shot_size if shot else None,
        "scene_id": shot.scene_id if shot else None,
        "scene_code": (db.get(Scene, shot.scene_id).code if shot else None),
        "scene_title": (db.get(Scene, shot.scene_id).title if shot else None),
        "story_order": (db.get(Scene, shot.scene_id).story_order if shot else None),
        "state_id": shot.state_id if shot else None,
        "state_label": (db.get(StoryState, shot.state_id).label if shot else None),
        "day_date": day.date if day else None,
        "notes": [note_out(n, db) for n in sorted(t.notes, key=lambda x: x.created_at)],
    }


# ==================== 台词补录（ADR） =================

def adr_recording_out(r: AdrRecording, db: Session, viewer: User | None = None) -> dict:
    actor = db.get(User, r.actor_id)
    checker = db.get(User, r.checked_by) if r.checked_by else None
    session = db.get(AdrSession, r.session_id)
    audition_count = len(list(db.scalars(
        select(AdrAudition).where(AdrAudition.recording_id == r.id)
    ).all()))
    auditioned_by_me = False
    if viewer is not None:
        auditioned_by_me = db.scalar(
            select(AdrAudition).where(
                AdrAudition.recording_id == r.id, AdrAudition.editor_id == viewer.id)
        ) is not None
    return {
        "id": r.id,
        "line_id": r.line_id,
        "session_id": r.session_id,
        "seg_no": session.seg_no if session else None,
        "actor_id": r.actor_id,
        "actor_name": actor.display_name if actor else f"用户{r.actor_id}",
        "take_no": r.take_no,
        "content": r.content,
        "duration_ms": r.duration_ms,
        "text_version": r.text_version,
        "check_status": r.check_status,
        "checked_by_name": checker.display_name if checker else None,
        "checked_at": r.checked_at.isoformat() if r.checked_at else None,
        "check_note": r.check_note,
        "check_words": r.check_words,
        "check_duration": r.check_duration,
        "check_join": r.check_join,
        "needs_recheck": r.needs_recheck,
        "audition_count": audition_count,
        "auditioned_by_me": auditioned_by_me,
        "created_at": r.created_at.isoformat(),
    }


def adr_selection_out(s: AdrSelection, db: Session) -> dict:
    editor = db.get(User, s.editor_id)
    superseder = db.get(User, s.superseded_by) if s.superseded_by else None
    rec = db.get(AdrRecording, s.recording_id)
    rec_actor = db.get(User, rec.actor_id) if rec else None
    rec_session = db.get(AdrSession, rec.session_id) if rec else None
    return {
        "id": s.id,
        "line_id": s.line_id,
        "recording_id": s.recording_id,
        "editor_id": s.editor_id,
        "editor_name": editor.display_name if editor else f"用户{s.editor_id}",
        "reason": s.reason,
        "status": s.status,
        "content_snapshot": s.content_snapshot,
        "needs_recheck": s.needs_recheck,
        "created_at": s.created_at.isoformat(),
        "superseded_by_name": superseder.display_name if superseder else None,
        "superseded_at": s.superseded_at.isoformat() if s.superseded_at else None,
        "supersede_reason": s.supersede_reason,
        "recording_brief": {
            "take_no": rec.take_no if rec else None,
            "duration_ms": rec.duration_ms if rec else None,
            "seg_no": rec_session.seg_no if rec_session else None,
            "actor_name": rec_actor.display_name if rec_actor else None,
            "check_status": rec.check_status if rec else None,
        },
    }


def adr_line_out(line: AdrLine, db: Session, viewer: User | None = None) -> dict:
    from . import adr_service as adr_svc

    ch = db.get(Character, line.character_id)
    take = db.get(Take, line.source_take_id)
    shot = db.get(Shot, take.shot_id) if take else None
    scene = db.get(Scene, shot.scene_id) if shot else None
    actor = db.get(User, line.assigned_actor_id) if line.assigned_actor_id else None
    approver = db.get(User, line.approved_by) if line.approved_by else None
    win_confirmer = db.get(User, line.window_confirmed_by) if line.window_confirmed_by else None

    # 接词提示：同任务内前后句的当前目标词（逐句起录时接词靠提示复建）
    siblings = sorted(
        [x for x in db.scalars(select(AdrLine).where(AdrLine.task_id == line.task_id)).all()],
        key=lambda x: x.seq,
    )
    idx = next((i for i, x in enumerate(siblings) if x.id == line.id), -1)
    join_prev = siblings[idx - 1].current_text if idx > 0 else None
    join_next = siblings[idx + 1].current_text if 0 <= idx < len(siblings) - 1 else None

    cur = adr_svc.current_selection(db, line.id)
    recs = list(db.scalars(
        select(AdrRecording).where(AdrRecording.line_id == line.id).order_by(AdrRecording.id)
    ).all())
    return {
        "id": line.id,
        "task_id": line.task_id,
        "seq": line.seq,
        "character_id": line.character_id,
        "character_name": ch.name if ch else None,
        "character_code": ch.code if ch else None,
        "original_text": line.original_text,
        "current_text": line.current_text,
        "text_version": line.text_version,
        "reason": line.reason,
        "original_duration_ms": line.original_duration_ms,
        "window_min_ms": line.window_min_ms,
        "window_max_ms": line.window_max_ms,
        "window_confirmed": line.window_confirmed_by is not None,
        "window_confirmed_by_name": win_confirmer.display_name if win_confirmer else None,
        "window_confirmed_at": line.window_confirmed_at.isoformat() if line.window_confirmed_at else None,
        "source_take_id": line.source_take_id,
        "source_take_code": take.code if take else None,
        "source_shot_code": shot.code if shot else None,
        "source_scene_code": scene.code if scene else None,
        "source_ref": line.source_ref,
        "assigned_actor_id": line.assigned_actor_id,
        "assigned_actor_name": actor.display_name if actor else None,
        "approval_status": line.approval_status,
        "approved_by_name": approver.display_name if approver else None,
        "approved_at": line.approved_at.isoformat() if line.approved_at else None,
        "approval_note": line.approval_note,
        "stage": adr_svc.line_stage(db, line),
        "join_prev": join_prev,
        "join_next": join_next,
        "recordings": [adr_recording_out(r, db, viewer) for r in recs],
        "current_selection": adr_selection_out(cur, db) if cur else None,
        "created_at": line.created_at.isoformat(),
    }


def adr_task_out(task: AdrTask, db: Session, *, with_lines: bool = False,
                 viewer: User | None = None) -> dict:
    from . import adr_service as adr_svc

    take = db.get(Take, task.take_id)
    shot = db.get(Shot, take.shot_id) if take else None
    scene = db.get(Scene, task.scene_id)
    creator = db.get(User, task.created_by)
    lines = sorted(task.lines, key=lambda x: x.seq)
    sessions = list(db.scalars(
        select(AdrSession).where(AdrSession.task_id == task.id)).all())
    all_recs = [r for line in lines for r in line.recordings]
    progress = {
        "lines": len(lines),
        "approved": sum(1 for l in lines if l.approval_status == "approved"),
        "withdrawn": sum(1 for l in lines if l.approval_status == "withdrawn"),
        "pending": sum(1 for l in lines if l.approval_status == "pending"),
        "selected": 0,
        "recheck": 0,
        "recordings": len(all_recs),
        "sessions": len(sessions),
        "actors": len({s.actor_id for s in sessions}),
    }
    for line in lines:
        cur = adr_svc.current_selection(db, line.id)
        if cur is not None:
            if cur.needs_recheck:
                progress["recheck"] += 1
            else:
                progress["selected"] += 1
    data = {
        "id": task.id,
        "code": task.code,
        "title": task.title,
        "day_id": task.day_id,
        "take_id": task.take_id,
        "take_code": take.code if take else None,
        "shot_code": shot.code if shot else None,
        "scene_id": task.scene_id,
        "scene_code": scene.code if scene else None,
        "scene_title": scene.title if scene else None,
        "mode": task.mode,
        "reason": task.reason,
        "status": task.status,
        "prep_seconds": task.prep_seconds,
        "actor_reports": task.actor_reports or [],
        "created_by_name": creator.display_name if creator else None,
        "created_at": task.created_at.isoformat(),
        "completed_at": task.completed_at.isoformat() if task.completed_at else None,
        "completion_note": task.completion_note,
        "progress": progress,
        "completion_missing": adr_svc.completion_missing(db, task) if task.status == "open" else [],
    }
    if with_lines:
        data["lines"] = [adr_line_out(l, db, viewer) for l in lines]
        data["panel"] = adr_svc.organization_panel(db, task)
        data["replacement_list"] = adr_replacement_list(task, db)
        sels = list(db.scalars(
            select(AdrSelection)
            .join(AdrLine, AdrSelection.line_id == AdrLine.id)
            .where(AdrLine.task_id == task.id)
            .order_by(AdrSelection.id.desc())
        ).all())
        data["selections_history"] = [adr_selection_out(s, db) for s in sels]
        data["window_approvals"] = [adr_window_approval_out(w, db) for w in db.scalars(
            select(AdrWindowApproval)
            .join(AdrLine, AdrWindowApproval.line_id == AdrLine.id)
            .where(AdrLine.task_id == task.id)
            .order_by(AdrWindowApproval.id.desc())
        ).all()]
        data["text_approvals"] = [adr_text_approval_out(t, db) for t in db.scalars(
            select(AdrTextApproval)
            .join(AdrLine, AdrTextApproval.line_id == AdrLine.id)
            .where(AdrLine.task_id == task.id)
            .order_by(AdrTextApproval.id.desc())
        ).all()]
    return data


def adr_replacement_list(task: AdrTask, db: Session) -> list[dict]:
    """正式替换清单：仅含获准句的当前采用项；未批准/已退出句永不出现。"""
    from . import adr_service as adr_svc

    entries = []
    for line in sorted(task.lines, key=lambda x: x.seq):
        if line.approval_status != "approved":
            continue
        cur = adr_svc.current_selection(db, line.id)
        if cur is None:
            continue
        rec = db.get(AdrRecording, cur.recording_id)
        take = db.get(Take, line.source_take_id)
        shot = db.get(Shot, take.shot_id) if take else None
        scene = db.get(Scene, shot.scene_id) if shot else None
        ch = db.get(Character, line.character_id)
        entries.append({
            "line_id": line.id,
            "seq": line.seq,
            "character_name": ch.name if ch else None,
            "current_text": line.current_text,
            "window_min_ms": line.window_min_ms,
            "window_max_ms": line.window_max_ms,
            "effective": not cur.needs_recheck,
            "selection": adr_selection_out(cur, db),
            "recording": adr_recording_out(rec, db) if rec else None,
            "trace": {
                "source_take_id": line.source_take_id,
                "source_take_code": take.code if take else None,
                "source_shot_code": shot.code if shot else None,
                "source_scene_code": scene.code if scene else None,
                "source_ref": line.source_ref,
            },
        })
    return entries


def adr_window_approval_out(w: AdrWindowApproval, db: Session) -> dict:
    director = db.get(User, w.director_id)
    line = db.get(AdrLine, w.line_id)
    return {
        "id": w.id,
        "line_id": w.line_id,
        "line_seq": line.seq if line else None,
        "director_name": director.display_name if director else None,
        "old_min_ms": w.old_min_ms, "old_max_ms": w.old_max_ms,
        "new_min_ms": w.new_min_ms, "new_max_ms": w.new_max_ms,
        "reason": w.reason,
        "created_at": w.created_at.isoformat(),
    }


def adr_text_approval_out(t: AdrTextApproval, db: Session) -> dict:
    director = db.get(User, t.director_id)
    line = db.get(AdrLine, t.line_id)
    return {
        "id": t.id,
        "line_id": t.line_id,
        "line_seq": line.seq if line else None,
        "director_name": director.display_name if director else None,
        "old_text": t.old_text,
        "new_text": t.new_text,
        "reason": t.reason,
        "created_at": t.created_at.isoformat(),
    }
