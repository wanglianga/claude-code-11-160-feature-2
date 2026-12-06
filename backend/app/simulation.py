"""12 项要求 × 20 次开拍的复核协议量化模拟（确定性，不触碰数据库）。

场景设定（与题目一致）：同一场 12 项连续性要求；20 次开拍；其中 4 次开拍前各有 2 项
被部门预先登记变化。比较两种协议的“项次确认”工作量，并显式区分：
- 新观察/新确认（真正重新核对实物并产生当前确认）
- 绑定复用（仍有效的旧确认继续生效，不算新观察、不算新照片）
另计范围维护与改动登记成本，以及场记等待（按每项核项模型耗时估算，仅作演示口径）。
"""
from __future__ import annotations

from dataclasses import asdict, dataclass

ITEM_COUNT = 12
START_COUNT = 20
# 在第 n 次开拍（1-based）之前发生的变化：每次 2 项
CHANGE_POINTS: dict[int, list[int]] = {
    3: [0, 1],
    7: [2, 3],
    12: [4, 5],
    17: [6, 7],
}
CHECK_SECONDS_PER_ITEM = 15      # 模型口径：逐项现场核对约 15 秒/项
REGISTER_SECONDS = 45            # 每次变化登记（部门填报+说明）模型耗时
PROPAGATE_SECONDS_PER_ITEM = 10  # 每条受影响要求的传播/边界维护模型耗时


@dataclass
class StartRow:
    start_no: int
    changed_codes: list[str]
    fresh_checks: int
    reused_bindings: int
    evaluations: int
    wait_seconds: int
    note: str


def run_simulation() -> dict:
    codes = [f"R{i + 1:02d}" for i in range(ITEM_COUNT)]

    # ---- 协议 A：每次开拍把 12 项全部重新检查（全检） ----
    full_rows = []
    for n in range(1, START_COUNT + 1):
        full_rows.append({
            "start_no": n,
            "checked_items": ITEM_COUNT,
            "confirm_events": ITEM_COUNT,
            "wait_seconds": ITEM_COUNT * CHECK_SECONDS_PER_ITEM,
        })
    full_confirm_events = START_COUNT * ITEM_COUNT  # 240
    full_wait_seconds = full_confirm_events * CHECK_SECONDS_PER_ITEM

    # ---- 协议 B：绑定复用 + 变化失效（本系统采用） ----
    reuse_rows: list[StartRow] = []
    change_log = []
    fresh_total = 0
    reused_total = 0
    for n in range(1, START_COUNT + 1):
        changed_idx = CHANGE_POINTS.get(n, [])
        changed_codes = [codes[i] for i in changed_idx]
        if n == 1:
            # 第一次开拍前建立首次全量绑定：12 项全部为新观察
            fresh = ITEM_COUNT
            note = "首次开拍前建立场次状态绑定，12 项全部现场确认"
        else:
            fresh = len(changed_idx)  # 只有被登记变化影响的项需要重新核
            note = (
                f"开拍前部门预先登记 {len(changed_idx)} 项变化，仅受影响项失效待核"
                if changed_idx else "无变化登记，有效绑定直接复用，不重复打断部门"
            )
        reused = ITEM_COUNT - fresh
        wait = fresh * CHECK_SECONDS_PER_ITEM
        fresh_total += fresh
        reused_total += reused
        reuse_rows.append(StartRow(
            start_no=n,
            changed_codes=changed_codes,
            fresh_checks=fresh,
            reused_bindings=reused,
            evaluations=ITEM_COUNT,
            wait_seconds=wait,
            note=note,
        ))
        if changed_codes:
            change_log.append({
                "before_start": n,
                "changed_items": changed_codes,
                "registered_by_dept": "props/wardrobe",
                "propagated_requirements": changed_codes,
                "registration_seconds": REGISTER_SECONDS,
                "propagation_seconds": len(changed_codes) * PROPAGATE_SECONDS_PER_ITEM,
                "timing": "开拍前由部门预先登记（非开拍中漏报）",
            })

    reuse_confirm_events = fresh_total  # 12 + 4*2 = 20
    reuse_check_wait_seconds = fresh_total * CHECK_SECONDS_PER_ITEM
    maintenance_seconds = sum(
        c["registration_seconds"] + c["propagation_seconds"] for c in change_log
    )
    total_reuse_overhead_seconds = reuse_check_wait_seconds + maintenance_seconds

    result = {
        "title": "同一场 12 项要求 · 20 次开拍 · 4 次各改 2 项（均预先登记）",
        "assumptions": {
            "item_count": ITEM_COUNT,
            "start_count": START_COUNT,
            "change_rounds": len(CHANGE_POINTS),
            "changed_items_per_round": 2,
            "check_seconds_per_item_model": CHECK_SECONDS_PER_ITEM,
            "register_seconds_model": REGISTER_SECONDS,
            "propagate_seconds_per_item_model": PROPAGATE_SECONDS_PER_ITEM,
            "note": "耗时为演示用模型估算，用于比较两种协议的打断强度；项次确认数为精确计数。",
        },
        "adopted_protocol": "binding-reuse",
        "full_check": {
            "name": "协议一：每次全部重新检查",
            "confirm_events": full_confirm_events,
            "new_observations": full_confirm_events,
            "reused_bindings": 0,
            "model_wait_seconds": full_wait_seconds,
            "model_wait_minutes": round(full_wait_seconds / 60, 1),
            "rows": full_rows,
            "drawback": "未变的服装道具也在每次开拍前被反复打断；部门等待随开拍次数线性放大。",
        },
        "reuse": {
            "name": "协议二：状态绑定 + 变化传播复用（本系统采用）",
            "confirm_events": reuse_confirm_events,
            "first_binding": ITEM_COUNT,
            "supplementary_after_changes": sum(len(v) for v in CHANGE_POINTS.values()),
            "new_observations": fresh_total,
            "reused_bindings": reused_total,
            "item_start_evaluations": START_COUNT * ITEM_COUNT,
            "check_wait_seconds": reuse_check_wait_seconds,
            "check_wait_minutes": round(reuse_check_wait_seconds / 60, 1),
            "maintenance_seconds": maintenance_seconds,
            "maintenance_minutes": round(maintenance_seconds / 60, 1),
            "total_overhead_seconds": total_reuse_overhead_seconds,
            "total_overhead_minutes": round(total_reuse_overhead_seconds / 60, 1),
            "rows": [asdict(r) for r in reuse_rows],
            "change_log": change_log,
            "boundary_rules": [
                "确认绑定到 拍摄日 × 场次剧情状态 × 实物要求；新拍摄日不沿用昨日确认。",
                "部门先登记变化，系统按资产传播使受影响要求的旧确认失效。",
                "未变化要求的有效确认可继续用于后续开拍；复用的是绑定，不是把旧照片当新观察。",
                "每次开拍仍对全部 12 项求值：任一要求无当前有效确认且无精确例外，即拒绝开拍。",
                "漏报变化被发现后，受影响条次转待复核并补现场说明；已拍记录不改，补拍另建条次。",
            ],
        },
        "comparison": {
            "confirm_event_reduction": full_confirm_events - reuse_confirm_events,
            "confirm_event_ratio": round(reuse_confirm_events / full_confirm_events, 3),
            "wait_reduction_minutes": round(
                (full_wait_seconds - reuse_check_wait_seconds) / 60, 1
            ),
            "headline": (
                f"全检 {full_confirm_events} 项次确认；范围复用首次 {ITEM_COUNT} 项 + "
                f"4 轮补核 {sum(len(v) for v in CHANGE_POINTS.values())} 项 = "
                f"{reuse_confirm_events} 项次；另有 4 次改动登记与 8 项传播维护。"
            ),
        },
    }
    # 硬断言，保证题目给定数字成立
    assert full_confirm_events == 240, full_confirm_events
    assert reuse_confirm_events == 20, reuse_confirm_events
    assert fresh_total == 20
    assert reused_total == 220
    return result
