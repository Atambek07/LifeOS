package app.lifeos;

import android.app.Activity;
import android.content.Intent;
import android.content.SharedPreferences;
import android.graphics.Color;
import android.net.Uri;
import android.os.Bundle;
import android.text.InputType;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.inputmethod.EditorInfo;
import android.webkit.CookieManager;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.TextView;

/**
 * LifeOS for Android: a full-screen WebView over the user's own LifeOS server.
 * The server address is asked once and kept; the "Change server" launcher shortcut
 * (long-press the icon) or a failed first load brings the address screen back.
 */
public class MainActivity extends Activity {
    private static final String PREFS = "lifeos";
    private static final String KEY_SERVER = "server";
    private static final String ACTION_CHANGE_SERVER = "app.lifeos.CHANGE_SERVER";
    private static final int FILE_REQUEST = 1;

    private static final int INK = Color.parseColor("#0b0c11");
    private static final int SURFACE = Color.parseColor("#1a1d27");
    private static final int TEXT = Color.parseColor("#eceef5");
    private static final int MUTED = Color.parseColor("#a1a7ba");
    private static final int DANGER = Color.parseColor("#f2878b");
    private static final int BRAND = Color.parseColor("#5650e6");

    private WebView web;
    private ValueCallback<Uri[]> pendingFiles;
    private boolean pageLoaded;

    /** "my-laptop.ts.net" → "https://my-laptop.ts.net"; null when the input is not an address. */
    static String normalizeServer(String raw) {
        if (raw == null) return null;
        String s = raw.trim();
        if (s.isEmpty() || s.contains(" ")) return null;
        if (!s.startsWith("http://") && !s.startsWith("https://")) s = "https://" + s;
        while (s.endsWith("/")) s = s.substring(0, s.length() - 1);
        Uri uri = Uri.parse(s);
        if (uri.getHost() == null || uri.getHost().isEmpty()) return null;
        return s;
    }

    private SharedPreferences prefs() {
        return getSharedPreferences(PREFS, MODE_PRIVATE);
    }

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        route(getIntent(), savedInstanceState);
    }

    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        route(intent, null);
    }

    private void route(Intent intent, Bundle state) {
        String server = prefs().getString(KEY_SERVER, null);
        boolean change = intent != null && ACTION_CHANGE_SERVER.equals(intent.getAction());
        if (server == null || change) showSetup(server, null);
        else showWeb(server, state);
    }

    private void showSetup(String current, String error) {
        web = null;
        int pad = dp(24);
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setGravity(Gravity.CENTER_VERTICAL);
        box.setPadding(pad, pad, pad, pad);
        box.setBackgroundColor(INK);

        TextView title = new TextView(this);
        title.setText("LifeOS");
        title.setTextColor(TEXT);
        title.setTextSize(28);
        box.addView(title);

        TextView hint = new TextView(this);
        hint.setText("Адрес вашего сервера LifeOS, например my-laptop.tail1234.ts.net");
        hint.setTextColor(MUTED);
        hint.setTextSize(15);
        hint.setPadding(0, dp(8), 0, dp(16));
        box.addView(hint);

        EditText input = new EditText(this);
        input.setSingleLine(true);
        input.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI);
        input.setImeOptions(EditorInfo.IME_ACTION_GO);
        input.setTextColor(TEXT);
        input.setHintTextColor(MUTED);
        input.setHint("https://…");
        input.setBackgroundColor(SURFACE);
        input.setPadding(dp(12), dp(12), dp(12), dp(12));
        if (current != null) input.setText(current);
        box.addView(input, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        TextView errorView = new TextView(this);
        errorView.setTextColor(DANGER);
        errorView.setTextSize(14);
        errorView.setPadding(0, dp(8), 0, 0);
        errorView.setText(error == null ? "" : error);
        box.addView(errorView);

        Button connect = new Button(this);
        connect.setText("Подключить");
        connect.setAllCaps(false);
        connect.setTextColor(Color.WHITE);
        connect.setBackgroundColor(BRAND);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, dp(48));
        lp.topMargin = dp(16);
        box.addView(connect, lp);

        View.OnClickListener submit = v -> {
            String server = normalizeServer(input.getText().toString());
            if (server == null) {
                errorView.setText("Это не похоже на адрес");
                return;
            }
            prefs().edit().putString(KEY_SERVER, server).apply();
            showWeb(server, null);
        };
        connect.setOnClickListener(submit);
        input.setOnEditorActionListener((v, actionId, event) -> {
            submit.onClick(v);
            return true;
        });
        setContentView(box);
    }

    private void showWeb(String server, Bundle state) {
        pageLoaded = false;
        web = new WebView(this);
        web.setBackgroundColor(INK);
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setDatabaseEnabled(true);
        s.setMediaPlaybackRequiresUserGesture(true);
        CookieManager.getInstance().setAcceptCookie(true);
        CookieManager.getInstance().setAcceptThirdPartyCookies(web, false);

        final String host = Uri.parse(server).getHost();
        web.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                Uri uri = request.getUrl();
                if (host != null && host.equals(uri.getHost())) return false;
                // Links to other sites open in the browser, not inside the app.
                try {
                    startActivity(new Intent(Intent.ACTION_VIEW, uri));
                } catch (Exception ignored) {
                    // No app can open it: stay where we are.
                }
                return true;
            }

            @Override
            public void onPageFinished(WebView view, String url) {
                pageLoaded = true;
                CookieManager.getInstance().flush();
            }

            @Override
            public void onReceivedError(WebView view, WebResourceRequest request, WebResourceError error) {
                // Only a failed first page load means the address is wrong or the server is off.
                if (request.isForMainFrame() && !pageLoaded) {
                    showSetup(server, "Не удалось открыть сервер: " + error.getDescription()
                            + ". Проверьте адрес и что сервер включён.");
                }
            }
        });
        web.setWebChromeClient(new WebChromeClient() {
            @Override
            public boolean onShowFileChooser(WebView view, ValueCallback<Uri[]> callback, FileChooserParams params) {
                if (pendingFiles != null) pendingFiles.onReceiveValue(null);
                pendingFiles = callback;
                try {
                    startActivityForResult(params.createIntent(), FILE_REQUEST);
                } catch (Exception e) {
                    pendingFiles = null;
                    return false;
                }
                return true;
            }
        });
        // Android 15 draws apps under the status and navigation bars; keep the page between them.
        FrameLayout root = new FrameLayout(this);
        root.setBackgroundColor(INK);
        root.addView(web);
        root.setOnApplyWindowInsetsListener((v, insets) -> {
            v.setPadding(insets.getSystemWindowInsetLeft(), insets.getSystemWindowInsetTop(),
                    insets.getSystemWindowInsetRight(), insets.getSystemWindowInsetBottom());
            return insets.consumeSystemWindowInsets();
        });
        setContentView(root);
        if (state == null || web.restoreState(state) == null) web.loadUrl(server + "/");
    }

    @Override
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
        if (requestCode == FILE_REQUEST && pendingFiles != null) {
            pendingFiles.onReceiveValue(WebChromeClient.FileChooserParams.parseResult(resultCode, data));
            pendingFiles = null;
        }
    }

    @Override
    protected void onSaveInstanceState(Bundle outState) {
        super.onSaveInstanceState(outState);
        if (web != null) web.saveState(outState);
    }

    @Override
    @SuppressWarnings("deprecation")
    public void onBackPressed() {
        if (web != null && web.canGoBack()) web.goBack();
        else super.onBackPressed();
    }

    private int dp(int value) {
        return Math.round(value * getResources().getDisplayMetrics().density);
    }
}
