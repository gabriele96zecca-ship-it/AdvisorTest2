package it.gabriele.giornata;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.ActivityNotFoundException;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.ContentValues;
import android.content.DialogInterface;
import android.content.Intent;
import android.content.SharedPreferences;
import android.graphics.Bitmap;
import android.graphics.Color;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.SystemClock;
import android.security.keystore.KeyGenParameterSpec;
import android.security.keystore.KeyProperties;
import android.text.InputType;
import android.util.Base64;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.webkit.JavascriptInterface;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.TextView;
import android.widget.Toast;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.security.GeneralSecurityException;
import java.security.KeyStore;
import java.util.concurrent.ConcurrentHashMap;

import javax.crypto.Cipher;
import javax.crypto.KeyGenerator;
import javax.crypto.SecretKey;
import javax.crypto.spec.GCMParameterSpec;

/** Mostra a schermo intero la pagina che GitHub ricalcola ogni 6 ore. */
public class MainActivity extends Activity {
    private WebView web;
    private LinearLayout avviso;
    private TextView testo;
    private String pagina;
    private boolean errore;
    private Cassaforte cassaforte;
    private AlertDialog finestra;
    private boolean pronta;                      // la pagina ha finito di caricarsi
    private volatile boolean appenaSalvata;      // chiave nuova, non ancora provata dal servizio
    private long rimandata = -60000;

    @Override
    protected void onCreate(Bundle stato) {
        super.onCreate(stato);
        pagina = getString(R.string.pagina);
        cassaforte = new Cassaforte();
        FrameLayout base = new FrameLayout(this);

        web = new WebView(this);
        web.setBackgroundColor(getColor(R.color.campo));
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);        // serve alla pagina per cambiare campionato
        s.setDomStorageEnabled(true);        // ricorda l'ultimo campionato scelto
        s.setAllowFileAccess(false);
        s.setAllowContentAccess(false);
        web.setWebViewClient(new Cliente());
        web.addJavascriptInterface(new Ponte(), "Ponte");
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
        web.clearCache(true);                // GitHub fa riusare la pagina vecchia per 10 minuti: qui sempre l'ultima
        web.loadUrl(pagina);
        if (!cassaforte.piena()) {
            base.post(new Runnable() {
                @Override
                public void run() {
                    chiediChiave(R.string.chiave_testo);
                }
            });
        }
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
        if (finestra != null) {
            finestra.dismiss();
        }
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

    /**
     * Chiave personale delle quote, cifrata con una chiave AES custodita dal telefono
     * (Android Keystore) che non si puo' estrarre ne' copiare su un altro dispositivo.
     */
    private class Cassaforte {
        private static final String ALIAS = "quote";
        private final SharedPreferences memoria = getSharedPreferences("quote", MODE_PRIVATE);

        boolean piena() {
            return memoria.contains("dati");
        }

        void svuota() {
            memoria.edit().clear().apply();
        }

        boolean salva(String chiave) {
            try {
                Cipher c = Cipher.getInstance("AES/GCM/NoPadding");
                c.init(Cipher.ENCRYPT_MODE, segreto());
                byte[] dati = c.doFinal(chiave.getBytes("UTF-8"));
                return memoria.edit().putString("iv", Base64.encodeToString(c.getIV(), Base64.NO_WRAP))
                        .putString("dati", Base64.encodeToString(dati, Base64.NO_WRAP)).commit();
            } catch (GeneralSecurityException e) {
                return false;
            } catch (IOException e) {
                return false;
            } catch (RuntimeException e) {      // alcuni telefoni segnalano cosi' i guasti del Keystore
                return false;
            }
        }

        /** Null se manca o se il telefono non riesce piu' a decifrarla: va inserita di nuovo. */
        String leggi() {
            String iv = memoria.getString("iv", null), dati = memoria.getString("dati", null);
            if (iv == null || dati == null) {
                return null;
            }
            try {
                Cipher c = Cipher.getInstance("AES/GCM/NoPadding");
                c.init(Cipher.DECRYPT_MODE, segreto(), new GCMParameterSpec(128, Base64.decode(iv, Base64.NO_WRAP)));
                return new String(c.doFinal(Base64.decode(dati, Base64.NO_WRAP)), "UTF-8");
            } catch (GeneralSecurityException e) {
                return null;
            } catch (IOException e) {
                return null;
            } catch (RuntimeException e) {
                return null;
            }
        }

        private SecretKey segreto() throws GeneralSecurityException, IOException {
            KeyStore ks = KeyStore.getInstance("AndroidKeyStore");
            ks.load(null);
            if (!ks.containsAlias(ALIAS)) {
                KeyGenerator g = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore");
                g.init(new KeyGenParameterSpec.Builder(ALIAS, KeyProperties.PURPOSE_ENCRYPT | KeyProperties.PURPOSE_DECRYPT)
                        .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                        .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE).build());
                g.generateKey();
            }
            return (SecretKey) ks.getKey(ALIAS, null);
        }
    }

    private static final String FORMA_CHIAVE = "[!-~]{10,300}";
    private static final String ISCRIZIONE = "https://odss-api.com/en/signup";

    /** La pagina riceve la chiave nuova (senza vederla) e apre il pannello, dove si legge com'e' andata. */
    private static final String CHIAVE_SALVATA = "(function(){if(!window.__chiave)return;__chiave(true);"
            + "var d=document.getElementById('pannello');if(d&&!d.open)document.getElementById('quote').click()})()";

    /** Si apre da sola all'avvio finche' la chiave manca, anche se la pagina non si e' ancora caricata. */
    private void chiediChiave(int messaggio) {
        if (isFinishing() || (finestra != null && finestra.isShowing())) {
            return;
        }
        int m = Math.round(20 * getResources().getDisplayMetrics().density);
        final EditText campo = new EditText(this);
        campo.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_PASSWORD);
        campo.setHint("odss_live_...");
        Button crea = new Button(this, null, android.R.attr.borderlessButtonStyle);
        crea.setText(R.string.chiave_crea);
        crea.setAllCaps(false);
        crea.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                apri(Uri.parse(ISCRIZIONE));
            }
        });
        LinearLayout cornice = new LinearLayout(this);
        cornice.setOrientation(LinearLayout.VERTICAL);
        cornice.setPadding(m, m / 2, m, 0);
        cornice.addView(campo);
        cornice.addView(crea);
        finestra = new AlertDialog.Builder(this).setTitle(R.string.chiave_titolo).setMessage(messaggio).setView(cornice)
                .setNegativeButton(R.string.non_ora, new DialogInterface.OnClickListener() {
                    @Override
                    public void onClick(DialogInterface d, int quale) {
                        rimandata = SystemClock.elapsedRealtime();
                    }
                })
                .setNeutralButton(R.string.incolla, null).setPositiveButton(R.string.salva, null).create();
        finestra.setCanceledOnTouchOutside(false);      // un tocco fuori non deve farla sparire
        finestra.show();
        // Collegati dopo show(): cosi' la finestra resta aperta se la chiave non va bene.
        finestra.getButton(DialogInterface.BUTTON_NEUTRAL).setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                ClipboardManager appunti = (ClipboardManager) getSystemService(CLIPBOARD_SERVICE);
                ClipData c = appunti == null ? null : appunti.getPrimaryClip();
                CharSequence t = c == null || c.getItemCount() == 0 ? null : c.getItemAt(0).coerceToText(MainActivity.this);
                String chiave = pulita(t);
                if (chiave.isEmpty()) {
                    campo.setError(getString(R.string.appunti_vuoti));
                } else {
                    campo.setError(null);
                    campo.setText(chiave);
                    campo.setSelection(campo.length());
                }
            }
        });
        finestra.getButton(DialogInterface.BUTTON_POSITIVE).setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                String chiave = pulita(campo.getText());
                if (!chiave.matches(FORMA_CHIAVE)) {
                    campo.setError(getString(R.string.chiave_errata));
                    return;
                }
                if (!cassaforte.salva(chiave)) {
                    campo.setError(getString(R.string.chiave_no));
                    return;
                }
                campo.setText("");
                finestra.dismiss();
                appenaSalvata = true;
                if (pronta) {
                    web.evaluateJavascript(CHIAVE_SALVATA, null);
                }
            }
        });
    }

    /** Toglie spazi, a capo e caratteri invisibili che si copiano insieme alla chiave. */
    private static String pulita(CharSequence t) {
        return t == null ? "" : t.toString().replaceAll("[^!-~]", "");
    }

    private void apri(Uri u) {
        try {
            startActivity(new Intent(Intent.ACTION_VIEW, u));
        } catch (ActivityNotFoundException e) {
            // nessun browser installato: non si apre nulla
        }
    }

    // ---------------------------------------------------------------- schedina in PDF
    private static final int SCEGLI_CARTELLA = 1;
    private static final String PDF = "application/pdf";

    /** Da Android 10 un'app puo' scrivere nei Download senza permessi. Null se non riesce. */
    private Uri neiDownload(String nome, byte[] dati) {
        Uri u = null;
        try {
            ContentValues v = new ContentValues();
            v.put("_display_name", nome);
            v.put("mime_type", PDF);
            v.put("relative_path", "Download");
            v.put("is_pending", 1);                 // invisibile alle altre app finche' non e' completo
            u = getContentResolver().insert(Uri.parse("content://media/external_primary/downloads"), v);
            if (u == null) {
                return null;
            }
            scrivi(u, dati);
            v = new ContentValues();
            v.put("is_pending", 0);
            getContentResolver().update(u, v, null, null);
            return u;
        } catch (IOException e) {
            scarta(u);
        } catch (RuntimeException e) {              // permessi o memoria condivisa non disponibili
            scarta(u);
        }
        return null;
    }

    private void scarta(Uri u) {
        try {
            if (u != null) {
                getContentResolver().delete(u, null, null);
            }
        } catch (RuntimeException e) {
            // resta un file vuoto e nascosto, che Android elimina da solo
        }
    }

    private void scrivi(Uri u, byte[] dati) throws IOException {
        OutputStream out = getContentResolver().openOutputStream(u);
        if (out == null) {
            throw new IOException("file non disponibile");
        }
        try {
            out.write(dati);
        } finally {
            out.close();
        }
    }

    /** Android piu' vecchi: la cartella si sceglie a mano. Il PDF aspetta nella memoria dell'app, che puo' essere chiusa nel frattempo. */
    private void scegliCartella(String nome, byte[] dati) {
        try {
            FileOutputStream out = new FileOutputStream(inAttesa());
            try {
                out.write(dati);
            } finally {
                out.close();
            }
            startActivityForResult(new Intent(Intent.ACTION_CREATE_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE)
                    .setType(PDF).putExtra(Intent.EXTRA_TITLE, nome), SCEGLI_CARTELLA);
        } catch (IOException e) {
            avvisa(R.string.pdf_no);
        } catch (ActivityNotFoundException e) {
            avvisa(R.string.pdf_no);
        }
    }

    private File inAttesa() {
        return new File(getCacheDir(), "schedina.pdf");
    }

    @Override
    protected void onActivityResult(int richiesta, int esito, Intent risposta) {
        super.onActivityResult(richiesta, esito, risposta);
        if (richiesta != SCEGLI_CARTELLA || esito != RESULT_OK || risposta == null || risposta.getData() == null) {
            return;
        }
        try {
            ByteArrayOutputStream dati = new ByteArrayOutputStream();
            InputStream in = new FileInputStream(inAttesa());
            try {
                byte[] b = new byte[16384];
                for (int n = in.read(b); n >= 0; n = in.read(b)) {
                    dati.write(b, 0, n);
                }
            } finally {
                in.close();
            }
            scrivi(risposta.getData(), dati.toByteArray());
            salvata(risposta.getData(), R.string.pdf_cartella);
        } catch (IOException e) {
            avvisa(R.string.pdf_no);
        } catch (RuntimeException e) {
            avvisa(R.string.pdf_no);
        }
    }

    private void salvata(final Uri u, int dove) {
        new AlertDialog.Builder(this).setTitle(R.string.pdf_salvato).setMessage(dove)
                .setPositiveButton(R.string.pdf_apri, new DialogInterface.OnClickListener() {
                    @Override
                    public void onClick(DialogInterface d, int quale) {
                        mostra(new Intent(Intent.ACTION_VIEW).setDataAndType(u, PDF).addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION));
                    }
                })
                .setNeutralButton(R.string.pdf_condividi, new DialogInterface.OnClickListener() {
                    @Override
                    public void onClick(DialogInterface d, int quale) {
                        Intent i = new Intent(Intent.ACTION_SEND).setType(PDF).putExtra(Intent.EXTRA_STREAM, u).addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
                        i.setClipData(ClipData.newRawUri(null, u));      // passa il permesso di lettura all'app scelta
                        mostra(Intent.createChooser(i, null));
                    }
                })
                .setNegativeButton(R.string.chiudi, null).show();
    }

    private void mostra(Intent i) {
        try {
            startActivity(i);
        } catch (ActivityNotFoundException e) {
            avvisa(R.string.pdf_lettore);
        } catch (SecurityException e) {
            avvisa(R.string.pdf_lettore);
        }
    }

    private void avvisa(int messaggio) {
        Toast.makeText(this, messaggio, Toast.LENGTH_LONG).show();
    }

    /**
     * Scarica le quote per conto della pagina, che da sola potrebbe essere bloccata dal
     * servizio. Parla SOLO con odss-api.com: la chiave personale non puo' andare altrove.
     */
    private class Ponte {
        private static final String SERVIZIO = "https://odss-api.com/api/v1/odds?";
        private static final int MASSIMO = 16 * 1024 * 1024;
        private final ConcurrentHashMap<String, String> corpi = new ConcurrentHashMap<String, String>();

        /** La schedina gia' composta dalla pagina. Accetta solo un PDF, con un nome semplice. */
        @JavascriptInterface
        public void salvaPdf(final String nome, String base64) {
            if (!nome.matches("[A-Za-z0-9_-]{1,60}[.]pdf") || base64.length() > 4 * 1024 * 1024) {
                return;
            }
            final byte[] dati;
            try {
                dati = Base64.decode(base64, Base64.DEFAULT);
            } catch (IllegalArgumentException e) {
                return;
            }
            if (dati.length < 5 || dati[0] != '%' || dati[1] != 'P' || dati[2] != 'D' || dati[3] != 'F') {
                return;
            }
            final Uri u = Build.VERSION.SDK_INT >= 29 ? neiDownload(nome, dati) : null;
            runOnUiThread(new Runnable() {
                @Override
                public void run() {
                    if (isFinishing() || isDestroyed()) {
                        return;
                    }
                    if (u == null) {
                        scegliCartella(nome, dati);
                    } else {
                        salvata(u, R.string.pdf_download);
                    }
                }
            });
        }

        /** La pagina sa solo se la chiave c'e': il valore resta nell'app. */
        @JavascriptInterface
        public boolean haChiave() {
            return cassaforte.piena();
        }

        @JavascriptInterface
        public void inserisci() {
            runOnUiThread(new Runnable() {
                @Override
                public void run() {
                    // la pagina la chiede anche da sola: non deve ricomparire subito dopo un "Non ora"
                    if (SystemClock.elapsedRealtime() - rimandata > 5000) {
                        chiediChiave(R.string.chiave_testo);
                    }
                }
            });
        }

        @JavascriptInterface
        public void togli() {
            cassaforte.svuota();
        }

        /** Chiave salvata dalla versione 1.1 nella pagina: si sposta qui e non si sovrascrive mai. */
        @JavascriptInterface
        public void importa(String chiave) {
            if (chiave.matches(FORMA_CHIAVE) && !cassaforte.piena()) {
                cassaforte.salva(chiave);
            }
        }

        @JavascriptInterface
        public void quote(String query, String id) {
            String chiave = cassaforte.leggi();
            if (chiave == null) {
                cassaforte.svuota();
            }
            chiedi(query, chiave == null ? "mancante" : chiave, id);
        }

        /** Usato dalle pagine della versione 1.1. */
        @JavascriptInterface
        public void chiedi(final String query, final String chiave, final String id) {
            if (!id.matches("q[0-9]{1,9}") || !query.matches("[A-Za-z0-9%&=._+*-]*") || !chiave.matches("[!-~]{1,300}")) {
                return;
            }
            new Thread(new Runnable() {
                @Override
                public void run() {
                    int stato = 0;
                    String corpo = "", limite = "", resto = "";
                    HttpURLConnection c = null;
                    try {
                        c = (HttpURLConnection) new URL(SERVIZIO + query).openConnection();
                        c.setInstanceFollowRedirects(false);
                        c.setConnectTimeout(15000);
                        c.setReadTimeout(30000);
                        c.setRequestProperty("x-api-key", chiave);
                        c.setRequestProperty("Accept", "application/json");
                        stato = c.getResponseCode();
                        limite = numero(c.getHeaderField("X-Quota-Limit"));
                        resto = numero(c.getHeaderField("X-Quota-Remaining"));
                        corpo = leggi(stato < 400 ? c.getInputStream() : c.getErrorStream());
                    } catch (IOException e) {
                        stato = 0;
                    } finally {
                        if (c != null) {
                            c.disconnect();
                        }
                    }
                    corpi.put(id, corpo);
                    final String avviso = "__ponte('" + id + "'," + stato + ",'" + limite + "','" + resto + "')";
                    final boolean rifiutata = stato == 401 && appenaSalvata;
                    if (stato != 0) {
                        appenaSalvata = false;
                    }
                    runOnUiThread(new Runnable() {
                        @Override
                        public void run() {
                            if (!isDestroyed()) {
                                web.evaluateJavascript(avviso, null);
                                if (rifiutata) {
                                    chiediChiave(R.string.chiave_rifiutata);
                                }
                            }
                        }
                    });
                }
            }).start();
        }

        /** Consegna la risposta una volta sola. */
        @JavascriptInterface
        public String corpo(String id) {
            String c = corpi.remove(id);
            return c == null ? "" : c;
        }

        private String numero(String s) {
            return s != null && s.matches("[0-9]{1,12}") ? s : "";
        }

        private String leggi(InputStream in) throws IOException {
            if (in == null) {
                return "";
            }
            try {
                ByteArrayOutputStream out = new ByteArrayOutputStream();
                byte[] b = new byte[16384];
                for (int n = in.read(b); n >= 0; n = in.read(b)) {
                    out.write(b, 0, n);
                    if (out.size() > MASSIMO) {
                        throw new IOException("risposta troppo grande");
                    }
                }
                return out.toString("UTF-8");
            } finally {
                in.close();
            }
        }
    }

    private class Cliente extends WebViewClient {
        @Override
        public void onPageStarted(WebView v, String url, Bitmap icona) {
            errore = false;
            pronta = false;
        }

        @Override
        public void onPageFinished(WebView v, String url) {
            if (errore) {
                return;
            }
            avviso.setVisibility(View.GONE);
            pronta = true;
            if (appenaSalvata) {              // chiave salvata prima che la pagina fosse pronta
                v.evaluateJavascript(CHIAVE_SALVATA, null);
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
                apri(u);
            }
            return true;
        }
    }
}
