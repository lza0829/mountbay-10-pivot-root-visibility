from __future__ import annotations

import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.db import 连接
from app.modules import 根转移可见性 as 根转移

api = APIRouter()


def 此刻() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def 行(r) -> dict:
    return dict(r) if r is not None else {}


def _翻译(e: 根转移.根转移错) -> HTTPException:
    return HTTPException(e.状态码, e.详情)


class 名空间入(BaseModel):
    别名: str = "演示名空间"
    类型: str = "主机"
    说明: str = ""
    臂: str = Field(default="snap", description="snap=解释快照臂 | map=重基映射臂")


class 挂载入(BaseModel):
    名空间键: str
    源路径: str = "/demo/src"
    目标路径: str = "/mnt/demo"
    模式: str = "bind"
    传播: str = "private"
    只读: bool = False


class 传播入(BaseModel):
    传播: str = Field(description="private|shared|slave")


class 忙点入(BaseModel):
    挂载号: str
    占用说明: str = "演示占用"


class 转移入(BaseModel):
    新根: str
    停顿秒: float = Field(default=0, description="测试钩：撑开转移窗口")
    注入故障: bool = Field(default=False, description="测试钩：物化后换根前断点")


@api.get("/健康")
def 健康():
    return {"ok": True, "名": "载界"}


@api.get("/总览")
def 总览():
    with 连接() as c:
        ns = c.execute("SELECT COUNT(*) n FROM 名空间册").fetchone()["n"]
        m = c.execute("SELECT COUNT(*) n FROM 挂载账 WHERE 状态='已挂'").fetchone()["n"]
        b = c.execute("SELECT COUNT(*) n FROM 忙点闸 WHERE 状态='占用'").fetchone()["n"]
    return {"名空间数": ns, "已挂数": m, "忙点数": b}


@api.get("/名空间册")
def 名空间列表():
    with 连接() as c:
        rows = c.execute("SELECT * FROM 名空间册 ORDER BY 入册时 DESC").fetchall()
    return [行(r) for r in rows]


@api.post("/演示/入册")
def 演示入册(body: 名空间入 | None = None):
    body = body or 名空间入()
    if body.臂 not in 根转移.两臂:
        raise HTTPException(400, "臂须为 snap|map（互斥物化，选定不改）")
    key = "ns-" + uuid.uuid4().hex[:8]
    with 连接() as c:
        c.execute(
            "INSERT INTO 名空间册(名空间键,别名,类型,说明,入册时) VALUES (?,?,?,?,?)",
            (key, body.别名, body.类型, body.说明, 此刻()),
        )
        c.execute(
            "INSERT INTO 名空间根(名空间键,根路径,世代,臂,转移中,更新时) VALUES (?,?,0,?,0,?)",
            (key, "/", body.臂, 此刻()),
        )
        c.commit()
        r = c.execute("SELECT * FROM 名空间册 WHERE 名空间键=?", (key,)).fetchone()
    return 行(r)


@api.get("/名空间根")
def 名空间根列表():
    with 连接() as c:
        rows = c.execute(
            """SELECT g.*, n.别名 FROM 名空间根 g
               LEFT JOIN 名空间册 n ON n.名空间键=g.名空间键
               ORDER BY n.入册时 DESC"""
        ).fetchall()
    return [行(r) for r in rows]


@api.get("/挂载账")
def 挂载列表():
    with 连接() as c:
        rows = c.execute("SELECT * FROM 挂载账 ORDER BY 申请时 DESC").fetchall()
    return [行(r) for r in rows]


@api.post("/演示/申请挂载")
def 申请挂载(body: 挂载入):
    with 连接() as c:
        ns = c.execute("SELECT 1 FROM 名空间册 WHERE 名空间键=?", (body.名空间键,)).fetchone()
        if not ns:
            raise HTTPException(400, "名空间不存在")
        try:
            根 = 根转移.确保根(c, body.名空间键)
            根转移.申请闸(根)  # 转移中新挂申请失败闭
            根转移.目标闸(根, body.目标路径)  # 根外目标拒绝入帐
        except 根转移.根转移错 as e:
            raise _翻译(e)
        mid = "mnt-" + uuid.uuid4().hex[:8]
        c.execute(
            """INSERT INTO 挂载账(挂载号,名空间键,源路径,目标路径,模式,传播,状态,只读,申请时,挂载世代)
               VALUES (?,?,?,?,?,?, '已挂', ?, ?, ?)""",
            (
                mid,
                body.名空间键,
                body.源路径,
                body.目标路径,
                body.模式,
                body.传播,
                1 if body.只读 else 0,
                此刻(),
                根["世代"],
            ),
        )
        c.commit()
        r = c.execute("SELECT * FROM 挂载账 WHERE 挂载号=?", (mid,)).fetchone()
    return 行(r)


@api.post("/mnt/{mount_id}/prop")
def 设传播(mount_id: str, body: 传播入):
    if body.传播 not in ("private", "shared", "slave"):
        raise HTTPException(400, "传播须为 private|shared|slave")
    with 连接() as c:
        r = c.execute("SELECT * FROM 挂载账 WHERE 挂载号=?", (mount_id,)).fetchone()
        if not r:
            raise HTTPException(404, "挂载不存在")
        if r["状态"] != "已挂":
            raise HTTPException(400, "仅已挂可改传播")
        c.execute("UPDATE 挂载账 SET 传播=? WHERE 挂载号=?", (body.传播, mount_id))
        c.commit()
        r = c.execute("SELECT * FROM 挂载账 WHERE 挂载号=?", (mount_id,)).fetchone()
    return 行(r)


@api.get("/忙点闸")
def 忙点列表():
    with 连接() as c:
        rows = c.execute("SELECT * FROM 忙点闸 ORDER BY 占用时 DESC").fetchall()
    return [行(r) for r in rows]


@api.post("/演示/占忙点")
def 占忙点(body: 忙点入):
    with 连接() as c:
        m = c.execute("SELECT * FROM 挂载账 WHERE 挂载号=?", (body.挂载号,)).fetchone()
        if not m:
            raise HTTPException(404, "挂载不存在")
        if m["状态"] != "已挂":
            raise HTTPException(400, "仅已挂可占忙点")
        bid = "busy-" + uuid.uuid4().hex[:8]
        c.execute(
            "INSERT INTO 忙点闸(忙点号,挂载号,占用说明,状态,占用时) VALUES (?,?,?,'占用',?)",
            (bid, body.挂载号, body.占用说明, 此刻()),
        )
        c.commit()
        r = c.execute("SELECT * FROM 忙点闸 WHERE 忙点号=?", (bid,)).fetchone()
    return 行(r)


@api.post("/busy/{busy_id}/release")
def 释放忙点(busy_id: str):
    with 连接() as c:
        b = c.execute("SELECT * FROM 忙点闸 WHERE 忙点号=?", (busy_id,)).fetchone()
        if not b:
            raise HTTPException(404, "忙点不存在")
        if b["状态"] != "占用":
            raise HTTPException(400, "已释放")
        c.execute(
            "UPDATE 忙点闸 SET 状态='已释放', 释放时=? WHERE 忙点号=?",
            (此刻(), busy_id),
        )
        c.commit()
        r = c.execute("SELECT * FROM 忙点闸 WHERE 忙点号=?", (busy_id,)).fetchone()
    return 行(r)


@api.post("/mnt/{mount_id}/umount")
def 卸载(mount_id: str):
    with 连接() as c:
        m = c.execute("SELECT * FROM 挂载账 WHERE 挂载号=?", (mount_id,)).fetchone()
        if not m:
            raise HTTPException(404, "挂载不存在")
        if m["状态"] != "已挂":
            raise HTTPException(400, "已非已挂")
        busy = c.execute(
            "SELECT COUNT(*) n FROM 忙点闸 WHERE 挂载号=? AND 状态='占用'",
            (mount_id,),
        ).fetchone()["n"]
        if busy:
            raise HTTPException(409, f"忙点占用中({busy})，拒绝卸载")
        c.execute(
            "UPDATE 挂载账 SET 状态='已卸', 卸载时=? WHERE 挂载号=?",
            (此刻(), mount_id),
        )
        c.commit()
        r = c.execute("SELECT * FROM 挂载账 WHERE 挂载号=?", (mount_id,)).fetchone()
    return 行(r)


@api.post("/ns/{ns_key}/pivot")
def 发起转移(ns_key: str, body: 转移入):
    """根转移：物化（快照/映射）+换根+世代+转移单同票；半截转移整体回滚。"""
    try:
        return 根转移.转移(ns_key, body.新根, body.停顿秒, body.注入故障)
    except 根转移.根转移错 as e:
        raise _翻译(e)


@api.get("/转移单")
def 转移单列表():
    with 连接() as c:
        rows = c.execute("SELECT * FROM 转移单 ORDER BY rowid DESC").fetchall()
    return [行(r) for r in rows]


@api.get("/mnt/{mount_id}/解释")
def 读解释(mount_id: str):
    """解释唯一性读口：只咬快照或只走映射链，缺物化行即 409。"""
    with 连接() as c:
        try:
            return 根转移.解释(c, mount_id)
        except 根转移.根转移错 as e:
            raise _翻译(e)


@api.get("/核证")
def 核证():
    """核证口：挂载号、解释路径、坐标系世代、valid；物化互斥与世代单调断言。"""
    with 连接() as c:
        return 根转移.核证(c)


@api.get("/载界验")
def 载界验():
    with 连接() as c:
        mounts = [行(r) for r in c.execute("SELECT * FROM 挂载账").fetchall()]
        busy = [行(r) for r in c.execute("SELECT * FROM 忙点闸 WHERE 状态='占用'").fetchall()]
        ns = [行(r) for r in c.execute("SELECT * FROM 名空间册").fetchall()]
        核 = 根转移.核证(c)
    active = [m for m in mounts if m["状态"] == "已挂"]
    issues = []
    for m in active:
        if m["传播"] not in ("private", "shared", "slave"):
            issues.append(f"{m['挂载号']} 传播非法")
    for m in 核["挂载"]:
        if not m["valid"]:
            issues.append(f"{m['挂载号']} 解释失败：{m['原因']}")
    if not 核["物化互斥"]:
        issues.append("物化不互斥：同名空间混用快照与映射，双解")
    if not 核["世代单调"]:
        issues.append("坐标系世代链断裂或回滚水位越界")
    ok = len(ns) >= 1 and len(active) + sum(1 for m in mounts if m["状态"] == "已卸") >= 1 and not issues
    return {
        "valid": ok,
        "名空间数": len(ns),
        "已挂数": len(active),
        "忙点数": len(busy),
        "世代单调": 核["世代单调"],
        "物化互斥": 核["物化互斥"],
        "解释": 核["挂载"],
        "说明": "名空间、挂载与忙点账可对上；忙点占用时卸载应被拒绝；已挂解释唯一可复算。" if ok else "缺演示链路、传播非法或解释不唯一",
        "issues": issues,
    }
