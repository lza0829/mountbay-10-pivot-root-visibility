# -*- coding: utf-8 -*-
"""快照臂对照夹具：根转移可见性 · snap 臂。

链路：挂旧根下路径 → 读解释 → 转移根 → 再读解释 → 再转移 → 旧解释不得漂移；
半截转移注入 → 回滚到转移前水位；抹快照 → 再读必须失败，不得静默旧前缀。
"""
from __future__ import annotations

import os
import sqlite3
import sys
import tempfile
from pathlib import Path


def _backend() -> Path:
    for anc in Path(__file__).resolve().parents:
        if (anc / "backend" / "app").is_dir():
            return anc / "backend"
    raise SystemExit("找不到 backend 目录")


BACKEND = _backend()
TMP = Path(tempfile.mkdtemp(prefix="pivot-snap-"))
os.environ["数据目录"] = str(TMP)
sys.path.insert(0, str(BACKEND))

from fastapi.testclient import TestClient  # noqa: E402
from app.main import app  # noqa: E402

DB = TMP / "载界.db"


def 主():
    with TestClient(app) as c:
        ns = c.post("/演示/入册", json={"别名": "快照臂名空间", "臂": "snap"}).json()
        k = ns["名空间键"]

        # 1) 挂旧根下路径，读解释：本世代恒等
        m1 = c.post("/演示/申请挂载", json={"名空间键": k, "源路径": "/var/a", "目标路径": "/mnt/alpha"}).json()
        r = c.get(f"/mnt/{m1['挂载号']}/解释").json()
        assert r["解释路径"] == "/mnt/alpha" and r["坐标系世代"] == 0 and r["来源"] == "恒等", r
        print("1 挂旧根下路径，转移前解释=目标路径@0 ✓")

        # 2) 转移根 / → /newroot：解释被钉入快照
        p1 = c.post(f"/ns/{k}/pivot", json={"新根": "/newroot"}).json()
        assert p1["转移"]["旧根"] == "/" and p1["转移"]["新根"] == "/newroot", p1
        assert p1["转移"]["旧世代"] == 0 and p1["转移"]["新世代"] == 1, p1
        r = c.get(f"/mnt/{m1['挂载号']}/解释").json()
        assert r["解释路径"] == "/newroot/mnt/alpha" and r["坐标系世代"] == 1 and r["来源"] == "快照", r
        print("2 转移后解释钉入快照 /newroot/mnt/alpha@1 ✓")

        # 3) 新根坐标下再挂一笔，读为恒等
        m2 = c.post("/演示/申请挂载", json={"名空间键": k, "源路径": "/var/b", "目标路径": "/newroot/mnt/beta"}).json()
        r2 = c.get(f"/mnt/{m2['挂载号']}/解释").json()
        assert r2["解释路径"] == "/newroot/mnt/beta" and r2["来源"] == "恒等" and r2["坐标系世代"] == 1, r2

        # 4) 再改根 /newroot → /elsewhere：旧挂解释不得漂移（快照臂钉死）
        p2 = c.post(f"/ns/{k}/pivot", json={"新根": "/elsewhere"}).json()
        assert p2["转移"]["新世代"] == 2, p2
        r = c.get(f"/mnt/{m1['挂载号']}/解释").json()
        assert r["解释路径"] == "/newroot/mnt/alpha" and r["坐标系世代"] == 1, ("快照臂旧解释漂移！", r)
        r2 = c.get(f"/mnt/{m2['挂载号']}/解释").json()
        assert r2["解释路径"] == "/elsewhere/mnt/beta" and r2["坐标系世代"] == 2 and r2["来源"] == "快照", r2
        print("3 再改根：m1 解释不漂移仍 @1，m2 钉 /elsewhere/mnt/beta@2 ✓")

        # 5) 半截转移：物化后换根前注入断点 → 整体回滚到转移前水位
        p3 = c.post(f"/ns/{k}/pivot", json={"新根": "/nowhere", "注入故障": True})
        assert p3.status_code == 409 and "回滚" in p3.text, p3.text
        g = [x for x in c.get("/名空间根").json() if x["名空间键"] == k][0]
        assert g["根路径"] == "/elsewhere" and g["世代"] == 2 and not g["转移中"], g
        r = c.get(f"/mnt/{m1['挂载号']}/解释").json()
        assert r["解释路径"] == "/newroot/mnt/alpha" and r["坐标系世代"] == 1, ("回滚后解释水位变了", r)
        账 = [x for x in c.get("/挂载账").json() if x["名空间键"] == k and x["状态"] == "已挂"]
        assert len(账) == 2, 账
        单 = [x for x in c.get("/转移单").json() if x["名空间键"] == k]
        assert any(x["状态"] == "回滚" and x["新世代"] == x["旧世代"] == 2 for x in 单), 单
        print("4 半截转移回滚：根/世代/快照/挂载账保持转移前水位 ✓")

        # 6) 核证：世代单调、物化互斥、全部 valid
        h = c.get("/核证").json()
        assert h["valid"] and h["世代单调"] and h["物化互斥"], h
        源 = {x["挂载号"]: x["来源"] for x in h["挂载"]}
        assert 源[m1["挂载号"]] == "快照" and 源[m2["挂载号"]] == "快照", 源
        print("5 核证：世代单调、物化互斥、解释唯一来源 ✓")

        # 7) 抹快照再读：必须失败闭，不得静默回落旧前缀
        with sqlite3.connect(DB) as s:
            s.execute("DELETE FROM 解释快照 WHERE 挂载号=?", (m1["挂载号"],))
        rr = c.get(f"/mnt/{m1['挂载号']}/解释")
        assert rr.status_code == 409, rr.text
        assert "快照" in rr.text and "/mnt/alpha" not in rr.text, rr.text
        h2 = c.get("/核证").json()
        bad = [x for x in h2["挂载"] if x["挂载号"] == m1["挂载号"]][0]
        assert not bad["valid"] and not h2["valid"], h2
        print("6 抹快照后再读 409，拒绝静默旧前缀 ✓")

    print("SNAP FIXTURE OK", TMP)


if __name__ == "__main__":
    主()
