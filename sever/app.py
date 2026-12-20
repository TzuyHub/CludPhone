import asyncio
import io
import os
import shlex
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, File, HTTPException, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from PIL import Image, ImageDraw
from pydantic import BaseModel

ANDROID_SERIAL = os.environ.get("ANDROID_SERIAL", "127.0.0.1:5555")
SCREEN_WIDTH = int(os.environ.get("SCREEN_WIDTH", "720"))
SCREEN_HEIGHT = int(os.environ.get("SCREEN_HEIGHT", "1280"))
STREAM_FPS = float(os.environ.get("STREAM_FPS", "8"))
JPEG_QUALITY = int(os.environ.get("JPEG_QUALITY", "70"))
DEMO_MODE = os.environ.get("DEMO_MODE", "0").strip() in ("1", "true", "yes")
WEB_DIR = Path(__file__).resolve().parent.parent / "web"

app = FastAPI(title="CloudPhone Android 13 Server (Live ADB + Local Test Mode)")

afk_state = {
    "enabled": False,
    "interval_sec": 900,
    "watchdog": True,
    "package": "com.roblox.client",
    "last_action": None,
}
afk_task: Optional[asyncio.Task] = None

# In-memory state used only when DEMO_MODE=1 (no Redroid/ADB needed)
demo_state = {
    "app": "home",
    "tap_x": None,
    "tap_y": None,
    "tap_at": 0.0,
    "coins": 12450,
    "jump_offset": 0,
    "frame_idx": 0,
    "last_msg": "DEMO MODE (FastAPI + WebSocket thật)",
}


def run_adb(*args: str, timeout: int = 15, binary: bool = False):
    cmd = ["adb", "-s", ANDROID_SERIAL, *args]
    return subprocess.run(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=timeout,
        check=False,
        text=not binary,
    )


def ensure_adb_connected() -> bool:
    if DEMO_MODE:
        return True
    try:
        res = subprocess.run(
            ["adb", "connect", ANDROID_SERIAL],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=10,
        )
        out = (res.stdout + res.stderr).lower()
        return "connected" in out or "already connected" in out
    except Exception:
        return False


def render_demo_jpeg() -> bytes:
    """Renders a live JPEG frame over WebSocket so the server can be tested without a VPS/ADB."""
    demo_state["frame_idx"] += 1
    w, h = SCREEN_WIDTH, SCREEN_HEIGHT
    img = Image.new("RGB", (w, h), (11, 18, 36))
    draw = ImageDraw.Draw(img)

    # Top status bar
    draw.rectangle([0, 0, w, 58], fill=(5, 9, 20))
    now_str = time.strftime("%H:%M:%S")
    draw.text((28, 18), f"{now_str}  |  Android 13", fill=(226, 232, 240))
    draw.text((w - 230, 18), "DEMO-ADB  ARM64  100%", fill=(52, 211, 153))

    if demo_state["app"] == "roblox":
        # Sky + ground
        draw.rectangle([0, 58, w, int(h * 0.72)], fill=(15, 23, 42))
        draw.rectangle([0, int(h * 0.72), w, h], fill=(21, 128, 61))
        draw.rectangle([0, int(h * 0.72), w, int(h * 0.72) + 18], fill=(34, 197, 94))

        # Moving cloud
        cx = (demo_state["frame_idx"] * 18) % (w + 160) - 80
        draw.rectangle([cx, 170, cx + 120, 210], fill=(51, 65, 85))
        draw.rectangle([cx + 25, 145, cx + 95, 175], fill=(71, 85, 105))

        # Jump decay
        if demo_state["jump_offset"] > 0:
            demo_state["jump_offset"] = max(0, demo_state["jump_offset"] - 18)
        if afk_state["enabled"] and demo_state["frame_idx"] % 10 == 0:
            demo_state["coins"] += 45
            demo_state["jump_offset"] = 70

        # Blocky avatar
        ax = w // 2
        ay = int(h * 0.72) - demo_state["jump_offset"]
        draw.rectangle([ax - 36, ay - 75, ax - 4, ay], fill=(30, 58, 138))
        draw.rectangle([ax + 4, ay - 75, ax + 36, ay], fill=(30, 58, 138))
        draw.rectangle([ax - 44, ay - 165, ax + 44, ay - 75], fill=(16, 185, 129))
        draw.rectangle([ax - 72, ay - 160, ax - 44, ay - 85], fill=(250, 204, 21))
        draw.rectangle([ax + 44, ay - 160, ax + 72, ay - 85], fill=(250, 204, 21))
        draw.rectangle([ax - 34, ay - 230, ax + 34, ay - 165], fill=(253, 224, 71))
        draw.rectangle([ax - 16, ay - 208, ax - 6, ay - 196], fill=(15, 23, 42))
        draw.rectangle([ax + 6, ay - 208, ax + 16, ay - 196], fill=(15, 23, 42))

        draw.rectangle([24, 80, 320, 150], fill=(9, 13, 22), outline=(52, 211, 153))
        draw.text((40, 96), "Roblox · Blox Fruits", fill=(255, 255, 255))
        draw.text((40, 120), f"Beli: {demo_state['coins']:,}", fill=(251, 191, 36))
    else:
        # Home screen
        draw.text((48, 130), now_str, fill=(248, 250, 252))
        draw.text((48, 180), "CloudPhone Android 13 - Backend LIVE", fill=(148, 163, 184))
        icons = [
            ("Roblox", (30, 41, 59)),
            ("Play", (16, 185, 129)),
            ("Chrome", (14, 165, 233)),
            ("Settings", (71, 85, 105)),
        ]
        for i, (label, color) in enumerate(icons):
            ix = 60 + i * 160
            iy = 460
            draw.rounded_rectangle([ix, iy, ix + 115, iy + 115], radius=24, fill=color, outline=(148, 163, 184))
            draw.text((ix + 24, iy + 130), label, fill=(226, 232, 240))

    # Recent tap ripple indicator
    if demo_state["tap_x"] is not None and (time.time() - demo_state["tap_at"] < 1.2):
        tx, ty = demo_state["tap_x"], demo_state["tap_y"]
        draw.ellipse([tx - 32, ty - 32, tx + 32, ty + 32], outline=(52, 211, 153), width=4)

    # Bottom status banner
    draw.rectangle([20, h - 90, w - 20, h - 24], fill=(15, 23, 42), outline=(51, 65, 85))
    draw.text((38, h - 68), demo_state["last_msg"][:46], fill=(125, 211, 252))

    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=JPEG_QUALITY, optimize=True)
    return buf.getvalue()


def capture_jpeg() -> Optional[bytes]:
    if DEMO_MODE:
        return render_demo_jpeg()
    res = run_adb("exec-out", "screencap", "-p", timeout=8, binary=True)
    if res.returncode != 0 or not res.stdout:
        return None
    try:
        img = Image.open(io.BytesIO(res.stdout)).convert("RGB")
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=JPEG_QUALITY, optimize=True)
        return buf.getvalue()
    except Exception:
        return None


async def afk_loop():
    while afk_state["enabled"]:
        try:
            if DEMO_MODE:
                demo_state["jump_offset"] = 75
                demo_state["coins"] += 60
                afk_state["last_action"] = "DEMO: Da gui Jump + Tap chong AFK"
            else:
                if afk_state["watchdog"]:
                    chk = run_adb("shell", "pidof", afk_state["package"], timeout=8)
                    if chk.returncode != 0 or not chk.stdout.strip():
                        run_adb(
                            "shell",
                            "monkey",
                            "-p",
                            afk_state["package"],
                            "-c",
                            "android.intent.category.LAUNCHER",
                            "1",
                            timeout=12,
                        )
                        afk_state["last_action"] = f"Da mo lai {afk_state['package']}"
                run_adb("shell", "input", "keyevent", "62", timeout=8)
                run_adb("shell", "input", "tap", str(SCREEN_WIDTH // 2), str(SCREEN_HEIGHT // 2), timeout=8)
                afk_state["last_action"] = "Da gui Jump + Tap chong AFK"
        except Exception as e:
            afk_state["last_action"] = f"Loi AFK: {e}"
        await asyncio.sleep(max(5 if DEMO_MODE else 30, int(afk_state["interval_sec"])))


class TapReq(BaseModel):
    x: int
    y: int


class SwipeReq(BaseModel):
    x1: int
    y1: int
    x2: int
    y2: int
    duration_ms: int = 250


class KeyReq(BaseModel):
    keycode: int


class TextReq(BaseModel):
    text: str


class LaunchReq(BaseModel):
    package: str


class AfkReq(BaseModel):
    enabled: bool
    interval_sec: int = 900
    watchdog: bool = True
    package: str = "com.roblox.client"


@app.on_event("startup")
async def on_startup():
    ensure_adb_connected()


@app.get("/")
async def serve_index():
    return FileResponse(WEB_DIR / "index.html")


@app.get("/api/status")
async def api_status():
    if DEMO_MODE:
        return {
            "connected": True,
            "mode": "DEMO_LOCAL",
            "serial": "local-demo:5555",
            "android_version": "13 (DEMO)",
            "abi": "arm64-v8a",
            "ram_mb": 8192,
            "width": SCREEN_WIDTH,
            "height": SCREEN_HEIGHT,
            "afk": afk_state,
        }
    connected = ensure_adb_connected()
    android_ver = run_adb("shell", "getprop", "ro.build.version.release").stdout.strip() if connected else ""
    abi = run_adb("shell", "getprop", "ro.product.cpu.abi").stdout.strip() if connected else ""
    mem_raw = run_adb("shell", "cat", "/proc/meminfo").stdout if connected else ""
    mem_total_mb = 0
    for line in mem_raw.splitlines():
        if line.startswith("MemTotal:"):
            parts = line.split()
            if len(parts) >= 2 and parts[1].isdigit():
                mem_total_mb = int(parts[1]) // 1024
            break
    return {
        "connected": connected,
        "mode": "LIVE_ADB",
        "serial": ANDROID_SERIAL,
        "android_version": android_ver or "unknown",
        "abi": abi or "unknown",
        "ram_mb": mem_total_mb,
        "width": SCREEN_WIDTH,
        "height": SCREEN_HEIGHT,
        "afk": afk_state,
    }


@app.post("/api/tap")
async def api_tap(req: TapReq):
    x = max(0, min(SCREEN_WIDTH, req.x))
    y = max(0, min(SCREEN_HEIGHT, req.y))
    if DEMO_MODE:
        demo_state["tap_x"] = x
        demo_state["tap_y"] = y
        demo_state["tap_at"] = time.time()
        demo_state["last_msg"] = f"Tap ({x}, {y})"
        if demo_state["app"] == "home" and 460 <= y <= 590 and 60 <= x <= 175:
            demo_state["app"] = "roblox"
        return {"ok": True, "stderr": ""}
    res = run_adb("shell", "input", "tap", str(x), str(y))
    return {"ok": res.returncode == 0, "stderr": res.stderr.strip()}


@app.post("/api/swipe")
async def api_swipe(req: SwipeReq):
    if DEMO_MODE:
        demo_state["last_msg"] = f"Swipe ({req.x1},{req.y1})->({req.x2},{req.y2})"
        return {"ok": True, "stderr": ""}
    res = run_adb(
        "shell",
        "input",
        "swipe",
        str(req.x1),
        str(req.y1),
        str(req.x2),
        str(req.y2),
        str(max(50, min(2000, req.duration_ms))),
    )
    return {"ok": res.returncode == 0, "stderr": res.stderr.strip()}


@app.post("/api/key")
async def api_key(req: KeyReq):
    if DEMO_MODE:
        if req.keycode == 3:
            demo_state["app"] = "home"
            demo_state["last_msg"] = "Key: HOME"
        elif req.keycode == 4:
            demo_state["app"] = "home"
            demo_state["last_msg"] = "Key: BACK"
        elif req.keycode == 62:
            demo_state["jump_offset"] = 85
            demo_state["last_msg"] = "Key: JUMP (Space)"
        else:
            demo_state["last_msg"] = f"Keycode: {req.keycode}"
        return {"ok": True, "stderr": ""}
    res = run_adb("shell", "input", "keyevent", str(req.keycode))
    return {"ok": res.returncode == 0, "stderr": res.stderr.strip()}


@app.post("/api/text")
async def api_text(req: TextReq):
    if DEMO_MODE:
        demo_state["last_msg"] = f"Text: {req.text}"
        return {"ok": True, "stderr": ""}
    safe = shlex.quote(req.text.replace(" ", "%s"))
    res = run_adb("shell", f"input text {safe}")
    return {"ok": res.returncode == 0, "stderr": res.stderr.strip()}


@app.post("/api/launch")
async def api_launch(req: LaunchReq):
    if DEMO_MODE:
        demo_state["app"] = "roblox" if "roblox" in req.package.lower() else "home"
        demo_state["last_msg"] = f"Launch: {req.package}"
        return {"ok": True, "stdout": "DEMO launched", "stderr": ""}
    res = run_adb("shell", "monkey", "-p", req.package, "-c", "android.intent.category.LAUNCHER", "1")
    return {"ok": res.returncode == 0, "stdout": res.stdout.strip(), "stderr": res.stderr.strip()}


@app.post("/api/afk")
async def api_afk(req: AfkReq):
    global afk_task
    afk_state["enabled"] = req.enabled
    afk_state["interval_sec"] = max(5 if DEMO_MODE else 30, min(1140, req.interval_sec))
    afk_state["watchdog"] = req.watchdog
    afk_state["package"] = req.package
    if DEMO_MODE:
        demo_state["last_msg"] = "Anti-AFK: BAT" if req.enabled else "Anti-AFK: TAT"
    if afk_task and not afk_task.done():
        afk_task.cancel()
    if req.enabled:
        afk_task = asyncio.create_task(afk_loop())
    return {"ok": True, "afk": afk_state}


@app.post("/api/install-apk")
async def api_install_apk(file: UploadFile = File(...)):
    if not file.filename or not file.filename.lower().endswith(".apk"):
        raise HTTPException(status_code=400, detail="Chi chap nhan file .apk")
    if DEMO_MODE:
        demo_state["last_msg"] = f"DEMO da nhan APK: {file.filename}"
        return {"ok": True, "stdout": f"DEMO installed {file.filename}", "stderr": ""}
    with tempfile.NamedTemporaryFile(delete=False, suffix=".apk") as tmp:
        data = await file.read()
        tmp.write(data)
        tmp_path = tmp.name
    try:
        res = run_adb("install", "-r", tmp_path, timeout=180)
        return {"ok": res.returncode == 0, "stdout": res.stdout.strip(), "stderr": res.stderr.strip()}
    finally:
        try:
            os.remove(tmp_path)
        except OSError:
            pass


@app.post("/api/reboot")
async def api_reboot():
    if DEMO_MODE:
        demo_state["app"] = "home"
        demo_state["last_msg"] = "DEMO da reboot Android 13"
        return JSONResponse({"ok": True, "stderr": ""})
    res = run_adb("reboot", timeout=15)
    return JSONResponse({"ok": res.returncode == 0, "stderr": res.stderr.strip()})


@app.websocket("/ws/screen")
async def ws_screen(ws: WebSocket):
    await ws.accept()
    delay = 1.0 / max(1.0, STREAM_FPS)
    try:
        while True:
            frame = await asyncio.to_thread(capture_jpeg)
            if frame:
                await ws.send_bytes(frame)
            await asyncio.sleep(delay)
    except WebSocketDisconnect:
        return
    except Exception:
        try:
            await ws.close()
        except Exception:
            pass


if WEB_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(WEB_DIR)), name="static")
