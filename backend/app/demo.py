"""一键规定演示：在重置后的种子库上，用与 UI 完全相同的服务层编排题目要求的
全部关键场景，并记录每个核对点的通过/失败与证据。

演示时间线固定在拍摄日 2026-12-06 晚间（与剧情故事顺序无关）：
A 倒序先拍 S03 伤后(POST) 两条 → B 状态切换拍 S03 伤前(PRE)，其中 PRE-02 开拍中换道具
  → 复核限定通过旧条次、新建 T2 补拍；
C 拍 S01（共用信封）→ S04 准备时两名道具对同项相反确认 → 发现漏报变化、受影响 S01 条次
  列待复核并补现场说明 → 重新确认后拍 S04，并为 S01 新建补拍条次；
D S02-01 导演批准“镜头×要求”有限例外并开拍 → 镜头改到 S05 后旧例外自动失效、许可被拒
  → 改回 S02 后例外恢复。
最后汇总当前布置求值、开拍许可、待复核条次、部门待办与故事顺序衔接。
"""
from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import continuity as cy
from . import serializers as ser
from . import services
from .models import (
    ContinuityException,
    ContinuityRequirement,
    ShootDay,
    Shot,
    User,
)
from .seed import reset_and_seed


def _t(h: int, m: int, s: int = 0) -> datetime:
    return datetime(2026, 12, 6, h, m) + timedelta(seconds=s)


def run_demo(db: Session) -> dict:
    reset_and_seed(db)
    db.commit()

    users = {
        u.username: u
        for u in db.scalars(select(User)).all()
    }
    day = db.scalar(select(ShootDay).where(ShootDay.status == "active"))
    if day is None:
        day = db.scalar(select(ShootDay).order_by(ShootDay.id.desc()))

    def shot(code: str) -> Shot:
        return db.scalar(select(Shot).where(Shot.code == code))

    def req(code: str) -> ContinuityRequirement:
        return db.scalar(select(ContinuityRequirement).where(ContinuityRequirement.code == code))

    def asset(code: str):
        from .models import Asset

        return db.scalar(select(Asset).where(Asset.code == code))

    checkpoints: list[dict] = []

    def check(beat: str, title: str, passed: bool, expectation: str, actual: str,
              extra: dict | None = None) -> dict:
        cp = {
            "beat": beat, "title": title, "passed": bool(passed),
            "expectation": expectation, "actual": actual, "extra": extra or {},
        }
        checkpoints.append(cp)
        return cp

    ad = users["ad"]
    director = users["director"]
    script = users["script"]
    wardrobe = users["wardrobe"]
    props1 = users["props1"]
    props2 = users["props2"]

    # ============ A. 倒序：先拍 S03 伤后（POST，6 项） ============
    post_confirms = [
        ("S03-POST-R01", wardrobe, "confirmed", "右手红痕烫伤妆位置与飞溅方向一致", _t(19, 0, 10)),
        ("S03-POST-R02", wardrobe, "confirmed", "右袖口茶水湿痕范围正确", _t(19, 0, 20)),
        ("S03-POST-R03", wardrobe, "confirmed", "大衣第二颗扣缺失、仅余线脚", _t(19, 0, 30)),
        ("S03-POST-R04", props1, "confirmed", "破碎杯两瓣主片+缺角杯口", _t(19, 0, 40)),
        ("S03-POST-R06", props1, "confirmed", "碎瓷与茶渍布局符合示意图", _t(19, 0, 50)),
        ("S03-POST-R05", script, "confirmed", "左手持带杯柄破杯残片，关系正确", _t(19, 0, 60)),
    ]
    for code, user, result, note, when in post_confirms:
        services.add_confirmation(db, day, req(code), user, result, note, when=when)
    db.commit()

    post01 = shot("S03-POST-01")
    ev_post01 = cy.evaluate_shot(db, day.id, post01)
    check("A 倒序拍伤后", "S03-POST-01 伤后六项全部当前确认 → 许可开拍",
          ev_post01["can_start"] and ev_post01["required_count"] == 6,
          "can_start=true，6/6 项有效",
          f"can_start={ev_post01['can_start']}，有效确认 {ev_post01['confirmed_count']}，"
          f"例外 {ev_post01['exception_count']}",
          {"blockers": ev_post01["blockers"]})

    post_t1 = services.start_take(db, post01, day, script, started_at=_t(19, 2, 0))
    services.stop_take(
        db, post_t1, script,
        actual_performance="林岚低头看右手红痕，左手拢起碎片，呼吸急促；周远僵立。",
        usable_range="19:02:12–19:02:58 近景，左手破杯与红痕同框，约 46 秒可用。",
        deviation="第 20 秒杯柄残片反光一闪；演员台词略快，可后期。",
        verdict="usable", stopped_at=_t(19, 6, 10),
    )
    db.commit()
    check("A 倒序拍伤后", f"条次 {post_t1.code} 独立建立并停机为可用",
          post_t1.status == "stopped" and post_t1.verdict == "usable" and post_t1.take_no == 1,
          "产生独立条次且记录完整", f"{post_t1.code} / {post_t1.status} / {post_t1.verdict}")

    # 同状态第二镜头复用同一批绑定确认，不重复确认
    post02 = shot("S03-POST-02")
    ev_post02 = cy.evaluate_shot(db, day.id, post02)
    post02_t1 = services.start_take(db, post02, day, script, started_at=_t(19, 8, 0))
    services.stop_take(
        db, post02_t1, script,
        actual_performance="特写：左手拇指压住破杯杯柄残件，指尖微颤。",
        usable_range="整条 18 秒特写稳定，破杯/左手关系清晰，首选条。",
        deviation="无重大偏差；焦点在第 9 秒小幅呼吸漂移。",
        verdict="usable", stopped_at=_t(19, 11, 0),
    )
    db.commit()
    check("A 倒序拍伤后", "S03-POST-02 复用同状态有效绑定（未再提交确认）",
          ev_post02["can_start"] and ev_post02["confirmed_count"] == 6,
          "同一剧情状态的 6 项确认被第二镜头复用",
          f"can_start={ev_post02['can_start']}，confirmed={ev_post02['confirmed_count']}；"
          f"本次开机前新增确认 0 条")

    # ============ B. 状态切换 → 倒序拍伤前（PRE） ============
    services.register_change(
        db, day, wardrobe, kind="restore",
        title="状态切换①：恢复周远大衣第二颗纽扣（伤后→伤前）",
        asset_id=asset("coat-zhou").id,
        before_desc="右襟第二颗扣缺失、仅余线脚（POST）",
        after_desc="五颗纽扣齐全（PRE/S02）",
        occurred_at=_t(19, 13, 0), registered_at=_t(19, 14, 0),
    )
    services.register_change(
        db, day, props1, kind="replace",
        title="状态切换②：撤下破碎杯，换上完整青瓷杯",
        asset_id=asset("cup-broken").id,
        before_desc="破碎杯两瓣主片+碎片（POST）",
        after_desc="完整青瓷杯（PRE/S01/S02）",
        occurred_at=_t(19, 13, 20), registered_at=_t(19, 14, 10),
    )
    services.register_change(
        db, day, wardrobe, kind="restore",
        title="状态切换③：卸右手红痕妆、擦除右袖口湿痕",
        asset_id=asset("hand-injury").id,
        before_desc="右手红痕烫伤妆、袖口湿痕（POST）",
        after_desc="右手完好、袖口干净（PRE）",
        occurred_at=_t(19, 13, 40), registered_at=_t(19, 14, 20),
    )
    db.commit()

    pre_confirms = [
        ("S03-PRE-R01", wardrobe, "confirmed", "右手无红痕无妆，恢复完好", _t(19, 16, 10)),
        ("S03-PRE-R02", wardrobe, "confirmed", "右袖口干净无湿痕", _t(19, 16, 20)),
        ("S03-PRE-R03", wardrobe, "confirmed", "大衣五扣齐全，第二颗已缝回/换备用扣", _t(19, 16, 30)),
        ("S03-PRE-R04", props1, "confirmed", "完整杯无裂、七分热茶", _t(19, 17, 0)),
        ("S03-PRE-R06", props1, "confirmed", "桌面清空，无碎瓷无渍", _t(19, 17, 20)),
        ("S03-PRE-R05", script, "confirmed", "右手持完整杯、杯柄朝右，关系成立", _t(19, 17, 40)),
    ]
    for code, user, result, note, when in pre_confirms:
        services.add_confirmation(db, day, req(code), user, result, note, when=when)
    db.commit()

    pre01 = shot("S03-PRE-01")
    ev_pre01 = cy.evaluate_shot(db, day.id, pre01)
    check("B 倒序拍伤前", "S03-PRE-01 伤前六项建立 → 许可（两种剧情状态均已可拍摄）",
          ev_pre01["can_start"],
          "伤前状态独立确认后可开拍，不依赖伤后布置",
          f"can_start={ev_pre01['can_start']}，blockers={[b['code'] for b in ev_pre01['blockers']]}")
    pre01_t1 = services.start_take(db, pre01, day, script, started_at=_t(19, 20, 0))
    services.stop_take(
        db, pre01_t1, script,
        actual_performance="争执起，林岚后退半步，右手将完整杯举在胸前；周远起身。",
        usable_range="19:20:20–19:23:50 中景完整，情绪连贯，可用。",
        deviation="门外雨声过大，对白需后期补一条；不影响画面连续性。",
        verdict="usable", stopped_at=_t(19, 24, 0),
    )
    db.commit()

    # ---- B2. S03-PRE-02 开拍中更换道具 ----
    pre02 = shot("S03-PRE-02")
    pre02_t1 = services.start_take(db, pre02, day, script, started_at=_t(19, 26, 0))
    change_res = services.register_change(
        db, day, props1, kind="adjust",
        title="正在开拍时更换杯内热茶（增强蒸汽）",
        asset_id=asset("cup-intact").id,
        before_desc="七分热茶、蒸汽微弱",
        after_desc="新换沸水、蒸汽明显",
        occurred_at=_t(19, 27, 15), registered_at=_t(19, 27, 25),
        description="特写条次进行中，道具趁镜头聚焦手部时快速更换杯中水；未停拍。",
    )
    db.commit()
    ev_during = cy.evaluate_shot(db, day.id, pre02)
    check("B 开拍中换道具", "变化按资产传播，R04/R05 旧确认失效，后续开拍被拦",
          (not ev_during["can_start"])
          and {b["code"] for b in ev_during["blockers"]} >= {"S03-PRE-R04", "S03-PRE-R05"},
          "传播到绑定 cup-intact 的道具项与动作关系项，两项转 stale",
          f"blockers={[b['code'] + ':' + b['status'] for b in ev_during['blockers']]}；"
          f"传播要求 {change_res['affected_requirement_ids']}")
    db.refresh(pre02_t1)
    check("B 开拍中换道具", "在拍条次 T1 被自动列待复核（系统不靠绿灯反证实物未动）",
          pre02_t1.review_status == "pending_review"
          and pre02_t1.id in change_res["flagged_take_ids"],
          "拍摄区间与变化时刻重叠 → T1 pending_review 并追加说明",
          f"{pre02_t1.code} review={pre02_t1.review_status}，flagged={change_res['flagged_take_ids']}")

    services.stop_take(
        db, pre02_t1, script,
        actual_performance="右手握杯特写，演员保持动作未中断；第 75 秒画面中杯子被快速换过水。",
        usable_range="前 75 秒（19:26:00–19:27:15）右手持完整杯画面稳定可用；换水后段不入可用范围。",
        deviation="拍摄中道具更换热茶，蒸汽前后不一致；杯位有轻微位移。",
        verdict="recorded", stopped_at=_t(19, 29, 0),
    )
    db.commit()

    # 部门重新核对受影响两项
    services.add_confirmation(db, day, req("S03-PRE-R04"), props1, "confirmed",
                               "已换回符合要求的热茶，杯完整、蒸汽与灯光核对", when=_t(19, 32, 0))
    services.add_confirmation(db, day, req("S03-PRE-R05"), script, "confirmed",
                               "右手持杯动作关系未变，重新核对杯柄方向", when=_t(19, 33, 0))
    db.commit()
    ev_pre02_fixed = cy.evaluate_shot(db, day.id, pre02)
    check("B 开拍中换道具", "受影响项重新确认后许可恢复",
          ev_pre02_fixed["can_start"], f"can_start=true",
          f"can_start={ev_pre02_fixed['can_start']}")

    pre02_t2 = services.start_take(db, pre02, day, script, started_at=_t(19, 34, 0))
    services.stop_take(
        db, pre02_t2, script,
        actual_performance="右手握完整杯特写，蒸汽自然，杯柄朝右。",
        usable_range="整条 22 秒特写可用，作为伤前关系首选条。",
        deviation="无偏差。", verdict="usable", stopped_at=_t(19, 37, 0),
    )
    db.commit()
    check("B 重拍不覆盖", f"补拍新建 {pre02_t2.code}，失败/异常条 {pre02_t1.code} 原记录保留",
          pre02_t2.code != pre02_t1.code and pre02_t1.status == "stopped"
          and pre02_t1.deviation != "" and pre02_t2.take_no == 2,
          "同镜头第二条次独立追加，T1 偏差与待复核状态不被覆盖",
          f"{pre02_t1.code}(review={pre02_t1.review_status}) 保留；新建 {pre02_t2.code}")

    # 场记对 T1 做连续性复核：限定可用范围后通过
    services.review_take(db, pre02_t1, script, "clear",
                         note="变化发生在第 75 秒后，前 75 秒伤前右手持完整杯画面可用，可用范围已限定。")
    db.commit()
    db.refresh(pre02_t1)
    check("B 复核闭环", f"{pre02_t1.code} 经场记复核转为 cleared（限定可用范围）",
          pre02_t1.review_status == "cleared", "复核通过但保留偏差记录",
          f"review={pre02_t1.review_status}")

    # ============ C. 同一道具跨场共用：S01 拍摄 → S04 相反确认 → 漏报 ============
    s01 = shot("S01-MAIN-01")
    s01_confirms = [
        ("S01-R01", wardrobe, "confirmed", "盘发整齐、右手无伤", _t(19, 45, 10)),
        ("S01-R02", wardrobe, "confirmed", "围裙系结、针织衫干净", _t(19, 45, 20)),
        ("S01-R03", props1, "confirmed", "信封在柜台左侧、封口未拆字面朝上", _t(19, 45, 30)),
        ("S01-R04", props1, "confirmed", "完整杯热茶、热气正常", _t(19, 45, 40)),
        ("S01-R05", script, "confirmed", "右手拿起完整杯，杯柄朝右", _t(19, 45, 50)),
        ("S01-R06", script, "confirmed", "台面仅一杯，阿梅背景擦桌", _t(19, 46, 0)),
    ]
    for code, user, result, note, when in s01_confirms:
        services.add_confirmation(db, day, req(code), user, result, note, when=when)
    db.commit()
    ev_s01 = cy.evaluate_shot(db, day.id, s01)
    s01_t1 = services.start_take(db, s01, day, script, started_at=_t(19, 48, 0))
    services.stop_take(
        db, s01_t1, script,
        actual_performance="林岚拉下卷帘、回柜台，右手持杯；雨幕与门头灯氛围到位。",
        usable_range="19:48:10–19:51:30 全景+中景过渡可用。",
        deviation="卷帘声稍大；信封在本条后段才入画（S01-MAIN-02 才有放信动作）。",
        verdict="usable", stopped_at=_t(19, 52, 0),
    )
    db.commit()
    check("C 跨场共用", f"{s01_t1.code} 拍摄完成；信封资产 letter-yellow 同时绑定 S01/S02/S04/S05 要求",
          ev_s01["can_start"] and asset("letter-yellow").shared,
          "同一实物资产跨 4 个场次状态的要求共享",
          f"信封资产 shared=True；S01 条次已拍 {s01_t1.code}")

    # S04 准备：其余项先确认，信封项出现两人相反确认
    s04 = shot("S04-MAIN-01")
    s04_other = [
        ("S04-R01", wardrobe, "confirmed", "右手白纱布包扎位置正确", _t(20, 0, 10)),
        ("S04-R02", wardrobe, "confirmed", "浅灰卫衣符合次日换装", _t(20, 0, 20)),
        ("S04-R04", props1, "confirmed", "碎片在牛皮纸盒、杯柄残片在最上", _t(20, 0, 30)),
        ("S04-R06", props1, "confirmed", "急救包烫伤膏无现代品牌", _t(20, 0, 40)),
        ("S04-R05", script, "confirmed", "左手捏碎片，纱布右手垂放", _t(20, 0, 50)),
    ]
    for code, user, result, note, when in s04_other:
        services.add_confirmation(db, day, req(code), user, result, note, when=when)
    services.add_confirmation(db, day, req("S04-R03"), props1, "confirmed",
                              "信封仍在柜台左侧，封口朝上、与 S01 朝向一致", when=_t(20, 5, 0))
    services.add_confirmation(db, day, req("S04-R03"), props2, "mismatch",
                              "我 20:02 整理柜台时把信封翻面移动过，封口现在朝右；当时忘了登记变化。",
                              when=_t(20, 6, 0))
    db.commit()
    ev_conflict = cy.evaluate_shot(db, day.id, s04)
    state_letter_s04 = cy.requirement_state(db, day.id, req("S04-R03"))
    check("C 相反确认", "两名道具对 S04-R03 给出相反最新确认 → 状态 disputed，S04 开拍被拦",
          state_letter_s04["status"] == cy.ST_DISPUTED and not ev_conflict["can_start"],
          "同一要求两人最新表态 confirmed vs mismatch → 冲突且无许可",
          f"state={state_letter_s04['status_label']}；"
          f"people={[(p['user_name'], p['result']) for p in state_letter_s04['people']]}；"
          f"blockers={[b['code'] for b in ev_conflict['blockers']]}")

    # 发现漏报：AD 补登 late 变化 + 现场说明 → 受影响已拍 S01 条次列待复核
    late_res = services.register_change(
        db, day, ad, kind="late_report",
        title="漏报补登：信封在转场间隙被翻面移动",
        asset_id=asset("letter-yellow").id,
        before_desc="封口朝上、字面朝镜头（S01 拍摄时）",
        after_desc="封口朝右（小吴 20:02 整理柜台时移动）",
        occurred_at=_t(20, 2, 0), registered_at=_t(20, 8, 0), reported_late=True,
        found_note="两名道具确认相反后追查：道具员小吴 20:02 移动信封未预先登记。"
                   "现补登变化并补现场说明；S01-MAIN-01 已拍条次中信封朝向需复核衔接，"
                   "原记录保留，必要时为 S01 另建补拍条次。",
    )
    db.commit()
    db.refresh(s01_t1)
    check("C 漏报传播", "漏报变化传播到 S01/S04 信封要求；已拍 S01 条次转待复核并附现场说明",
          s01_t1.review_status == "pending_review" and s01_t1.id in late_res["flagged_take_ids"]
          and any(n.kind == "late_report" for n in s01_t1.notes),
          "受影响镜次列 pending_review + late_report 说明；系统不据绿灯反证实物未动",
          f"flagged_takes={late_res['flagged_take_ids']}；{s01_t1.code} review={s01_t1.review_status}；"
          f"说明条数={len(s01_t1.notes)}")

    # 解决冲突：恢复朝向并由两人重新确认（旧确认被变化截止线排除）
    services.register_change(
        db, day, props2, kind="restore",
        title="纠正：将信封恢复为 S01 朝向并归位",
        asset_id=asset("letter-yellow").id,
        before_desc="封口朝右、位置偏移",
        after_desc="封口朝上、柜台左侧原位",
        occurred_at=_t(20, 11, 0), registered_at=_t(20, 11, 30),
    )
    services.add_confirmation(db, day, req("S04-R03"), props2, "confirmed",
                              "已按 S01 朝向恢复信封并归位，重新逐项核对", when=_t(20, 12, 0))
    services.add_confirmation(db, day, req("S04-R03"), props1, "confirmed",
                              "复核信封朝向/新旧程度与示意图一致，冲突解除", when=_t(20, 13, 0))
    # S01-R03 的旧确认早于漏报登记，同样失效；为 S01 补拍重新确认
    services.add_confirmation(db, day, req("S01-R03"), props1, "confirmed",
                              "补拍前重新核对信封已归位、与故事顺序衔接", when=_t(20, 14, 0))
    db.commit()
    state_resolved = cy.requirement_state(db, day.id, req("S04-R03"))
    ev_s04_ok = cy.evaluate_shot(db, day.id, s04)
    check("C 冲突解除", "变化后各方最新确认一致 → S04 许可恢复",
          state_resolved["status"] == cy.ST_CONFIRMED and ev_s04_ok["can_start"],
          "disputed → confirmed（仅取每人最新有效表态）",
          f"state={state_resolved['status']}；can_start={ev_s04_ok['can_start']}")

    s04_t1 = services.start_take(db, s04, day, script, started_at=_t(20, 15, 0))
    services.stop_take(
        db, s04_t1, script,
        actual_performance="清晨柜台，林岚左手将碎片放进纸盒，拿起信封停顿。",
        usable_range="20:15:10–20:19:00 中景可用；信封朝向已核对。",
        deviation="演员纱布右手在第 40 秒扶桌，符合要求。",
        verdict="usable", stopped_at=_t(20, 19, 0),
    )
    db.commit()

    # S01 补拍另建条次；原 T1 保持待复核、原记录不动
    ev_s01_re = cy.evaluate_shot(db, day.id, s01)
    s01_t2 = services.start_take(db, s01, day, script, started_at=_t(20, 22, 0))
    services.stop_take(
        db, s01_t2, script,
        actual_performance="补拍：林岚回柜台右手持杯；柜台左侧信封朝向与 S04 一致。",
        usable_range="20:22:08–20:26:30 可用，作为 S01 衔接首选条。",
        deviation="无；本条为漏报后的补拍条次。",
        verdict="usable", stopped_at=_t(20, 26, 0),
    )
    db.commit()
    db.refresh(s01_t1)
    check("C 补拍另建", f"S01 新建 {s01_t2.code}；{s01_t1.code} 仍为待复核且原始表演/偏差记录未改",
          s01_t2.code == "S01-MAIN-01-T2" and s01_t1.review_status == "pending_review"
          and s01_t1.actual_performance != "" and s01_t1.take_no == 1,
          "失败/存疑条次不覆盖，补拍追加新条",
          f"T1={s01_t1.code}({s01_t1.review_status}) 原记录保留；T2={s01_t2.code}(usable)")

    # ============ D. 导演有限例外 → 镜头改场 → 例外失效 ============
    s02 = shot("S02-MAIN-01")
    for code, user, note, when in [
        ("S02-R01", wardrobe, "林岚右手完好", _t(20, 30, 10)),
        ("S02-R03", wardrobe, "针织衫围裙干净", _t(20, 30, 20)),
        ("S02-R04", props1, "完整杯在右手侧杯柄朝右", _t(20, 30, 30)),
        ("S02-R05", props1, "柜台信封与 S01 一致", _t(20, 30, 40)),
        ("S02-R06", script, "隔桌对坐、左手压合同", _t(20, 30, 50)),
    ]:
        services.add_confirmation(db, day, req(code), user, "confirmed", note, when=when)
    db.commit()

    coat_req = req("S02-R02")
    ex = services.approve_exception(
        db, s02, coat_req, director,
        reason="S02-MAIN-01 为过肩中景，周远大衣右襟第二颗扣处于焦外阴影且被合同遮挡；"
               "纽扣连续性改由同场 S02-MAIN-02 近景严格保证，故仅豁免本镜头本要求。",
        scope_note="仅限镜头 S02-MAIN-01 × 要求 S02-R02；不覆盖 S02-MAIN-02，不覆盖任何其他场次。",
    )
    db.commit()
    ev_ex = cy.evaluate_shot(db, day.id, s02)
    check("D 有限例外", "导演批准带具体理由的例外（精确 镜头×要求）→ S02-MAIN-01 许可",
          ev_ex["can_start"] and ev_ex["exception_count"] == 1
          and ev_ex["items"][[i["requirement"].id for i in ev_ex["items"]].index(coat_req.id)]["covered_by_exception"],
          "5 项确认 + R02 被精确例外覆盖",
          f"can_start={ev_ex['can_start']}，exception_count={ev_ex['exception_count']}，"
          f"exception_id={ex.id}，理由 {len(ex.reason)} 字")

    s02_t1 = services.start_take(db, s02, day, script, started_at=_t(20, 36, 0))
    services.stop_take(
        db, s02_t1, script,
        actual_performance="过肩中景：周远推合同，林岚右手搭杯；大衣纽扣在焦外。",
        usable_range="20:36:10–20:40:20 可用（例外镜头，R02 不入焦）。",
        deviation="例外项 R02 本镜头不可辨；已在条次快照记录例外编号。",
        verdict="usable", stopped_at=_t(20, 40, 0),
    )
    db.commit()
    check("D 例外留痕", f"{s02_t1.code} 开拍快照记录例外 {ex.id}",
          any(x.get("exception_id") == ex.id for x in s02_t1.exception_snapshot),
          "条次保存开拍时适用的例外快照",
          f"snapshot={s02_t1.exception_snapshot}")

    # 镜头改场到 S05（按编码取目标场次/状态）
    from .models import Scene, StoryState

    s05_scene_obj = db.scalar(select(Scene).where(Scene.code == "S05"))
    s05_state_obj = db.scalar(
        select(StoryState).where(StoryState.scene_id == s05_scene_obj.id, StoryState.code == "MAIN")
    )
    services.move_shot(db, s02, s05_scene_obj.id, s05_state_obj.id, ad)
    db.commit()
    db.refresh(s02)
    ex_after_move = cy.applicable_exception(db, s02, coat_req)
    ev_moved = cy.evaluate_shot(db, day.id, s02)
    check("D 改场失效", "例外批准后镜头改到 S05：旧例外因 镜头场次/状态 不匹配自动失效，开拍被拒",
          ex_after_move is None and not ev_moved["can_start"]
          and {b["code"] for b in ev_moved["blockers"]} >= {"S05-R01", "S05-R02"},
          "例外不能随镜头漂到别的场次；S05 六项要求均无当前确认",
          f"ex_applies={ex_after_move is not None}；现在适用要求={[b['code'] for b in ev_moved['blockers']][:6]}…")

    # 改回 S02 → 例外重新精确匹配（按场次编码重新取目标，不依赖已被移动的镜头自身）
    s02_scene_obj = db.scalar(select(Scene).where(Scene.code == "S02"))
    s02_state_obj = db.scalar(
        select(StoryState).where(StoryState.scene_id == s02_scene_obj.id, StoryState.code == "MAIN")
    )
    services.move_shot(db, s02, s02_scene_obj.id, s02_state_obj.id, ad)
    db.commit()
    ev_back = cy.evaluate_shot(db, day.id, s02)
    ex_back = cy.applicable_exception(db, s02, coat_req)
    check("D 改回恢复", "镜头改回 S02/MAIN 后，原精确例外重新适用，许可恢复",
          ev_back["can_start"] and ex_back is not None,
          "例外始终绑定原始 镜头×要求×场次状态",
          f"can_start={ev_back['can_start']}，ex_applies={ex_back is not None}")

    # ============ 汇总：当前布置 / 许可 / 待复核 / 待办 / 故事衔接 ============
    board = views_build_board(db, day.id)
    review = views_build_review(db, day.id)

    final_permissions = []
    for card in board["shots"]:
        final_permissions.append({
            "shot_code": card["code"],
            "scene": card["scene_code"],
            "state": card["state_label"],
            "can_start": card["evaluation"]["can_start"],
            "required": card["evaluation"]["required_count"],
            "confirmed": card["evaluation"]["confirmed_count"],
            "exceptions": card["evaluation"]["exception_count"],
            "blockers": [b["code"] for b in card["evaluation"]["blockers"]],
        })

    all_passed = all(cp["passed"] for cp in checkpoints)
    report = {
        "title": "《灯下碎杯》规定场景一键演示报告",
        "day": ser.day_out(day),
        "all_checkpoints_passed": all_passed,
        "checkpoints": checkpoints,
        "final": {
            "permissions": final_permissions,
            "pending_review_takes": [
                {"code": t["code"], "shot": t["shot_code"], "review_status": t["review_status"],
                 "review_note": t["review_note"][-220:]}
                for t in board["pending_takes"]
            ],
            "department_todos": board["requirement_todos"],
            "review_todos_count": len(board["pending_takes"]),
            "stats": board["stats"],
            "story_chain": review["summary"],
            "shoot_order_codes": [t["code"] for t in review["shoot_order"]],
        },
    }
    db.commit()
    return report


# 延迟导入避免循环
from . import views as _views  # noqa: E402


def views_build_board(db: Session, day_id: int) -> dict:
    return _views.build_board(db, day_id)


def views_build_review(db: Session, day_id: int) -> dict:
    return _views.build_review(db, day_id)
