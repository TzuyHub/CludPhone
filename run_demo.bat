@echo off
title CloudPhone Android 13 - Local Test Mode
echo === Chay thu CloudPhone Android 13 (Khong can VPS/Docker) ===
if not exist .venv (
    python -m venv .venv
    call .venv\Scripts\activate.bat
    pip install -r server\requirements.txt
) else (
    call .venv\Scripts\activate.bat
)
set DEMO_MODE=1
set STREAM_FPS=6
echo Mo trinh duyet tai: http://127.0.0.1:8080
start http://127.0.0.1:8080
uvicorn server.app:app --host 127.0.0.1 --port 8080
pause
