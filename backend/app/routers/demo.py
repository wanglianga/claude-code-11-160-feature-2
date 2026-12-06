"""一键规定演示、协议量化模拟、数据重置与演示账号清单。"""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from .. import simulation
from ..adr_demo import run_adr_demo
from ..db import get_db
from ..deps import current_user
from ..demo import run_demo
from ..models import User
from ..seed import reset_and_seed

router = APIRouter(prefix="/api", tags=["demo"])

DEMO_ACCOUNTS = [
    {"username": "ad", "password": "123456", "display_name": "林溪", "role": "ad",
     "title": "导演助理", "duty": "编场、编镜头、协调与重置演示、建补录任务"},
    {"username": "director", "password": "123456", "display_name": "陈默", "role": "director",
     "title": "导演", "duty": "批准连续性例外、补录替换范围、改词与改画面窗口"},
    {"username": "script", "password": "123456", "display_name": "夏小场", "role": "script",
     "title": "场记", "duty": "开停机、记表演/可用范围/偏差、复核条次"},
    {"username": "wardrobe", "password": "123456", "display_name": "阿绣", "role": "wardrobe",
     "title": "服装造型", "duty": "衣装与角色造型逐项确认、登记变化"},
    {"username": "props1", "password": "123456", "display_name": "老周", "role": "props",
     "title": "道具组长", "duty": "道具逐项确认与变化登记"},
    {"username": "props2", "password": "123456", "display_name": "小吴", "role": "props",
     "title": "道具员", "duty": "道具确认（演示与组长相反确认/漏报）"},
    {"username": "actor1", "password": "123456", "display_name": "周奕", "role": "actor",
     "title": "演员", "duty": "饰 周远；按指派逐句提交补录实录"},
    {"username": "actor2", "password": "123456", "display_name": "苏晚", "role": "actor",
     "title": "演员", "duty": "饰 林岚、阿梅两角（同演员两角色）"},
    {"username": "sound", "password": "123456", "display_name": "老贺", "role": "sound",
     "title": "录音师", "duty": "核查每句实录的字句、时长与前后接词"},
    {"username": "editor1", "password": "123456", "display_name": "祁一", "role": "editor",
     "title": "剪辑师", "duty": "确认可用时长区间、完整试听、选用交接"},
    {"username": "editor2", "password": "123456", "display_name": "祁二", "role": "editor",
     "title": "剪辑师", "duty": "剪辑（与祁一并行选用演示冲突）"},
]


@router.get("/auth/demo-accounts")
def demo_accounts():
    return {"accounts": DEMO_ACCOUNTS}


@router.post("/demo/run")
def demo_run(db: Session = Depends(get_db), _: User = Depends(current_user)):
    report = run_demo(db)
    return report


@router.post("/adr/demo/run")
def adr_demo_run(db: Session = Depends(get_db), _: User = Depends(current_user)):
    """台词补录规定场景一键演示（先跑拍摄日主演示得到真实条次，再编排补录全流程）。"""
    return run_adr_demo(db)


@router.post("/admin/reset")
def admin_reset(db: Session = Depends(get_db), _: User = Depends(current_user)):
    reset_and_seed(db)
    db.commit()
    return {"ok": True, "message": "已重置为初始虚构剧本与拍摄日（无任何条次/确认）"}


@router.get("/simulation/run")
def simulation_run(_: User = Depends(current_user)):
    return simulation.run_simulation()
