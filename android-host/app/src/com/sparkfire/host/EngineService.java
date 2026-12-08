package com.sparkfire.host;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;
import android.os.PowerManager;
import android.util.Log;

import java.io.BufferedReader;
import java.io.File;
import java.io.InputStreamReader;
import java.net.HttpURLConnection;
import java.net.URL;
import java.util.Map;
import java.util.concurrent.atomic.AtomicBoolean;

/**
 * 前台服务：通过 proot 在应用私有目录里运行 Debian 环境和 SparkFire 服务。
 * 持有唤醒锁保证息屏后继续工作。
 */
public class EngineService extends Service {

    private static final String TAG = "SparkFireEngine";
    public static final String ACTION_STOP = "com.sparkfire.host.STOP";
    private static final String CH = "engine";
    private static final int NOTIF_ID = 1;

    public static final AtomicBoolean running = new AtomicBoolean(false);
    public static volatile boolean serverReady = false;

    private Process proc;
    private PowerManager.WakeLock wakelock;

    private final Handler uiHandler = new Handler(Looper.getMainLooper());
    private final StringBuilder logBatch = new StringBuilder();
    private boolean logFlushScheduled = false;
    private final Runnable logFlush = new Runnable() {
        @Override public void run() { flushLog(); }
    };

    @Override public IBinder onBind(Intent intent) { return null; }

    @Override public void onCreate() {
        super.onCreate();
        NotificationManager nm = (NotificationManager) getSystemService(NOTIFICATION_SERVICE);
        NotificationChannel ch = new NotificationChannel(CH, "引擎状态", NotificationManager.IMPORTANCE_LOW);
        ch.setShowBadge(false);
        ch.setSound(null, null);
        nm.createNotificationChannel(ch);
    }

    @Override public int onStartCommand(Intent intent, int flags, int startId) {
        String action = intent != null ? intent.getAction() : null;
        if (ACTION_STOP.equals(action)) {
            log("收到停止指令");
            flushLog();
            running.set(false);
            serverReady = false;
            stopEngine();
            stopForeground(true);
            stopSelf();
            Installer.status(this);
            return START_NOT_STICKY;
        }
        startForeground(NOTIF_ID, buildNotification("正在启动…", true));
        if (proc == null || !proc.isAlive()) {
            log("正在启动引擎…");
            new Thread(new Runnable() {
                @Override public void run() { startEngine(); }
            }, "sparkfire-start").start();
        } else {
            log("引擎已在运行");
        }
        return START_STICKY;
    }

    private synchronized void startEngine() {
        try {
            File rootfs = Installer.rootfsDir(this);
            File nativeDir = Installer.nativeDir(this);
            if (!new File(rootfs, ".sparkfire_ready").exists()) {
                log("尚未安装运行环境，请先在应用主页点「一键安装」");
                updateNotification("尚未安装运行环境", false);
                stopSelf();
                return;
            }
            Installer.writeResolvConf(rootfs);
            Installer.writeStartScript(rootfs);
            Installer.ensureGuestLibs(this);
            try {
                Installer.ensureEngineFiles(this);
            } catch (Exception e) {
                Log.w(TAG, "同步引擎代码失败", e);
                log("警告：引擎代码同步失败，将继续使用旧版本运行");
            }

            File tmp = new File(getCacheDir(), "proot-tmp");
            tmp.mkdirs();
            File proot = new File(nativeDir, "proot");
            String[] cmd = {
                    proot.getAbsolutePath(),
                    "--kill-on-exit",
                    "--link2symlink",
                    "-0",
                    "-r", rootfs.getAbsolutePath(),
                    "-b", "/dev",
                    "-b", "/proc",
                    "-b", "/sys",
                    "-b", tmp.getAbsolutePath() + ":/tmp",
                    "-w", "/root",
                    "/bin/bash", "/root/sparkfire/phone/start.sh"
            };
            ProcessBuilder pb = new ProcessBuilder(cmd);
            Map<String, String> env = pb.environment();
            env.put("PATH", "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin");
            env.put("LD_LIBRARY_PATH", nativeDir.getAbsolutePath());
            env.put("PROOT_TMP_DIR", tmp.getAbsolutePath());
            env.put("TMPDIR", "/tmp");
            env.put("HOME", "/root");
            env.put("PROOT_LOADER", new File(nativeDir, "loader").getAbsolutePath());
            env.put("PROOT_LOADER_32", new File(nativeDir, "loader32").getAbsolutePath());
            pb.redirectErrorStream(true);
            proc = pb.start();
            running.set(true);
            log("引擎进程已启动，等待界面服务就绪…");
            acquireWakelock();
            startPump();
            startReadyWatch();
        } catch (Exception e) {
            Log.e(TAG, "start engine failed", e);
            log("启动失败：" + e.getMessage());
            running.set(false);
            stopSelf();
        }
    }

    private void startPump() {
        new Thread(new Runnable() {
            @Override public void run() {
                final Process p = proc;
                try {
                    BufferedReader r = new BufferedReader(
                            new InputStreamReader(p.getInputStream(), "UTF-8"));
                    String line;
                    while ((line = r.readLine()) != null) {
                        log("[引擎] " + line);
                    }
                } catch (Exception ignored) {
                }
                int exit = -1;
                try { exit = p.waitFor(); } catch (InterruptedException ignored) { }
                if (proc == p) {
                    running.set(false);
                    serverReady = false;
                    log("引擎进程已退出（code=" + exit + "）");
                    flushLog();
                    updateNotification("引擎已停止，点开应用可重新启动", false);
                    Installer.status(EngineService.this);
                    stopSelf();
                }
            }
        }, "sparkfire-pump").start();
    }

    private void startReadyWatch() {
        new Thread(new Runnable() {
            @Override public void run() {
                for (int i = 0; i < 360; i++) {
                    if (proc == null || !proc.isAlive()) return;
                    if (ping()) {
                        serverReady = true;
                        log("✔ 界面服务已就绪");
                        updateNotification("运行中 · 到点自动发送火花", true);
                        Installer.status(EngineService.this);
                        return;
                    }
                    try { Thread.sleep(500); } catch (InterruptedException e) { return; }
                }
                log("界面服务启动超时，请查看上方日志");
            }
        }, "sparkfire-ready").start();
    }

    private boolean ping() {
        return pingUrl("http://127.0.0.1:8899/api/me")
                || pingUrl("http://[::1]:8899/api/me");
    }

    private boolean pingUrl(String url) {
        HttpURLConnection c = null;
        try {
            c = (HttpURLConnection) new URL(url).openConnection();
            c.setConnectTimeout(1500);
            c.setReadTimeout(1500);
            int code = c.getResponseCode();
            return code > 0;
        } catch (Exception e) {
            return false;
        } finally {
            if (c != null) c.disconnect();
        }
    }

    private synchronized void stopEngine() {
        if (proc != null) {
            proc.destroy();
            try { proc.waitFor(); } catch (InterruptedException ignored) { }
            if (proc.isAlive()) proc.destroyForcibly();
            proc = null;
        }
        releaseWakelock();
    }

    private void acquireWakelock() {
        try {
            if (wakelock == null) {
                PowerManager pm = (PowerManager) getSystemService(POWER_SERVICE);
                wakelock = pm.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "SparkFire::engine");
                wakelock.setReferenceCounted(false);
            }
            if (!wakelock.isHeld()) wakelock.acquire();
        } catch (Exception e) {
            Log.w(TAG, "wakelock fail", e);
        }
    }

    private void releaseWakelock() {
        try {
            if (wakelock != null && wakelock.isHeld()) wakelock.release();
        } catch (Exception ignored) {
        }
    }

    private Notification buildNotification(String text, boolean withStop) {
        Intent open = new Intent(this, MainActivity.class)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
        PendingIntent piOpen = PendingIntent.getActivity(this, 0, open,
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
        Notification.Builder b = new Notification.Builder(this, CH)
                .setSmallIcon(android.R.drawable.stat_notify_sync)
                .setContentTitle("自动续火花")
                .setContentText(text)
                .setContentIntent(piOpen)
                .setOngoing(true);
        if (withStop) {
            Intent stop = new Intent(this, EngineService.class).setAction(ACTION_STOP);
            PendingIntent piStop = PendingIntent.getService(this, 1, stop,
                    PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
            b.addAction(new Notification.Action.Builder(
                    android.R.drawable.ic_media_pause, "停止", piStop).build());
        }
        return b.build();
    }

    private void updateNotification(String text, boolean withStop) {
        try {
            NotificationManager nm = (NotificationManager) getSystemService(NOTIFICATION_SERVICE);
            nm.notify(NOTIF_ID, buildNotification(text, withStop));
        } catch (Exception ignored) {
        }
    }

    private void log(String line) {
        Log.i(TAG, line);
        synchronized (logBatch) {
            logBatch.append(line).append('\n');
            if (logBatch.length() > 16000) {
                logBatch.delete(0, logBatch.length() - 14000);
                logBatch.insert(0, "…\n");
            }
            if (!logFlushScheduled) {
                logFlushScheduled = true;
                uiHandler.postDelayed(logFlush, 250);
            }
        }
    }

    private void flushLog() {
        String payload;
        synchronized (logBatch) {
            logFlushScheduled = false;
            if (logBatch.length() == 0) return;
            payload = logBatch.toString();
            logBatch.setLength(0);
        }
        sendBroadcast(new Intent(MainActivity.ACTION_LOG)
                .setPackage(getPackageName())
                .putExtra(MainActivity.EXTRA_LINE, payload));
    }

    @Override public void onDestroy() {
        running.set(false);
        serverReady = false;
        stopEngine();
        releaseWakelock();
        flushLog();
        Installer.status(this);
        super.onDestroy();
    }
}
