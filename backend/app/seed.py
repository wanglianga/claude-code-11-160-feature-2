"""虚构剧本《灯下碎杯》与演示基础数据种子。

所有图片均为前端 public/images 下的自制 SVG 示意图。
重置 = drop_all + create_all + seed_all；一键演示在此基础上编排。
"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from .db import Base, engine
from .models import (
    Asset,
    Character,
    ContinuityRequirement,
    Scene,
    ShootDay,
    Shot,
    StoryState,
    User,
)
from .security import hash_password

DEMO_PASSWORD = "123456"
DEMO_DATE = "2026-12-06"


USER_SPECS = [
    ("ad", "林溪", "ad", None, "导演助理：编场、编镜头、协调各部门、建补录任务"),
    ("director", "陈默", "director", None, "导演：批准有限连续性例外、批准补录替换范围/改词/改画面窗口"),
    ("script", "夏小场", "script", "场记", "场记：开停机、实际表演/可用范围/偏差、复核"),
    ("wardrobe", "阿绣", "wardrobe", "服装", "服装造型：衣装与角色造型状态确认"),
    ("props1", "老周", "props", "道具", "道具组长：道具布置与变化登记"),
    ("props2", "小吴", "props", "道具", "道具员：道具布置（可与组长给出相反确认）"),
    ("actor1", "周奕", "actor", "演员", "演员：饰 周远；按指派逐句提交补录实录"),
    ("actor2", "苏晚", "actor", "演员", "演员：饰 林岚、阿梅两角（同演员两角色演示）"),
    ("sound", "老贺", "sound", "录音", "录音师：核查每句实录的字句、时长与前后接词"),
    ("editor1", "祁一", "editor", "剪辑", "剪辑师：确认可用时长区间、完整试听、选用交接"),
    ("editor2", "祁二", "editor", "剪辑", "剪辑师：与祁一并行选用（冲突演示）"),
]


def seed_users(db: Session) -> dict[str, User]:
    """幂等补齐演示账号：已存在的用户名跳过（老库升级也能拿到新角色账号）。"""
    users: dict[str, User] = {}
    for username, name, role, dept, _desc in USER_SPECS:
        u = db.scalar(select(User).where(User.username == username))
        if u is None:
            salt, pw_hash = hash_password(DEMO_PASSWORD)
            u = User(
                username=username, display_name=name, role=role, dept=dept,
                password_salt=salt, password_hash=pw_hash,
            )
            db.add(u)
        users[username] = u
    db.flush()
    return users


def seed_script(db: Session) -> dict:
    # ---------- 角色 ----------
    chars = {
        "linlan": Character(code="linlan", name="林岚", profile="32 岁，「岚记面馆」老板。三年前周远不告而别；雨夜争执中右手被碎杯划伤。"),
        "zhouyuan": Character(code="zhouyuan", name="周远", profile="34 岁，食材供应商，林岚旧识。雨夜带来一封当年未寄出的信。"),
        "amei": Character(code="amei", name="阿梅", profile="22 岁，面馆服务员，雨夜提前下班，仅在背景出现。"),
    }
    db.add_all(chars.values())

    # ---------- 实物/造型资产（可登记变化、可跨场共用） ----------
    assets = {
        "cup-intact": Asset(code="cup-intact", name="青瓷杯（完整）", kind="prop", owner_dept="props",
                            description="林岚母亲留下的青瓷杯，伤前始终完整；杯柄朝右、盛七分热茶。",
                            reference_image="/images/cup-intact-right.svg"),
        "cup-broken": Asset(code="cup-broken", name="青瓷杯（破碎版道具）", kind="prop", owner_dept="props",
                            description="同一剧情杯子的破碎筹备道具：两瓣主片+杯柄残件+若干碎片，杯口缺角。",
                            reference_image="/images/cup-broken-left.svg"),
        "cup-shards": Asset(code="cup-shards", name="碎瓷片与茶渍套装", kind="prop", owner_dept="props",
                            description="桌面散落碎瓷片、杯柄残件与茶水渍；清晨收进牛皮纸盒。"),
        "letter-yellow": Asset(code="letter-yellow", name="泛黄信封（旧信）", kind="prop", owner_dept="props",
                               shared=True, description="周远带来的三年前未寄出的信；S01 放上柜台后，S02/S04/S05 跨场共用同一封。",
                               reference_image="/images/envelope.svg"),
        "coat-zhou": Asset(code="coat-zhou", name="周远深灰大衣", kind="costume", owner_dept="wardrobe",
                            shared=True, description="右襟五颗纽扣；S02/S03 伤前齐全，S03 高潮被扯落第二颗，S05 仍缺。",
                            reference_image="/images/coat-buttons.svg"),
        "knit-lin": Asset(code="knit-lin", name="林岚米白针织衫", kind="costume", owner_dept="wardrobe",
                          description="雨夜场次服装；伤前袖口干净，伤后右袖口有茶水湿痕。"),
        "apron-lin": Asset(code="apron-lin", name="林岚藏青围裙", kind="costume", owner_dept="wardrobe",
                           description="藏青帆布围裙，身后系结。"),
        "hand-healthy": Asset(code="hand-healthy", name="林岚右手（完好造型）", kind="character", owner_dept="wardrobe",
                              description="右手无伤痕、无红痕妆。"),
        "hand-injury": Asset(code="hand-injury", name="林岚右手（烫伤红痕妆）", kind="character", owner_dept="wardrobe",
                             description="右手背约 3cm 红痕与轻微烫伤妆，指节泛红。"),
        "hand-bandage": Asset(code="hand-bandage", name="林岚右手（纱布包扎）", kind="character", owner_dept="wardrobe",
                              description="次日清晨右手背至手掌缠白色纱布。"),
        "cuff-wet": Asset(code="cuff-wet", name="针织衫右袖口茶水湿痕", kind="costume", owner_dept="wardrobe",
                          description="米白针织衫右袖口至小臂深色茶水晕染。"),
    }
    db.add_all(assets.values())
    db.flush()

    # ---------- 场次与剧本正文 ----------
    scenes_data = [
        {
            "code": "S01", "title": "夜雨归店", "story_order": 1,
            "location": "岚记面馆 · 门头与柜台", "time_label": "雨夜 21:40",
            "image": "/images/s01-night-shop.svg",
            "synopsis": "打烊后的面馆，林岚收拾柜台，右手握着母亲留下的青瓷杯。雨幕中周远推门而入，把一封泛黄的旧信放在柜台上。",
            "script": (
                "【S01 夜雨归店 / 故事顺序 1】\n"
                "雨声。门头灯在湿石板上晕开黄光。林岚（32，藏青围裙、米白针织衫）拉下一半卷帘，"
                "回到柜台后，右手拿起那只完整的青瓷杯——杯柄朝右，她习惯用右手。\n"
                "柜台左侧还空着。她把杯子放下又拿起。\n"
                "风铃响。周远（34，深灰大衣，右襟五颗纽扣齐全）收伞进门，肩背带着雨气。"
                "他没有寒暄，只把一只泛黄的信封轻轻放在柜台左侧：「三年了。这封信，我当年没寄出去。」\n"
                "林岚的右手停在杯柄上。"
            ),
            "states": [("MAIN", "夜雨基准", 1, "本场为单一雨夜基准状态：杯完整、右手完好、大衣纽扣齐全、信封刚到柜台。")],
        },
        {
            "code": "S02", "title": "旧客登门", "story_order": 2,
            "location": "岚记面馆 · 堂食区", "time_label": "雨夜 22:05",
            "image": "/images/s01-night-shop.svg",
            "synopsis": "两人隔桌对坐。周远谈供货合同与旧信，林岚始终右手搭在完整杯旁。信封在柜台，是 S01 那同一封。",
            "script": (
                "【S02 旧客登门 / 故事顺序 2】\n"
                "堂食区只亮一桌灯。周远脱下? 不——他仍穿着深灰大衣，五颗纽扣扣着四颗，第二颗在灯下清楚。"
                "他把供货合同推过桌面，左手压住纸角。\n"
                "周远：「以后各家面馆的货，我供。就当……重新认识一次。」\n"
                "林岚没看合同。她的右手搭在青瓷杯旁，杯里七分热茶还冒着细汽，杯柄始终朝右。\n"
                "镜头摇向柜台：那只泛黄信封躺在左侧木架旁，封口未拆，和 S01 是同一封。\n"
                "林岚：「信你留着。我们之间，早就打完烊了。」"
            ),
            "states": [("MAIN", "对坐基准", 1, "冲突前：所有物品与 S01 一致，服装纽扣齐全。")],
        },
        {
            "code": "S03", "title": "灯下碎杯", "story_order": 3,
            "location": "岚记面馆 · 堂食区灯下", "time_label": "雨夜 22:20",
            "image": "/images/s03-climax.svg",
            "synopsis": "争执升级，周远挥手扫落青瓷杯。杯子碎裂，林岚右手被碎片与热茶划伤——故事在此分为伤前/伤后两个必须分别建立的状态。",
            "script": (
                "【S03 灯下碎杯 / 故事顺序 3】\n"
                "周远起身去拉她，林岚后退，右手仍握着那只完整的青瓷杯。\n"
                "周远：「林岚，那杯子——」\n"
                "他伸手不是抢杯，却在争执中扫过她的手腕。青瓷杯脱手，砸在桌沿又落到地上，"
                "脆响。茶与碎瓷溅开。林岚闷哼一声，右手背被划开一道红痕，热茶烫红指节。\n"
                "——伤前（PRE）：右手、完整杯、齐全纽扣、干净袖口。\n"
                "——伤后（POST）：右手红痕妆、右袖口湿痕、周远大衣第二颗纽扣在拉扯中扯落、"
                "杯子破碎，林岚改用左手拾起带杯柄的残片。\n"
                "周远僵在原地，看着她用左手把碎瓷一片一片拢起。"
            ),
            "states": [
                ("PRE", "伤前", 1, "冲突发生前的剧情状态：林岚右手完好，右手持完整青瓷杯；周远大衣五扣齐全；桌面干净。"),
                ("POST", "伤后", 2, "碎杯与受伤后的剧情状态：右手烫伤红痕、袖口湿痕、大衣缺第二扣、青瓷杯破碎、林岚左手持破杯残片。"),
            ],
        },
        {
            "code": "S04", "title": "清晨余波", "story_order": 4,
            "location": "岚记面馆 · 柜台", "time_label": "次日清晨 06:50",
            "image": "/images/s04-morning.svg",
            "synopsis": "次日清晨，林岚右手缠着纱布收拾昨夜。信封仍在柜台原处；碎杯碎片收进纸盒。时间已跳转，服装可以更换，但道具与伤势必须连续。",
            "script": (
                "【S04 清晨余波 / 故事顺序 4】\n"
                "晨光从卷帘门缝切进来。林岚换了浅灰卫衣，右手缠着干净白纱布，用左手把碎瓷片"
                "一片片放进牛皮纸盒——带杯柄的那块压在最上面。\n"
                "柜台上，急救包和烫伤膏摊开。那只泛黄信封还在柜台左侧，"
                "和昨夜是同一封（道具跨场共用，位置与朝向需要核对）。\n"
                "她拿起信封，没有拆，只是把它和纸盒并排放在一起。"
            ),
            "states": [("MAIN", "次日清晨", 1, "时间跳转后的状态：右手纱布、换装；信封与碎杯延续 S03；不要求延续雨夜服装。")],
        },
        {
            "code": "S05", "title": "晨光回信", "story_order": 5,
            "location": "岚记面馆 · 门口与柜台", "time_label": "次日清晨 07:10",
            "image": "/images/s04-morning.svg",
            "synopsis": "周远带着药膏回到门口，仍穿那件缺了第二颗纽扣的深灰大衣。林岚用左手把拼合的破杯推到他面前。故事在晨光里收束。",
            "script": (
                "【S05 晨光回信 / 故事顺序 5】\n"
                "风铃响。周远站在门框的晨光里，深灰大衣右襟第二颗纽扣的位置空着，线脚还在——"
                "和昨夜拉扯后一致，没有凭空恢复。\n"
                "他把烫伤膏放在门口，不敢进来。\n"
                "林岚右手纱布垂在身侧，用左手把拼合后仍带着裂纹的青瓷杯推过柜台。"
                "杯子没有复原，但被拼住了。柜台左侧，泛黄信封仍在。\n"
                "林岚：「扣子掉了。」\n"
                "周远低头：「我知道。……信，你要不要现在看？」\n"
                "（剧终）"
            ),
            "states": [("MAIN", "晨光和解", 1, "延续 S04 伤势与 S03 伤后的大衣缺扣、碎杯、共用信封。")],
        },
    ]

    scene_map: dict[str, Scene] = {}
    state_map: dict[tuple[str, str], StoryState] = {}
    for sd in scenes_data:
        scene = Scene(
            code=sd["code"], title=sd["title"], story_order=sd["story_order"],
            location=sd["location"], time_label=sd["time_label"], synopsis=sd["synopsis"],
            script_text=sd["script"], reference_image=sd["image"],
        )
        db.add(scene)
        db.flush()
        scene_map[sd["code"]] = scene
        for code, label, order, desc in sd["states"]:
            st = StoryState(scene_id=scene.id, code=code, label=label, story_order=order, description=desc)
            db.add(st)
            db.flush()
            state_map[(sd["code"], code)] = st

    # ---------- 连续性要求（按 场次×状态） ----------
    # 字段: scene, state, code, category, title, detail, dept, asset?, character?, image?
    R = ContinuityRequirement
    req_specs: list[dict] = [
        # ===== S01 夜雨归店（6） =====
        dict(scene="S01", state="MAIN", code="S01-R01", category="character",
             title="林岚造型：盘发整齐、双手无伤",
             detail="黑色盘发无散落；双手干净，右手背无红痕、无纱布、无烫伤妆。",
             dept="wardrobe", character="linlan", asset="hand-healthy",
             image="/images/cup-intact-right.svg"),
        dict(scene="S01", state="MAIN", code="S01-R02", category="costume",
             title="林岚围裙与针织衫",
             detail="藏青帆布围裙穿戴整齐、身后系结；米白针织衫领口袖口干净无湿痕。",
             dept="wardrobe", asset="apron-lin"),
        dict(scene="S01", state="MAIN", code="S01-R03", category="prop",
             title="泛黄信封在柜台左侧",
             detail="S01 周远放上柜台的同一封泛黄信封；位于柜台左侧木架旁，封口未拆、字面朝上。",
             dept="props", asset="letter-yellow", image="/images/envelope.svg"),
        dict(scene="S01", state="MAIN", code="S01-R04", category="prop",
             title="青瓷杯完整、盛热茶",
             detail="母亲遗物青瓷杯完整无裂、杯口无缺；盛七分热茶，有可见热气。",
             dept="props", asset="cup-intact", image="/images/cup-intact-right.svg"),
        dict(scene="S01", state="MAIN", code="S01-R05", category="action",
             title="动作关系：右手持完整杯",
             detail="林岚以右手握持/拿起完整青瓷杯，杯柄朝右；建立“右手—完整杯”的动作关系，供 S03 伤前呼应。",
             dept="script", asset="cup-intact", image="/images/cup-intact-right.svg"),
        dict(scene="S01", state="MAIN", code="S01-R06", category="action",
             title="台面仅此一杯、背景阿梅擦桌",
             detail="柜台/桌面只有一只青瓷杯，不得出现碎瓷或第二只杯；阿梅在背景擦桌且不抢戏。",
             dept="script"),
        # ===== S02 旧客登门（6） =====
        dict(scene="S02", state="MAIN", code="S02-R01", category="character",
             title="林岚右手完好",
             detail="林岚右手无伤痕无妆效，与 S01 一致。",
             dept="wardrobe", character="linlan", asset="hand-healthy"),
        dict(scene="S02", state="MAIN", code="S02-R02", category="costume",
             title="周远大衣五颗纽扣齐全",
             detail="深灰大衣右襟五颗纽扣（领口下第一至第五）齐全，出镜时扣好四颗；第二颗必须在。",
             dept="wardrobe", asset="coat-zhou", image="/images/coat-buttons.svg"),
        dict(scene="S02", state="MAIN", code="S02-R03", category="costume",
             title="林岚雨夜服装无湿损",
             detail="米白针织衫+藏青围裙，干净干燥，无茶水湿痕、无破损。",
             dept="wardrobe", asset="knit-lin"),
        dict(scene="S02", state="MAIN", code="S02-R04", category="prop",
             title="完整杯在林岚右手侧",
             detail="完整青瓷杯置于桌面林岚右手侧，杯柄朝右，茶量七分；与 S01 同一只。",
             dept="props", asset="cup-intact", image="/images/cup-intact-right.svg"),
        dict(scene="S02", state="MAIN", code="S02-R05", category="prop",
             title="信封跨场一致（柜台）",
             detail="柜台左侧的泛黄信封即 S01 同一封；位置、封口朝向、新旧程度一致。",
             dept="props", asset="letter-yellow", image="/images/envelope.svg"),
        dict(scene="S02", state="MAIN", code="S02-R06", category="action",
             title="隔桌对坐、手部关系",
             detail="两人隔桌一臂距离；林岚右手搭在杯旁，周远左手压供货合同；合同为普通打印纸。",
             dept="script"),
        # ===== S03 伤前 PRE（6） =====
        dict(scene="S03", state="PRE", code="S03-PRE-R01", category="character",
             title="伤前：林岚右手无伤",
             detail="右手背、手指、指节无红痕、无烫伤妆、无纱布；这是伤前状态的核心角色条件。",
             dept="wardrobe", character="linlan", asset="hand-healthy"),
        dict(scene="S03", state="PRE", code="S03-PRE-R02", category="costume",
             title="伤前：右袖口干净",
             detail="米白针织衫右袖口至小臂干净，无茶水湿痕、无污渍。",
             dept="wardrobe", asset="knit-lin"),
        dict(scene="S03", state="PRE", code="S03-PRE-R03", category="costume",
             title="伤前：大衣五扣齐全",
             detail="周远深灰大衣右襟第二颗纽扣在，五颗齐全（与 S02 一致）；不得提前缺扣。",
             dept="wardrobe", asset="coat-zhou", image="/images/coat-buttons.svg"),
        dict(scene="S03", state="PRE", code="S03-PRE-R04", category="prop",
             title="伤前：青瓷杯完整",
             detail="青瓷杯完整无裂、杯口无缺角、釉面完好；盛七分热茶。",
             dept="props", asset="cup-intact", image="/images/cup-intact-right.svg"),
        dict(scene="S03", state="PRE", code="S03-PRE-R05", category="action",
             title="伤前动作关系：右手持完整杯",
             detail="林岚以右手握住完整杯举起/对峙；动作关系必须是【右手 + 完整杯】，与伤后【左手 + 破杯】严格对照。",
             dept="script", asset="cup-intact", image="/images/cup-intact-right.svg"),
        dict(scene="S03", state="PRE", code="S03-PRE-R06", category="prop",
             title="伤前：桌面无碎瓷无渍",
             detail="冲突前桌面干净，无碎瓷片、无茶水渍扩散、无备用碎片入镜。",
             dept="props"),
        # ===== S03 伤后 POST（6） =====
        dict(scene="S03", state="POST", code="S03-POST-R01", category="character",
             title="伤后：右手烫伤红痕妆",
             detail="林岚右手背一道约 3cm 红痕+轻微烫伤妆，指节泛红；妆效位置与杯碎飞溅方向一致。",
             dept="wardrobe", character="linlan", asset="hand-injury"),
        dict(scene="S03", state="POST", code="S03-POST-R02", category="costume",
             title="伤后：右袖口茶水湿痕",
             detail="米白针织衫右袖口至小臂有深色茶水晕染湿痕，范围与泼洒动作匹配。",
             dept="wardrobe", asset="cuff-wet"),
        dict(scene="S03", state="POST", code="S03-POST-R03", category="costume",
             title="伤后：大衣缺第二颗扣",
             detail="周远大衣右襟第二颗纽扣在拉扯中扯落，仅余线脚；其余四颗在。缺扣位置前后镜头一致。",
             dept="wardrobe", asset="coat-zhou", image="/images/coat-buttons.svg"),
        dict(scene="S03", state="POST", code="S03-POST-R04", category="prop",
             title="伤后：青瓷杯破碎",
             detail="青瓷杯为破碎筹备道具：两瓣主片、杯口缺角、若干碎片；不得在伤后镜头里出现完整杯。",
             dept="props", asset="cup-broken", image="/images/cup-broken-left.svg"),
        dict(scene="S03", state="POST", code="S03-POST-R05", category="action",
             title="伤后动作关系：左手持破杯",
             detail="林岚改用左手拾起/握住带杯柄的破杯残片；右手缩回护在身前。动作关系必须是【左手 + 破杯】。",
             dept="script", asset="cup-broken", image="/images/cup-broken-left.svg"),
        dict(scene="S03", state="POST", code="S03-POST-R06", category="prop",
             title="伤后：碎瓷与茶渍布局",
             detail="碎瓷片与茶水渍散落桌面，含带杯柄残块；布局在同状态各镜头间保持方向一致。",
             dept="props", asset="cup-shards", image="/images/s03-climax.svg"),
        # ===== S04 清晨余波（6） =====
        dict(scene="S04", state="MAIN", code="S04-R01", category="character",
             title="次日：右手纱布包扎",
             detail="林岚右手背至手掌缠干净白色纱布，覆盖红痕；纱布层数与位置在 S04/S05 一致。",
             dept="wardrobe", character="linlan", asset="hand-bandage"),
        dict(scene="S04", state="MAIN", code="S04-R02", category="costume",
             title="次日：浅灰卫衣（允许换装）",
             detail="时间已跳转至次日清晨，林岚换浅灰卫衣；不要求延续雨夜针织衫/围裙，但须整洁居家感。",
             dept="wardrobe"),
        dict(scene="S04", state="MAIN", code="S04-R03", category="prop",
             title="信封仍在柜台（跨场共用）",
             detail="泛黄信封即 S01/S02 同一封，清晨仍在柜台左侧；位置与封口朝向须与前面已拍条次核对。",
             dept="props", asset="letter-yellow", image="/images/envelope.svg"),
        dict(scene="S04", state="MAIN", code="S04-R04", category="prop",
             title="碎杯碎片收进纸盒",
             detail="S03 碎杯的同一批碎片收在牛皮纸盒中置于桌角，带杯柄残片在最上。",
             dept="props", asset="cup-shards"),
        dict(scene="S04", state="MAIN", code="S04-R05", category="action",
             title="左手整理碎片、纱布右手垂放",
             detail="林岚以左手捏取碎片/胶水瓶；缠纱布的右手自然垂放或扶桌，不得用右手精细动作。",
             dept="script", asset="cup-shards"),
        dict(scene="S04", state="MAIN", code="S04-R06", category="prop",
             title="急救包与烫伤膏",
             detail="柜台摊开急救包、烫伤膏一支，包装无现代品牌穿帮。",
             dept="props"),
        # ===== S05 晨光回信（6） =====
        dict(scene="S05", state="MAIN", code="S05-R01", category="character",
             title="林岚右手纱布延续",
             detail="白色纱布与 S04 完全一致，不得在和解镜头中突然痊愈。",
             dept="wardrobe", character="linlan", asset="hand-bandage"),
        dict(scene="S05", state="MAIN", code="S05-R02", category="costume",
             title="大衣仍缺第二颗扣",
             detail="周远清晨再到，深灰大衣右襟第二颗扣仍缺失（延续 S03 伤后），不得恢复成五扣。",
             dept="wardrobe", asset="coat-zhou", image="/images/coat-buttons.svg"),
        dict(scene="S05", state="MAIN", code="S05-R03", category="prop",
             title="信封在柜台可被拿起",
             detail="泛黄信封仍在柜台左侧（跨 S01-S05 共用）；本场林岚可拿起，朝向与前几场连续。",
             dept="props", asset="letter-yellow", image="/images/envelope.svg"),
        dict(scene="S05", state="MAIN", code="S05-R04", category="prop",
             title="拼合破杯带裂纹",
             detail="青瓷杯已被拼合/胶带固定，裂纹可见、杯口仍缺；不得换成完整杯或新杯。",
             dept="props", asset="cup-broken"),
        dict(scene="S05", state="MAIN", code="S05-R05", category="action",
             title="左手推拼合破杯",
             detail="林岚以左手将拼合破杯推过柜台；纱布右手扶桌；动作关系延续伤后【左手处理破杯】。",
             dept="script", asset="cup-broken"),
        dict(scene="S05", state="MAIN", code="S05-R06", category="action",
             title="门口晨光与缺扣朝向",
             detail="周远站在门框晨光中，缺扣一侧朝向镜头可辨；风铃、门头灯与 S01 同一店面。",
             dept="script", asset="coat-zhou"),
    ]
    for i, spec in enumerate(req_specs):
        req = R(
            scene_id=scene_map[spec["scene"]].id,
            state_id=state_map[(spec["scene"], spec["state"])].id,
            code=spec["code"], category=spec["category"], title=spec["title"], detail=spec["detail"],
            owner_dept=spec["dept"], sort_order=i, active=True,
            reference_image=spec.get("image"),
            character_id=chars[spec["character"]].id if spec.get("character") else None,
            asset_id=assets[spec["asset"]].id if spec.get("asset") else None,
        )
        db.add(req)

    # ---------- 拍摄日 ----------
    day = ShootDay(
        date=DEMO_DATE, label="拍摄日 D1 · 2026-12-06（现场倒序：先 S03 伤后/伤前，再 S01/S04/S02/S05）",
        status="active",
        note="剧情顺序 S01→S05；本日实际开拍顺序不按故事顺序。所有确认仅对本拍摄日有效。",
    )
    db.add(day)
    db.flush()

    # ---------- 镜头计划（明确属于场次+状态） ----------
    shot_specs = [
        ("S01", "MAIN", 1, "S01-MAIN-01", "全景", "雨巷门头→林岚拉下卷帘、回柜台；建立雨夜店面。", 10),
        ("S01", "MAIN", 2, "S01-MAIN-02", "中景", "周远收伞进门，将泛黄信封放在柜台左侧，台词「三年了」。", 11),
        ("S02", "MAIN", 1, "S02-MAIN-01", "中景", "隔桌对坐，周远推合同、谈供货；林岚右手搭杯旁。", 12),
        ("S02", "MAIN", 2, "S02-MAIN-02", "近景", "手部关系镜头：右手与完整杯柄、周远左手压合同；摇向柜台信封。", 13),
        ("S03", "PRE", 1, "S03-PRE-01", "中景", "争执起，林岚后退、右手举着完整杯；周远起身。", 1),
        ("S03", "PRE", 2, "S03-PRE-02", "特写", "伤前核心关系特写：右手握完整青瓷杯、杯柄朝右。", 2),
        ("S03", "POST", 1, "S03-POST-01", "近景", "碎杯落地后：碎瓷茶渍、林岚右手红痕、周远缺扣大衣。", 3),
        ("S03", "POST", 2, "S03-POST-02", "特写", "伤后核心关系特写：左手拾起带杯柄破杯残片。", 4),
        ("S04", "MAIN", 1, "S04-MAIN-01", "中景", "清晨柜台，林岚纱布右手、左手把碎片放进纸盒。", 5),
        ("S04", "MAIN", 2, "S04-MAIN-02", "特写", "左手拼碎片、急救包与柜台信封；晨光切入。", 6),
        ("S05", "MAIN", 1, "S05-MAIN-01", "全景", "门口晨光，周远穿缺扣大衣站立，放烫伤膏。", 7),
        ("S05", "MAIN", 2, "S05-MAIN-02", "中景", "林岚左手把拼合破杯推过柜台，两人和解；信封在侧。", 8),
    ]
    for scene_code, state_code, seq, code, size, desc, order in shot_specs:
        db.add(Shot(
            scene_id=scene_map[scene_code].id, state_id=state_map[(scene_code, state_code)].id,
            code=code, seq=seq, shot_size=size, description=desc, planned_order=order, status="planned",
        ))

    db.flush()
    return {"scenes": scene_map, "states": state_map, "assets": assets}


def init_db() -> None:
    Base.metadata.create_all(bind=engine)


def seed_all(db: Session) -> dict:
    """在已有空库上写入种子（若剧本已存在则只补齐账号）。"""
    existing = db.scalar(select(User).where(User.username == "ad"))
    if existing:
        return {"already": True}
    seed_users(db)
    return seed_script(db)


def ensure_seed_users(db: Session) -> None:
    """启动时幂等补齐演示账号（老库升级后也能登录新增的补录角色）。"""
    seed_users(db)


# 重置时保留账号与登录 token：一键演示/重置后当前登录会话不失效，可继续操作。
_PRESERVE_TABLES = {"users", "auth_tokens"}


def reset_and_seed(db: Session) -> dict:
    """演示/重置用：清空全部业务表并重新播种剧本与拍摄日；保留账号和登录态。"""
    # 调用方会话可能已加载过旧数据（如鉴权依赖），先清空身份映射
    db.expunge_all()
    # 按外键依赖的逆序删除业务数据（sorted_tables 为父表在前）
    for table in reversed(Base.metadata.sorted_tables):
        if table.name in _PRESERVE_TABLES:
            continue
        db.execute(table.delete())
    db.flush()
    return seed_script(db)
