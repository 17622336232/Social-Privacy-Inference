package org.socialprivacy.profilelab;

import android.app.Activity;
import android.graphics.Color;
import android.net.Uri;
import android.os.Bundle;
import android.webkit.JavascriptInterface;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URI;
import java.net.UnknownHostException;
import java.net.SocketTimeoutException;
import java.nio.charset.StandardCharsets;
import java.util.Collections;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import org.json.JSONObject;

public final class MainActivity extends Activity {
    private static final String APP_HOST = "profile-lab.invalid";
    private static final String APP_URL = "https://" + APP_HOST + "/index.html";
    private static final int MAX_RESPONSE_BYTES = 24 * 1024 * 1024;
    private static final int JS_CHUNK_CHARS = 24000;
    private final ExecutorService io = Executors.newFixedThreadPool(3);
    private WebView webView;

    @Override
    public void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        webView = new WebView(this);
        webView.setBackgroundColor(Color.rgb(248, 245, 238));
        WebSettings settings = webView.getSettings();
        settings.setJavaScriptEnabled(true);
        settings.setDomStorageEnabled(true);
        settings.setAllowFileAccess(false);
        settings.setAllowContentAccess(false);
        settings.setAllowFileAccessFromFileURLs(false);
        settings.setAllowUniversalAccessFromFileURLs(false);
        settings.setJavaScriptCanOpenWindowsAutomatically(false);
        settings.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        settings.setBlockNetworkLoads(true);
        webView.setWebViewClient(new AssetsClient());
        webView.setWebChromeClient(new WebChromeClient());
        webView.addJavascriptInterface(new Requests(), "ProfileLabNative");
        setContentView(webView);
        if (savedInstanceState == null || webView.restoreState(savedInstanceState) == null) {
            webView.loadUrl(APP_URL);
        }
    }

    @Override
    protected void onSaveInstanceState(Bundle outState) {
        webView.saveState(outState);
        super.onSaveInstanceState(outState);
    }

    @Override
    public void onBackPressed() {
        webView.evaluateJavascript("window.profileLabBack && window.profileLabBack()", result -> {
            if (!"true".equals(result)) super.onBackPressed();
        });
    }

    @Override
    protected void onDestroy() {
        io.shutdownNow();
        if (webView != null) {
            webView.removeJavascriptInterface("ProfileLabNative");
            webView.destroy();
            webView = null;
        }
        super.onDestroy();
    }

    private static boolean bundled(Uri url) {
        return "https".equals(url.getScheme()) && APP_HOST.equals(url.getHost()) && url.getPort() == -1;
    }

    private final class AssetsClient extends WebViewClient {
        @Override
        public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
            return !bundled(request.getUrl());
        }

        @Override
        public WebResourceResponse shouldInterceptRequest(WebView view, WebResourceRequest request) {
            Uri url = request.getUrl();
            if (!bundled(url)) return placeholder(403, "Blocked");
            String path = url.getPath();
            if (path == null) return placeholder(404, "Missing");
            String mime;
            switch (path) {
                case "/index.html": mime = "text/html"; break;
                case "/styles.css": mime = "text/css"; break;
                case "/app.js": mime = "application/javascript"; break;
                case "/public.json":
                case "/replay.json": mime = "application/json"; break;
                default: return placeholder(404, "Missing");
            }
            try {
                InputStream data = getAssets().open("web" + path);
                return new WebResourceResponse(mime, "UTF-8", 200, "OK",
                    Collections.singletonMap("X-Content-Type-Options", "nosniff"), data);
            } catch (IOException exception) {
                return placeholder(404, "Missing");
            }
        }

        private WebResourceResponse placeholder(int status, String reason) {
            return new WebResourceResponse("text/plain", "UTF-8", status, reason, Collections.emptyMap(),
                new ByteArrayInputStream(new byte[0]));
        }
    }

    private final class Requests {
        @JavascriptInterface
        public void request(int id, String base, String path, String method, String body, String key) {
            io.execute(() -> doRequest(id, base, path, method, body, key));
        }

        private void doRequest(int id, String base, String path, String method, String body, String key) {
            HttpURLConnection connection = null;
            try {
                URI server = new URI(base);
                String scheme = server.getScheme();
                String root = server.getPath();
                if (!("http".equals(scheme) || "https".equals(scheme)) || server.getHost() == null ||
                    server.getUserInfo() != null || server.getRawQuery() != null || server.getFragment() != null ||
                    (root != null && !root.isEmpty() && !"/".equals(root))) {
                    throw new IllegalArgumentException();
                }
                URI relative = new URI(path);
                if (!path.startsWith("/api/") || relative.isAbsolute() || relative.getRawAuthority() != null ||
                    relative.getFragment() != null || !relative.normalize().getPath().startsWith("/api/") ||
                    !("GET".equals(method) || "POST".equals(method)) || body.length() > 16384 || key.length() > 1024 ||
                    key.indexOf('\r') >= 0 || key.indexOf('\n') >= 0) {
                    throw new IllegalArgumentException();
                }
                connection = (HttpURLConnection) server.resolve(relative).toURL().openConnection();
                connection.setConnectTimeout(10000);
                connection.setReadTimeout(18000);
                connection.setInstanceFollowRedirects(false);
                connection.setRequestMethod(method);
                connection.setRequestProperty("Accept", "application/json");
                if (!key.isEmpty()) connection.setRequestProperty("X-Lab-Key", key);
                if ("POST".equals(method)) {
                    byte[] request = body.getBytes(StandardCharsets.UTF_8);
                    connection.setDoOutput(true);
                    connection.setRequestProperty("Content-Type", "application/json; charset=UTF-8");
                    connection.setFixedLengthStreamingMode(request.length);
                    try (OutputStream output = connection.getOutputStream()) {
                        output.write(request);
                    }
                }
                int status = connection.getResponseCode();
                try (InputStream input = status >= 400 ? connection.getErrorStream() : connection.getInputStream()) {
                    deliver(id, status, input == null ? "" : read(input));
                }
            } catch (UnknownHostException exception) {
                deliver(id, 0, "找不到后端地址。请检查域名或局域网地址。");
            } catch (SocketTimeoutException exception) {
                deliver(id, 0, "后端没有及时响应。请检查后端是否运行及设备能否访问。");
            } catch (Exception exception) {
                deliver(id, 0, "无法连接实验后端。请核对地址、HTTPS 证书和设备网络。");
            } finally {
                if (connection != null) connection.disconnect();
            }
        }
    }

    private String read(InputStream input) throws IOException {
        ByteArrayOutputStream output = new ByteArrayOutputStream();
        byte[] buffer = new byte[8192];
        int read;
        while ((read = input.read(buffer)) != -1) {
            if (output.size() + read > MAX_RESPONSE_BYTES) throw new IOException("Response exceeds size limit");
            output.write(buffer, 0, read);
        }
        return new String(output.toByteArray(), StandardCharsets.UTF_8);
    }

    private void deliver(int id, int status, String payload) {
        runOnUiThread(() -> {
            if (webView == null) return;
            int offset = 0;
            // Keep individual WebView messages small enough for the renderer IPC.
            while (payload.length() - offset > JS_CHUNK_CHARS) {
                int end = offset + JS_CHUNK_CHARS;
                if (Character.isHighSurrogate(payload.charAt(end - 1))) end--;
                webView.evaluateJavascript("window.profileLabChunk(" + id + "," + quote(payload.substring(offset, end)) + ")", null);
                offset = end;
            }
            webView.evaluateJavascript("window.profileLabReceive(" + id + "," + status + "," + quote(payload.substring(offset)) + ")", null);
        });
    }

    private static String quote(String text) {
        return JSONObject.quote(text).replace("\u2028", "\\u2028").replace("\u2029", "\\u2029");
    }
}
