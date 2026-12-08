package com.sparkfire.host;

import android.content.Context;
import android.content.Intent;
import android.content.res.AssetFileDescriptor;
import android.os.PowerManager;
import android.os.StatFs;
import android.system.ErrnoException;
import android.system.Os;
import android.system.OsConstants;
import android.system.StructStat;
import android.util.Log;

import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.util.concurrent.atomic.AtomicBoolean;

/**
 * 一键安装：拷贝 proot 运行组件，把打进 APK 里的 arm64 Debian 运行环境
 * 解压到应用私有目录。全程离线，无需下载。
 */
public class Installer {

    private static final String TAG = "SparkFireInstall";
    private static final String LAYOUT_VERSION = "2";
    private static final String ROOTFS_ASSET = "rootfs.tar.gz";

    private static final String[] NATIVE_FILES = {
            "proot", "loader", "loader32", "libtalloc.so.2", "libandroid-shmem.so",
            "libatomic.so.1"
    };

    private static final AtomicBoolean busy = new AtomicBoolean(false);

    public static boolean isBusy() { return busy.get(); }

    public static File rootfsDir(Context c) { return new File(c.getFilesDir(), "rootfs"); }

    public static File nativeDir(Context c) { return new File(c.getFilesDir(), "native"); }

    public static boolean isInstalled(Context c) {
        return new File(rootfsDir(c), ".sparkfire_ready").exists();
    }

    public static void start(final Context ctx) {
        if (!busy.compareAndSet(false, true)) return;
        final Context app = ctx.getApplicationContext();
        new Thread(new Runnable() {
            @Override public void run() {
                PowerManager pm = (PowerManager) app.getSystemService(Context.POWER_SERVICE);
                PowerManager.WakeLock wl = pm.newWakeLock(
                        PowerManager.PARTIAL_WAKE_LOCK, "SparkFire::install");
                wl.acquire();
                try {
                    install(app);
                    log(app, "✔ 运行环境安装完成");
                    try {
                        app.startForegroundService(new Intent(app, EngineService.class));
                        log(app, "引擎自动启动中，就绪后将自动打开操作界面…");
                    } catch (Exception e) {
                        log(app, "引擎未能自动启动，请点「② 启动引擎」");
                    }
                } catch (Throwable t) {
                    Log.e(TAG, "install failed", t);
                    log(app, "✘ 安装失败：" + t.getMessage());
                    log(app, "可以直接重新点「一键安装」重试。");
                } finally {
                    wl.release();
                    busy.set(false);
                    progress(app, -1);
                    status(app);
                }
            }
        }, "sparkfire-install").start();
    }

    private static void install(Context app) throws Exception {
        copyNative(app);
        if (isInstalled(app)) {
            log(app, "运行环境已安装过，跳过。");
            return;
        }

        StatFs sf = new StatFs(app.getFilesDir().getAbsolutePath());
        long avail = sf.getAvailableBytes();
        if (avail < 2000L * 1024 * 1024) {
            throw new IOException("存储空间不足：需要约 2GB 可用空间，当前仅 "
                    + (avail / 1048576) + "MB。请清理后重试。");
        }

        File cache = app.getCacheDir();
        new File(cache, "rootfs.tar.gz").delete();
        new File(cache, "rootfs.tar.gz.progress").delete();

        log(app, "开始解压内置运行环境（约 2~5 分钟，请保持屏幕点亮、不要退出）…");
        progress(app, 0);
        File rf = rootfsDir(app);
        deleteTree(rf);
        if (!rf.mkdirs()) throw new IOException("无法创建目录 " + rf);

        AssetFileDescriptor afd = app.getAssets().openFd(ROOTFS_ASSET);
        long total = afd.getLength();
        InputStream in = afd.createInputStream();
        try {
            TarGzExtractor.extract(in, total, rf, new TarGzExtractor.Progress() {
                @Override public void onProgress(int pct, String cur) {
                    progress(app, pct);
                }
            });
        } finally {
            in.close();
        }

        writeResolvConf(rf);
        writeStartScript(rf);
        ensureGuestLibs(app);
        ensureEngineFiles(app);
        seedData(app, rf);
        FileOutputStream fos = new FileOutputStream(new File(rf, ".sparkfire_ready"));
        fos.write((LAYOUT_VERSION + " " + System.currentTimeMillis()).getBytes("UTF-8"));
        fos.close();
        log(app, "解压完成。");
    }

    private static void copyNative(Context app) throws IOException {
        File dir = nativeDir(app);
        if (!dir.exists() && !dir.mkdirs()) throw new IOException("无法创建 native 目录");
        byte[] buf = new byte[1 << 16];
        for (String name : NATIVE_FILES) {
            File out = new File(dir, name);
            InputStream in = app.getAssets().open("native/" + name);
            FileOutputStream fos = new FileOutputStream(out);
            try {
                int n;
                while ((n = in.read(buf)) > 0) fos.write(buf, 0, n);
            } finally {
                in.close();
                fos.close();
            }
            try {
                Os.chmod(out.getAbsolutePath(), 0755);
            } catch (ErrnoException e) {
                Log.w(TAG, "chmod 失败: " + name, e);
            }
        }
    }

    /** 写入启动脚本：IPv6 双栈监听（::），朋友可经公网 IPv6 + 域名直连手机，局域网 IPv4 同样可达。 */
    static void writeStartScript(File rootfs) {
        File sh = new File(rootfs, "root/sparkfire/phone/start.sh");
        File parent = sh.getParentFile();
        if (parent != null) parent.mkdirs();
        String script = "#!/bin/bash\n"
                + "export PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin\n"
                + "export SPARKFIRE_CHROMIUM=/usr/bin/chromium\n"
                + "export SPARKFIRE_NO_SANDBOX=1\n"
                + "export HOME=/root\n"
                + "export LANG=C.UTF-8\n"
                + "export TZ=Asia/Shanghai\n"
                + "export TMPDIR=/tmp\n"
                + "mkdir -p /tmp\n"
                + "cd /root/sparkfire\n"
                + "mkdir -p /root/sparkfire/data/logs\n"
                + "echo \"[boot] engine starting\"\n"
                + "exec /usr/bin/xvfb-run -a -s \"-screen 0 1440x1000x24\" venv/bin/python phone/serve.py\n";
        try {
            FileOutputStream fos = new FileOutputStream(sh);
            fos.write(script.getBytes("UTF-8"));
            fos.close();
            Os.chmod(sh.getAbsolutePath(), 0755);
        } catch (Exception e) {
            Log.w(TAG, "写 start.sh 失败", e);
        }
    }

    /** 补装 rootfs 内缺失的系统库（Node 驱动依赖 libatomic.so.1），老环境无需重新解压。 */
    static void ensureGuestLibs(Context app) throws IOException {        File nativeDir = nativeDir(app);
        File src = new File(nativeDir, "libatomic.so.1");
        byte[] buf = new byte[1 << 16];
        if (!src.isFile()) {
            if (!nativeDir.exists() && !nativeDir.mkdirs()) throw new IOException("无法创建 native 目录");
            InputStream in = app.getAssets().open("native/libatomic.so.1");
            FileOutputStream fos = new FileOutputStream(src);
            try {
                int n;
                while ((n = in.read(buf)) > 0) fos.write(buf, 0, n);
            } finally {
                in.close();
                fos.close();
            }
        }
        File libDir = new File(rootfsDir(app), "usr/lib/aarch64-linux-gnu");
        if (!libDir.exists() && !libDir.mkdirs()) throw new IOException("无法创建目录 " + libDir);
        File dst = new File(libDir, "libatomic.so.1");
        if (!dst.isFile() || dst.length() != src.length()) {
            InputStream in = new FileInputStream(src);
            FileOutputStream fos = new FileOutputStream(dst);
            try {
                int n;
                while ((n = in.read(buf)) > 0) fos.write(buf, 0, n);
            } finally {
                in.close();
                fos.close();
            }
            try {
                Os.chmod(dst.getAbsolutePath(), 0644);
            } catch (ErrnoException e) {
                Log.w(TAG, "chmod libatomic 失败", e);
            }
        }
    }

    /** 首次安装时种入迁移数据（数据库），已存在则绝不覆盖。 */
    private static void seedData(Context app, File rf) throws IOException {
        File dataDir = new File(rf, "root/sparkfire/data");
        File db = new File(dataDir, "sparkfire.db");
        if (db.exists()) return;
        if (!dataDir.exists() && !dataDir.mkdirs()) throw new IOException("无法创建数据目录");
        new File(dataDir, "accounts").mkdirs();
        new File(dataDir, "uploads").mkdirs();
        new File(dataDir, "logs").mkdirs();
        copyAsset(app, "seed/sparkfire.db", db);
        try { Os.chmod(db.getAbsolutePath(), 0644); } catch (ErrnoException ignored) { }
    }

    /** 随安装包内置的完整服务端源码，每次启动同步进 rootfs：老用户升级 App 即生效，无需重装环境。 */
    static void ensureEngineFiles(Context app) throws IOException {
        File rf = rootfsDir(app);
        String[] files = {
            "phone/serve.py",
            "server/api.py", "server/auth.py", "server/db.py", "server/ddns.py",
            "server/runner.py", "server/scheduler.py", "server/store.py",
            "engine/browser.py", "engine/bionic.py", "engine/douyin.py", "engine/login.py",
            "engine/models.py", "engine/radar.py", "engine/selectors.py", "engine/sender.py",
            "engine/stickers.json",
            "web/index.html", "web/sw.js",
            "web/static/app.js", "web/static/style.css", "web/static/live.html",
        };
        for (String name : files) {
            copyAsset(app, name, new File(rf, "root/sparkfire/" + name));
        }
    }

    private static void copyAsset(Context app, String assetPath, File dst) throws IOException {
        File parent = dst.getParentFile();
        if (parent != null && !parent.exists() && !parent.mkdirs()) {
            throw new IOException("无法创建目录 " + parent);
        }
        InputStream in = app.getAssets().open(assetPath);
        FileOutputStream fos = new FileOutputStream(dst);
        try {
            byte[] buf = new byte[1 << 16];
            int n;
            while ((n = in.read(buf)) > 0) fos.write(buf, 0, n);
        } finally {
            in.close();
            fos.close();
        }
        try {
            Os.chmod(dst.getAbsolutePath(), 0644);
        } catch (ErrnoException e) {
            Log.w(TAG, "chmod 失败: " + dst, e);
        }
    }

    public static void writeResolvConf(File rootfs) {        File etc = new File(rootfs, "etc");
        etc.mkdirs();
        try {
            FileOutputStream fos = new FileOutputStream(new File(etc, "resolv.conf"));
            fos.write("nameserver 223.5.5.5\nnameserver 119.29.29.29\n".getBytes("US-ASCII"));
            fos.close();
        } catch (IOException e) {
            Log.w(TAG, "写 resolv.conf 失败", e);
        }
    }

    static void deleteTree(File f) {
        StructStat st = null;
        try {
            st = Os.lstat(f.getAbsolutePath());
        } catch (ErrnoException ignored) {
        }
        if (st != null && (st.st_mode & OsConstants.S_IFMT) == OsConstants.S_IFDIR) {
            File[] kids = f.listFiles();
            if (kids != null) for (File k : kids) deleteTree(k);
        }
        f.delete();
    }

    static void log(Context c, String msg) {
        Log.i(TAG, msg);
        c.sendBroadcast(new Intent(MainActivity.ACTION_LOG)
                .setPackage(c.getPackageName())
                .putExtra(MainActivity.EXTRA_LINE, msg));
    }

    static void progress(Context c, int pct) {
        c.sendBroadcast(new Intent(MainActivity.ACTION_PROGRESS)
                .setPackage(c.getPackageName())
                .putExtra(MainActivity.EXTRA_PCT, pct));
    }

    static void status(Context c) {
        c.sendBroadcast(new Intent(MainActivity.ACTION_STATUS)
                .setPackage(c.getPackageName()));
    }
}
