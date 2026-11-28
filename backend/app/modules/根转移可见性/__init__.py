# -*- coding: utf-8 -*-
"""根转移可见性：根转移后，任意已挂路径的解释坐标系必须唯一可复算。

正确性钉死：
- 转移与已挂解释重写/钉快照同票（同一事务提交，半截转移整体回滚到转移前水位）。
- 转移中新挂申请与读解释并发一律失败闭（409）。
- 禁止只改文案根路径：根路径、世代、物化实体同事务落库。

两臂互斥物化（同名空间混用快照与映射即双解，核证判 invalid）：
- 解释快照臂 snap：转移瞬间把每笔已挂、尚无快照的条目的解释后路径钉入不可变
  快照表；之后读只咬快照，再改根旧解释不漂移。
- 重基映射臂 map：转移同票物化 旧前缀→新根 映射行；读只经映射链解析，
  缺映射行即失败，不得回落旧前缀；再改根解释随链前漂（与快照臂可区分）。

读路径不变量：解释只咬快照表或映射表之一；读路径不取当前根路径串、不拼旧前缀，
绝不同时查当前根与旧前缀充当答案。
"""
from __future__ import annotations

import time
import uuid
from datetime import datetime, timezone

from app.db import 连接

两臂 = ("snap", "map")


class 根转移错(Exception):
    """业务错误：状态码 + 详情，路由层翻译成 HTTPException。"""

    def __init__(self, 状态码: int, 详情: str):
        super().__init__(详情)
        self.状态码 = 状态码
        self.详情 = 详情


class _注入断点(Exception):
    """测试注入：物化之后、换根之前断在这里，验证半截转移回滚。"""


def 此刻() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def 规范根(p: str) -> str:
    p = (p or "").strip()
    if not p.startswith("/"):
        raise 根转移错(400, f"根路径须为绝对路径：{p!r}")
    while "//" in p:
        p = p.replace("//", "/")
    return p.rstrip("/") or "/"


def 前缀匹配(路径: str, 前缀: str) -> bool:
    """段对齐前缀匹配：/r1 匹配 /r1 与 /r1/x，不匹配 /r10。"""
    if 前缀 == "/":
        return 路径.startswith("/")
    return 路径 == 前缀 or 路径.startswith(前缀 + "/")


def 重基(路径: str, 旧前缀: str, 新根: str) -> str:
    """把 旧前缀 坐标系下的 路径 改写到 新根 坐标系。调用前须 前缀匹配。"""
    if not 前缀匹配(路径, 旧前缀):
        raise 根转移错(409, f"路径 {路径} 不在旧前缀 {旧前缀} 下，拒绝重基")
    余 = 路径 if 旧前缀 == "/" else 路径[len(旧前缀):]
    return (新根.rstrip("/") + 余) or "/"


def 取根或默认(c, 名空间键: str) -> dict:
    r = c.execute("SELECT * FROM 名空间根 WHERE 名空间键=?", (名空间键,)).fetchone()
    if r:
        return dict(r)
    return {"名空间键": 名空间键, "根路径": "/", "世代": 0, "臂": "snap", "转移中": 0, "更新时": ""}


def 确保根(c, 名空间键: str, 臂: str = "snap") -> dict:
    """写路径用：名空间无根行则补建（兼容旧库），返回根行。"""
    r = c.execute("SELECT * FROM 名空间根 WHERE 名空间键=?", (名空间键,)).fetchone()
    if r:
        return dict(r)
    if 臂 not in 两臂:
        raise 根转移错(400, f"臂须为 {'|'.join(两臂)}")
    c.execute(
        "INSERT INTO 名空间根(名空间键,根路径,世代,臂,转移中,更新时) VALUES (?,?,0,?,0,?)",
        (名空间键, "/", 臂, 此刻()),
    )
    return 取根或默认(c, 名空间键)


def 申请闸(根: dict) -> None:
    """转移中新挂申请失败闭。"""
    if 根["转移中"]:
        raise 根转移错(409, "转移中，新挂申请失败闭")


def 目标闸(根: dict, 目标路径: str) -> None:
    """新挂目标须落在当前根坐标系内：根外路径转移后不可重基，入帐即双解。"""
    if not 前缀匹配(目标路径 or "", 根["根路径"]):
        raise 根转移错(400, f"目标路径 {目标路径} 不在当前根 {根['根路径']} 下，拒绝入帐")


def _读闸(c, 名空间键: str) -> dict:
    """读解释专用闸：只取 臂/世代/转移中，不取根路径串——读路径不得查当前根。"""
    r = c.execute("SELECT 臂,世代,转移中 FROM 名空间根 WHERE 名空间键=?", (名空间键,)).fetchone()
    根 = dict(r) if r else {"臂": "snap", "世代": 0, "转移中": 0}
    if 根["转移中"]:
        raise 根转移错(409, "转移中，读解释失败闭")
    return 根


def 转移(名空间键: str, 新根: str, 停顿秒: float = 0.0, 注入故障: bool = False) -> dict:
    """根转移：闸（已提交）→ 物化+换根+世代+转移单同票 → 清闸。

    半截转移（注入故障或任何异常）整体回滚：根路径、世代、快照/映射、挂载账
    全部保持转移前水位，并补记一笔 状态=回滚 的转移单。
    """
    新根 = 规范根(新根)
    停顿秒 = min(max(float(停顿秒 or 0), 0.0), 10.0)
    with 连接() as c:
        ns = c.execute("SELECT 1 FROM 名空间册 WHERE 名空间键=?", (名空间键,)).fetchone()
        if not ns:
            raise 根转移错(404, "名空间不存在")
        根 = 确保根(c, 名空间键)
        if 新根 == 根["根路径"]:
            raise 根转移错(400, "新根与当前根相同，拒绝空转")
        # 比较并置闸：并发转移只有一票能落下，其余 409。
        cur = c.execute(
            "UPDATE 名空间根 SET 转移中=1, 更新时=? WHERE 名空间键=? AND 转移中=0",
            (此刻(), 名空间键),
        )
        if cur.rowcount == 0:
            raise 根转移错(409, "转移进行中，拒绝并发转移")
        c.commit()
        旧根, 旧世代, 臂 = 根["根路径"], 根["世代"], 根["臂"]

    转移号 = "pvt-" + uuid.uuid4().hex[:8]
    发起时 = 此刻()
    try:
        if 停顿秒:
            time.sleep(停顿秒)  # 测试钩：撑开转移窗口，验证并发失败闭
        with 连接() as c:
            try:
                if 臂 == "snap":
                    # 解释快照臂：同票把尚无快照的已挂条目钉入不可变快照；
                    # 已有快照行一字不改——再改根旧解释不得漂移。
                    rows = c.execute(
                        """SELECT m.挂载号, m.目标路径 FROM 挂载账 m
                           WHERE m.名空间键=? AND m.状态='已挂'
                             AND NOT EXISTS (SELECT 1 FROM 解释快照 s WHERE s.挂载号=m.挂载号)""",
                        (名空间键,),
                    ).fetchall()
                    for m in rows:
                        c.execute(
                            "INSERT INTO 解释快照(挂载号,名空间键,解释路径,世代,钉入时) VALUES (?,?,?,?,?)",
                            (m["挂载号"], 名空间键, 重基(m["目标路径"], 旧根, 新根), 旧世代 + 1, 此刻()),
                        )
                else:
                    # 重基映射臂：同票物化 旧前缀→新根 映射行。
                    c.execute(
                        "INSERT INTO 重基映射(映射号,名空间键,旧前缀,新根,世代,物化时) VALUES (?,?,?,?,?,?)",
                        ("map-" + uuid.uuid4().hex[:8], 名空间键, 旧根, 新根, 旧世代 + 1, 此刻()),
                    )
                if 注入故障:
                    raise _注入断点("物化后换根前注入断点")
                c.execute(
                    "UPDATE 名空间根 SET 根路径=?, 世代=世代+1, 更新时=? WHERE 名空间键=?",
                    (新根, 此刻(), 名空间键),
                )
                c.execute(
                    """INSERT INTO 转移单(转移号,名空间键,臂,旧根,新根,旧世代,新世代,状态,说明,发起时,完成时)
                       VALUES (?,?,?,?,?,?,?,'完成','',?,?)""",
                    (转移号, 名空间键, 臂, 旧根, 新根, 旧世代, 旧世代 + 1, 发起时, 此刻()),
                )
                c.commit()
            except Exception:
                c.rollback()
                raise
    except Exception as e:
        # 半截转移：主事务已回滚，水位保持转移前；补记回滚单（新世代=旧世代）。
        with 连接() as c:
            c.execute(
                """INSERT INTO 转移单(转移号,名空间键,臂,旧根,新根,旧世代,新世代,状态,说明,发起时,完成时)
                   VALUES (?,?,?,?,?,?,?,'回滚',?,?,?)""",
                (转移号, 名空间键, 臂, 旧根, 新根, 旧世代, 旧世代, f"半截转移已回滚：{e}", 发起时, 此刻()),
            )
            c.commit()
        if isinstance(e, _注入断点):
            raise 根转移错(409, "半截转移已回滚，解释水位与挂载账保持转移前")
        if isinstance(e, 根转移错):
            raise
        raise 根转移错(500, f"转移失败已回滚：{e}")
    finally:
        with 连接() as c:
            c.execute("UPDATE 名空间根 SET 转移中=0, 更新时=? WHERE 名空间键=?", (此刻(), 名空间键))
            c.commit()

    with 连接() as c:
        单 = c.execute("SELECT * FROM 转移单 WHERE 转移号=?", (转移号,)).fetchone()
        根行 = c.execute("SELECT * FROM 名空间根 WHERE 名空间键=?", (名空间键,)).fetchone()
    return {"转移": dict(单), "名空间根": dict(根行)}


def 解释(c, 挂载号: str) -> dict:
    """读某已挂条目的解释：唯一来源，可复算，失败闭。

    快照臂只咬解释快照；映射臂只走重基映射链。缺物化行即 409，
    不得静默回落旧前缀，也不得用当前根拼答案。
    """
    m = c.execute("SELECT * FROM 挂载账 WHERE 挂载号=?", (挂载号,)).fetchone()
    if not m:
        raise 根转移错(404, "挂载不存在")
    if m["状态"] != "已挂":
        raise 根转移错(409, f"仅已挂可求解释（当前 {m['状态']}）")
    m = dict(m)
    根 = _读闸(c, m["名空间键"])
    世代, 挂载世代 = 根["世代"], m["挂载世代"]
    底 = {"挂载号": 挂载号, "名空间键": m["名空间键"], "臂": 根["臂"], "valid": True}

    if 根["臂"] == "snap":
        s = c.execute("SELECT * FROM 解释快照 WHERE 挂载号=?", (挂载号,)).fetchone()
        if s:
            return {**底, "解释路径": s["解释路径"], "坐标系世代": s["世代"], "来源": "快照"}
        if 挂载世代 == 世代:
            # 本世代新挂：坐标系自挂起未变，解释即目标路径本身（非根拼接）。
            return {**底, "解释路径": m["目标路径"], "坐标系世代": 世代, "来源": "恒等"}
        raise 根转移错(409, "快照缺失且世代已越过，拒绝回落重算")

    # map 臂
    if 挂载世代 == 世代:
        return {**底, "解释路径": m["目标路径"], "坐标系世代": 世代, "来源": "恒等"}
    rows = [
        dict(r)
        for r in c.execute(
            "SELECT * FROM 重基映射 WHERE 名空间键=? AND 世代>? ORDER BY 世代",
            (m["名空间键"], 挂载世代),
        ).fetchall()
    ]
    需要 = list(range(挂载世代 + 1, 世代 + 1))
    实得 = [r["世代"] for r in rows]
    if 实得 != 需要:
        raise 根转移错(409, f"映射链断裂：需世代{需要}实得{实得}，拒绝回落旧前缀")
    p = m["目标路径"]
    for r in rows:
        if not 前缀匹配(p, r["旧前缀"]):
            raise 根转移错(409, f"映射世代{r['世代']}（{r['旧前缀']}→{r['新根']}）不覆盖 {p}，拒绝回落旧前缀")
        p = 重基(p, r["旧前缀"], r["新根"])
    return {**底, "解释路径": p, "坐标系世代": 世代, "来源": "映射"}


def 核证(c) -> dict:
    """核证口：挂载号、解释路径、坐标系世代、valid；并断言物化互斥与世代单调。"""
    名空间 = []
    物化互斥 = True
    世代单调 = True
    for n in c.execute("SELECT * FROM 名空间册 ORDER BY 入册时").fetchall():
        k = n["名空间键"]
        根 = 取根或默认(c, k)
        快照数 = c.execute("SELECT COUNT(*) x FROM 解释快照 WHERE 名空间键=?", (k,)).fetchone()["x"]
        映射数 = c.execute("SELECT COUNT(*) x FROM 重基映射 WHERE 名空间键=?", (k,)).fetchone()["x"]
        if 快照数 and 映射数:
            物化互斥 = False  # 同名空间混用快照与映射 → 双解
        单 = [dict(r) for r in c.execute("SELECT * FROM 转移单 WHERE 名空间键=? ORDER BY rowid", (k,)).fetchall()]
        完成 = [r for r in 单 if r["状态"] == "完成"]
        if [r["新世代"] for r in 完成] != list(range(1, len(完成) + 1)):
            世代单调 = False
        if 根["世代"] != len(完成):
            世代单调 = False
        for r in 单:
            if r["状态"] == "完成" and r["新世代"] != r["旧世代"] + 1:
                世代单调 = False
            if r["状态"] == "回滚" and r["新世代"] != r["旧世代"]:
                世代单调 = False  # 回滚单必须保持转移前水位
        名空间.append(
            {
                "名空间键": k,
                "别名": n["别名"],
                "臂": 根["臂"],
                "根路径": 根["根路径"],
                "世代": 根["世代"],
                "转移中": 根["转移中"],
                "快照数": 快照数,
                "映射数": 映射数,
            }
        )

    挂载 = []
    for r in c.execute("SELECT 挂载号 FROM 挂载账 WHERE 状态='已挂' ORDER BY 申请时").fetchall():
        try:
            挂载.append({**解释(c, r["挂载号"]), "原因": ""})
        except 根转移错 as e:
            挂载.append(
                {
                    "挂载号": r["挂载号"],
                    "名空间键": "",
                    "臂": "",
                    "解释路径": None,
                    "坐标系世代": None,
                    "来源": "",
                    "valid": False,
                    "原因": e.详情,
                }
            )

    valid = 物化互斥 and 世代单调 and all(m["valid"] for m in 挂载)
    说明 = (
        "解释唯一：每笔已挂只有单一来源（快照/映射/恒等），物化互斥，世代单调。"
        if valid
        else "存在解释失败、物化混用或世代链断裂，见明细。"
    )
    return {
        "valid": valid,
        "物化互斥": 物化互斥,
        "世代单调": 世代单调,
        "名空间": 名空间,
        "挂载": 挂载,
        "说明": 说明,
    }
