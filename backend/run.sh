#!/usr/bin/env bash
# StudyPilot 后端启动脚本（Git Bash / WSL）
set -e

cd "$(dirname "$0")"

# 找 Python（优先项目内 venv，其次系统 Python）
PYTHON=""
for p in .venv/Scripts/python.exe .venv/bin/python /d/anaconda3/python.exe /usr/bin/python3 /usr/bin/python; do
    [ -f "$p" ] && PYTHON="$p" && break
done

if [ -z "$PYTHON" ]; then
    echo "[ERROR] 找不到 Python，请修改 run.sh 中的 PYTHON 路径"
    exit 1
fi

echo "[StudyPilot] Using: $PYTHON"
echo "[StudyPilot] Loading .env ..."

# 加载环境变量
if [ -f .env ]; then
    set -a; source .env; set +a
fi

# 启动
echo "[StudyPilot] Starting server on http://localhost:8000 (API docs: /docs)"
exec "$PYTHON" -m uvicorn main:app --reload --host 0.0.0.0 --port 8000
