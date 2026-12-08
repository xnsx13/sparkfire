#!/usr/bin/env bash
# SparkFire 一键部署脚本（Debian / Ubuntu，适用于腾讯云轻量应用服务器）
# 用法（root）：
#   cd /root/sparkfire && bash deploy/install.sh
# 说明：
#   - 安装到 /opt/sparkfire，数据在 /opt/sparkfire/data
#   - 通过 systemd 常驻，Chromium 以「Xvfb 虚拟显示 + 有头模式」运行（抖音风控最友好）
#   - 首次完成后浏览器打开 http://服务器IP:8899 设置访问密码
set -euo pipefail

APP_DIR=/opt/sparkfire
PORT=8899
SERVICE=/etc/systemd/system/sparkfire.service

if [[ $EUID -ne 0 ]]; then
  echo "请用 root 运行：sudo bash deploy/install.sh"
  exit 1
fi

SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
echo "==> 源目录: $SRC"

echo "==> [1/6] 安装系统依赖（python3-venv / xvfb / unzip / curl）"
export DEBIAN_FRONTEND=noninteractive
apt-get update -y
apt-get install -y python3 python3-venv python3-pip xvfb unzip curl ca-certificates

echo "==> [2/6] 创建运行用户 spark 并复制代码到 $APP_DIR"
id -u spark >/dev/null 2>&1 || useradd -r -m -s /bin/bash spark
systemctl stop sparkfire >/dev/null 2>&1 || true
mkdir -p "$APP_DIR"
tar -C "$SRC" --exclude=./data --exclude=./venv --exclude=./browsers --exclude=./.git -cf - . | tar -C "$APP_DIR" -xf -
mkdir -p "$APP_DIR/data" "$APP_DIR/browsers"
chown -R spark:spark "$APP_DIR"

echo "==> [3/6] 创建 Python 虚拟环境并安装依赖"
if [[ ! -x "$APP_DIR/venv/bin/python" ]]; then
  python3 -m venv "$APP_DIR/venv"
fi
"$APP_DIR/venv/bin/pip" install --upgrade pip wheel -q
"$APP_DIR/venv/bin/pip" install -r "$APP_DIR/requirements.txt" -q

echo "==> [4/6] 安装 Chromium 与系统库（首次约 300MB，请耐心等待）"
export PLAYWRIGHT_BROWSERS_PATH="$APP_DIR/browsers"
"$APP_DIR/venv/bin/playwright" install --with-deps chromium
chown -R spark:spark "$APP_DIR/browsers"

echo "==> [5/6] 写入 systemd 服务"
cat > "$SERVICE" <<EOF
[Unit]
Description=SparkFire - Douyin spark keeper
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=spark
WorkingDirectory=$APP_DIR
Environment=SPARKFIRE_DATA=$APP_DIR/data
Environment=PLAYWRIGHT_BROWSERS_PATH=$APP_DIR/browsers
Environment=TZ=Asia/Shanghai
# 小内存服务器：限制本服务内存，避免 Chromium 失控拖垮整机（保护现有站点）
Environment=SPARKFIRE_NO_SANDBOX=1
MemoryHigh=800M
MemoryMax=1100M
ExecStart=/usr/bin/xvfb-run -a -s "-screen 0 1440x1000x24" $APP_DIR/venv/bin/python -m uvicorn server.api:app --host 0.0.0.0 --port $PORT
Restart=always
RestartSec=5
LimitNOFILE=65536

[Install]
WantedBy=multi-user.target
EOF

echo "==> [6/6] 启动服务"
systemctl daemon-reload
systemctl enable sparkfire >/dev/null
systemctl restart sparkfire
sleep 3
systemctl --no-pager --lines=8 status sparkfire || true

IP="$(curl -s4 --max-time 6 ifconfig.me || true)"
echo
echo "================================================================"
echo " 部署完成！"
echo " 管理地址: http://${IP:-服务器公网IP}:$PORT"
echo " 数据目录: $APP_DIR/data（含登录态，请勿外传）"
echo " 查看日志: journalctl -u sparkfire -f"
echo " 重启服务: systemctl restart sparkfire"
echo " 请确认腾讯云防火墙/安全组已放行 TCP $PORT"
echo "================================================================"
