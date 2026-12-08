#!/bin/bash
# 火花管家（手机服务器宿主）APK 手工构建，无需 Gradle。
#
# 需要自行准备（体积大或属第三方，不随仓库分发）：
#   app/assets/rootfs.tar.gz      Debian + Python + Playwright + Chromium 运行环境
#   app/assets/native/*           proot / libtalloc / libatomic / libandroid-shmem / loader
#   app/assets/seed/sparkfire.db  用 make-seed-db.py 生成的空库（切勿放入真实数据）
# 另需：Android SDK（build-tools 34.0.0 + platforms/android-34）、JDK 17、Python 3。
#
# 用法：
#   export ANDROID_SDK=/path/to/sdk JAVA_HOME=/path/to/jdk
#   export KEYSTORE=/path/to/my.jks KEYSTORE_PASS='...'   # 自己的签名密钥库
#   ./sync-assets.sh && ./build.sh
set -e
cd "$(dirname "$0")"

SDK="${ANDROID_SDK:?请设置 ANDROID_SDK}"
JDK="${JAVA_HOME:?请设置 JAVA_HOME}"
BT="$SDK/build-tools/34.0.0"
AJAR="$SDK/platforms/android-34/android.jar"
PY="${PYTHON:-python3}"
KS="${KEYSTORE:?请设置 KEYSTORE（自己的签名密钥库）}"
: "${KEYSTORE_PASS:?请设置 KEYSTORE_PASS（不要写进脚本或提交到仓库）}"
export PATH="$JDK/bin:$PATH"

AAPT2="$BT/aapt2"; [ -x "$AAPT2" ] || AAPT2="$BT/aapt2.exe"
SIGNER="$BT/apksigner"; [ -x "$SIGNER" ] || SIGNER="$BT/apksigner.bat"
[ -x "$AAPT2" ] || { echo "缺少 build-tools: $BT"; exit 1; }
[ -f "$AJAR" ] || { echo "缺少 android.jar: $AJAR"; exit 1; }

rm -rf build
mkdir -p build/gen build/classes build/dex

echo "== aapt2 compile =="
"$AAPT2" compile --dir app/res -o build/res.zip

echo "== aapt2 link =="
"$AAPT2" link -o build/base.apk \
    -I "$AJAR" \
    --manifest app/AndroidManifest.xml \
    -R build/res.zip \
    --auto-add-overlay \
    -0 .gz \
    -A app/assets \
    --java build/gen

echo "== javac =="
find app/src -name '*.java' > build/sources.txt
find build/gen -name '*.java' >> build/sources.txt
"$JDK/bin/javac" -encoding UTF-8 -source 8 -target 8 \
    -bootclasspath "$AJAR" -classpath "$AJAR" \
    -d build/classes @build/sources.txt > build/javac.log 2>&1 \
    || { cat build/javac.log; exit 1; }
grep -v 'bootstrap class path' build/javac.log | grep -v '^Note:' || true

echo "== d8 =="
"$JDK/bin/jar" --create --file build/classes.jar -C build/classes .
"$JDK/bin/java" -cp "$BT/lib/d8.jar" com.android.tools.r8.D8 \
    --release --lib "$AJAR" --min-api 26 \
    --output build/dex build/classes.jar

echo "== 组装 apk =="
cp build/base.apk build/unsigned.apk
"$PY" - <<'PY'
import zipfile
with zipfile.ZipFile('build/unsigned.apk', 'a', zipfile.ZIP_DEFLATED) as z:
    z.write('build/dex/classes.dex', 'classes.dex')
print('classes.dex added')
PY

echo "== zipalign =="
"$BT/zipalign" -f 4 build/unsigned.apk build/aligned.apk

echo "== sign =="
"$SIGNER" sign --ks "$KS" \
    --ks-pass env:KEYSTORE_PASS --key-pass env:KEYSTORE_PASS \
    --out build/sparkfire-host.apk build/aligned.apk
"$SIGNER" verify --print-certs build/sparkfire-host.apk | head -4

ls -la build/sparkfire-host.apk
echo "== DONE: build/sparkfire-host.apk =="
