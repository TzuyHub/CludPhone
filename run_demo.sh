#!/usr/bin/env bash
set -euo pipefail

echo "=== Chay thu CloudPhone Android 13 (Local Demo Mode - khong can VPS/Docker) ==="
if [ ! -d ".venv" ]; then
  python3 -m venv .venv
  source .venv/bin/activate
  pip install -r server/requirements.txt
else
  source .venv/bin/activate
fi

export DEMO_MODE=1
export STREAM_FPS=6
echo "Mo trinh duyet tai: http://127.0.0.1:8080"
uvicorn server.app:app --host 127.0.0.1 --port 8080
