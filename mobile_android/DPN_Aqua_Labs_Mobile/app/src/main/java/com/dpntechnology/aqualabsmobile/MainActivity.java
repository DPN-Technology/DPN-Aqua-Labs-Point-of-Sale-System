package com.dpntechnology.aqualabsmobile;

import android.Manifest;
import android.app.*;
import android.os.Bundle;
import android.content.*;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.net.Uri;
import android.os.BatteryManager;
import android.view.*;
import android.webkit.*;
import android.widget.*;
import android.util.Log;

public class MainActivity extends Activity {
    private static final int REQ_CAMERA = 41, REQ_SCAN = 42, REQ_NOTIFY = 43;
    private static final String NOTIFY_CHANNEL = "dpn_aqua_ops";
    private static final String TAG = "DPNAquaMobile";
    private WebView web;
    private boolean hasLoadedMobileApp = false;
    private SharedPreferences prefs;
    private final int PURPLE = Color.rgb(139, 92, 246), BG = Color.rgb(7, 5, 13);

    @Override public void onCreate(Bundle b) {
        super.onCreate(b);
        getWindow().setStatusBarColor(BG);
        getWindow().setNavigationBarColor(BG);
        prefs = getSharedPreferences("dpn_mobile", MODE_PRIVATE);
        setupNotifications();
        showWeb();
    }

    private void setupNotifications() {
        NotificationManager nm=(NotificationManager)getSystemService(NOTIFICATION_SERVICE);
        if (android.os.Build.VERSION.SDK_INT >= 26) {
            NotificationChannel ch=new NotificationChannel(NOTIFY_CHANNEL,"Aqua Labs Store Operations",NotificationManager.IMPORTANCE_HIGH);
            ch.setDescription("Store alerts, AquaNode warnings and manager approvals");ch.enableVibration(true);nm.createNotificationChannel(ch);
        }
        if (android.os.Build.VERSION.SDK_INT >= 33 && checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS)!=PackageManager.PERMISSION_GRANTED)
            requestPermissions(new String[]{Manifest.permission.POST_NOTIFICATIONS},REQ_NOTIFY);
    }

    private void postStoreNotification(String title,String body,String tag) {
        try {
            NotificationManager nm=(NotificationManager)getSystemService(NOTIFICATION_SERVICE);
            Intent open=new Intent(this,MainActivity.class);open.setFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP|Intent.FLAG_ACTIVITY_CLEAR_TOP);
            PendingIntent pi=PendingIntent.getActivity(this,0,open,PendingIntent.FLAG_UPDATE_CURRENT|(android.os.Build.VERSION.SDK_INT>=23?PendingIntent.FLAG_IMMUTABLE:0));
            Notification.Builder b=android.os.Build.VERSION.SDK_INT>=26?new Notification.Builder(this,NOTIFY_CHANNEL):new Notification.Builder(this);
            b.setSmallIcon(R.drawable.ic_stat_dpn).setContentTitle(title==null?"DPN Aqua Labs":title).setContentText(body==null?"":body)
             .setStyle(new Notification.BigTextStyle().bigText(body==null?"":body)).setAutoCancel(true).setContentIntent(pi).setPriority(Notification.PRIORITY_HIGH);
            nm.notify(tag==null?1:Math.abs(tag.hashCode()),b.build());
        } catch(Exception ex) { Log.w(TAG, "Unable to post store notification", ex); }
    }

    private void showWeb() {
        WebView.setWebContentsDebuggingEnabled(false);
        web = new WebView(this);
        setContentView(web, new ViewGroup.LayoutParams(-1, -1));
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setMediaPlaybackRequiresUserGesture(false);
        s.setAllowFileAccess(false);
        s.setAllowContentAccess(false);
        s.setMixedContentMode(WebSettings.MIXED_CONTENT_ALWAYS_ALLOW);
        s.setTextZoom(100);
        s.setBuiltInZoomControls(false);
        s.setDisplayZoomControls(false);
        s.setLoadWithOverviewMode(true);
        s.setUseWideViewPort(true);
        s.setCacheMode(WebSettings.LOAD_DEFAULT);
        web.setBackgroundColor(BG);
        web.setOverScrollMode(View.OVER_SCROLL_NEVER);
        web.setVerticalScrollBarEnabled(false);
        web.addJavascriptInterface(new ScannerBridge(), "DPNScanner");
        web.setWebViewClient(new WebViewClient() {
            @Override public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r) { return false; }
            @Override public void onPageFinished(WebView v, String url) { if(url!=null && url.contains("/mobile/")) hasLoadedMobileApp=true; }
            @Override public void onReceivedError(WebView v, WebResourceRequest r, WebResourceError e) {
                if (r.isForMainFrame() && !hasLoadedMobileApp) showConnectionError(); else Log.w(TAG, "Transient WebView request error: "+e);
            }
        });
        web.setWebChromeClient(new WebChromeClient() {
            @Override public void onPermissionRequest(PermissionRequest r) {
                runOnUiThread(() -> {
                    if (android.os.Build.VERSION.SDK_INT >= 23 && checkSelfPermission(Manifest.permission.CAMERA) != PackageManager.PERMISSION_GRANTED) {
                        requestPermissions(new String[]{Manifest.permission.CAMERA}, REQ_CAMERA);
                        r.deny();
                    } else r.grant(r.getResources());
                });
            }
        });
        String url = prefs.getString("hub_url", "");
        if (url.isEmpty()) configureHub(); else web.loadUrl(normalize(url));
    }

    private String normalize(String x) {
        x = x == null ? "" : x.trim();
        if (x.isEmpty()) return "";
        if (!x.startsWith("http://") && !x.startsWith("https://")) x = "http://" + x;
        if (!x.endsWith("/")) x += "/";
        if (!x.contains(":47823")) {
            try {
                Uri u = Uri.parse(x);
                if (u.getPort() == -1) x = u.buildUpon().encodedAuthority(u.getHost() + ":47823").build().toString();
            } catch (Exception ex) { Log.w(TAG, "Invalid Hub URL", ex); }
        }
        if (!x.endsWith("mobile/")) x += (x.endsWith("/") ? "" : "/") + "mobile/";
        return x.replace("//mobile/", "/mobile/");
    }

    private TextView title(String text, int sp) {
        TextView t = new TextView(this);
        t.setText(text);
        t.setTextColor(Color.WHITE);
        t.setTextSize(sp);
        t.setGravity(Gravity.CENTER);
        t.setPadding(dp(8), dp(5), dp(8), dp(5));
        return t;
    }

    private void configureHub() {
        runOnUiThread(() -> {
            LinearLayout box = new LinearLayout(this);
            box.setOrientation(LinearLayout.VERTICAL);
            box.setPadding(dp(22), dp(18), dp(22), dp(8));
            ImageView logo = new ImageView(this);
            logo.setImageResource(R.drawable.dpn_aqua_labs_logo);
            logo.setAdjustViewBounds(true);
            logo.setScaleType(ImageView.ScaleType.CENTER_CROP);
            logo.setBackgroundColor(BG);
            box.addView(logo, new LinearLayout.LayoutParams(-1, dp(156)));
            box.addView(title("DPN Aqua Labs Store Hub", 22));
            TextView p = title("Enter the LAN address of the PC running Store Hub.\nDefault port: 47823", 13);
            p.setTextColor(Color.rgb(188, 176, 207));
            box.addView(p);
            EditText e = new EditText(this);
            e.setHint("192.168.1.20 or http://192.168.1.20:47823");
            e.setText(prefs.getString("hub_url", ""));
            e.setSingleLine(true);
            e.setTextColor(Color.WHITE);
            e.setHintTextColor(Color.rgb(130, 120, 145));
            box.addView(e, new LinearLayout.LayoutParams(-1, dp(58)));
            AlertDialog d = new AlertDialog.Builder(this).setView(box).setPositiveButton("CONNECT", null).setNegativeButton("CANCEL", null).create();
            d.setOnShowListener(x -> {
                d.getButton(AlertDialog.BUTTON_POSITIVE).setTextColor(PURPLE);
                d.getButton(AlertDialog.BUTTON_NEGATIVE).setTextColor(Color.LTGRAY);
                d.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener(v -> {
                    String u = normalize(e.getText().toString());
                    if (u.isEmpty()) { e.setError("Enter the Store Hub address"); return; }
                    prefs.edit().putString("hub_url", u).apply();
                    d.dismiss();
                    web.loadUrl(u);
                });
            });
            d.show();
        });
    }

    private void showConnectionError() {
        String html = "<html><meta name='viewport' content='width=device-width,initial-scale=1'>" +
                "<body style='margin:0;background:#07050d;color:#fff;font-family:sans-serif;display:grid;min-height:100vh;place-items:center;padding:24px;box-sizing:border-box'>" +
                "<div style='max-width:420px;text-align:center'>" +
                "<img src='file:///android_res/drawable/dpn_aqua_labs_logo.png' style='width:128px;max-width:45vw'>" +
                "<h2>DPN Aqua Labs Mobile</h2><p style='color:#aaa1bd;line-height:1.5'>Store Hub is unavailable. Check Wi-Fi, the Hub PC, and TCP 47823.</p>" +
                "<button onclick='DPNScanner.configureHub()' style='width:100%;min-height:52px;background:#8b5cf6;border:0;border-radius:14px;color:#fff;font-weight:bold'>CHANGE HUB CONNECTION</button>" +
                "<button onclick='location.reload()' style='width:100%;min-height:52px;margin-top:10px;background:#171123;border:1px solid #4a3568;border-radius:14px;color:#fff;font-weight:bold'>RETRY</button>" +
                "</div></body></html>";
        web.loadDataWithBaseURL("file:///android_res/", html, "text/html", "UTF-8", null);
    }

    private int dp(int v) { return (int)(v * getResources().getDisplayMetrics().density + .5f); }

    public class ScannerBridge {
        @JavascriptInterface public void scan() {
            runOnUiThread(() -> {
                if (android.os.Build.VERSION.SDK_INT >= 23 && checkSelfPermission(Manifest.permission.CAMERA) != PackageManager.PERMISSION_GRANTED)
                    requestPermissions(new String[]{Manifest.permission.CAMERA}, REQ_CAMERA);
                else startActivityForResult(new Intent(MainActivity.this, ScannerActivity.class), REQ_SCAN);
            });
        }
        @JavascriptInterface public void configureHub() { MainActivity.this.configureHub(); }
        @JavascriptInterface public void notify(String title,String body,String tag) { runOnUiThread(() -> postStoreNotification(title,body,tag)); }
        @JavascriptInterface public int batteryPercent() {
            try { BatteryManager bm=(BatteryManager)getSystemService(BATTERY_SERVICE); return bm.getIntProperty(BatteryManager.BATTERY_PROPERTY_CAPACITY); }
            catch(Exception ex) { return -1; }
        }
        @JavascriptInterface public void reloadApp() { runOnUiThread(() -> { if(web!=null) web.reload(); }); }
        @JavascriptInterface public void clearAppCache() { runOnUiThread(() -> { if(web!=null){ web.clearCache(true); web.reload(); } }); }
    }

    @Override public void onRequestPermissionsResult(int r, String[] p, int[] g) {
        super.onRequestPermissionsResult(r, p, g);
        if (r == REQ_CAMERA && g.length > 0 && g[0] == PackageManager.PERMISSION_GRANTED)
            startActivityForResult(new Intent(this, ScannerActivity.class), REQ_SCAN);
    }

    @Override protected void onActivityResult(int req, int res, Intent data) {
        super.onActivityResult(req, res, data);
        if (req == REQ_SCAN && res == RESULT_OK && data != null) {
            String code = data.getStringExtra("code");
            if (code != null) {
                String safe = code.replace("\\", "\\\\").replace("'", "\\'").replace("\n", "\\n").replace("\r", "");
                web.evaluateJavascript("window.onNativeScan('" + safe + "')", null);
            }
        }
    }

    @Override protected void onPause() {
        if (web != null) { web.onPause(); web.pauseTimers(); }
        super.onPause();
    }

    @Override protected void onResume() {
        super.onResume();
        if (web != null) { web.onResume(); web.resumeTimers(); }
    }

    @Override protected void onDestroy() {
        if (web != null) {
            web.stopLoading();
            web.loadUrl("about:blank");
            web.removeJavascriptInterface("DPNScanner");
            web.clearHistory();
            web.destroy();
            web = null;
        }
        super.onDestroy();
    }

    @Override public void onBackPressed() {
        if (web != null && web.canGoBack()) web.goBack(); else super.onBackPressed();
    }
}
