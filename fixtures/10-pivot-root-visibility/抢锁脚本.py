# -*- coding: utf-8 -*-
"""抢锁脚本（单独）：根变更与解释重写抢锁。

第一段：五个线程同时抢同一命名空间的根转移——恰一票成功，其余 409，
世代只进一格，转移单恰一笔完成。
第二段：转移线程连续换根（物化重写同票），申请/读线程并发风暴——
每个响应要么 200 要么 409，绝不出现半截态；停风暴后核证必须自洽：
世代 == 完成转移数，每笔已挂解释唯一可复算。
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
TMP = Path(tempfile.mkdtemp(prefix="pivot-race-"))
os.environ["数据目录"] = str(TMP)
sys.path.insert(0, str(BACKEND))

from fastapi.testclient import TestClient  # noqa: E402
from app.main import app  # noqa: E402


def 主():
    with TestClient(app) as c:
        ns = c.post("/演示/入册", json={"别名": "抢锁名空间", "臂": "map"}).json()
        k = ns["名空间键"]

        # 第一段：并发抢转移，恰一票成
        结果 = []

        def 抢(i):
            结果.append(c.post(f"/ns/{k}/pivot", json={"新根": f"/race{i}", "停顿秒": 0.3}))

        ts = [threading.Thread(target=抢, args=(i,)) for i in range(5)]
        for t in ts:
            t.start()
        for t in ts:
            t.join()
        码 = sorted(r.status_code for r in 结果)
        assert 码 == [200, 409, 409, 409, 409], 码
        g = [x for x in c.get("/名空间根").json() if x["名空间键"] == k][0]
        assert g["世代"] == 1 and not g["转移中"], g
        单 = [x for x in c.get("/转移单").json() if x["名空间键"] == k]
        assert sum(1 for x in 单 if x["状态"] == "完成") == 1, 单
        print(f"1 五线程抢转移：恰一票成（{[r.status_code for r in 结果]}），世代只进一格 ✓")

        # 第二段：转移 vs 申请/读 风暴
        停 = threading.Event()
        错 = []
        挂载号 = []
        锁 = threading.Lock()

        def 转移循环():
            n = 0
            while not 停.is_set():
                r = c.post(f"/ns/{k}/pivot", json={"新根": f"/storm{n}", "停顿秒": 0.02})
                if r.status_code not in (200, 409):
                    错.append(f"转移 {r.status_code} {r.text}")
                n += 1

        def 申请循环(i):
            n = 0
            while not 停.is_set():
                try:
                    根行 = [x for x in c.get("/名空间根").json() if x["名空间键"] == k][0]
                    基 = "" if 根行["根路径"] == "/" else 根行["根路径"]
                except Exception as e:
                    错.append(f"读根 {e}")
                    continue
                r = c.post("/演示/申请挂载", json={"名空间键": k, "源路径": "/s", "目标路径": f"{基}/t{i}-{n}"})
                if r.status_code == 200:
                    with 锁:
                        挂载号.append(r.json()["挂载号"])
                elif r.status_code == 409 and "失败闭" in r.text:
                    pass  # 转移闸失败闭，正解
                elif r.status_code == 400 and "当前根" in r.text:
                    pass  # 根在读取后又被转移，目标变陈旧被拒，正解
                else:
                    错.append(f"申请 {r.status_code} {r.text}")
                n += 1

        def 读循环():
            while not 停.is_set():
                with 锁:
                    样本 = 挂载号[-3:]
                for mid in 样本:
                    r = c.get(f"/mnt/{mid}/解释")
                    if r.status_code not in (200, 409):
                        错.append(f"读 {r.status_code} {r.text}")
                    if r.status_code == 409 and "失败闭" not in r.text:
                        错.append(f"读非闸拒 {r.text}")

        线程 = [threading.Thread(target=转移循环)]
        线程 += [threading.Thread(target=申请循环, args=(i,)) for i in range(2)]
        线程 += [threading.Thread(target=读循环)]
        for t in 线程:
            t.start()
        time.sleep(2.0)
        停.set()
        for t in 线程:
            t.join()
        assert not 错, 错[:5]

        # 风暴后必须自洽：世代 == 完成转移数；每笔已挂解释唯一可复算
        h = c.get("/核证").json()
        g = [x for x in c.get("/名空间根").json() if x["名空间键"] == k][0]
        完成数 = sum(1 for x in c.get("/转移单").json() if x["名空间键"] == k and x["状态"] == "完成")
        assert g["世代"] == 完成数, (g, 完成数)
        assert h["valid"] and h["世代单调"] and h["物化互斥"], h
        账 = [x for x in c.get("/挂载账").json() if x["名空间键"] == k and x["状态"] == "已挂"]
        for x in 账:
            assert x["挂载世代"] <= g["世代"], x
        print(f"2 风暴 {完成数} 次完成转移、{len(账)} 笔已挂：无半截态，核证自洽 ✓")

    print("RACE SCRIPT OK", TMP)


if __name__ == "__main__":
    主()
