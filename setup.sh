#!/usr/bin/env bash
set -euo pipefail

echo "=== Cai dat Cloud Phone Android 13 (Redroid + FastAPI Bridge) ==="

# 1. Cai dat goi he thong
sudo apt-get update -y
sudo apt-get install -y \
  docker.io \
  docker-compose-v2 \
  android-tools-adb \
  python3 \
  python3-venv \
  python3-pip \
  "linux-modules-extra-$(uname -r)" || true

# 2. Nap kernel module binder & ashmem cho Android container
sudo modprobe binder_linux devices="binder,hwbinder,vndbinder" || true
sudo modprobe ashmem_linux || true

# Tu dong nap lai khi reboot
echo "binder_linux" | sudo tee /etc/modules-load.d/redroid.conf >/dev/null
echo "ashmem_linux" | sudo tee -a /etc/modules-load.d/redroid.conf >/dev/null
echo 'options binder_linux devices="binder,hwbinder,vndbinder"' | sudo tee /etc/modprobe.d/redroid.conf >/dev/null

# 3. Khoi dong Docker & Redroid Android 13
sudo systemctl enable --now docker
mkdir -p ./data/android13
sudo docker compose up -d

echo "Dang cho Android 13 boot (khoang 20 giay)..."
sleep 20
adb connect 127.0.0.1:5555 || true
adb devices

# 4. Cai moi truong Python backend
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r server/requirements.txt

echo ""
echo "=== HOAN TAT ==="
echo "Chay server dieu khien web:"
echo "  source .venv/bin/activate"
echo "  export ANDROID_SERIAL=127.0.0.1:5555"
echo "  uvicorn server.app:app --host 127.0.0.1 --port 8080"
echo ""
echo "Tren may tinh ca nhan, mo SSH Tunnel:"
echo "  ssh -N -L 8080:127.0.0.1:8080 ubuntu@<IP_VPS>"
echo "Sau do mo trinh duyet: http://127.0.0.1:8080"
