package com.sparkfire.host;

import android.app.Activity;
import android.graphics.Color;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowManager;
import android.webkit.CookieManager;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.FrameLayout;
import android.widget.ProgressBar;
import android.widget.TextView;
import android.widget.Toast;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.File;
import java.io.FileOutputStream;
import java.nio.charset.StandardCharsets;

/**
 * 全屏打开抖音首页，自动点开「我的」弹出登录框。
 * 用户直接在真实网页上操作（含滑块验证），后台轮询 CookieManager，
 * 检测到登录成功（sessionid + sid_tt）后写 pending-login.json 并自动返回。
 */
public class DouyinLoginActivity extends Activity {

    private static final String HOME_URL = "https://www.douyin.com/";
    private static final String DESKTOP_UA =
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                    + "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36";

    private static final String CLICK_WODE_JS =
            "(function(){"
            + "var els=[].slice.call(document.querySelectorAll('a,div,span,p,li,button'));"
            + "for(var i=0;i<els.length;i++){var e=els[i];"
            + "var t=(e.innerText||'').trim();"
            + "if(t==='我的'){var r=e.getBoundingClientRect();"
            + "if(r.width>0&&r.height>0&&r.width<420&&r.height<220){e.click();return 'clicked';}}}"
            + "return 'notfound';})()";

    private static volatile boolean sPendingSaved = false;

    /** 由 WebViewActivity.onResume 调用：如果有新的登录态就返回 true（一次性）。 */
    public static boolean consumePending() {
        boolean saved = sPendingSaved;
        sPendingSaved = false;
        return saved;
    }

    private WebView web;
    private Handler handler;
    private ProgressBar bar;
    private TextView statusBar;
    private TextView retryBtn;
    private String accountId = "";
    private boolean done = false;
    private boolean wodeClicked = false;
    private int clickAttempts = 0;

    private final Runnable poller = new Runnable() {
        @Override public void run() {
            if (done) return;
            try {
                String raw = CookieManager.getInstance().getCookie(HOME_URL);
                if (tryImport(raw)) return;
            } catch (Exception ignored) {
            }
            handler.postDelayed(this, 1500);
        }
    };

    private final Runnable clickWode = new Runnable() {
        @Override public void run() {
            if (done || wodeClicked || web == null) return;
            web.evaluateJavascript(CLICK_WODE_JS, new android.webkit.ValueCallback<String>() {
                @Override public void onReceiveValue(String value) {
                    if (done || wodeClicked) return;
                    if (value != null && value.contains("clicked")) {
                        wodeClicked = true;
                        retryBtn.setVisibility(View.GONE);
                        setStatus("请完成登录，成功后自动导入并返回");
                    } else if (++clickAttempts < 3) {
                        handler.postDelayed(clickWode, 2000);
                    } else {
                        setStatus("请点页面上的「我的」完成登录，成功后自动导入并返回");
                    }
                }
            });
        }
    };

    @Override protected void onCreate(Bundle b) {
        super.onCreate(b);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        if (getIntent() != null) {
            String extra = getIntent().getStringExtra("account_id");
            if (extra != null) accountId = extra;
        }
        handler = new Handler(Looper.getMainLooper());

        FrameLayout root = new FrameLayout(this);
        root.setBackgroundColor(Color.parseColor("#12121A"));

        web = new WebView(this);
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setDatabaseEnabled(true);
        s.setUserAgentString(DESKTOP_UA);
        s.setUseWideViewPort(true);
        s.setLoadWithOverviewMode(true);
        s.setSupportZoom(true);
        s.setBuiltInZoomControls(true);
        s.setDisplayZoomControls(false);
        s.setCacheMode(WebSettings.LOAD_DEFAULT);
        s.setMediaPlaybackRequiresUserGesture(true);

        CookieManager cm = CookieManager.getInstance();
        cm.setAcceptCookie(true);
        cm.setAcceptThirdPartyCookies(web, true);

        web.setWebViewClient(new WebViewClient() {
            @Override public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest req) {
                return handleNav(req.getUrl().toString());
            }
            @Override public boolean shouldOverrideUrlLoading(WebView v, String url) {
                return handleNav(url);
            }
            @Override public void onPageFinished(WebView v, String url) {
                if (done) return;
                retryBtn.setVisibility(View.GONE);
                if (!wodeClicked) {
                    setStatus("正在打开登录框…");
                    handler.removeCallbacks(clickWode);
                    handler.postDelayed(clickWode, 1200);
                }
            }
            @Override public void onReceivedError(WebView v, WebResourceRequest req, WebResourceError err) {
                if (done || !req.isForMainFrame()) return;
                CharSequence desc = err != null ? err.getDescription() : "网络错误";
                setStatus("加载失败：" + desc + "，点左上角「重试」");
                retryBtn.setVisibility(View.VISIBLE);
            }
            @Override public void onReceivedHttpError(WebView v, WebResourceRequest req, android.webkit.WebResourceResponse res) {
                if (done || !req.isForMainFrame()) return;
                if (res != null && res.getStatusCode() >= 500) {
                    setStatus("页面加载失败（HTTP " + res.getStatusCode() + "），点左上角「重试」");
                    retryBtn.setVisibility(View.VISIBLE);
                }
            }
        });
        web.setWebChromeClient(new WebChromeClient() {
            @Override public void onProgressChanged(WebView v, int p) {
                if (done) return;
                bar.setProgress(p);
                bar.setVisibility(p >= 100 ? View.GONE : View.VISIBLE);
            }
        });

        root.addView(web, new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));

        statusBar = new TextView(this);
        statusBar.setTextColor(Color.parseColor("#DDDDDD"));
        statusBar.setTextSize(11);
        statusBar.setBackgroundColor(Color.parseColor("#66000000"));
        statusBar.setGravity(Gravity.CENTER);
        statusBar.setPadding(dp(8), dp(6), dp(8), dp(6));
        FrameLayout.LayoutParams hintLp = new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        hintLp.gravity = Gravity.BOTTOM;
        root.addView(statusBar, hintLp);

        TextView closeBtn = new TextView(this);
        closeBtn.setText("✕");
        closeBtn.setTextColor(Color.WHITE);
        closeBtn.setTextSize(16);
        closeBtn.setGravity(Gravity.CENTER);
        closeBtn.setBackgroundColor(Color.parseColor("#88000000"));
        closeBtn.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { finish(); }
        });
        FrameLayout.LayoutParams closeLp = new FrameLayout.LayoutParams(dp(36), dp(36));
        closeLp.gravity = Gravity.TOP | Gravity.END;
        closeLp.topMargin = dp(8);
        closeLp.rightMargin = dp(8);
        root.addView(closeBtn, closeLp);

        retryBtn = new TextView(this);
        retryBtn.setText("重试");
        retryBtn.setTextColor(Color.WHITE);
        retryBtn.setTextSize(12);
        retryBtn.setGravity(Gravity.CENTER);
        retryBtn.setBackgroundColor(Color.parseColor("#CCFF6B1A"));
        retryBtn.setPadding(dp(10), dp(6), dp(10), dp(6));
        retryBtn.setVisibility(View.GONE);
        retryBtn.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) {
                retryBtn.setVisibility(View.GONE);
                wodeClicked = false;
                clickAttempts = 0;
                setStatus("正在重新加载…");
                web.loadUrl(HOME_URL);
            }
        });
        FrameLayout.LayoutParams retryLp = new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        retryLp.gravity = Gravity.TOP | Gravity.START;
        retryLp.topMargin = dp(8);
        retryLp.leftMargin = dp(8);
        root.addView(retryBtn, retryLp);

        bar = new ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal);
        bar.setMax(100);
        bar.setProgressTintList(android.content.res.ColorStateList.valueOf(
                Color.parseColor("#FF6B1A")));
        FrameLayout.LayoutParams barLp = new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, dp(3));
        barLp.gravity = Gravity.TOP;
        root.addView(bar, barLp);

        setContentView(root);
        setStatus("正在打开抖音首页…");
        web.loadUrl(HOME_URL);
        handler.postDelayed(poller, 2500);
    }

    private void setStatus(String text) {
        if (statusBar != null) statusBar.setText(text);
    }

    private boolean tryImport(String raw) {
        if (raw == null || raw.isEmpty()) return false;
        String sessionId = null;
        String sidTt = null;
        JSONArray cookies = new JSONArray();
        for (String part : raw.split(";")) {
            String item = part.trim();
            if (item.isEmpty()) continue;
            int eq = item.indexOf('=');
            if (eq <= 0) continue;
            String name = item.substring(0, eq).trim();
            String value = item.substring(eq + 1);
            if (name.isEmpty()) continue;
            try {
                JSONObject c = new JSONObject();
                c.put("name", name);
                c.put("value", value);
                c.put("domain", ".douyin.com");
                c.put("path", "/");
                c.put("secure", true);
                c.put("httpOnly", false);
                cookies.put(c);
            } catch (Exception ignored) {
            }
            if ("sessionid".equals(name) && !value.isEmpty()) sessionId = value;
            if ("sid_tt".equals(name) && !value.isEmpty()) sidTt = value;
        }
        if (sessionId == null || sidTt == null) return false;

        try {
            File dataDir = new File(getFilesDir(), "rootfs/root/sparkfire/data");
            dataDir.mkdirs();
            JSONObject payload = new JSONObject();
            payload.put("account_id", accountId);
            payload.put("saved_at", System.currentTimeMillis() / 1000L);
            payload.put("cookies", cookies);
            FileOutputStream out = new FileOutputStream(new File(dataDir, "pending-login.json"));
            out.write(payload.toString().getBytes(StandardCharsets.UTF_8));
            out.close();
        } catch (Exception e) {
            Toast.makeText(this, "保存登录态失败：" + e.getMessage(), Toast.LENGTH_LONG).show();
            return false;
        }
        done = true;
        sPendingSaved = true;
        Toast.makeText(this, "登录成功，登录态已读取", Toast.LENGTH_SHORT).show();
        finish();
        return true;
    }

    private boolean handleNav(String url) {
        if (url == null) return false;
        String u = url.toLowerCase();
        if (u.startsWith("http://") || u.startsWith("https://")) return false;
        return true;
    }

    @Override public void onBackPressed() {
        if (web != null && web.canGoBack()) {
            web.goBack();
            return;
        }
        super.onBackPressed();
    }

    @Override protected void onDestroy() {
        done = true;
        if (handler != null) handler.removeCallbacksAndMessages(null);
        if (web != null) {
            web.loadUrl("about:blank");
            web.destroy();
            web = null;
        }
        super.onDestroy();
    }

    private int dp(int v) {
        return (int) (v * getResources().getDisplayMetrics().density + 0.5f);
    }
}
