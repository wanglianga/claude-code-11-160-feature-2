"""台词补录（ADR）规定场景一键演示。

先运行拍摄日主演示得到真实条次，再在其上编排补录全流程（全部走真实服务层）：

场景设定：S03-PRE-01-T1 可用画面里林岚两句台词被施工声盖住，需演员补录；
A/B/A/B 四句原声各 10 秒，仅 A（林岚）两句获准替换，B（周远）两句原声可用、明确退出。
起录准备每次 10 秒：逐句录 A 两次共 40 秒工作占用；组录四句 40 秒加一次准备共 50 秒
（对照估算，不执行）。

演示节拍：
1. 建任务与对白清单（按实际条次，原画面/原声引用保留）；
2. 剪辑师确认各句可用时长区间；导演批准 A 两句、明确退出 B 两句；
3. 组织做工对比（逐句 40s/2 起录 vs 组录 50s/1 起录）与实际统计（不预填）；
4. 未接任务的演员上传被拒；未批准句不能录；
5. 只录完成一半：演员报录完 ≠ 关场，完成核验拦截；
6. 完整试听前置；两剪辑师同时给同一句选不同录次 → 唯一当前采用项 + 冲突留痕；
7. 导演撤换选用（旧选用与原因保留可查）；
8. A 改词：只让相关待选录次与替换清单选用重核，B 原声与 A 另一句选用不受影响；
9. 新词实录 11s 超 9–10s 窗口：不能偷偷变速/截词，导演批准改画面窗口后重核通过；
10. 完成核验：获准句均有有效选用或明确退出；完成后任务锁定；
11. 同演员两角色（苏晚 饰 林岚 + 阿梅）；
12. 回查链：选用 → 录次 → 对白 → 原条次。
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import adr_service as adr
from . import serializers as ser
from .demo import run_demo
from .models import (
    AdrLine,
    AdrSelection,
    AdrTask,
    Character,
    ShootDay,
    Take,
    User,
)
from .services import ServiceError


def run_adr_demo(db: Session) -> dict:
    # 先跑拍摄日主演示：得到 S03-PRE-01-T1（雨声盖住对白）与 S01-MAIN-01-T2（补拍条）
    run_demo(db)
    db.commit()

    users = {u.username: u for u in db.scalars(select(User)).all()}
    ad = users["ad"]
    director = users["director"]
    actor1 = users["actor1"]   # 周奕 饰 周远
    actor2 = users["actor2"]   # 苏晚 饰 林岚、阿梅
    sound = users["sound"]
    editor1 = users["editor1"]
    editor2 = users["editor2"]

    day = db.scalar(select(ShootDay).where(ShootDay.status == "active"))
    chars = {c.code: c for c in db.scalars(select(Character)).all()}
    linlan, zhouyuan, amei = chars["linlan"], chars["zhouyuan"], chars["amei"]

    def take(code: str) -> Take:
        return db.scalar(select(Take).where(Take.code == code))

    checkpoints: list[dict] = []

    def check(beat: str, title: str, passed: bool, expectation: str, actual: str,
              extra: dict | None = None) -> None:
        checkpoints.append({
            "beat": beat, "title": title, "passed": bool(passed),
            "expectation": expectation, "actual": actual, "extra": extra or {},
        })

    def expect_err(beat: str, title: str, status: int, fn, expectation: str) -> None:
        """断言服务层以指定 HTTP 状态拒绝，并记录实际拒绝信息。"""
        try:
            fn()
        except ServiceError as e:
            db.rollback()
            check(beat, title, e.status_code == status, expectation,
                  f"被拒 {e.status_code}：{e.detail}")
            return
        db.rollback()
        check(beat, title, False, expectation, "未被拒绝（应被拦截）")

    # ============ 1. 建任务与对白清单（按实际条次 S03-PRE-01-T1） ============
    src_take = take("S03-PRE-01-T1")
    task = adr.create_task(
        db, src_take, ad,
        title="S03 争执戏两句补录（施工声盖住）",
        reason="S03-PRE-01-T1 可用画面中林岚两句台词被场外施工声盖住；"
               "原画面与原声引用保留，仅替换获准句。截止 10:00 前两演员均可完成。",
        lines=[
            {"seq": 1, "character_id": linlan.id,
             "original_text": "站住！你别过来——手里还攥着合同干什么？",
             "reason": "后半句被施工声盖住", "original_duration_ms": 10000,
             "window_min_ms": 9000, "window_max_ms": 10000,
             "source_ref": "S03-PRE-01-T1 画面 00:31–00:41 / 原声轨同期"},
            {"seq": 2, "character_id": zhouyuan.id,
             "original_text": "林岚，你听我解释，当年不是你想的那样。",
             "reason": "原声可用（施工间歇期）", "original_duration_ms": 10000,
             "window_min_ms": 9500, "window_max_ms": 10000,
             "source_ref": "S03-PRE-01-T1 画面 00:41–00:51 / 原声轨同期"},
            {"seq": 3, "character_id": linlan.id,
             "original_text": "解释？三年了，你一个字都没给我！",
             "reason": "整句被施工声盖住", "original_duration_ms": 10000,
             "window_min_ms": 9000, "window_max_ms": 10000,
             "source_ref": "S03-PRE-01-T1 画面 00:51–01:01 / 原声轨同期"},
            {"seq": 4, "character_id": zhouyuan.id,
             "original_text": "我写了。信，一直在我这儿。",
             "reason": "原声可用（施工间歇期）", "original_duration_ms": 10000,
             "window_min_ms": 9500, "window_max_ms": 10000,
             "source_ref": "S03-PRE-01-T1 画面 01:01–01:11 / 原声轨同期"},
        ],
    )
    db.commit()
    lines = sorted(task.lines, key=lambda x: x.seq)
    L1, L2, L3, L4 = lines
    check("1 建清单", "按实际条次建立对白清单：4 句（A/B/A/B），原画面与原声引用保留",
          len(lines) == 4 and all(l.source_take_id == src_take.id and l.source_ref for l in lines),
          "任务锚定 S03-PRE-01-T1；每句带角色/说话顺序/原句/原因/窗口/原条次引用",
          f"任务 {task.code}，句数 {len(lines)}，原条次引用 {[l.source_ref for l in lines][:2]}…")

    # ============ 2. 剪辑确认窗口 + 导演批准范围 ============
    for l, wmin, wmax in [(L1, 9000, 10000), (L2, 9500, 10000), (L3, 9000, 10000), (L4, 9500, 10000)]:
        adr.confirm_window(db, l, editor1, window_min_ms=wmin, window_max_ms=wmax,
                           note="按画面口型与剪辑点核定")
    db.commit()
    adr.approve_line(db, L1, director, note="施工声盖住后半句，批准替换")
    adr.approve_line(db, L3, director, note="整句被盖住，批准替换")
    adr.withdraw_line(db, L2, director, reason="原声清晰可用，保留原声不补录")
    adr.withdraw_line(db, L4, director, reason="原声清晰可用，保留原声不补录")
    db.commit()
    db.refresh(L1); db.refresh(L2); db.refresh(L3); db.refresh(L4)
    repl0 = ser.adr_replacement_list(task, db)
    check("2 批准范围", "导演批准 A 两句（林岚）替换、B 两句（周远）明确退出保留原声；替换清单为空",
          L1.approval_status == "approved" and L3.approval_status == "approved"
          and L2.approval_status == "withdrawn" and L4.approval_status == "withdrawn"
          and len(repl0) == 0,
          "approved={1,3}，withdrawn={2,4}；未批准句不进替换清单",
          f"L1={L1.approval_status} L2={L2.approval_status} L3={L3.approval_status} "
          f"L4={L4.approval_status}；替换清单 {len(repl0)} 条")

    # ============ 3. 组织做工对比（逐句 40s vs 组录 50s） ============
    panel0 = adr.organization_panel(db, task)
    pl, gr = panel0["planned"]["per_line"], panel0["planned"]["group"]
    check("3 组织对比", "逐句录 A 两次共 40s 占用/2 次起录；组录四句 40s+一次准备共 50s/1 次起录",
          pl["starts"] == 2 and pl["occupation_seconds"] == 40 and pl["lines_recorded"] == 2
          and gr["starts"] == 1 and gr["occupation_seconds"] == 50 and gr["lines_recorded"] == 4,
          "逐句 2×(10+10)=40s、2 起录、录 2 句；组录 10+4×10=50s、1 起录、录 4 句",
          f"逐句 {pl['occupation_seconds']}s/{pl['starts']} 起录/{pl['lines_recorded']} 句；"
          f"组录 {gr['occupation_seconds']}s/{gr['starts']} 起录/{gr['lines_recorded']} 句")
    check("3 组织对比", "实际区不预填：未开录时 0 起录/0 录次/0 参与演员",
          panel0["actual"]["starts"] == 0 and panel0["actual"]["recordings"] == 0
          and panel0["actual"]["actors"] == [],
          "实际统计只来自真实录次与起录段",
          f"actual={panel0['actual']}")

    # ============ 4. 指派演员；未接任务上传被拒；未批准句不能录 ============
    adr.assign_actor(db, L1, actor2, ad)
    adr.assign_actor(db, L3, actor2, ad)
    db.commit()
    check("4 指派", "A 两句（林岚）均指派给演员苏晚；B 两句已退出不安排录制",
          L1.assigned_actor_id == actor2.id and L3.assigned_actor_id == actor2.id
          and L2.assigned_actor_id is None and L4.assigned_actor_id is None,
          "仅获准句可指派演员",
          f"L1/L3 → 苏晚；L2/L4 未指派")

    expect_err("4 越权拦截", "演员未接任务却上传（周奕上传林岚句）→ 403", 403,
               lambda: adr.submit_recording(db, L1, actor1, content="抢录：我来替林岚念",
                                            duration_ms=9800),
               "非指派演员上传被拒")
    expect_err("4 越权拦截", "已退出句（周远 B 句）不能上传实录 → 422", 422,
               lambda: adr.submit_recording(db, L2, actor2, content="林岚，你听我解释……",
                                            duration_ms=9800),
               "明确退出句不在替换范围内")
    expect_err("4 越权拦截", "已退出句不能再指派演员 → 409", 409,
               lambda: adr.assign_actor(db, L2, actor1, ad),
               "替换清单不能扩大到未批准台词")

    # ============ 5. 只录完成一半：报录完 ≠ 关场 ============
    r1 = adr.submit_recording(db, L1, actor2, content=L1.current_text, duration_ms=9800)
    db.commit()
    adr.check_recording(db, r1, sound, result="pass",
                        join_note="按第 2 句原声提示复建接词，衔接自然")
    db.commit()
    adr.report_done(db, task, actor2, note="我先录到这，剩下的下午补")
    db.commit()
    half = ser.adr_task_out(task, db)
    expect_err("5 录一半", "只录完成一半：演员报录完后完成核验仍被拦 → 409", 409,
               lambda: adr.complete_task(db, task, editor1, note="尝试提前关场"),
               "获准句 L3 无有效选用，演员报录完不等于完成")
    db.refresh(task)
    check("5 录一半", "演员报录完仅留痕，任务仍 open；实际进度 1/2 句有录次",
          task.status == "open" and len(task.actor_reports) == 1
          and half["progress"]["recordings"] == 1,
          "任务不以演员点“录完了”一键关场",
          f"status={task.status}，报录完 {len(task.actor_reports)} 条，录次 {half['progress']['recordings']}")

    # ============ 6. 完整试听前置 + 两剪辑师冲突 ============
    r2 = adr.submit_recording(db, L1, actor2, content=L1.current_text, duration_ms=9900)
    db.commit()
    adr.check_recording(db, r2, sound, result="pass", join_note="接词稳定")
    db.commit()
    expect_err("6 试听前置", "剪辑师未完整试听就选用 → 422", 422,
               lambda: adr.select_recording(db, L1, editor2, r2, reason="未试听直接选用"),
               "选用前须本人完整试听（试听留痕）")

    adr.audition_recording(db, r1, editor1)
    adr.audition_recording(db, r2, editor2)
    db.commit()
    sel1 = adr.select_recording(db, L1, editor1, r1, reason="R1 情绪贴合原画面，选用交接混录")
    db.commit()
    conflict_sel_id = None
    try:
        adr.select_recording(db, L1, editor2, r2, reason="祁二同时段选用 R2（未刷新到祁一已选）")
        db.commit()
    except adr.AdrConflictError as e:
        conflict_sel_id = e.selection_id
        db.commit()  # 冲突尝试落库留痕
    cur_count = len(list(db.scalars(
        select(AdrSelection).where(AdrSelection.line_id == L1.id,
                                   AdrSelection.status == "current")).all()))
    conflict_row = db.get(AdrSelection, conflict_sel_id) if conflict_sel_id else None
    check("6 选用冲突", "两剪辑师同时给同一句选不同录次：只能有一个当前采用项，冲突尝试留痕可查",
          cur_count == 1 and conflict_row is not None and conflict_row.status == "conflicted"
          and conflict_row.reason != "",
          "第二个选用 409 未生效并落库 conflicted；当时原因保留",
          f"当前采用 {cur_count} 项；冲突记录 #{conflict_sel_id} 状态 "
          f"{conflict_row.status if conflict_row else None}")

    # ============ 7. 导演撤换选用 ============
    adr.supersede_selection(db, sel1, director,
                            reason="导演复听后认为 R2 气息更稳，撤换为 R2",
                            new_recording=r2)
    db.commit()
    db.refresh(sel1)
    cur_l1 = adr.current_selection(db, L1.id)
    history = list(db.scalars(
        select(AdrSelection).where(AdrSelection.line_id == L1.id)
        .order_by(AdrSelection.id)).all())
    check("7 导演撤换", "选用后导演撤换：旧选用转 superseded 原因可查，R2 成为唯一当前采用项",
          sel1.status == "superseded" and sel1.supersede_reason != ""
          and cur_l1 is not None and cur_l1.recording_id == r2.id
          and len(history) == 3,
          "历史=祁一选用(被撤换)+祁二冲突尝试+导演撤换后采用，共 3 条全可查",
          f"sel#{sel1.id}={sel1.status}（{sel1.supersede_reason[:18]}…）；当前=R{r2.take_no}；"
          f"历史 {len(history)} 条")

    # ============ 8. L3 首录选用 → A 改词只让相关项重核 ============
    r3 = adr.submit_recording(db, L3, actor2, content=L3.current_text, duration_ms=9800)
    db.commit()
    adr.check_recording(db, r3, sound, result="pass", join_note="与第 2/4 句原声接词核对无误")
    adr.audition_recording(db, r3, editor1)
    db.commit()
    sel3 = adr.select_recording(db, L3, editor1, r3, reason="原词版情绪到位，先入库")
    db.commit()

    # 演员交来新词版（改词）：11 秒
    new_words = "解释？三年了，你连一封信都没寄给我！"
    r4 = adr.submit_recording(db, L3, actor2, content=new_words, duration_ms=11000)
    db.commit()
    expect_err("8 改词", "新词版未获改词批准，录音师不能核查通过（字句不符）→ 422", 422,
               lambda: adr.check_recording(db, r4, sound, result="pass"),
               "字句与当前目标词不一致，须导演先批准改词")
    adr.check_recording(db, r4, sound, result="reject",
                        words_note="字句与当前目标词不一致：演员改词，待导演批准",
                        note="改词版 11s，字句/时长均待导演处理")
    db.commit()

    adr.change_text(db, L3, director, new_text=new_words,
                    reason="导演认可新词更贴合人物，批准改词；旧词版相关项重核")
    db.commit()
    db.refresh(r3); db.refresh(sel3); db.refresh(r2)
    cur_l1_after = adr.current_selection(db, L1.id)
    l2_after, l4_after = db.get(AdrLine, L2.id), db.get(AdrLine, L4.id)
    check("8 改词重核", "A 改词只让相关待选录次与替换清单选用重核；B 原声与 A 另一句选用不丢",
          r3.needs_recheck and sel3.needs_recheck
          and not cur_l1_after.needs_recheck
          and l2_after.approval_status == "withdrawn" and l4_after.approval_status == "withdrawn",
          "L3 旧词录次与选用标 needs_recheck；L1 选用、L2/L4 退出状态不受影响",
          f"L3 R1 needs_recheck={r3.needs_recheck}，L3 选用 needs_recheck={sel3.needs_recheck}；"
          f"L1 选用 needs_recheck={cur_l1_after.needs_recheck}；L2/L4={l2_after.approval_status}")

    # ============ 9. 11s 超窗：不能偷偷变速/截词 → 导演批准改画面窗口 ============
    expect_err("9 超窗", "新词实录 11000ms 超 9000–10000ms 窗口，核查通过被拒 → 422", 422,
               lambda: adr.check_recording(db, r4, sound, result="pass"),
               "超窗须导演批准改画面窗口或重录，禁止变速/截词")
    adr.check_recording(db, r4, sound, result="reject",
                        duration_note="时长 11000ms 超窗口 9000–10000ms，不能偷偷变速或截词",
                        note="待导演批准改画面窗口或演员重录")
    db.commit()
    adr.change_window(db, L3, director, new_min_ms=9000, new_max_ms=11500,
                      reason="画面口型实际约 11 秒，剪辑复核可扩窗至 11.5 秒；不采用变速或截词")
    db.commit()
    adr.check_recording(db, r4, sound, result="pass",
                        duration_note="11000ms 在导演批准新窗口 9000–11500ms 内",
                        join_note="新词与前后句接词核对无误")
    db.commit()
    db.refresh(L3); db.refresh(r4)
    win_approvals = ser.adr_task_out(task, db, with_lines=True)["window_approvals"]
    check("9 改窗留痕", "导演批准改画面窗口 9000–10000 → 9000–11500 留痕后，11s 录次重核通过",
          L3.window_max_ms == 11500 and r4.check_status == "passed" and len(win_approvals) == 1,
          "窗口调整须导演批准并留痕；系统不提供变速/截词",
          f"窗口 {L3.window_min_ms}–{L3.window_max_ms}ms；R4={r4.check_status}；"
          f"改窗批准 {len(win_approvals)} 条")

    # 导演撤换 L3 旧词选用 → 采用新词版 R4
    adr.supersede_selection(db, sel3, director,
                            reason="改词已批准，撤换旧词选用，采用新词版 R4",
                            new_recording=r4)
    db.commit()
    cur_l3 = adr.current_selection(db, L3.id)
    check("9 改词交接", "L3 替换清单更新为新词版（旧选用撤换留痕），接词/时长均核查通过",
          cur_l3 is not None and cur_l3.recording_id == r4.id and not cur_l3.needs_recheck,
          "正式替换清单当前采用项 = 新词版 R4",
          f"L3 当前选用录次 R{r4.take_no}，needs_recheck={cur_l3.needs_recheck}")

    # ============ 10. 完成核验 ============
    missing_now = adr.completion_missing(db, task)
    adr.complete_task(db, task, editor1, note="获准句均已有有效选用，B 两句明确退出保留原声")
    db.commit()
    db.refresh(task)
    repl = ser.adr_replacement_list(task, db)
    check("10 完成核验", "获准句都有有效选用、B 两句明确退出 → 任务完成；替换清单仅含获准句",
          task.status == "completed" and missing_now == [] and len(repl) == 2
          and {e["line_id"] for e in repl} == {L1.id, L3.id},
          "完成前核验无缺口；替换清单不扩大到未批准台词",
          f"status={task.status}；替换清单 {len(repl)} 条（句 "
          f"{sorted(e['seq'] for e in repl)}）")
    expect_err("10 完成后锁定", "任务完成后不能再上传实录 → 409", 409,
               lambda: adr.submit_recording(db, L1, actor2, content="补一版", duration_ms=9700),
               "已完成核验关闭的任务不可再改动")

    # 实际统计（真实录次，不预填）
    panel1 = adr.organization_panel(db, task)
    act = panel1["actual"]
    check("10 实际统计", "界面实际区：4 次起录、2 句有录次、1 名演员参与（苏晚），来自真实数据",
          act["starts"] == 4 and act["recorded_lines"] == 2 and act["actors"] == ["苏晚"]
          and act["recordings"] == 4,
          "实际录入句数/演员参与/起录次数均按真实录次统计",
          f"actual={act}")

    # ============ 11. 同演员两角色（任务二：苏晚 饰 林岚 + 阿梅） ============
    task2 = adr.create_task(
        db, take("S01-MAIN-01-T2"), ad,
        title="S01 补拍条背景词补录（卷帘声）",
        reason="S01-MAIN-01-T2 补拍条中两句背景词被卷帘声盖住；同一演员苏晚分饰两角。",
        lines=[
            {"seq": 1, "character_id": linlan.id,
             "original_text": "三年了，他还留着这封信。",
             "reason": "低声自语被卷帘声盖住", "original_duration_ms": 6000,
             "window_min_ms": 5500, "window_max_ms": 6500,
             "source_ref": "S01-MAIN-01-T2 画面 00:18–00:24 / 原声轨同期"},
            {"seq": 2, "character_id": amei.id,
             "original_text": "老板，垃圾我倒了，先走啦！",
             "reason": "背景词被卷帘声盖住", "original_duration_ms": 5000,
             "window_min_ms": 4500, "window_max_ms": 5500,
             "source_ref": "S01-MAIN-01-T2 画面 00:24–00:29 / 原声轨同期"},
        ],
    )
    db.commit()
    t2l1, t2l2 = sorted(task2.lines, key=lambda x: x.seq)
    adr.confirm_window(db, t2l1, editor2, window_min_ms=5500, window_max_ms=6500)
    adr.confirm_window(db, t2l2, editor2, window_min_ms=4500, window_max_ms=5500)
    adr.approve_line(db, t2l1, director, note="批准替换")
    adr.approve_line(db, t2l2, director, note="批准替换")
    adr.assign_actor(db, t2l1, actor2, ad)  # 林岚 → 苏晚
    adr.assign_actor(db, t2l2, actor2, ad)  # 阿梅 → 苏晚（同演员两角色）
    db.commit()
    t2r1 = adr.submit_recording(db, t2l1, actor2, content=t2l1.current_text, duration_ms=6000)
    db.commit()
    adr.check_recording(db, t2r1, sound, result="pass", join_note="背景词接词核对无误")
    db.commit()
    db.refresh(t2l1); db.refresh(t2l2)
    check("11 同演员两角色", "同一演员苏晚分饰林岚与阿梅：两角色句均指派同一人并可分别录制",
          t2l1.assigned_actor_id == actor2.id and t2l2.assigned_actor_id == actor2.id
          and t2l1.character_id != t2l2.character_id
          and t2r1.check_status == "passed",
          "角色 ≠ 演员：林岚句与阿梅句都指派苏晚；林岚句已录并通过核查",
          f"林岚句/阿梅句 均指派 actor#{actor2.id}（苏晚）；任务 {task2.code} 独立进行")

    # ============ 12. 回查链 ============
    entry = next(e for e in repl if e["seq"] == 3)
    trace_ok = (
        entry["trace"]["source_take_code"] == "S03-PRE-01-T1"
        and entry["recording"]["id"] == r4.id
        and entry["selection"]["id"] == cur_l3.id
        and entry["trace"]["source_ref"].startswith("S03-PRE-01-T1")
    )
    check("12 回查链", "从选句回查录次、对白和原条次：替换清单条目携带完整引用链",
          trace_ok,
          "选用 → 录次 → 对白句 → 原条次（S03-PRE-01-T1）+ 原画面/原声引用",
          f"句3 → 录次 R{r4.take_no} → 对白 L3 → 条次 {entry['trace']['source_take_code']} "
          f"（{entry['trace']['source_ref']}）")

    # ============ 汇总 ============
    all_passed = all(cp["passed"] for cp in checkpoints)
    report = {
        "title": "台词补录（ADR）规定场景一键演示报告",
        "day": ser.day_out(day),
        "all_checkpoints_passed": all_passed,
        "checkpoints": checkpoints,
        "final": {
            "tasks": [ser.adr_task_out(t, db) for t in (task, task2)],
            "replacement_list": repl,
            "panel": panel1,
            "selections_history": ser.adr_task_out(task, db, with_lines=True)["selections_history"],
            "window_approvals": win_approvals,
            "text_approvals": ser.adr_task_out(task, db, with_lines=True)["text_approvals"],
        },
    }
    db.commit()
    return report
