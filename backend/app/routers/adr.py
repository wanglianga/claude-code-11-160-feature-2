"""台词补录（ADR）：任务/对白清单/窗口确认/批准范围/指派/录次/核查/试听/选用/撤换/改词/改窗/完成核验。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import adr_service as adr
from .. import serializers as ser
from ..db import get_db
from ..deps import current_user, require_roles
from ..models import AdrLine, AdrRecording, AdrSelection, AdrTask, Take, User
from ..services import ServiceError

router = APIRouter(prefix="/api/adr", tags=["adr"])


@router.get("/participants")
def participants(db: Session = Depends(get_db), _: User = Depends(current_user)):
    """补录协作角色清单（指派演员等下拉用）。"""
    users = list(db.scalars(select(User).where(User.is_active.is_(True))).all())

    def brief(role: str):
        return [{"id": u.id, "username": u.username, "display_name": u.display_name}
                for u in users if u.role == role]

    return {"actors": brief("actor"), "editors": brief("editor"), "sounds": brief("sound")}


def _handle(db: Session, fn):
    """统一 ServiceError 处理；选用冲突（AdrConflictError）先提交冲突留痕再 409。"""
    try:
        return fn()
    except adr.AdrConflictError as e:
        db.commit()  # 冲突尝试（status=conflicted）保留可查
        raise HTTPException(status_code=409, detail=e.detail)
    except ServiceError as e:
        db.rollback()
        raise HTTPException(status_code=e.status_code, detail=e.detail)


def _get_task(db: Session, task_id: int) -> AdrTask:
    task = db.get(AdrTask, task_id)
    if task is None:
        raise HTTPException(404, "补录任务不存在")
    return task


def _get_line(db: Session, line_id: int) -> AdrLine:
    line = db.get(AdrLine, line_id)
    if line is None:
        raise HTTPException(404, "对白句不存在")
    return line


def _get_rec(db: Session, rec_id: int) -> AdrRecording:
    rec = db.get(AdrRecording, rec_id)
    if rec is None:
        raise HTTPException(404, "录次不存在")
    return rec


# ---------------- 任务 ----------------
class LineIn(BaseModel):
    seq: int
    character_id: int
    original_text: str = Field(min_length=1)
    reason: str = ""
    original_duration_ms: int = 10000
    window_min_ms: int
    window_max_ms: int
    source_ref: str = ""


class TaskIn(BaseModel):
    take_id: int
    title: str = Field(min_length=2)
    reason: str = ""
    lines: list[LineIn]


@router.get("/tasks")
def list_tasks(day_id: int | None = None, status: str | None = None,
               db: Session = Depends(get_db), _: User = Depends(current_user)):
    stmt = select(AdrTask).order_by(AdrTask.id.desc())
    if day_id:
        stmt = stmt.where(AdrTask.day_id == day_id)
    if status:
        stmt = stmt.where(AdrTask.status == status)
    return [ser.adr_task_out(t, db) for t in db.scalars(stmt).all()]


@router.post("/tasks")
def create_task(body: TaskIn, db: Session = Depends(get_db),
                user: User = Depends(require_roles("ad"))):
    take = db.get(Take, body.take_id)
    if take is None:
        raise HTTPException(404, "原条次不存在")
    if take.status != "stopped":
        raise HTTPException(422, "只能按已停机的实际条次建立补录任务")

    def work():
        task = adr.create_task(
            db, take, user, title=body.title, reason=body.reason,
            lines=[l.model_dump() for l in body.lines],
        )
        db.commit()
        db.refresh(task)
        return ser.adr_task_out(task, db, with_lines=True, viewer=user)

    return _handle(db, work)


@router.get("/tasks/{task_id}")
def task_detail(task_id: int, db: Session = Depends(get_db),
                user: User = Depends(current_user)):
    task = _get_task(db, task_id)
    return ser.adr_task_out(task, db, with_lines=True, viewer=user)


@router.get("/tasks/{task_id}/replacement-list")
def replacement_list(task_id: int, db: Session = Depends(get_db),
                     _: User = Depends(current_user)):
    task = _get_task(db, task_id)
    return {"task_id": task.id, "code": task.code, "entries": ser.adr_replacement_list(task, db)}


class CompleteIn(BaseModel):
    note: str = ""


@router.post("/tasks/{task_id}/complete")
def complete_task(task_id: int, body: CompleteIn, db: Session = Depends(get_db),
                  user: User = Depends(require_roles("editor", "ad"))):
    task = _get_task(db, task_id)

    def work():
        t = adr.complete_task(db, task, user, note=body.note)
        db.commit()
        return ser.adr_task_out(t, db, with_lines=True, viewer=user)

    return _handle(db, work)


class ReportDoneIn(BaseModel):
    note: str = ""


@router.post("/tasks/{task_id}/report-done")
def report_done(task_id: int, body: ReportDoneIn, db: Session = Depends(get_db),
                user: User = Depends(require_roles("actor"))):
    task = _get_task(db, task_id)

    def work():
        t = adr.report_done(db, task, user, note=body.note)
        db.commit()
        return ser.adr_task_out(t, db, with_lines=True, viewer=user)

    return _handle(db, work)


# ---------------- 对白句：窗口确认 / 批准 / 退出 / 指派 / 改词 / 改窗 ----------------
class WindowConfirmIn(BaseModel):
    window_min_ms: int
    window_max_ms: int
    note: str = ""


@router.post("/lines/{line_id}/window/confirm")
def confirm_window(line_id: int, body: WindowConfirmIn, db: Session = Depends(get_db),
                   user: User = Depends(require_roles("editor"))):
    line = _get_line(db, line_id)

    def work():
        l = adr.confirm_window(db, line, user, window_min_ms=body.window_min_ms,
                               window_max_ms=body.window_max_ms, note=body.note)
        db.commit()
        return ser.adr_line_out(l, db, user)

    return _handle(db, work)


class ApproveIn(BaseModel):
    note: str = ""


@router.post("/lines/{line_id}/approve")
def approve_line(line_id: int, body: ApproveIn, db: Session = Depends(get_db),
                 user: User = Depends(require_roles("director"))):
    line = _get_line(db, line_id)

    def work():
        l = adr.approve_line(db, line, user, note=body.note)
        db.commit()
        return ser.adr_line_out(l, db, user)

    return _handle(db, work)


class WithdrawIn(BaseModel):
    reason: str = Field(min_length=4)


@router.post("/lines/{line_id}/withdraw")
def withdraw_line(line_id: int, body: WithdrawIn, db: Session = Depends(get_db),
                  user: User = Depends(require_roles("director"))):
    line = _get_line(db, line_id)

    def work():
        l = adr.withdraw_line(db, line, user, reason=body.reason)
        db.commit()
        return ser.adr_line_out(l, db, user)

    return _handle(db, work)


class AssignIn(BaseModel):
    actor_id: int


@router.post("/lines/{line_id}/assign")
def assign_actor(line_id: int, body: AssignIn, db: Session = Depends(get_db),
                 user: User = Depends(require_roles("ad"))):
    line = _get_line(db, line_id)
    actor = db.get(User, body.actor_id)
    if actor is None:
        raise HTTPException(404, "演员账号不存在")

    def work():
        l = adr.assign_actor(db, line, actor, user)
        db.commit()
        return ser.adr_line_out(l, db, user)

    return _handle(db, work)


class TextChangeIn(BaseModel):
    new_text: str = Field(min_length=1)
    reason: str = Field(min_length=4)


@router.post("/lines/{line_id}/text")
def change_text(line_id: int, body: TextChangeIn, db: Session = Depends(get_db),
                user: User = Depends(require_roles("director"))):
    line = _get_line(db, line_id)

    def work():
        l = adr.change_text(db, line, user, new_text=body.new_text, reason=body.reason)
        db.commit()
        return ser.adr_line_out(l, db, user)

    return _handle(db, work)


class WindowChangeIn(BaseModel):
    new_min_ms: int
    new_max_ms: int
    reason: str = Field(min_length=10)


@router.post("/lines/{line_id}/window/change")
def change_window(line_id: int, body: WindowChangeIn, db: Session = Depends(get_db),
                  user: User = Depends(require_roles("director"))):
    line = _get_line(db, line_id)

    def work():
        l = adr.change_window(db, line, user, new_min_ms=body.new_min_ms,
                              new_max_ms=body.new_max_ms, reason=body.reason)
        db.commit()
        return ser.adr_line_out(l, db, user)

    return _handle(db, work)


# ---------------- 录次：提交 / 核查 / 试听 ----------------
class RecordingIn(BaseModel):
    line_id: int
    content: str = Field(min_length=1)
    duration_ms: int = Field(gt=0)
    seg_no: int | None = None


@router.post("/recordings")
def submit_recording(body: RecordingIn, db: Session = Depends(get_db),
                     user: User = Depends(require_roles("actor"))):
    line = _get_line(db, body.line_id)

    def work():
        rec = adr.submit_recording(db, line, user, content=body.content,
                                   duration_ms=body.duration_ms, seg_no=body.seg_no)
        db.commit()
        return ser.adr_recording_out(rec, db, user)

    return _handle(db, work)


class CheckIn(BaseModel):
    result: str  # pass / reject
    note: str = ""
    words_note: str = ""
    duration_note: str = ""
    join_note: str = ""


@router.post("/recordings/{rec_id}/check")
def check_recording(rec_id: int, body: CheckIn, db: Session = Depends(get_db),
                    user: User = Depends(require_roles("sound"))):
    rec = _get_rec(db, rec_id)

    def work():
        r = adr.check_recording(db, rec, user, result=body.result, note=body.note,
                                words_note=body.words_note, duration_note=body.duration_note,
                                join_note=body.join_note)
        db.commit()
        return ser.adr_recording_out(r, db, user)

    return _handle(db, work)


@router.post("/recordings/{rec_id}/audition")
def audition(rec_id: int, db: Session = Depends(get_db),
             user: User = Depends(require_roles("editor"))):
    rec = _get_rec(db, rec_id)

    def work():
        adr.audition_recording(db, rec, user)
        db.commit()
        return {"ok": True, "recording_id": rec.id, "editor_id": user.id}

    return _handle(db, work)


# ---------------- 选用 / 撤换 / 回查 ----------------
class SelectIn(BaseModel):
    recording_id: int
    reason: str = Field(min_length=4)


@router.post("/lines/{line_id}/select")
def select_recording(line_id: int, body: SelectIn, db: Session = Depends(get_db),
                     user: User = Depends(require_roles("editor"))):
    line = _get_line(db, line_id)
    rec = _get_rec(db, body.recording_id)

    def work():
        sel = adr.select_recording(db, line, user, rec, reason=body.reason)
        db.commit()
        return ser.adr_selection_out(sel, db)

    return _handle(db, work)


class SupersedeIn(BaseModel):
    reason: str = Field(min_length=4)
    new_recording_id: int | None = None


@router.post("/selections/{sel_id}/supersede")
def supersede(sel_id: int, body: SupersedeIn, db: Session = Depends(get_db),
              user: User = Depends(require_roles("director"))):
    sel = db.get(AdrSelection, sel_id)
    if sel is None:
        raise HTTPException(404, "选用记录不存在")
    new_rec = None
    if body.new_recording_id is not None:
        new_rec = _get_rec(db, body.new_recording_id)

    def work():
        adr.supersede_selection(db, sel, user, reason=body.reason, new_recording=new_rec)
        db.commit()
        line = db.get(AdrLine, sel.line_id)
        return ser.adr_line_out(line, db, user)

    return _handle(db, work)


@router.get("/selections/{sel_id}/trace")
def trace(sel_id: int, db: Session = Depends(get_db), _: User = Depends(current_user)):
    """从选用回查：选用 → 录次 → 对白句 → 原条次（原画面/原声引用保留）。"""
    sel = db.get(AdrSelection, sel_id)
    if sel is None:
        raise HTTPException(404, "选用记录不存在")
    line = db.get(AdrLine, sel.line_id)
    rec = db.get(AdrRecording, sel.recording_id)
    take = db.get(Take, line.source_take_id)
    return {
        "selection": ser.adr_selection_out(sel, db),
        "recording": ser.adr_recording_out(rec, db) if rec else None,
        "line": ser.adr_line_out(line, db),
        "source_take": ser.take_out(take, db) if take else None,
    }
