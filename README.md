# CloudPhone Android 13 — Ban Server That + Che do Chay Thu Ngay (DEMO_MODE)

## 1. Chay thu ngay tren may tinh ca nhan (Khong can VPS / Docker)
Giai nen file zip, sau do:
- **Windows:** Nhan dup vao `run_demo.bat`
- **Linux / macOS:** Chay lenh `bash run_demo.sh`

Trinh duyet se tu mo `http://127.0.0.1:8080`. Backend **FastAPI + WebSocket** that se truyen luong khung hinh JPEG truc tiep toi giao dien dien thoai, xu ly cac lenh `/api/tap`, `/api/key`, `/api/launch` (Roblox), `/api/afk` va `/api/reboot` ngay tren may cua ban!

*(Da kiem thu thanh cong `GET /`, `/api/status`, `/api/launch`, `/api/tap`, `/api/key` va WebSocket `/ws/screen` tra ve khung hinh JPEG hop le).*

## 2. Chay voi may chu Android 13 THAT tren VPS Linux (Redroid + ADB)
- He dieu hanh: Ubuntu 20.04 / 22.04 LTS (Kernel 5.18+)
- CPU: **ARM64** (uu tien Oracle Cloud Ampere A1 / AWS Graviton vi Roblox dung thu vien goc `arm64-v8a`) hoac x86_64 co GPU ho tro
- RAM: toi thieu 4GB (khuyen nghi 8GB)

Chay tren VPS:
```bash
chmod +x setup.sh
bash setup.sh
source .venv/bin/activate
export DEMO_MODE=0
export ANDROID_SERIAL=127.0.0.1:5555
uvicorn server.app:app --host 127.0.0.1 --port 8080
```

Tren may tinh ca nhan, mo SSH Tunnel bao mat (khong mo cong 5555/8080 ra Internet):
```bash
ssh -N -L 8080:127.0.0.1:8080 ubuntu@<IP_VPS_CUA_BAN>
```
Mo trinh duyet: `http://127.0.0.1:8080`
