"""台词补录（ADR）业务服务层：路由与一键演示共用，保证演示走真实协议逻辑。

组织方式（系统唯一实现）：**逐句独立安排**——每句独立指派所需演员、单独起录，
仅录真正要换的句，少占其他演员时间；每句接词靠前后句提示复建。
组录方案只在“组织做工对比”面板按同一口径估算展示，不作为可执行流程，
因此不存在“整组录音自动覆盖整组原声”的路径：正式替换清单永远逐句形成。

硬规则：
- 录音以本地文本 + 整数毫秒时长模拟；时长超出剪辑确认窗口的录次不能通过核查，
  只能由导演批准改画面窗口或重录——系统不提供任何变速/截词能力。
- 正式替换每句只能有一个当前采用项；并发选用第二个直接冲突留痕。
- 替换清单不能扩大到未获导演批准的台词。
- 录得满意 ≠ 已替入；任务完成须核获准句都已有有效选用或明确退出，
  演员点“报录完”不会关闭任务。
"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from .continuity import log_event
from .models import (
    AdrAudition,
    AdrLine,
    AdrRecording,
    AdrSelection,
    AdrSession,
    AdrTask,
    AdrTextApproval,
    AdrWindowApproval,
    Character,
    Scene,
    Shot,
    Take,
    User,
)
from .services import ServiceError

PREP_SECONDS = 10  # 每次起录准备秒数（逐句组织：每句单独起录）


class AdrConflictError(ServiceError):
    """选用冲突：该句已有当前采用项。冲突尝试已落库（status=conflicted），路由需提交后返回 409。"""

    def __init__(self, detail: str, selection_id: int):
        super().__init__(409, detail, payload={"conflict_selection_id": selection_id})
        self.selection_id = selection_id


# ---------------- 派生状态 ----------------
def current_selection(db: Session, line_id: int) -> AdrSelection | None:
    return db.scalar(
        select(AdrSelection)
        .where(AdrSelection.line_id == line_id, AdrSelection.status == "current")
        .order_by(AdrSelection.id.desc())
    )


def line_stage(db: Session, line: AdrLine) -> str:
    """每句当前阶段：pending_approval/withdrawn/to_record/checking/to_select/selected/recheck。"""
    if line.approval_status == "withdrawn":
        return "withdrawn"
    if line.approval_status == "pending":
        return "pending_approval"
    cur = current_selection(db, line.id)
    if cur is not None:
        return "recheck" if cur.needs_recheck else "selected"
    recs = list(db.scalars(select(AdrRecording).where(AdrRecording.line_id == line.id)).all())
    if any(r.check_status == "passed" and not r.needs_recheck for r in recs):
        return "to_select"
    if recs:
        return "checking"
    return "to_record"


def _ensure_open(task: AdrTask) -> None:
    if task.status != "open":
        raise ServiceError(409, f"补录任务 {task.code} 已完成核验关闭，不能再改动；如需调整请重新开任务。")


def _line_and_task(db: Session, line_id: int) -> tuple[AdrLine, AdrTask]:
    line = db.get(AdrLine, line_id)
    if line is None:
        raise ServiceError(404, "对白句不存在")
    task = db.get(AdrTask, line.task_id)
    return line, task


# ---------------- 建任务与对白清单 ----------------
def create_task(db: Session, take: Take, user: User, *, title: str, reason: str,
                lines: list[dict]) -> AdrTask:
    """按主任务实际条次建立补录任务与对白清单（原画面/原声引用保留）。"""
    shot = db.get(Shot, take.shot_id)
    if shot is None:
        raise ServiceError(404, "原条次所属镜头不存在")
    if not lines:
        raise ServiceError(422, "对白清单不能为空：请按实际条次逐句建立")
    seqs = [int(l["seq"]) for l in lines]
    if len(set(seqs)) != len(seqs):
        raise ServiceError(422, "说话顺序 seq 不能重复")

    count = len(list(db.scalars(select(AdrTask)).all()))
    task = AdrTask(
        code=f"ADR-{count + 1:02d}",
        title=title.strip(),
        reason=reason.strip(),
        day_id=take.day_id,
        take_id=take.id,
        scene_id=shot.scene_id,
        mode="per_line",
        prep_seconds=PREP_SECONDS,
        created_by=user.id,
    )
    db.add(task)
    db.flush()
    for spec in lines:
        ch = db.get(Character, int(spec["character_id"]))
        if ch is None:
            raise ServiceError(404, f"角色不存在：{spec['character_id']}")
        wmin, wmax = int(spec["window_min_ms"]), int(spec["window_max_ms"])
        odur = int(spec.get("original_duration_ms") or 10000)
        if wmin <= 0 or wmax < wmin:
            raise ServiceError(422, f"第 {spec['seq']} 句可用时长区间非法（需 0 < 最小 ≤ 最大，整数毫秒）")
        original = str(spec["original_text"]).strip()
        if not original:
            raise ServiceError(422, f"第 {spec['seq']} 句原句不能为空")
        db.add(AdrLine(
            task_id=task.id, seq=int(spec["seq"]), character_id=ch.id,
            original_text=original, current_text=original,
            reason=str(spec.get("reason") or "").strip(),
            original_duration_ms=odur,
            window_min_ms=wmin, window_max_ms=wmax,
            source_take_id=take.id,
            source_ref=str(spec.get("source_ref") or "").strip(),
        ))
    db.flush()
    log_event(
        db, "adr_task_create",
        f"{user.display_name} 按条次 {take.code} 建立补录任务 {task.code}（{len(lines)} 句对白）",
        actor_id=user.id, day_id=take.day_id,
        payload={"task_id": task.id, "take_id": take.id, "lines": len(lines)},
    )
    return task


# ---------------- 剪辑确认可用时长区间 ----------------
def confirm_window(db: Session, line: AdrLine, editor: User, *,
                   window_min_ms: int, window_max_ms: int, note: str = "") -> AdrLine:
    _, task = _line_and_task(db, line.id)
    _ensure_open(task)
    if line.approval_status != "pending":
        raise ServiceError(409, "该句已由导演处理（批准/退出），窗口如需调整请走导演改画面窗口流程。")
    if window_min_ms <= 0 or window_max_ms < window_min_ms:
        raise ServiceError(422, "可用时长区间非法：需 0 < 最小 ≤ 最大（整数毫秒）")
    line.window_min_ms = window_min_ms
    line.window_max_ms = window_max_ms
    line.window_confirmed_by = editor.id
    line.window_confirmed_at = datetime.now()
    log_event(
        db, "adr_window_confirm",
        f"{editor.display_name} 确认第 {line.seq} 句可用时长区间 {window_min_ms}–{window_max_ms}ms。{note}",
        actor_id=editor.id, day_id=task.day_id, payload={"line_id": line.id},
    )
    return line


# ---------------- 导演批准替换范围 / 明确退出 ----------------
def approve_line(db: Session, line: AdrLine, director: User, *, note: str = "") -> AdrLine:
    _, task = _line_and_task(db, line.id)
    _ensure_open(task)
    if line.approval_status != "pending":
        raise ServiceError(409, f"该句当前状态为 {line.approval_status}，不能重复批准")
    if line.window_confirmed_by is None:
        raise ServiceError(422, "剪辑师尚未确认该句可用时长区间，导演不能批准替换范围。")
    line.approval_status = "approved"
    line.approved_by = director.id
    line.approved_at = datetime.now()
    line.approval_note = note.strip()
    log_event(
        db, "adr_line_approve",
        f"{director.display_name} 批准第 {line.seq} 句替换（窗口 {line.window_min_ms}–{line.window_max_ms}ms）。{note}",
        actor_id=director.id, day_id=task.day_id, payload={"line_id": line.id},
    )
    return line


def withdraw_line(db: Session, line: AdrLine, director: User, *, reason: str) -> AdrLine:
    """明确退出：该句不补录，保留原声。退出后不得再上传实录、不得进入替换清单。"""
    _, task = _line_and_task(db, line.id)
    _ensure_open(task)
    reason = reason.strip()
    if len(reason) < 4:
        raise ServiceError(422, "明确退出必须写明原因（如：原声可用，保留原声）")
    if line.approval_status == "withdrawn":
        raise ServiceError(409, "该句已是明确退出状态")
    if current_selection(db, line.id) is not None:
        raise ServiceError(409, "该句已有当前采用项，需先由导演撤换选用，才能明确退出。")
    line.approval_status = "withdrawn"
    line.approved_by = director.id
    line.approved_at = datetime.now()
    line.approval_note = reason
    log_event(
        db, "adr_line_withdraw",
        f"{director.display_name} 将第 {line.seq} 句明确退出补录（保留原声）：{reason}",
        actor_id=director.id, day_id=task.day_id, payload={"line_id": line.id},
    )
    return line


# ---------------- 指派演员 ----------------
def assign_actor(db: Session, line: AdrLine, actor: User, user: User) -> AdrLine:
    _, task = _line_and_task(db, line.id)
    _ensure_open(task)
    if line.approval_status != "approved":
        raise ServiceError(409, "仅获导演批准替换的句才能指派演员；未批准/已退出句不安排录制。")
    if actor.role != "actor":
        raise ServiceError(422, f"账号 {actor.display_name} 不是演员角色，不能被指派")
    line.assigned_actor_id = actor.id
    log_event(
        db, "adr_line_assign",
        f"{user.display_name} 将第 {line.seq} 句指派给演员 {actor.display_name}",
        actor_id=user.id, day_id=task.day_id, payload={"line_id": line.id, "actor_id": actor.id},
    )
    return line


# ---------------- 演员提交实录（本地文本 + 整数毫秒 + 连续录制段号） ----------------
def submit_recording(db: Session, line: AdrLine, actor: User, *,
                     content: str, duration_ms: int, seg_no: int | None = None) -> AdrRecording:
    _, task = _line_and_task(db, line.id)
    _ensure_open(task)
    if actor.role != "actor":
        raise ServiceError(403, "仅演员角色可提交实录")
    if line.approval_status == "withdrawn":
        raise ServiceError(422, "该句已明确退出（保留原声），不在替换范围内，不能上传实录。")
    if line.approval_status != "approved":
        raise ServiceError(422, "该句尚未获导演批准替换，不能上传实录。")
    if line.assigned_actor_id != actor.id:
        raise ServiceError(
            403,
            f"未接任务：第 {line.seq} 句已指派给其他演员，当前账号不能上传实录。",
        )
    content = content.strip()
    if not content:
        raise ServiceError(422, "实录内容不能为空（本地文本模拟录音）")
    if not isinstance(duration_ms, int) or duration_ms <= 0:
        raise ServiceError(422, "时长必须为正的整数毫秒")

    # 连续录制段号：演员可提交已有段号（续录，不重复起录准备），缺省则新起一段
    if seg_no is None:
        existing = list(db.scalars(
            select(AdrSession).where(AdrSession.task_id == task.id, AdrSession.actor_id == actor.id)
        ).all())
        seg_no = (max((s.seg_no for s in existing), default=0)) + 1
    session = db.scalar(
        select(AdrSession).where(
            AdrSession.task_id == task.id, AdrSession.actor_id == actor.id,
            AdrSession.seg_no == seg_no,
        )
    )
    if session is None:
        session = AdrSession(task_id=task.id, actor_id=actor.id, seg_no=seg_no,
                             prep_seconds=task.prep_seconds)
        db.add(session)
        db.flush()
        log_event(
            db, "adr_session_start",
            f"{actor.display_name} 起录段 {seg_no}（任务 {task.code}，准备 {task.prep_seconds}s）",
            actor_id=actor.id, day_id=task.day_id,
            payload={"task_id": task.id, "session_id": session.id, "seg_no": seg_no},
        )

    take_no = len(list(db.scalars(
        select(AdrRecording).where(AdrRecording.line_id == line.id)
    ).all())) + 1
    rec = AdrRecording(
        line_id=line.id, session_id=session.id, actor_id=actor.id, take_no=take_no,
        content=content, duration_ms=duration_ms, text_version=line.text_version,
    )
    db.add(rec)
    db.flush()
    log_event(
        db, "adr_recording",
        f"{actor.display_name} 提交第 {line.seq} 句第 {take_no} 录（段 {seg_no}，{duration_ms}ms）",
        actor_id=actor.id, day_id=task.day_id,
        payload={"line_id": line.id, "recording_id": rec.id, "duration_ms": duration_ms},
    )
    return rec


# ---------------- 录音师核查：字句 / 时长 / 前后接词 ----------------
def check_recording(db: Session, rec: AdrRecording, sound: User, *,
                    result: str, note: str = "", words_note: str = "",
                    duration_note: str = "", join_note: str = "") -> AdrRecording:
    line, task = _line_and_task(db, rec.line_id)
    _ensure_open(task)
    if result not in ("pass", "reject"):
        raise ServiceError(422, "核查结果必须是 pass 或 reject")
    if rec.actor_id == sound.id:
        raise ServiceError(403, "不能核查自己提交的录次")

    words_ok = rec.content.strip() == line.current_text.strip()
    duration_ok = line.window_min_ms <= rec.duration_ms <= line.window_max_ms
    if result == "pass":
        # 硬规则：字句须与当前目标词一致；时长须在剪辑确认窗口内。
        # 超窗只能导演批准改画面窗口或重录——系统不做变速/截词。
        if not words_ok:
            raise ServiceError(
                422,
                "字句与当前目标词不一致，不能核查通过；若确认改词，须由导演先批准改词，"
                "否则按拒绝重录处理。",
            )
        if not duration_ok:
            raise ServiceError(
                422,
                f"实录时长 {rec.duration_ms}ms 超出剪辑确认窗口 "
                f"{line.window_min_ms}–{line.window_max_ms}ms，不能核查通过；"
                "须由导演批准改画面窗口或重录，禁止偷偷变速或截掉词。",
            )
        rec.check_status = "passed"
        rec.needs_recheck = False  # 重核通过，解除改词后的待重核标记
    else:
        rec.check_status = "rejected"
        rec.needs_recheck = False
    rec.checked_by = sound.id
    rec.checked_at = datetime.now()
    rec.check_note = note.strip()
    rec.check_words = words_note.strip() or ("字句一致" if words_ok else "字句与当前目标词不一致")
    rec.check_duration = duration_note.strip() or (
        f"时长 {rec.duration_ms}ms 在窗口 {line.window_min_ms}–{line.window_max_ms}ms 内"
        if duration_ok else
        f"时长 {rec.duration_ms}ms 超出窗口 {line.window_min_ms}–{line.window_max_ms}ms"
    )
    rec.check_join = join_note.strip()
    log_event(
        db, "adr_check",
        f"{sound.display_name} 核查第 {line.seq} 句第 {rec.take_no} 录 → {rec.check_status}",
        actor_id=sound.id, day_id=task.day_id,
        payload={"recording_id": rec.id, "result": rec.check_status},
    )
    return rec


# ---------------- 完整试听 ----------------
def audition_recording(db: Session, rec: AdrRecording, editor: User) -> AdrAudition:
    line, task = _line_and_task(db, rec.line_id)
    _ensure_open(task)
    au = AdrAudition(recording_id=rec.id, editor_id=editor.id)
    db.add(au)
    db.flush()
    log_event(
        db, "adr_audition",
        f"{editor.display_name} 完整试听第 {line.seq} 句第 {rec.take_no} 录（{rec.duration_ms}ms）",
        actor_id=editor.id, day_id=task.day_id,
        payload={"recording_id": rec.id, "editor_id": editor.id},
    )
    return au


def has_auditioned(db: Session, rec_id: int, editor_id: int) -> bool:
    return db.scalar(
        select(AdrAudition).where(
            AdrAudition.recording_id == rec_id, AdrAudition.editor_id == editor_id)
    ) is not None


# ---------------- 剪辑师选用（唯一当前采用项；冲突留痕） ----------------
def select_recording(db: Session, line: AdrLine, editor: User, rec: AdrRecording, *,
                     reason: str) -> AdrSelection:
    _, task = _line_and_task(db, line.id)
    _ensure_open(task)
    reason = reason.strip()
    if len(reason) < 4:
        raise ServiceError(422, "选用交接必须写明说明（选用理由/交接备注）")
    if line.approval_status != "approved":
        raise ServiceError(422, "该句未获导演批准替换，正式替换清单不能扩大到未批准台词。")
    if rec.line_id != line.id:
        raise ServiceError(422, "录次不属于该句")
    if rec.check_status != "passed":
        raise ServiceError(422, "仅录音师核查通过的获准录次可被选用；录得满意不等于已替入。")
    if rec.needs_recheck:
        raise ServiceError(409, "该录次在改词后需重新核查，暂不能选用。")
    if not has_auditioned(db, rec.id, editor.id):
        raise ServiceError(422, "选用前须由本人完整试听该录次（试听留痕）。")

    cur = current_selection(db, line.id)
    if cur is not None:
        # 并发/重复选用：每句只能有一个当前采用项；本次尝试落库为 conflicted，原因保留可查。
        conflict = AdrSelection(
            line_id=line.id, recording_id=rec.id, editor_id=editor.id,
            reason=reason, status="conflicted", content_snapshot=rec.content,
        )
        db.add(conflict)
        db.flush()
        log_event(
            db, "adr_select_conflict",
            f"{editor.display_name} 选用第 {line.seq} 句第 {rec.take_no} 录时冲突："
            f"该句已有当前采用项（选用 #{cur.id}），本次未生效",
            actor_id=editor.id, day_id=task.day_id,
            payload={"line_id": line.id, "conflict_selection_id": conflict.id},
        )
        raise AdrConflictError(
            f"第 {line.seq} 句已有当前采用项（选用 #{cur.id}）；本次选用未生效并已留痕，"
            "如需更换请由导演撤换。",
            selection_id=conflict.id,
        )

    sel = AdrSelection(
        line_id=line.id, recording_id=rec.id, editor_id=editor.id,
        reason=reason, status="current", content_snapshot=rec.content,
    )
    db.add(sel)
    db.flush()
    log_event(
        db, "adr_select",
        f"{editor.display_name} 选用第 {line.seq} 句第 {rec.take_no} 录进入正式替换清单：{reason}",
        actor_id=editor.id, day_id=task.day_id,
        payload={"line_id": line.id, "selection_id": sel.id, "recording_id": rec.id},
    )
    return sel


# ---------------- 导演撤换选用 ----------------
def supersede_selection(db: Session, selection: AdrSelection, director: User, *,
                        reason: str, new_recording: AdrRecording | None = None) -> AdrSelection | None:
    line, task = _line_and_task(db, selection.line_id)
    _ensure_open(task)
    reason = reason.strip()
    if len(reason) < 4:
        raise ServiceError(422, "撤换必须写明具体原因")
    if selection.status != "current":
        raise ServiceError(409, "该选用不是当前采用项，不能撤换")

    selection.status = "superseded"
    selection.superseded_by = director.id
    selection.superseded_at = datetime.now()
    selection.supersede_reason = reason
    log_event(
        db, "adr_supersede",
        f"{director.display_name} 撤换第 {line.seq} 句选用 #{selection.id}：{reason}",
        actor_id=director.id, day_id=task.day_id,
        payload={"line_id": line.id, "old_selection_id": selection.id},
    )

    new_sel = None
    if new_recording is not None:
        if new_recording.line_id != line.id:
            raise ServiceError(422, "新录次不属于该句")
        if new_recording.check_status != "passed":
            raise ServiceError(422, "新录次须为核查通过的获准录次")
        if new_recording.needs_recheck:
            raise ServiceError(409, "新录次在改词后需重新核查，暂不能采用")
        new_sel = AdrSelection(
            line_id=line.id, recording_id=new_recording.id, editor_id=director.id,
            reason=f"导演撤换后采用：{reason}", status="current",
            content_snapshot=new_recording.content,
        )
        db.add(new_sel)
        db.flush()
        log_event(
            db, "adr_select",
            f"导演撤换后为第 {line.seq} 句采用第 {new_recording.take_no} 录",
            actor_id=director.id, day_id=task.day_id,
            payload={"line_id": line.id, "selection_id": new_sel.id},
        )
    return new_sel


# ---------------- 导演批准改词（只让相关句重核） ----------------
def change_text(db: Session, line: AdrLine, director: User, *,
                new_text: str, reason: str) -> AdrLine:
    _, task = _line_and_task(db, line.id)
    _ensure_open(task)
    new_text = new_text.strip()
    reason = reason.strip()
    if line.approval_status != "approved":
        raise ServiceError(422, "仅获准替换的句才能批准改词")
    if not new_text or new_text == line.current_text.strip():
        raise ServiceError(422, "新词不能为空，且须与当前目标词不同")
    if len(reason) < 4:
        raise ServiceError(422, "改词必须写明具体原因")

    old_text = line.current_text
    db.add(AdrTextApproval(
        line_id=line.id, director_id=director.id,
        old_text=old_text, new_text=new_text, reason=reason,
    ))
    line.current_text = new_text
    line.text_version += 1

    # 作用域严格限本句：旧词录次（待选）与当前选用（替换清单）标需重核；其他句不受影响。
    recheck_recordings = 0
    for rec in db.scalars(select(AdrRecording).where(AdrRecording.line_id == line.id)).all():
        if rec.check_status == "passed" and rec.content.strip() != new_text:
            rec.needs_recheck = True
            recheck_recordings += 1
    cur = current_selection(db, line.id)
    selection_flagged = False
    if cur is not None and cur.content_snapshot.strip() != new_text:
        cur.needs_recheck = True
        selection_flagged = True
    log_event(
        db, "adr_text_change",
        f"{director.display_name} 批准第 {line.seq} 句改词（v{line.text_version}）：{reason}；"
        f"相关待选录次 {recheck_recordings} 条、替换清单选用 {'1' if selection_flagged else '0'} 项需重核",
        actor_id=director.id, day_id=task.day_id,
        payload={"line_id": line.id, "recheck_recordings": recheck_recordings,
                 "selection_flagged": selection_flagged},
    )
    return line


# ---------------- 导演批准改画面窗口 ----------------
def change_window(db: Session, line: AdrLine, director: User, *,
                  new_min_ms: int, new_max_ms: int, reason: str) -> AdrLine:
    _, task = _line_and_task(db, line.id)
    _ensure_open(task)
    reason = reason.strip()
    if new_min_ms <= 0 or new_max_ms < new_min_ms:
        raise ServiceError(422, "新窗口非法：需 0 < 最小 ≤ 最大（整数毫秒）")
    if len(reason) < 10:
        raise ServiceError(422, "改画面窗口必须写明具体理由（至少 10 字）")
    db.add(AdrWindowApproval(
        line_id=line.id, director_id=director.id,
        old_min_ms=line.window_min_ms, old_max_ms=line.window_max_ms,
        new_min_ms=new_min_ms, new_max_ms=new_max_ms, reason=reason,
    ))
    log_event(
        db, "adr_window_change",
        f"{director.display_name} 批准第 {line.seq} 句改画面窗口 "
        f"{line.window_min_ms}–{line.window_max_ms}ms → {new_min_ms}–{new_max_ms}ms：{reason}",
        actor_id=director.id, day_id=task.day_id, payload={"line_id": line.id},
    )
    line.window_min_ms = new_min_ms
    line.window_max_ms = new_max_ms
    return line


# ---------------- 演员报录完（不等于关场） ----------------
def report_done(db: Session, task: AdrTask, actor: User, *, note: str = "") -> AdrTask:
    _ensure_open(task)
    reports = list(task.actor_reports or [])
    reports.append({
        "actor_id": actor.id, "actor_name": actor.display_name,
        "note": note.strip(), "at": datetime.now().isoformat(timespec="seconds"),
    })
    task.actor_reports = reports
    log_event(
        db, "adr_actor_done",
        f"{actor.display_name} 报录完（任务 {task.code}）：{note or '无备注'}——"
        "仅为演员报告，任务完成仍需逐句核验",
        actor_id=actor.id, day_id=task.day_id, payload={"task_id": task.id},
    )
    return task


# ---------------- 任务完成核验 ----------------
def completion_missing(db: Session, task: AdrTask) -> list[dict]:
    """完成前核验：每句要么 明确退出，要么 获准且有有效当前选用。返回缺口清单。"""
    missing = []
    for line in sorted(task.lines, key=lambda x: x.seq):
        if line.approval_status == "withdrawn":
            continue
        if line.approval_status == "pending":
            missing.append({"line_id": line.id, "seq": line.seq,
                            "reason": "导演尚未批准替换范围，也未明确退出"})
            continue
        cur = current_selection(db, line.id)
        if cur is None:
            missing.append({"line_id": line.id, "seq": line.seq,
                            "reason": "获准句尚无有效选用（录得满意不等于已替入）"})
        elif cur.needs_recheck:
            missing.append({"line_id": line.id, "seq": line.seq,
                            "reason": "当前选用在改词后需重核"})
    return missing


def complete_task(db: Session, task: AdrTask, user: User, *, note: str = "") -> AdrTask:
    _ensure_open(task)
    missing = completion_missing(db, task)
    if missing:
        raise ServiceError(
            409,
            "补录任务不能完成：仍有获准句无有效选用或未明确退出（演员报录完不等于完成）。",
            payload={"missing": missing},
        )
    task.status = "completed"
    task.completed_at = datetime.now()
    task.completion_note = note.strip()
    log_event(
        db, "adr_task_complete",
        f"{user.display_name} 核验完成任务 {task.code}：获准句均已有有效选用或明确退出",
        actor_id=user.id, day_id=task.day_id, payload={"task_id": task.id},
    )
    return task


# ---------------- 组织做工对比（逐句=实现；组录=对照估算） ----------------
def organization_panel(db: Session, task: AdrTask) -> dict:
    """A/B/A/B 四句、原各 10s、仅 A 两句需替换、起录准备 10s/次 的同一口径对比：

    - 逐句（本系统实现）：仅录获准句，每句一次起录 → 2×(10+10)=40s 占用，2 次起录；
    - 组录（对照，不执行）：一次起录录全部对白 → 10+4×10=50s，1 次起录，
      会多录不需要替换的对手台词，且需两演员共同在场。
    实际区从真实录次/起录段统计，不预填结果。
    """
    lines = sorted(task.lines, key=lambda x: x.seq)
    approved = [l for l in lines if l.approval_status == "approved"]
    prep = task.prep_seconds

    def char_names(ls: list[AdrLine]) -> list[str]:
        names: list[str] = []
        for l in ls:
            ch = db.get(Character, l.character_id)
            nm = ch.name if ch else f"角色{l.character_id}"
            if nm not in names:
                names.append(nm)
        return names

    per_line_record_s = sum(l.original_duration_ms for l in approved) / 1000
    group_record_s = sum(l.original_duration_ms for l in lines) / 1000
    planned = {
        "per_line": {
            "name": "逐句独立安排（本系统实现）",
            "starts": len(approved),
            "record_seconds": per_line_record_s,
            "occupation_seconds": len(approved) * prep + per_line_record_s,
            "lines_recorded": len(approved),
            "characters_needed": char_names(approved),
            "note": "仅录真正要换的句；每句单独起录，接词靠前后句提示复建；少占其他演员时间。",
        },
        "group": {
            "name": "组录对照（不执行，仅估算）",
            "starts": 1 if lines else 0,
            "record_seconds": group_record_s,
            "occupation_seconds": (prep + group_record_s) if lines else 0,
            "lines_recorded": len(lines),
            "characters_needed": char_names(lines),
            "note": "一次起录、完整互答上下文；但多录不需替换的对手台词，且需相关演员共同在场。",
        },
    }

    sessions = list(db.scalars(
        select(AdrSession).where(AdrSession.task_id == task.id)
    ).all())
    recs = list(db.scalars(
        select(AdrRecording)
        .join(AdrLine, AdrRecording.line_id == AdrLine.id)
        .where(AdrLine.task_id == task.id)
    ).all())
    actor_ids = sorted({s.actor_id for s in sessions})
    actual = {
        "starts": len(sessions),
        "recordings": len(recs),
        "recorded_lines": len({r.line_id for r in recs}),
        "actors": [db.get(User, aid).display_name for aid in actor_ids if db.get(User, aid)],
        "occupation_seconds": sum(s.prep_seconds for s in sessions)
        + sum(r.duration_ms for r in recs) / 1000,
    }
    return {"planned": planned, "actual": actual, "prep_seconds": prep}
