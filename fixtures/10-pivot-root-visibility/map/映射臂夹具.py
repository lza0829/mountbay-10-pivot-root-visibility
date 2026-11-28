# -*- coding: utf-8 -*-
"""映射臂对照夹具：根转移可见性 · map 臂。

链路：挂旧根下路径 → 转移根 → 读解释走映射链 → 再转移 → 解释随链前漂
（与快照臂「不漂移」对照，两臂可区分）；半截转移回滚；抹映射行 → 再读
必须失败闭，不得静默回落旧前缀。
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
TMP = Path(tempfile.mkdtemp(prefix="pivot-map-"))
os.environ["数据目录"] = str(TMP)
sys.path.insert(0, str(BACKEND))

from fastapi.testclient import TestClient  # noqa: E402
from app.main import app  # noqa: E402

DB = TMP / "载界.db"


def 主():
    with TestClient(app) as c:
        ns = c.post("/演示/入册", json={"别名": "映射臂名空间", "臂": "map"}).json()
        k = ns["名空间键"]

        # 1) 挂旧根下路径，转移前解释=目标路径@0
        m1 = c.post("/演示/申请挂载", json={"名空间键": k, "源路径": "/var/a", "目标路径": "/mnt/alpha"}).json()
        r = c.get(f"/mnt/{m1['挂载号']}/解释").json()
        assert r["解释路径"] == "/mnt/alpha" and r["坐标系世代"] == 0 and r["来源"] == "恒等", r
        print("1 挂旧根下路径，转移前解释=目标路径@0 ✓")

        # 2) 转移 / → /r1：解释经映射行重基
        p1 = c.post(f"/ns/{k}/pivot", json={"新根": "/r1"}).json()
        assert p1["转移"]["新世代"] == 1, p1
        r = c.get(f"/mnt/{m1['挂载号']}/解释").json()
        assert r["解释路径"] == "/r1/mnt/alpha" and r["坐标系世代"] == 1 and r["来源"] == "映射", r
        print("2 转移后解释经映射链 /r1/mnt/alpha@1 ✓")

        # 3) 再改根 /r1 → /r2：映射臂解释随链前漂（对照快照臂的不漂移）
        p2 = c.post(f"/ns/{k}/pivot", json={"新根": "/r2"}).json()
        assert p2["转移"]["新世代"] == 2, p2
        r = c.get(f"/mnt/{m1['挂载号']}/解释").json()
        assert r["解释路径"] == "/r2/mnt/alpha" and r["坐标系世代"] == 2 and r["来源"] == "映射", r
        print("3 再改根：映射臂解释随链前漂 /r2/mnt/alpha@2（对照快照臂不漂移）✓")

        # 4) 本世代新挂：恒等，不经映射
        m2 = c.post("/演示/申请挂载", json={"名空间键": k, "源路径": "/var/b", "目标路径": "/r2/mnt/beta"}).json()
        r2 = c.get(f"/mnt/{m2['挂载号']}/解释").json()
        assert r2["解释路径"] == "/r2/mnt/beta" and r2["来源"] == "恒等" and r2["坐标系世代"] == 2, r2

        # 5) 半截转移回滚：水位保持转移前
        p3 = c.post(f"/ns/{k}/pivot", json={"新根": "/r3", "注入故障": True})
        assert p3.status_code == 409 and "回滚" in p3.text, p3.text
        g = [x for x in c.get("/名空间根").json() if x["名空间键"] == k][0]
        assert g["根路径"] == "/r2" and g["世代"] == 2 and not g["转移中"], g
        r = c.get(f"/mnt/{m1['挂载号']}/解释").json()
        assert r["解释路径"] == "/r2/mnt/alpha" and r["坐标系世代"] == 2, ("回滚后解释水位变了", r)
        with sqlite3.connect(DB) as s:
            n = s.execute("SELECT COUNT(*) FROM 重基映射 WHERE 名空间键=?", (k,)).fetchone()[0]
        assert n == 2, f"回滚后映射行数应为 2，实得 {n}"
        print("4 半截转移回滚：根/世代/映射行保持转移前水位 ✓")

        # 6) 核证：世代单调、物化互斥
        h = c.get("/核证").json()
        assert h["valid"] and h["世代单调"] and h["物化互斥"], h
        源 = {x["挂载号"]: x["来源"] for x in h["挂载"]}
        assert 源[m1["挂载号"]] == "映射" and 源[m2["挂载号"]] == "恒等", 源
        print("5 核证：世代单调、物化互斥、解释唯一来源 ✓")

        # 7) 抹映射行（断链）再读：必须失败闭，不得静默回落旧前缀
        with sqlite3.connect(DB) as s:
            s.execute("DELETE FROM 重基映射 WHERE 名空间键=? AND 世代=1", (k,))
        rr = c.get(f"/mnt/{m1['挂载号']}/解释")
        assert rr.status_code == 409, rr.text
        assert "映射链断裂" in rr.text and "拒绝回落旧前缀" in rr.text, rr.text
        r2 = c.get(f"/mnt/{m2['挂载号']}/解释").json()
        assert r2["解释路径"] == "/r2/mnt/beta", r2  # 本世代恒等不受断链影响
        h2 = c.get("/核证").json()
        bad = [x for x in h2["挂载"] if x["挂载号"] == m1["挂载号"]][0]
        assert not bad["valid"] and not h2["valid"], h2
        print("6 抹映射后再读 409，拒绝静默旧前缀；本世代挂载不受影响 ✓")

    print("MAP FIXTURE OK", TMP)


if __name__ == "__main__":
    主()
