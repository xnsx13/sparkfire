# android-host · 火花管家宿主 App

`com.sparkfire.host` 是一个「手机服务器」宿主：把 Debian + Python + Playwright + Chromium
运行环境（`rootfs.tar.gz`）装进手机本地，用 proot 跑起来，再由 App 内的 WebView 或任意浏览器
打开面板（端口 8899）。手机插电常亮即可 7×24 自动续火花，不需要电脑，也不需要云服务器。

## 目录

| 路径 | 说明 |
| --- | --- |
| `app/src/com/sparkfire/host/` | Java 源码：`MainActivity`（安装/启动/日志）、`Installer`（解压 rootfs、种数据、热同步引擎文件）、`EngineService`（前台服务 + 双栈监听）、`WebViewActivity`（面板 WebView + `SparkFireNative` 桥）、`DouyinLoginActivity`（已停用的系统 WebView 登录，见下）、`BootReceiver`（开机自启）、`TarGzExtractor` |
| `app/res/`、`app/AndroidManifest.xml` | 图标与清单（minSdk 26 / Android 8.0+） |
| `app/assets/` | 构建时打包进 APK 的资源：服务端/引擎/面板源码（由 `sync-assets.sh` 同步）、`phone/serve.py`（IPv4+IPv6 双栈启动器）、`seed/sparkfire.db`（空种子库）、`native/`（proot 等运行库）、`rootfs.tar.gz` |
| `build.sh` | 手工构建脚本（aapt2 → javac → d8 → zipalign → apksigner），无需 Gradle |
| `sync-assets.sh` | 构建前把仓库里的 `server/` `engine/` `web/` 同步进 `app/assets/` |
| `make-seed-db.py` | 生成**空**种子库（只有表结构与默认设置） |

## 构建

仓库只放源码。以下三类输入体积大或属第三方，需要自行准备后放进 `app/assets/`：

1. `rootfs.tar.gz` —— Debian + Python + Playwright + Chromium 运行环境（约 370 MB）。
2. `native/` —— `proot`、`libtalloc.so.2`、`libatomic.so.1`、`libandroid-shmem.so`、`loader`、`loader32`。
3. `seed/sparkfire.db` —— 用 `python3 make-seed-db.py` 生成。

> 种子库必须是空库。App 首次安装时若数据目录里没有 `sparkfire.db`，会把这个文件种进去；
> 一旦把真实账号 / 好友 / 消息数据打进安装包，所有下载者都能看到。

然后：

```bash
export ANDROID_SDK=/path/to/sdk          # build-tools 34.0.0 + platforms/android-34
export JAVA_HOME=/path/to/jdk            # JDK 17
export KEYSTORE=/path/to/my.jks          # 自己的签名密钥库
export KEYSTORE_PASS='...'               # 口令走环境变量，不要写进脚本或提交
./sync-assets.sh
./build.sh                               # 产物：build/sparkfire-host.apk
```

## 运行时要点

- **首次安装**：`Installer` 解压 `rootfs.tar.gz`（约 2~5 分钟，需保持屏幕常亮），随后 `seedData`
  只在数据库不存在时种入；已存在的库绝不覆盖。
- **热同步**：`Installer.ensureEngineFiles()` 每次引擎启动都会把 APK 里的服务端 / 引擎 / 面板文件
  同步进 rootfs，所以「换 App 版本」就等于「换面板版本」，无需重装运行环境。
- **监听**：`phone/serve.py` 同时绑定 `0.0.0.0` 与 `[::]`（Android 默认 `bindv6only=1`，只绑 `::`
  会导致本机 WebView 与局域网 IPv4 连不上）。
- **登录**：面板里的「登录」统一走引擎浏览器内的扫码 / 验证码弹窗。`DouyinLoginActivity`
  （用系统 WebView 打开抖音首页再导入 Cookie）是早期方案，老手机系统 WebView 打不开抖音网页，
  且跨浏览器搬运 Cookie 会让账号信任降级（点击迟钝、消息被吞、踢会话），现已不再使用。

## 签名

务必使用自己的密钥库签名。密钥库文件、口令、已签名的 APK 都不要提交到仓库。
