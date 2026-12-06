"""端到端验证脚本（不依赖外部服务）：
1. TestClient 启动应用（临时 verify.db，自动播种）；
2. 六个账号登录与错误密码；
3. 一键演示 /api/demo/run，断言全部核对点通过并检查最终状态；
4. 模拟引擎 240 vs 20；
5. 角色权限与例外校验；
6. 重新进入（新客户端同库）数据持久化；
7. 重置后验证“未停机条次不能关拍摄日 / 不能开第二条 / 停机后可关闭”。

运行：cd backend && .venv/bin/python scripts/verify_system.py
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

# 必须在导入 app.config 之前指定临时库
DB_PATH = BACKEND_DIR / "data" / "verify.db"
for suffix in ("", "-wal", "-shm"):
    p = Path(str(DB_PATH) + suffix)
    if p.exists():
        p.unlink()
os.environ["DATABASE_URL"] = f"sqlite:///{DB_PATH}"
os.environ["CONTINUITY_SEED"] = "1"

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402

PASS = 0
FAIL = 0


def ok(name: str, cond: bool, detail: str = "") -> None:
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  ✅ {name}" + (f" — {detail}" if detail else ""))
    else:
        FAIL += 1
        print(f"  ❌ {name}" + (f" — {detail}" if detail else ""))


def login(client: TestClient, username: str, password: str = "123456") -> dict:
    r = client.post("/api/auth/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text
    data = r.json()
    return {"Authorization": f"Bearer {data['token']}"}


def main() -> int:
    print("=" * 78)
    print("片场连续性系统 · 端到端验证")
    print("=" * 78)

    with TestClient(app) as client:
        r = client.get("/api/health")
        ok("健康检查", r.status_code == 200 and r.json()["ok"], r.text[:120])

        acc = client.get("/api/auth/demo-accounts").json()["accounts"]
        ok("演示账号清单 11 个（含补录角色）", len(acc) == 11, f"{[a['username'] for a in acc]}")

        # 登录
        headers = {}
        for a in acc:
            h = login(client, a["username"])
            headers[a["username"]] = h
            me = client.get("/api/auth/me", headers=h)
            ok(f"登录 {a['username']}({a['title']})", me.status_code == 200 and me.json()["role"] == a["role"])
        bad = client.post("/api/auth/login", json={"username": "ad", "password": "wrong"})
        ok("错误密码被拒 401", bad.status_code == 401, str(bad.status_code))
        noauth = client.get("/api/board")
        ok("未带 token 访问被拒 401", noauth.status_code == 401)

        # 一键演示
        print("\n--- 执行一键规定演示 /api/demo/run ---")
        r = client.post("/api/demo/run", headers=headers["ad"])
        ok("演示接口 200", r.status_code == 200, r.text[:300])
        report = r.json()
        for cp in report["checkpoints"]:
            ok(f"[{cp['beat']}] {cp['title']}", cp["passed"],
               f"期望:{cp['expectation']} | 实际:{cp['actual']}")
        ok("演示全部核对点通过", report["all_checkpoints_passed"],
           f"{sum(1 for c in report['checkpoints'] if c['passed'])}/{len(report['checkpoints'])}")

        day_id = report["day"]["id"]
        final = report["final"]
        ok("最终有待复核条次（漏报信封影响 S01 T1）",
           len(final["pending_review_takes"]) >= 1,
           str([t["code"] for t in final["pending_review_takes"]]))
        ok("最终无冲突（相反确认已解决）", final["stats"]["disputed_count"] == 0,
           str(final["stats"]))
        ok("最终无未停机条次", final["stats"]["recording_count"] == 0, str(final["stats"]))
        ok("部门待办非空（S05 未拍 + S02-R02 例外仅限 S02-01）",
           len(final["department_todos"]) >= 7,
           f"{len(final['department_todos'])} 项: "
           f"{[(t['code'], t['status']) for t in final['department_todos']]}")
        chain = final["story_chain"]
        ok("故事顺序 6 个状态节点", chain["node_count"] == 6, str(chain))
        ok("衔接：4 连通 / 1 待复核(S01旧条) / 1 缺失(S05)",
           chain["connected"] == 4 and chain["review"] == 1 and chain["missing"] == 1, str(chain))
        order = final["shoot_order_codes"]
        ok("实际拍摄顺序以 S03-POST 开头（倒序）",
           order[0].startswith("S03-POST") and "S03-PRE" in " ".join(order[:6]),
           str(order))
        # 关键条次不可变/补拍
        take_list = client.get("/api/takes", params={"day_id": day_id}, headers=headers["script"]).json()
        codes = [t["code"] for t in take_list]
        ok("S01 存在 T1(待复核) 与 T2(补拍) 两条",
           "S01-MAIN-01-T1" in codes and "S01-MAIN-01-T2" in codes, str(codes))
        s01_t1 = next(t for t in take_list if t["code"] == "S01-MAIN-01-T1")
        ok("S01-T1 原记录保留且为 pending_review",
           s01_t1["review_status"] == "pending_review" and bool(s01_t1["actual_performance"])
           and any(n["kind"] == "late_report" for n in s01_t1["notes"]),
           s01_t1["review_status"])
        pre02_t1 = next(t for t in take_list if t["code"] == "S03-PRE-02-T1")
        ok("S03-PRE-02-T1 开拍中换道具后已复核通过(cleared)且偏差保留",
           pre02_t1["review_status"] == "cleared" and "更换" in pre02_t1["deviation"],
           pre02_t1["review_status"])
        s02_t1 = next(t for t in take_list if t["code"] == "S02-MAIN-01-T1")
        ok("S02-MAIN-01-T1 保存例外快照",
           len(s02_t1["exception_snapshot"]) == 1
           and s02_t1["exception_snapshot"][0]["requirement_code"] == "S02-R02",
           str(s02_t1["exception_snapshot"]))

        # 看板与待办接口
        board = client.get("/api/board", params={"day_id": day_id}, headers=headers["wardrobe"]).json()
        ok("看板返回镜头评估", len(board["shots"]) == 12, f"{len(board['shots'])} shots")
        wtodo = client.get("/api/todos", params={"day_id": day_id}, headers=headers["wardrobe"]).json()
        ok("服装部门待办按角色过滤", all(t["owner_dept"] == "wardrobe" for t in wtodo["requirement_todos"]),
           f"{len(wtodo['requirement_todos'])} 项")
        ptodo = client.get("/api/todos", params={"day_id": day_id}, headers=headers["props2"]).json()
        ok("道具部门待办按角色过滤", all(t["owner_dept"] == "props" for t in ptodo["requirement_todos"]))

        # 模拟引擎
        print("\n--- 协议模拟 /api/simulation/run ---")
        sim = client.get("/api/simulation/run", headers=headers["ad"]).json()
        ok("全检 240 项次", sim["full_check"]["confirm_events"] == 240)
        ok("复用 20 项次（首 12 + 补 8）", sim["reuse"]["confirm_events"] == 20,
           sim["comparison"]["headline"])
        ok("20 行开拍记录", len(sim["reuse"]["rows"]) == 20)
        ok("4 次变化登记", len(sim["reuse"]["change_log"]) == 4)
        total_fresh = sum(r["fresh_checks"] for r in sim["reuse"]["rows"])
        ok("逐行新核项合计 20", total_fresh == 20, f"fresh sum={total_fresh}")
        ok("复用绑定合计 220（非新观察）", sum(r["reused_bindings"] for r in sim["reuse"]["rows"]) == 220)

        # 权限
        print("\n--- 权限与校验 ---")
        r = client.post("/api/meta/scenes", headers=headers["props1"],
                        json={"code": "SX", "title": "x", "story_order": 99})
        ok("道具账号不能编场 403", r.status_code == 403, str(r.status_code))
        r = client.post("/api/exceptions", headers=headers["props1"],
                         json={"shot_id": 1, "requirement_id": 1, "reason": "需要足够长的具体理由文字"})
        ok("道具账号不能批准例外 403", r.status_code == 403)
        # 找一个真实 shot/req 给导演测理由长度
        script_data = client.get("/api/meta/script", headers=headers["ad"]).json()
        all_shots = client.get("/api/board", headers=headers["ad"]).json()["shots"]
        s05_shot = next(s for s in all_shots if s["code"] == "S05-MAIN-01")
        s05_r01 = next(r for sc in script_data["scenes"] if sc["code"] == "S05"
                        for r in sc["requirements"] if r["code"] == "S05-R01")
        r = client.post("/api/exceptions", headers=headers["director"],
                        json={"shot_id": s05_shot["id"], "requirement_id": s05_r01["id"],
                              "reason": "太短"})
        ok("例外理由 <10 字被拒 422", r.status_code == 422, str(r.status_code))
        # 跨场次例外（镜头当前场次与要求不匹配）
        s02_shot = next(s for s in all_shots if s["code"] == "S02-MAIN-01")
        s05_r02 = next(r for sc in script_data["scenes"] if sc["code"] == "S05"
                       for r in sc["requirements"] if r["code"] == "S05-R02")
        r = client.post("/api/exceptions", headers=headers["director"],
                        json={"shot_id": s02_shot["id"], "requirement_id": s05_r02["id"],
                              "reason": "试图把例外开到别的场次要求上的测试理由"})
        ok("镜头与要求不同场次不能建例外 422", r.status_code == 422, str(r.status_code))

        # ---------- 台词补录（ADR） ----------
        print("\n--- 台词补录（ADR）规定场景演示 /api/adr/demo/run ---")
        r = client.post("/api/adr/demo/run", headers=headers["ad"])
        ok("补录演示接口 200", r.status_code == 200, r.text[:300])
        adr_report = r.json()
        for cp in adr_report["checkpoints"]:
            ok(f"[{cp['beat']}] {cp['title']}", cp["passed"],
               f"期望:{cp['expectation']} | 实际:{cp['actual']}")
        ok("补录演示全部核对点通过", adr_report["all_checkpoints_passed"],
           f"{sum(1 for c in adr_report['checkpoints'] if c['passed'])}/{len(adr_report['checkpoints'])}")

        adr_final = adr_report["final"]
        task1 = adr_final["tasks"][0]
        ok("任务一已完成核验关闭", task1["status"] == "completed", task1["code"])
        ok("任务二（同演员两角色）独立进行中", adr_final["tasks"][1]["status"] == "open",
           adr_final["tasks"][1]["code"])
        ok("正式替换清单仅含获准句（第1/3句）",
           sorted(e["seq"] for e in adr_final["replacement_list"]) == [1, 3],
           str([(e["seq"], e["character_name"]) for e in adr_final["replacement_list"]]))
        panel = adr_final["panel"]
        ok("组织对比：逐句 40s/2 起录 vs 组录 50s/1 起录",
           panel["planned"]["per_line"]["occupation_seconds"] == 40
           and panel["planned"]["per_line"]["starts"] == 2
           and panel["planned"]["group"]["occupation_seconds"] == 50
           and panel["planned"]["group"]["starts"] == 1,
           f"per_line={panel['planned']['per_line']['occupation_seconds']}s "
           f"group={panel['planned']['group']['occupation_seconds']}s")
        ok("实际统计来自真实录次（4 起录/2 句/1 演员苏晚）",
           panel["actual"]["starts"] == 4 and panel["actual"]["recorded_lines"] == 2
           and panel["actual"]["actors"] == ["苏晚"], str(panel["actual"]))
        ok("改画面窗口批准留痕（9000–10000 → 9000–11500）",
           len(adr_final["window_approvals"]) == 1
           and adr_final["window_approvals"][0]["new_max_ms"] == 11500)
        ok("改词批准留痕（旧词→新词）", len(adr_final["text_approvals"]) == 1)
        hist_status = {s["status"] for s in adr_final["selections_history"]}
        ok("选用历史含 current/superseded/conflicted 三类留痕",
           {"current", "superseded", "conflicted"} <= hist_status, str(hist_status))

        # 任务详情与回查链
        detail = client.get(f"/api/adr/tasks/{task1['id']}", headers=headers["editor1"]).json()
        ok("对白清单 4 句、B 两句明确退出保留原声",
           len(detail["lines"]) == 4
           and {l["seq"] for l in detail["lines"] if l["approval_status"] == "withdrawn"} == {2, 4})
        repl_entries = client.get(f"/api/adr/tasks/{task1['id']}/replacement-list",
                                  headers=headers["editor1"]).json()["entries"]
        ok("替换清单接口仅含获准句（不扩大到未批准台词）",
           {e["seq"] for e in repl_entries} == {1, 3})
        sel_id = repl_entries[0]["selection"]["id"]
        trace = client.get(f"/api/adr/selections/{sel_id}/trace", headers=headers["editor1"]).json()
        ok("回查链完整：选用→录次→对白→原条次",
           trace["source_take"]["code"] == "S03-PRE-01-T1"
           and trace["recording"]["id"] == trace["selection"]["recording_id"]
           and trace["line"]["id"] == trace["selection"]["line_id"],
           trace["source_take"]["code"])

        # ADR 角色权限与校验
        r = client.post("/api/adr/tasks", headers=headers["actor1"],
                        json={"take_id": 1, "title": "演员越权建任务", "lines": []})
        ok("演员不能建补录任务 403", r.status_code == 403, str(r.status_code))
        line1 = next(l for l in detail["lines"] if l["seq"] == 1)
        r = client.post(f"/api/adr/lines/{line1['id']}/approve", headers=headers["sound"],
                        json={"note": "录音师越权批准"})
        ok("录音师不能批准替换范围 403", r.status_code == 403)
        r = client.post(f"/api/adr/lines/{line1['id']}/window/change", headers=headers["editor1"],
                        json={"new_min_ms": 9000, "new_max_ms": 12000,
                              "reason": "剪辑师试图自行改画面窗口的测试理由"})
        ok("剪辑师不能批准改画面窗口 403", r.status_code == 403)
        r = client.post("/api/adr/recordings", headers=headers["actor2"],
                        json={"line_id": line1["id"], "content": "x", "duration_ms": 9800.5})
        ok("非整数毫秒时长被拒 422", r.status_code == 422, str(r.status_code))
        r = client.post("/api/adr/recordings", headers=headers["actor2"],
                        json={"line_id": line1["id"], "content": line1["current_text"],
                              "duration_ms": 9800})
        ok("已完成任务不能再上传实录 409", r.status_code == 409, str(r.status_code))
        r = client.post(f"/api/adr/tasks/{task1['id']}/complete", headers=headers["actor1"],
                        json={"note": "演员试图关场"})
        ok("演员不能执行完成核验 403", r.status_code == 403)

        # 前端静态资源（dist 尚未构建时后端给 hint；图片由 vite/public 或 dist 提供）
        r = client.get("/images/cup-intact-right.svg")
        ok("SVG 示意图可经静态目录访问（若已构建）或 404（未构建）",
           r.status_code in (200, 404), f"status={r.status_code}")

    # ---------- 重新进入：新客户端/新会话同一 SQLite 文件，数据继续 ----------
    print("\n--- 持久化：重新打开应用（模拟保存后重新进入本拍摄日） ---")
    with TestClient(app) as client2:
        h_ad = login(client2, "ad")
        board2 = client2.get("/api/board", headers=h_ad).json()
        ok("重新进入后演示条次仍在（演示共 9 条）", board2["stats"]["take_count"] == 9,
           f"take_count={board2['stats']['take_count']}")
        ok("重新进入后待复核条次仍在", board2["stats"]["pending_review_count"] >= 1)
        ok("当前活动拍摄日仍为 D1", board2["day"]["date"] == "2026-12-06", board2["day"]["label"][:40])
        adr_tasks = client2.get("/api/adr/tasks", headers=h_ad).json()
        ok("重新进入后补录任务仍在（ADR-01 已完成 / ADR-02 进行中）",
           len(adr_tasks) == 2 and {t["status"] for t in adr_tasks} == {"completed", "open"},
           str([(t["code"], t["status"]) for t in adr_tasks]))

        # ---------- 未停机语义 + 重置 ----------
        print("\n--- 未停机条次语义与重置 ---")
        r = client2.post("/api/admin/reset", headers=h_ad)
        ok("重置为初始剧本", r.status_code == 200 and r.json()["ok"])
        h_script = login(client2, "script")
        days = client2.get("/api/meta/days", headers=h_script).json()
        day0 = days[0]
        shots = client2.get("/api/board", params={"day_id": day0["id"]}, headers=h_script).json()["shots"]
        shot_a = shots[0]
        shot_b = shots[1]
        r = client2.post(f"/api/takes/shots/{shot_a['id']}/start",
                         headers=h_script, json={"day_id": day0["id"]})
        ok("场记开机成功（初始无确认应被许可拦截！）", r.status_code == 409,
           "初始无确认 → 预期 409 许可拦截")
        # 先由 AD 无法替部门确认（ad 可以）——用 ad 确认该镜头全部要求
        h_ad2 = login(client2, "ad")
        ev = client2.get("/api/board", params={"day_id": day0["id"], "shot_id": shot_a["id"]},
                         headers=h_ad2).json()["shots"][0]["evaluation"]
        for item in ev["items"]:
            rid = item["requirement"]["id"]
            rr = client2.post("/api/confirmations", headers=h_ad2,
                              json={"day_id": day0["id"], "requirement_id": rid,
                                    "result": "confirmed", "note": "验证脚本逐项确认"})
            assert rr.status_code == 200, rr.text
        r = client2.post(f"/api/takes/shots/{shot_a['id']}/start",
                         headers=h_script, json={"day_id": day0["id"]})
        ok("全部确认后开机 200", r.status_code == 200, r.text[:200])
        take_id = r.json()["id"]
        r = client2.post(f"/api/takes/shots/{shot_b['id']}/start",
                         headers=h_script, json={"day_id": day0["id"]})
        ok("已有未停机条次时不能开第二条 409", r.status_code == 409, str(r.status_code))
        close = client2.post(f"/api/meta/days/{day0['id']}/close", headers=h_ad2, json={})
        ok("存在未停机条次时不能关闭拍摄日 409", close.status_code == 409, str(close.status_code))
        board_open = client2.get("/api/board", params={"day_id": day0["id"]}, headers=h_ad2).json()
        ok("看板显示未停机条次且不自动算成功",
           board_open["recording_take"] is not None and board_open["recording_take"]["status"] == "recording",
           str(board_open["recording_take"]["code"] if board_open["recording_take"] else None))
        r = client2.post(f"/api/takes/{take_id}/stop", headers=h_script,
                          json={"actual_performance": "验证用表演", "verdict": "usable"})
        ok("停机记录 200", r.status_code == 200 and r.json()["status"] == "stopped", r.text[:160])
        r = client2.post(f"/api/takes/{take_id}/stop", headers=h_script, json={})
        ok("已停机条次不可覆盖 409", r.status_code == 409)
        close = client2.post(f"/api/meta/days/{day0['id']}/close", headers=h_ad2, json={})
        ok("停机后可关闭拍摄日 200", close.status_code == 200, str(close.status_code))

    print("\n" + "=" * 78)
    print(f"验证结果：PASS={PASS}  FAIL={FAIL}")
    print("=" * 78)
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
