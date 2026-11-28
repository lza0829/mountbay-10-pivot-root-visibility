# -*- coding: utf-8 -*-
"""并发闸夹具：转移中新挂申请与读解释并发必须失败闭。

转移线程撑开转移窗口（停顿秒测试钩），主线程在窗口内并发：
新挂申请 → 409；读解释 → 409；并发转移 → 409。闸落后全部恢复。
"""
from __future__ import annotations

import os
import sys
import tempfile
import threading
import time
from pathlib import Path


def _backend() -> Path:
    for anc in Path(__file__).resolve().parents:
        if (anc / "backend" / "app").is_dir():
            return anc / "backend"
    raise SystemExit("找不到 backend 目录")


BACKEND = _backend()
TMP = Path(tempfile.mkdtemp(prefix="pivot-gate-"))
os.environ["数据目录"] = str(TMP)
sys.path.insert(0, str(BACKEND))

from fastapi.testclient import TestClient  # noqa: E402
from app.main import app  # noqa: E402


def 主():
    with TestClient(app) as c:
        ns = c.post("/演示/入册", json={"别名": "并发闸名空间", "臂": "snap"}).json()
        k = ns["名空间键"]
        m1 = c.post("/演示/申请挂载", json={"名空间键": k, "源路径": "/var/a", "目标路径": "/mnt/alpha"}).json()

        结果 = {}

        def 转():
            结果["p"] = c.post(f"/ns/{k}/pivot", json={"新根": "/r1", "停顿秒": 1.5})

        t = threading.Thread(target=转)
        t.start()
        # 等闸真正落下（轮询名空间根的转移中标志）
        for _ in range(50):
            g = [x for x in c.get("/名空间根").json() if x["名空间键"] == k][0]
            if g["转移中"]:
                break
            time.sleep(0.1)
        else:
            raise AssertionError("转移闸未在预期内落下")

        # 窗口内并发：新挂申请失败闭
        r = c.post("/演示/申请挂载", json={"名空间键": k, "源路径": "/x", "目标路径": "/mnt/x"})
        assert r.status_code == 409 and "失败闭" in r.text, r.text
        # 窗口内并发：读解释失败闭
        r = c.get(f"/mnt/{m1['挂载号']}/解释")
        assert r.status_code == 409 and "失败闭" in r.text, r.text
        # 窗口内并发：第二个转移失败闭
        r = c.post(f"/ns/{k}/pivot", json={"新根": "/r2"})
        assert r.status_code == 409, r.text
        print("1 转移窗口内：新挂/读解释/并发转移全部 409 失败闭 ✓")

        t.join()
        assert 结果["p"].status_code == 200, 结果["p"].text

        # 闸落后恢复：新挂落在转移后世代，旧挂解释已钉快照
        m2 = c.post("/演示/申请挂载", json={"名空间键": k, "源路径": "/y", "目标路径": "/r1/mnt/y"})
        assert m2.status_code == 200 and m2.json()["挂载世代"] == 1, m2.text
        r = c.get(f"/mnt/{m1['挂载号']}/解释").json()
        assert r["解释路径"] == "/r1/mnt/alpha" and r["坐标系世代"] == 1, r
        h = c.get("/核证").json()
        assert h["valid"], h
        print("2 闸落恢复：新挂世代=1，旧挂解释 /r1/mnt/alpha@1，核证通过 ✓")

    print("GATE FIXTURE OK", TMP)


if __name__ == "__main__":
    主()
