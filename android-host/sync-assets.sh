#!/bin/bash
# 构建前把仓库里的服务端 / 引擎 / 面板源码同步进 APK 资源目录。
# App 每次启动会把这些文件热同步进 rootfs，所以升级 App 就等于升级面板，无需重装环境。
set -e
cd "$(dirname "$0")"

mkdir -p app/assets/server app/assets/engine app/assets/web/static

cp ../server/*.py app/assets/server/
cp ../engine/*.py ../engine/*.json app/assets/engine/
cp ../web/index.html ../web/sw.js app/assets/web/
cp ../web/static/app.js ../web/static/style.css ../web/static/live.html app/assets/web/static/

echo "已同步 server / engine / web 到 app/assets"
