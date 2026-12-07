#!/usr/bin/env bash
# 端到端验证入口：先启动后端（本地或容器映射的 8000），再运行纯标准库验证脚本。
# 用法： ./scripts/verify.sh            # 默认 http://127.0.0.1:8000
#       BASE=http://host:8000 ./scripts/verify.sh
# 依次运行：
#   verify_e2e.py           排班/换班/现场既有 118 项断言
#   verify_training_e2e.py  岗位带教与资格取得专项断言
set -euo pipefail
cd "$(dirname "$0")/.."
PY="${PYTHON:-python3}"

echo "#################### 1/2 排班与换班端到端验证 ####################"
"$PY" scripts/verify_e2e.py

echo
echo "#################### 2/2 岗位带教与资格端到端验证 ####################"
"$PY" scripts/verify_training_e2e.py
