package io.github.kvsl11.autofichaope;

import android.os.Handler;
import android.os.Looper;
import android.util.Log;

import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.util.concurrent.Executors;
import java.util.concurrent.ScheduledExecutorService;
import java.util.concurrent.TimeUnit;

/** Consulta no GitHub o controle de bloqueio e as versões novas. */
final class Vigia {
    static final String APK = "AutoFichaOPE-android.apk";
    private static final String RELEASES = "https://github.com/" + BuildConfig.REPO + "/releases";
    static final String URL_APK = RELEASES + "/latest/download/" + APK;

    interface Ouvinte {
        void aoControlar(boolean ativo, String mensagem);
        void aoSairVersao(String versao);
    }

    private final Handler tela = new Handler(Looper.getMainLooper());
    private final ScheduledExecutorService relogio = Executors.newSingleThreadScheduledExecutor();
    private final Ouvinte ouvinte;

    Vigia(Ouvinte ouvinte) {
        this.ouvinte = ouvinte;
        relogio.scheduleWithFixedDelay(this::controle, 0, 2, TimeUnit.MINUTES);
        relogio.scheduleWithFixedDelay(this::versao, 0, 30, TimeUnit.MINUTES);
    }

    void encerrar() {
        relogio.shutdownNow();
    }

    private void controle() {
        try {
            JSONObject c = ler("https://raw.githubusercontent.com/" + BuildConfig.REPO + "/main/controle.json");
            boolean ativo = c.optBoolean("ativo", true);
            String mensagem = c.optString("mensagem", "procure o administrador.");
            tela.post(() -> ouvinte.aoControlar(ativo, mensagem));
        } catch (Exception erro) { // sem internet, o app continua utilizável
            Log.w("AutoFicha", "Controle não consultado", erro);
        }
    }

    private void versao() {
        try {
            JSONObject v = ler(RELEASES + "/latest/download/versao.json");
            String nova = v.getString("versao");
            JSONObject arquivos = v.optJSONObject("arquivos");
            if (arquivos != null && arquivos.has(APK) && comparar(nova, BuildConfig.VERSION_NAME) > 0) {
                tela.post(() -> ouvinte.aoSairVersao(nova));
            }
        } catch (Exception erro) {
            Log.w("AutoFicha", "Versão não consultada", erro);
        }
    }

    static int comparar(String a, String b) {
        String[] x = a.split("\\."), y = b.split("\\.");
        for (int i = 0; i < Math.max(x.length, y.length); i++) {
            int p = i < x.length ? Integer.parseInt(x[i]) : 0;
            int q = i < y.length ? Integer.parseInt(y[i]) : 0;
            if (p != q) return Integer.compare(p, q);
        }
        return 0;
    }

    private static JSONObject ler(String endereco) throws Exception {
        HttpURLConnection c = (HttpURLConnection) new URL(endereco).openConnection();
        c.setConnectTimeout(15000);
        c.setReadTimeout(15000);
        c.setUseCaches(false);
        try (InputStream entrada = c.getInputStream()) {
            ByteArrayOutputStream saida = new ByteArrayOutputStream();
            byte[] bloco = new byte[8192];
            for (int n; (n = entrada.read(bloco)) > 0; ) saida.write(bloco, 0, n);
            return new JSONObject(saida.toString("UTF-8"));
        } finally {
            c.disconnect();
        }
    }
}
