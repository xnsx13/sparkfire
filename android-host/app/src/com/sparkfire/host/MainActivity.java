package com.sparkfire.host;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.provider.Settings;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;

public class MainActivity extends Activity {

    public static final String ACTION_LOG = "com.sparkfire.host.LOG";
    public static final String ACTION_STATUS = "com.sparkfire.host.STATUS";
    public static final String ACTION_PROGRESS = "com.sparkfire.host.PROGRESS";
    public static final String EXTRA_LINE = "line";
    public static final String EXTRA_PCT = "pct";

    private final StringBuilder logBuf = new StringBuilder();
    private final Handler ui = new Handler(Looper.getMainLooper());

    private TextView statusText;
    private TextView logText;
    private ProgressBar progress;
    private Button btnSetup, btnStart, btnStop, btnOpen, btnBattery;
    private boolean autoEngineStarted = false;
    private boolean autoUiOpened = false;
    private boolean renderScheduled = false;

    private final Runnable renderLogs = new Runnable() {
        @Override public void run() {
            renderScheduled = false;
            if (logText == null) return;
            if (logBuf.length() > 24000) {
                logBuf.delete(0, logBuf.length() - 20000);
            }
            logText.setText(logBuf);
            if (logText.getParent() != null) {
                ((ScrollView) logText.getParent()).fullScroll(View.FOCUS_DOWN);
            }
        }
    };

    private final BroadcastReceiver receiver = new BroadcastReceiver() {
        @Override public void onReceive(Context context, Intent intent) {
            String a = intent.getAction();
            if (ACTION_LOG.equals(a)) {
                appendLog(intent.getStringExtra(EXTRA_LINE));
            } else if (ACTION_PROGRESS.equals(a)) {
                int pct = intent.getIntExtra(EXTRA_PCT, -1);
                if (pct < 0) {
                    progress.setVisibility(View.GONE);
                } else {
                    progress.setVisibility(View.VISIBLE);
                    progress.setProgress(pct);
                }
            } else if (ACTION_STATUS.equals(a)) {
                refreshState();
            }
        }
    };

    @Override protected void onCreate(Bundle b) {
        super.onCreate(b);
        getWindow().setStatusBarColor(Color.parseColor("#12121A"));
        getWindow().setNavigationBarColor(Color.parseColor("#12121A"));
        buildUi();
        appendLog("欢迎使用自动续火花（手机本地版）");
        appendLog("运行环境已内置在安装包中，无需下载。");
        appendLog("首次使用自动解压安装（约 2~5 分钟，仅一次）");
        appendLog("安装完成后自动启动引擎并打开操作界面：设置访问密码 → 扫码登录抖音 → 添加好友");
        appendLog("之后每天到点自动发消息续火花。手机插电、保持联网即可。");
        if (!Installer.isInstalled(this) && !Installer.isBusy()) {
            appendLog("检测到首次使用，自动开始安装…");
            Installer.start(this);
        }
        if (Build.VERSION.SDK_INT >= 33
                && checkSelfPermission("android.permission.POST_NOTIFICATIONS")
                != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(new String[]{"android.permission.POST_NOTIFICATIONS"}, 1);
        }
    }

    private void buildUi() {
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(Color.parseColor("#12121A"));
        int pad = dp(18);
        root.setPadding(pad, dp(14), pad, dp(14));

        TextView title = new TextView(this);
        title.setText("火花管家");
        title.setTextSize(26);
        title.setTextColor(Color.WHITE);
        title.setTypeface(Typeface.DEFAULT_BOLD);
        root.addView(title);

        TextView subtitle = new TextView(this);
        subtitle.setText("抖音火花自动续 · 手机服务器版 · 数据不出手机");
        subtitle.setTextSize(13);
        subtitle.setTextColor(Color.parseColor("#8A8A99"));
        LinearLayout.LayoutParams subLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        subLp.topMargin = dp(2);
        subLp.bottomMargin = dp(14);
        root.addView(subtitle, subLp);

        LinearLayout card = new LinearLayout(this);
        card.setOrientation(LinearLayout.VERTICAL);
        GradientDrawable cardBg = new GradientDrawable();
        cardBg.setColor(Color.parseColor("#1C1C26"));
        cardBg.setCornerRadius(dp(14));
        card.setBackground(cardBg);
        card.setPadding(dp(16), dp(14), dp(16), dp(14));

        statusText = new TextView(this);
        statusText.setTextSize(15);
        statusText.setTextColor(Color.WHITE);
        statusText.setText("检查状态中…");
        card.addView(statusText);

        progress = new ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal);
        progress.setMax(100);
        progress.setProgressTintList(android.content.res.ColorStateList.valueOf(
                Color.parseColor("#FF6B1A")));
        progress.setVisibility(View.GONE);
        LinearLayout.LayoutParams progLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, dp(6));
        progLp.topMargin = dp(10);
        card.addView(progress, progLp);

        LinearLayout.LayoutParams cardLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        cardLp.bottomMargin = dp(12);
        root.addView(card, cardLp);

        btnSetup = makeButton("① 一键安装运行环境", true);
        btnStart = makeButton("② 启动引擎", true);
        btnOpen = makeButton("③ 打开操作界面", true);
        btnStop = makeButton("停止引擎", false);
        btnBattery = makeButton("后台保活设置", false);

        root.addView(btnSetup, buttonLp());
        root.addView(btnStart, buttonLp());
        root.addView(btnOpen, buttonLp());

        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        LinearLayout.LayoutParams halfLp1 = new LinearLayout.LayoutParams(0, dp(46), 1f);
        halfLp1.rightMargin = dp(6);
        LinearLayout.LayoutParams halfLp2 = new LinearLayout.LayoutParams(0, dp(46), 1f);
        halfLp2.leftMargin = dp(6);
        LinearLayout.LayoutParams rowLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        rowLp.topMargin = dp(10);
        row.addView(btnStop, halfLp1);
        row.addView(btnBattery, halfLp2);
        root.addView(row, rowLp);

        ScrollView scroll = new ScrollView(this);
        GradientDrawable logBg = new GradientDrawable();
        logBg.setColor(Color.parseColor("#0B0B0F"));
        logBg.setCornerRadius(dp(10));
        scroll.setBackground(logBg);
        LinearLayout.LayoutParams scrollLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f);
        scrollLp.topMargin = dp(12);
        logText = new TextView(this);
        logText.setTextSize(11);
        logText.setTypeface(Typeface.MONOSPACE);
        logText.setTextColor(Color.parseColor("#9FE89F"));
        logText.setPadding(dp(10), dp(8), dp(10), dp(8));
        logText.setTextIsSelectable(true);
        scroll.addView(logText);
        root.addView(scroll, scrollLp);

        setContentView(root);

        btnSetup.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) {
                appendLog("开始安装…安装期间请保持屏幕常亮。");
                Installer.start(MainActivity.this);
                refreshState();
            }
        });
        btnStart.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) {
                startForegroundService(new Intent(MainActivity.this, EngineService.class));
                ui.postDelayed(new Runnable() { @Override public void run() { refreshState(); } }, 600);
            }
        });
        btnStop.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) {
                startService(new Intent(MainActivity.this, EngineService.class)
                        .setAction(EngineService.ACTION_STOP));
                ui.postDelayed(new Runnable() { @Override public void run() { refreshState(); } }, 600);
            }
        });
        btnOpen.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) {
                if (!EngineService.serverReady) {
                    Toast.makeText(MainActivity.this, "引擎还没就绪，先点「启动引擎」等十几秒", Toast.LENGTH_SHORT).show();
                    return;
                }
                startActivity(new Intent(MainActivity.this, WebViewActivity.class));
                refreshState();
            }
        });
        btnBattery.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) {
                showBatteryHelp();
            }
        });
        refreshState();
    }

    private Button makeButton(String text, boolean primary) {
        Button b = new Button(this);
        b.setText(text);
        b.setTextSize(primary ? 16 : 14);
        b.setTextColor(Color.WHITE);
        b.setTypeface(Typeface.DEFAULT_BOLD);
        GradientDrawable bg = new GradientDrawable();
        bg.setColor(Color.parseColor(primary ? "#FF6B1A" : "#262632"));
        bg.setCornerRadius(dp(12));
        b.setBackground(bg);
        b.setAllCaps(false);
        return b;
    }

    private LinearLayout.LayoutParams buttonLp() {
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, dp(52));
        lp.topMargin = dp(10);
        return lp;
    }

    @Override protected void onStart() {
        super.onStart();
        IntentFilter filter = new IntentFilter();
        filter.addAction(ACTION_LOG);
        filter.addAction(ACTION_STATUS);
        filter.addAction(ACTION_PROGRESS);
        registerReceiver(receiver, filter);
        refreshState();
    }

    @Override protected void onStop() {
        try { unregisterReceiver(receiver); } catch (Exception ignored) { }
        super.onStop();
    }

    @Override protected void onResume() {
        super.onResume();
        refreshState();
    }

    private void refreshState() {
        boolean installed = Installer.isInstalled(this);
        boolean busy = Installer.isBusy();
        boolean running = EngineService.running.get();
        boolean ready = EngineService.serverReady;

        String st;
        if (busy) st = "正在安装…请保持屏幕常亮、不要退出";
        else if (running && ready) st = "引擎运行中 · 操作界面已就绪";
        else if (running) st = "引擎启动中…（首次启动约 20~60 秒）";
        else if (installed) st = "已安装 · 引擎未运行";
        else st = "尚未安装运行环境";

        if (statusText != null) statusText.setText(st);
        if (btnSetup != null) {
            btnSetup.setVisibility(installed ? View.GONE : View.VISIBLE);
            btnSetup.setEnabled(!busy);
            btnStart.setEnabled(!busy && installed && !running);
            btnStop.setEnabled(running);
            btnOpen.setEnabled(running && ready);
            btnSetup.setAlpha(btnSetup.isEnabled() ? 1f : 0.45f);
            btnStart.setAlpha(btnStart.isEnabled() ? 1f : 0.45f);
            btnStop.setAlpha(btnStop.isEnabled() ? 1f : 0.45f);
            btnOpen.setAlpha(btnOpen.isEnabled() ? 1f : 0.45f);
        }

        if (installed && !running && !busy && !autoEngineStarted) {
            autoEngineStarted = true;
            appendLog("引擎未运行，自动启动…");
            try {
                startForegroundService(new Intent(this, EngineService.class));
            } catch (Exception e) {
                appendLog("自动启动失败，请手动点「② 启动引擎」");
            }
        }
        if (running && ready && !autoUiOpened) {
            autoUiOpened = true;
            String ip = lanIp();
            if (ip != null) {
                appendLog("局域网访问地址（同一 Wi-Fi 下 iPhone 可用 Safari 打开）：http://" + ip + ":8899");
            }
            startActivity(new Intent(this, WebViewActivity.class));
        }
    }

    private String lanIp() {
        try {
            java.util.Enumeration<java.net.NetworkInterface> nifs =
                    java.net.NetworkInterface.getNetworkInterfaces();
            String fallback = null;
            while (nifs != null && nifs.hasMoreElements()) {
                java.net.NetworkInterface nif = nifs.nextElement();
                if (!nif.isUp() || nif.isLoopback()) continue;
                java.util.Enumeration<java.net.InetAddress> addrs = nif.getInetAddresses();
                while (addrs.hasMoreElements()) {
                    java.net.InetAddress a = addrs.nextElement();
                    if (a.isLoopbackAddress() || !(a instanceof java.net.Inet4Address)) continue;
                    String ip = a.getHostAddress();
                    if (ip != null && ip.startsWith("192.168.")) return ip;
                    if (fallback == null) fallback = ip;
                }
            }
            return fallback;
        } catch (Exception e) {
            return null;
        }
    }

    private void showBatteryHelp() {
        new AlertDialog.Builder(this)
                .setTitle("后台保活设置")
                .setMessage("要让引擎息屏后继续运行，请完成：\n\n"
                        + "1. 点下方「去设置」，允许忽略电池优化。\n"
                        + "2. 打开系统设置 → 电池 → 后台耗电管理，把「自动续火花」设为「允许后台高耗电」。\n"
                        + "3. 在 iQOO/vivo 的「自启动」管理里允许本应用自启动。\n"
                        + "4. 最近任务里给本应用下拉加锁。\n\n"
                        + "完成以上设置后，手机插着充电器放着就会自动续火花。")
                .setPositiveButton("去设置", new android.content.DialogInterface.OnClickListener() {
                    @Override public void onClick(android.content.DialogInterface d, int w) {
                        try {
                            startActivity(new Intent(
                                    Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS,
                                    Uri.parse("package:" + getPackageName())));
                        } catch (Exception e) {
                            try {
                                startActivity(new Intent(Settings.ACTION_IGNORE_BATTERY_OPTIMIZATION_SETTINGS));
                            } catch (Exception ignored) {
                            }
                        }
                    }
                })
                .setNegativeButton("知道了", null)
                .show();
    }

    private void appendLog(final String line) {
        if (line == null) return;
        ui.post(new Runnable() {
            @Override public void run() {
                logBuf.append(line);
                if (line.length() == 0 || line.charAt(line.length() - 1) != '\n') {
                    logBuf.append('\n');
                }
                if (logBuf.length() > 80000) {
                    logBuf.delete(0, logBuf.length() - 60000);
                }
                if (!renderScheduled) {
                    renderScheduled = true;
                    ui.postDelayed(renderLogs, 250);
                }
            }
        });
    }

    private int dp(int v) {
        return (int) (v * getResources().getDisplayMetrics().density + 0.5f);
    }
}
