#!/usr/bin/env bash
# 根转移可见性：全部夹具 + 抢锁脚本
set -euo pipefail
cd "$(dirname "$0")"
PY="${PYTHON:-python3}"
"$PY" snap/快照臂夹具.py
"$PY" map/映射臂夹具.py
"$PY" 并发闸夹具.py
"$PY" 抢锁脚本.py
echo "ALL PIVOT FIXTURES OK"
