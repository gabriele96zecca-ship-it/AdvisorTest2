package it.gabriele.giornata;

import android.app.Activity;
import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.graphics.Bitmap;
import android.graphics.Color;
import android.net.Uri;
import android.os.Bundle;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.TextView;

/** Mostra a schermo intero la pagina che GitHub ricalcola ogni 6 ore. */
public class MainActivity extends Activity {
    private WebView web;
    private LinearLayout avviso;
    private TextView testo;
    private String pagina;
    private boolean errore;

    @Override
    protected void onCreate(Bundle stato) {
        super.onCreate(stato);
        pagina = getString(R.string.pagina);
        FrameLayout base = new FrameLayout(this);

        web = new WebView(this);
        web.setBackgroundColor(getColor(R.color.campo));
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);        // serve alla pagina per cambiare campionato
        s.setDomStorageEnabled(true);        // ricorda l'ultimo campionato scelto
        s.setAllowFileAccess(false);
        s.setAllowContentAccess(false);
        web.setWebViewClient(new Cliente());
        base.addView(web, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));

        int spazio = Math.round(24 * getResources().getDisplayMetrics().density);
        avviso = new LinearLayout(this);
        avviso.setOrientation(LinearLayout.VERTICAL);
        avviso.setGravity(Gravity.CENTER);
        avviso.setPadding(spazio, spazio, spazio, spazio);
        avviso.setBackgroundColor(getColor(R.color.campo));
        testo = new TextView(this);
        testo.setTextSize(18);
        testo.setTextColor(Color.WHITE);
        testo.setGravity(Gravity.CENTER);
        testo.setPadding(0, 0, 0, spazio);
        avviso.addView(testo);
        Button riprova = new Button(this);
        riprova.setText(R.string.riprova);
        riprova.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                web.loadUrl(pagina);
            }
        });
        avviso.addView(riprova, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        avviso.setVisibility(View.GONE);
        base.addView(avviso, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));

        setContentView(base);
        web.loadUrl(pagina);
    }

    /** onPause/onResume avvisano la pagina, che al ritorno controlla se ci sono dati nuovi. */
    @Override
    protected void onPause() {
        web.onPause();
        super.onPause();
    }

    @Override
    protected void onResume() {
        super.onResume();
        web.onResume();
    }

    @Override
    protected void onDestroy() {
        ((ViewGroup) web.getParent()).removeView(web);
        web.destroy();
        super.onDestroy();
    }

    @Override
    public void onBackPressed() {
        if (web.canGoBack() && !errore) {
            web.goBack();
        } else {
            super.onBackPressed();
        }
    }

    private void mostraErrore(int messaggio) {
        errore = true;
        testo.setText(messaggio);
        avviso.setVisibility(View.VISIBLE);
    }

    private class Cliente extends WebViewClient {
        @Override
        public void onPageStarted(WebView v, String url, Bitmap icona) {
            errore = false;
        }

        @Override
        public void onPageFinished(WebView v, String url) {
            if (!errore) {
                avviso.setVisibility(View.GONE);
            }
        }

        @Override
        public void onReceivedError(WebView v, WebResourceRequest r, WebResourceError e) {
            if (r.isForMainFrame()) {
                mostraErrore(R.string.senza_rete);
            }
        }

        @Override
        public void onReceivedHttpError(WebView v, WebResourceRequest r, WebResourceResponse e) {
            if (r.isForMainFrame()) {
                mostraErrore(e.getStatusCode() == 404 ? R.string.non_online : R.string.senza_rete);
            }
        }

        /** Dentro l'app resta solo la pagina dei pronostici; ogni altro indirizzo va al browser. */
        @Override
        public boolean shouldOverrideUrlLoading(WebView v, String url) {
            if (url.startsWith(pagina)) {
                return false;
            }
            Uri u = Uri.parse(url);
            if ("https".equals(u.getScheme())) {
                try {
                    startActivity(new Intent(Intent.ACTION_VIEW, u));
                } catch (ActivityNotFoundException e) {
                    // nessun browser installato: non si apre nulla
                }
            }
            return true;
        }
    }
}
