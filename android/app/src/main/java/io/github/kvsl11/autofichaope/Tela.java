package io.github.kvsl11.autofichaope;

import android.animation.ObjectAnimator;
import android.animation.PropertyValuesHolder;
import android.animation.ValueAnimator;
import android.annotation.SuppressLint;
import android.app.Activity;
import android.app.AlertDialog;
import android.content.Intent;
import android.content.pm.ActivityInfo;
import android.content.res.ColorStateList;
import android.content.res.Configuration;
import android.graphics.Typeface;
import android.net.Uri;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.text.SpannableStringBuilder;
import android.text.Spanned;
import android.text.style.ForegroundColorSpan;
import android.util.Log;
import android.text.method.PasswordTransformationMethod;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowManager;
import android.view.inputmethod.InputMethodManager;
import android.webkit.CookieManager;
import android.webkit.JavascriptInterface;
import android.webkit.RenderProcessGoneDetail;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebStorage;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.CompoundButton;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.ImageButton;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.RadioGroup;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.io.IOException;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.text.SimpleDateFormat;
import java.util.ArrayDeque;
import java.util.Date;
import java.util.Locale;

/** Tela única: formulário enquanto parado; portal e andamento durante a execução. */
public class Tela extends Activity implements Vigia.Ouvinte {
    private static final int[] ETAPAS = {R.id.etapa0, R.id.etapa1, R.id.etapa2, R.id.etapa3};
    private static final String[] NOMES_ETAPAS = {"Abrir a ficha", "Preencher as linhas", "Salvar", "Voltar para a lista"};
    private static final int MAXIMO_CARTOES = 200;
    private static final String[] NOMES = {"Fazenda", "Zona", "Talhão"};
    private static final Uri PORTAL = Uri.parse(BuildConfig.PORTAL);

    private final Handler relogio = new Handler(Looper.getMainLooper());
    private Credenciais credenciais;
    private Vigia vigia;
    private WebView navegador;
    private String robo;

    private EditText usuario, senha, fazenda, zona, talhao;
    private CompoundButton lembrar;
    private RadioGroup modo;
    private View valores, preenchimento;
    private TextView faixa, estadoTexto, registro;
    private ObjectAnimator pulso;
    private Button iniciar, pausar;

    private String estado = "ocioso", ultimoErro = "", ultimoAviso = "";
    private String usuarioAtual, senhaAtual;
    private boolean loginEnviado, bloqueado, cheia;
    private int fichas, linhas;
    private long comeco;
    private final SpannableStringBuilder texto = new SpannableStringBuilder();
    private final Handler escrita = new Handler(Looper.getMainLooper());
    private final ArrayDeque<Object[]> fila = new ArrayDeque<>(); // {hora, mensagem, cor}
    private String digitando = "";
    private int corDigitando;
    private boolean escrevendo;
    private LinearLayout cartoes;
    private View cartao; // o da ficha que está sendo feita
    private String dataCartao = "";

    @Override
    protected void onCreate(Bundle salvo) {
        super.onCreate(salvo);
        setContentView(R.layout.tela);
        usuario = findViewById(R.id.usuario);
        senha = findViewById(R.id.senha);
        fazenda = findViewById(R.id.fazenda);
        zona = findViewById(R.id.zona);
        talhao = findViewById(R.id.talhao);
        lembrar = findViewById(R.id.lembrar);
        modo = findViewById(R.id.modo);
        valores = findViewById(R.id.valores);
        preenchimento = findViewById(R.id.preenchimento);
        faixa = findViewById(R.id.faixa);
        estadoTexto = findViewById(R.id.estado);
        registro = findViewById(R.id.registro);
        cartoes = findViewById(R.id.cartoes);
        iniciar = findViewById(R.id.iniciar);
        pausar = findViewById(R.id.pausar);
        ((TextView) findViewById(R.id.versao)).setText("Versão " + BuildConfig.VERSION_NAME);

        ImageButton olho = findViewById(R.id.ver_senha);
        olho.setOnClickListener(v -> {
            boolean mostrar = senha.getTransformationMethod() != null;
            int cursor = senha.getSelectionEnd();
            senha.setTransformationMethod(mostrar ? null : PasswordTransformationMethod.getInstance());
            senha.setSelection(cursor);
            olho.setImageResource(mostrar ? R.drawable.olho : R.drawable.olho_cortado);
            olho.setContentDescription(mostrar ? "Esconder a senha" : "Mostrar a senha");
        });

        credenciais = new Credenciais(this);
        String[] salvas = credenciais.carregar();
        if (salvas != null) {
            usuario.setText(salvas[0]);
            senha.setText(salvas[1]);
            lembrar.setChecked(true);
        }
        try (InputStream arquivo = getAssets().open("robo.js")) {
            byte[] tudo = new byte[arquivo.available()];
            int lidos = 0;
            while (lidos < tudo.length) lidos += arquivo.read(tudo, lidos, tudo.length - lidos);
            robo = new String(tudo, StandardCharsets.UTF_8);
        } catch (IOException erro) {
            throw new IllegalStateException(erro);
        }

        modo.setOnCheckedChangeListener((g, id) -> ajustarModo());
        ajustarModo();
        iniciar.setOnClickListener(v -> iniciar());
        pausar.setOnClickListener(v -> {
            if (estado.equals("executando")) js("roboAutoFicha.pausar()");
            else continuar();
        });
        findViewById(R.id.protecao).setOnClickListener(v -> {
            if (estado.equals("executando")) {
                Toast.makeText(this, "Para mexer no portal, toque em Assumir controle.", Toast.LENGTH_SHORT).show();
            }
        });
        findViewById(R.id.ajustar).setOnClickListener(v -> ajustarValores());
        findViewById(R.id.detalhes).setOnClickListener(v -> alternarDetalhes());
        findViewById(R.id.ver_portal).setOnClickListener(v -> telaCheia(true));
        findViewById(R.id.expandir).setOnClickListener(v -> telaCheia(!cheia));
        findViewById(R.id.girar).setOnClickListener(v -> {
            boolean deitada = getResources().getConfiguration().orientation == Configuration.ORIENTATION_LANDSCAPE;
            setRequestedOrientation(deitada ? ActivityInfo.SCREEN_ORIENTATION_PORTRAIT
                    : ActivityInfo.SCREEN_ORIENTATION_SENSOR_LANDSCAPE);
        });
        findViewById(R.id.parar).setOnClickListener(v -> encerrar("Execução encerrada."));
        pulso = ObjectAnimator.ofPropertyValuesHolder(findViewById(R.id.sinal),
                PropertyValuesHolder.ofFloat(View.ALPHA, 1f, .35f),
                PropertyValuesHolder.ofFloat(View.SCALE_X, 1f, .7f),
                PropertyValuesHolder.ofFloat(View.SCALE_Y, 1f, .7f));
        pulso.setDuration(700);
        pulso.setRepeatCount(ValueAnimator.INFINITE);
        pulso.setRepeatMode(ValueAnimator.REVERSE);
        vigia = new Vigia(this);
    }

    @Override
    protected void onDestroy() {
        vigia.encerrar();
        relogio.removeCallbacksAndMessages(null);
        escrita.removeCallbacksAndMessages(null);
        pulso.cancel();
        fecharPortal();
        super.onDestroy();
    }

    @Override
    public void onBackPressed() {
        if (cheia) telaCheia(false);
        else if (estado.equals("ocioso")) super.onBackPressed();
        else new AlertDialog.Builder(this)
                .setMessage("Encerrar o preenchimento e fechar o portal?")
                .setPositiveButton("Encerrar", (d, b) -> encerrar("Execução encerrada."))
                .setNegativeButton("Continuar", null)
                .show();
    }

    // ---- formulário ----

    private boolean zeradas() {
        return modo.getCheckedRadioButtonId() == R.id.zeradas;
    }

    private void ajustarModo() {
        valores.setVisibility(zeradas() ? View.VISIBLE : View.GONE);
        ((TextView) findViewById(R.id.ajuda)).setText(zeradas()
                ? "Fichas sem nenhum valor: usa os números digitados abaixo."
                : "Fichas com linhas faltando: copia os valores da linha preenchida mais próxima.");
    }

    /** Dados de preenchimento, ou null (com aviso) se faltar algo. */
    private JSONObject lerPreenchimento() {
        JSONArray v = new JSONArray();
        boolean algum = false;
        for (EditText campo : new EditText[]{fazenda, zona, talhao}) {
            String t = zeradas() ? campo.getText().toString().trim() : "";
            if (!t.isEmpty()) algum = true;
            v.put(t);
        }
        if (zeradas() && !algum) {
            avisar("No modo Zeradas, preencha pelo menos um campo entre Fazenda, Zona e Talhão.");
            return null;
        }
        try {
            return new JSONObject().put("modo", zeradas() ? "zeradas" : "parciais").put("valores", v);
        } catch (JSONException erro) {
            throw new IllegalStateException(erro);
        }
    }

    private void iniciar() {
        if (bloqueado) return;
        usuarioAtual = usuario.getText().toString().trim();
        senhaAtual = senha.getText().toString();
        if (usuarioAtual.isEmpty() || senhaAtual.isEmpty()) {
            avisar("Informe o usuário e a senha do portal.");
            return;
        }
        if (lerPreenchimento() == null) return;
        try {
            if (lembrar.isChecked()) credenciais.salvar(usuarioAtual, senhaAtual);
            else credenciais.remover();
        } catch (Exception erro) {
            Log.w("AutoFicha", "Credenciais não salvas", erro);
        }
        esconderTeclado();
        loginEnviado = false;
        fichas = linhas = 0;
        comeco = SystemClock.elapsedRealtime();
        texto.clear();
        fila.clear();
        digitando = "";
        cartoes.removeAllViews();
        cartao = null;
        mudarEstado("abrindo");
        mostrarEtapa(-1);
        registrar("info", "Acessando o portal...");
        abrirPortal();
    }

    private void continuar() {
        JSONObject dados = lerPreenchimento();
        if (dados == null) return;
        esconderTeclado();
        js("roboAutoFicha.continuar(" + dados + ")");
    }

    private void encerrar(String motivo) {
        if (estado.equals("ocioso")) return;
        registrar("info", motivo);
        fecharPortal();
        mudarEstado("ocioso");
    }

    // ---- portal ----

    @SuppressLint({"SetJavaScriptEnabled", "AddJavascriptInterface"})
    private void abrirPortal() {
        // Sessão limpa: outra pessoa pode ter usado o app antes.
        CookieManager.getInstance().removeAllCookies(null);
        WebStorage.getInstance().deleteAllData();

        navegador = new WebView(this);
        WebSettings s = navegador.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setAllowFileAccess(false);
        s.setUseWideViewPort(true);
        s.setLoadWithOverviewMode(true);
        s.setBuiltInZoomControls(true);
        s.setDisplayZoomControls(false);
        // Pede ao portal a versão de computador, que é a que o robô conhece.
        s.setUserAgentString(s.getUserAgentString()
                .replaceFirst("\\(Linux; Android[^)]*\\)", "(X11; Linux x86_64)")
                .replaceFirst("Version/\\S+ ", "").replace(" Mobile", ""));
        navegador.addJavascriptInterface(new Ponte(navegador), "AutoFichaApp");
        navegador.setWebChromeClient(new WebChromeClient());
        navegador.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest pedido) {
                return pedido.isForMainFrame() && !doPortal(pedido.getUrl().toString());
            }

            @Override
            public void onPageFinished(WebView v, String endereco) {
                if (v == navegador && doPortal(endereco)) injetar();
            }

            @Override
            public void onReceivedError(WebView v, WebResourceRequest pedido, WebResourceError erro) {
                if (v == navegador && pedido.isForMainFrame()) {
                    falhar("O portal não abriu. Verifique a internet.");
                }
            }

            @Override
            public boolean onRenderProcessGone(WebView v, RenderProcessGoneDetail detalhe) {
                if (v == navegador) falhar("O Android fechou o portal por falta de memória. Inicie de novo.");
                return true;
            }
        });
        ((FrameLayout) findViewById(R.id.portal)).addView(navegador,
                new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
        navegador.loadUrl(BuildConfig.PORTAL);
    }

    private void fecharPortal() {
        if (navegador == null) return;
        WebView v = navegador;
        navegador = null;
        ((ViewGroup) v.getParent()).removeView(v);
        v.destroy();
    }

    /** A senha só pode ser entregue a uma página do próprio portal. */
    private static boolean doPortal(String endereco) {
        Uri u = Uri.parse(endereco);
        return PORTAL.getScheme().equals(u.getScheme()) && PORTAL.getAuthority().equals(u.getAuthority());
    }

    private void injetar() {
        try {
            JSONObject dados = lerDadosAtuais()
                    .put("usuario", usuarioAtual).put("senha", senhaAtual)
                    .put("loginEnviado", loginEnviado)
                    .put("fichas", fichas).put("linhas", linhas);
            js("(function(){var m=document.querySelector('meta[name=viewport]')||document.head.appendChild(document.createElement('meta'));"
                    + "m.name='viewport';m.content='width=1280';})();\n" + robo
                    + "\nroboAutoFicha.iniciar(" + dados + ",function(t,v){AutoFichaApp.evento(t,JSON.stringify([v]));});");
        } catch (JSONException erro) {
            throw new IllegalStateException(erro);
        }
    }

    private JSONObject lerDadosAtuais() {
        JSONObject d = lerPreenchimento();
        return d != null ? d : new JSONObject();
    }

    private void js(String codigo) {
        if (navegador != null) navegador.evaluateJavascript(codigo, null);
    }

    /** Recebe os avisos do robo.js. A página não consegue comandar o app por aqui. */
    private final class Ponte {
        private final WebView dona;

        Ponte(WebView dona) {
            this.dona = dona;
        }

        @JavascriptInterface
        public void evento(String tipo, String json) {
            runOnUiThread(() -> {
                if (dona != navegador) return; // execução já encerrada
                try {
                    aoEvento(tipo, new JSONArray(json));
                } catch (JSONException erro) {
                    Log.w("AutoFicha", "Evento inválido", erro);
                }
            });
        }
    }

    private void aoEvento(String tipo, JSONArray valor) throws JSONException {
        switch (tipo) {
            case "log":
                registrar(valor.getJSONArray(0).getString(0), valor.getJSONArray(0).getString(1));
                break;
            case "login":
                loginEnviado = true;
                break;
            case "contadores":
                fichas = valor.getJSONArray(0).getInt(0);
                linhas = valor.getJSONArray(0).getInt(1);
                mostrarNumeros();
                break;
            case "etapa":
                mostrarEtapa(valor.getInt(0));
                break;
            case "foco":
                mostrarAcao(valor.getString(0));
                break;
            case "ficha":
                aoFicha(valor.getJSONArray(0));
                break;
            case "alerta":
                avisar(valor.getString(0));
                break;
            case "estado":
                if (valor.getString(0).equals("ocioso")) fecharPortal();
                mudarEstado(valor.getString(0));
                break;
            default:
        }
    }

    private void falhar(String motivo) {
        registrar("erro", motivo);
        fecharPortal();
        mudarEstado("ocioso");
        avisar(motivo);
    }

    // ---- andamento ----

    private void mudarEstado(String novo) {
        estado = novo;
        boolean parado = novo.equals("ocioso");
        boolean ajustavel = novo.equals("pausado") || novo.equals("aguardando");

        findViewById(R.id.formulario).setVisibility(parado ? View.VISIBLE : View.GONE);
        findViewById(R.id.execucao).setVisibility(parado ? View.GONE : View.VISIBLE);
        if (parado) getWindow().clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        else getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);

        switch (novo) {
            case "abrindo": estadoTexto.setText("Abrindo o portal"); break;
            case "executando": estadoTexto.setText("Preenchendo as fichas"); break;
            case "pausado": estadoTexto.setText("Você está no controle"); break;
            case "aguardando": estadoTexto.setText("Sua vez"); break;
            default:
        }
        int cor = getColor(novo.equals("executando") ? R.color.verde : R.color.sol);
        estadoTexto.setTextColor(cor);
        ((ImageView) findViewById(R.id.sinal)).setImageTintList(ColorStateList.valueOf(cor));
        if (parado) pulso.cancel();
        else if (!pulso.isStarted()) pulso.start();
        pausar.setText(ajustavel ? "Continuar" : "Assumir controle");
        pausar.setEnabled(!novo.equals("abrindo"));
        pausar.setAlpha(novo.equals("abrindo") ? .5f : 1f);

        boolean aguardando = novo.equals("aguardando");
        TextView instrucao = findViewById(R.id.instrucao);
        instrucao.setText(ultimoErro.isEmpty() ? ultimoAviso : ultimoErro + "\n" + ultimoAviso);
        instrucao.setVisibility(aguardando ? View.VISIBLE : View.GONE);
        findViewById(R.id.ajustar).setVisibility(ajustavel ? View.VISIBLE : View.GONE);
        findViewById(R.id.protecao).setVisibility(ajustavel ? View.GONE : View.VISIBLE);
        if (parado) telaCheia(false);
        else ajustarTela();
        if (!aguardando) ultimoErro = "";

        relogio.removeCallbacksAndMessages(null);
        mostrarNumeros();
        if (novo.equals("executando") || novo.equals("abrindo")) relogio.postDelayed(new Runnable() {
            @Override
            public void run() {
                mostrarNumeros();
                relogio.postDelayed(this, 1000);
            }
        }, 1000);
    }

    /** Etapa da ficha atual; -1 quando ainda não há ficha. */
    private void mostrarEtapa(int atual) {
        TextView titulo = findViewById(R.id.ficha_atual), nome = findViewById(R.id.etapa_nome);
        if (atual < 0) titulo.setText("Entrando no portal");
        if (atual == 0) titulo.setText("Ficha " + (fichas + 1));
        nome.setText(atual < 0 ? "Cada ficha feita aparece aqui." : NOMES_ETAPAS[atual]);
        for (int i = 0; i < ETAPAS.length; i++) {
            View parte = findViewById(ETAPAS[i]);
            parte.setBackgroundTintList(ColorStateList.valueOf(getColor(i <= atual ? R.color.verde : R.color.borda)));
            if (i == atual) {
                parte.setPivotX(0);
                parte.setScaleX(0);
                parte.animate().scaleX(1).setDuration(300);
            }
        }
    }

    /** O que o robô acabou de escrever ("Zona 2") ou clicar ("Salvar"). */
    private void mostrarAcao(String legenda) {
        if (cartao == null) return;
        boolean campo = false;
        for (String nome : NOMES) campo |= legenda.startsWith(nome + " ");
        situacao((campo ? "Escrevendo " : "Tocando em ") + legenda);
    }

    // ---- um cartão para cada ficha ----

    private void aoFicha(JSONArray dados) throws JSONException {
        switch (dados.getString(0)) {
            case "retomar":
                if (cartao == null) abrirCartao(dados.getString(1), "");
                break;
            case "abrir":
                abrirCartao(dados.getString(1), dados.optString(2));
                break;
            case "valores":
                if (cartao != null) mostrarValores(dados.getJSONArray(1));
                break;
            case "salva":
                int correcoes = dados.getInt(1);
                if (correcoes == 0) terminarCartao(R.drawable.ficha_certa, "Já estava certa");
                else terminarCartao(R.drawable.etapa_feita, correcoes + (correcoes == 1 ? " correção em " : " correções em ")
                        + dados.getInt(2) + " s");
                break;
            case "parada":
                if (cartoes.getChildCount() > 0) {
                    TextView t = cartoes.getChildAt(0).findViewById(R.id.situacao);
                    t.append(", continua na lista");
                }
                break;
            case "falhou":
                terminarCartao(R.drawable.ficha_falhou, "Não concluída: " + dados.getString(1));
                break;
            default:
        }
    }

    private void abrirCartao(String nome, String data) {
        terminarCartao(R.drawable.ficha_falhou, "Interrompida");
        cartao = getLayoutInflater().inflate(R.layout.ficha, cartoes, false);
        dataCartao = data;
        ((TextView) cartao.findViewById(R.id.nome)).setText(nome);
        situacao("Abrindo a ficha");
        cartoes.addView(cartao, 0);
        if (cartoes.getChildCount() > MAXIMO_CARTOES) cartoes.removeViewAt(MAXIMO_CARTOES);
    }

    private void situacao(String texto) {
        ((TextView) cartao.findViewById(R.id.situacao)).setText(dataCartao.isEmpty() ? texto : dataCartao + "   " + texto);
    }

    private void mostrarValores(JSONArray lista) throws JSONException {
        ViewGroup etiquetas = cartao.findViewById(R.id.etiquetas);
        etiquetas.setVisibility(View.VISIBLE);
        for (int i = 0; i < etiquetas.getChildCount(); i++) {
            TextView t = (TextView) etiquetas.getChildAt(i);
            t.setVisibility(i < lista.length() ? View.VISIBLE : View.GONE);
            if (i < lista.length()) t.setText(lista.getString(i));
        }
    }

    private void terminarCartao(int resultado, String texto) {
        if (cartao == null) return;
        situacao(texto);
        ((TextView) cartao.findViewById(R.id.situacao)).setTextColor(
                getColor(resultado == R.drawable.ficha_falhou ? R.color.coral : R.color.suave));
        cartao.setBackgroundResource(R.drawable.cartao);
        cartao.findViewById(R.id.girando).setVisibility(View.GONE);
        ImageView sinal = cartao.findViewById(R.id.resultado);
        sinal.setImageResource(resultado);
        sinal.setVisibility(View.VISIBLE);
        sinal.setScaleX(.4f);
        sinal.setScaleY(.4f);
        sinal.animate().scaleX(1).scaleY(1).setDuration(250);
        cartao = null;
    }

    /** Troca os cartões pelo registro escrito, e vice-versa. */
    private void alternarDetalhes() {
        View registroTodo = findViewById(R.id.rolagem);
        boolean mostrar = registroTodo.getVisibility() != View.VISIBLE;
        registroTodo.setVisibility(mostrar ? View.VISIBLE : View.GONE);
        findViewById(R.id.rolagem_cartoes).setVisibility(mostrar ? View.GONE : View.VISIBLE);
        ((TextView) findViewById(R.id.detalhes)).setText(mostrar ? "Fichas" : "Detalhes");
        if (mostrar) registroTodo.post(() -> registroTodo.scrollTo(0, registro.getHeight()));
    }

    private void telaCheia(boolean ligar) {
        cheia = ligar;
        if (!ligar) setRequestedOrientation(ActivityInfo.SCREEN_ORIENTATION_UNSPECIFIED);
        ajustarTela();
    }

    /** Distribui o espaço: o portal fica com tudo o que os outros não precisam. */
    private void ajustarTela() {
        boolean parado = estado.equals("ocioso");
        boolean robo = estado.equals("executando") || estado.equals("abrindo");
        findViewById(R.id.topo).setVisibility(parado ? View.VISIBLE : View.GONE);
        findViewById(R.id.resumo).setVisibility(cheia ? View.GONE : View.VISIBLE);
        findViewById(R.id.dados).setVisibility(robo && !cheia ? View.VISIBLE : View.GONE);
        findViewById(R.id.barra).setVisibility(robo ? View.VISIBLE : View.GONE);
        findViewById(R.id.linha_cheia).setVisibility(cheia ? View.VISIBLE : View.GONE);
        findViewById(R.id.girar).setVisibility(cheia ? View.VISIBLE : View.GONE);
        ImageButton expandir = findViewById(R.id.expandir);
        expandir.setImageResource(cheia ? R.drawable.reduzir : R.drawable.expandir);
        expandir.setContentDescription(cheia ? "Sair da tela cheia" : "Portal em tela cheia");
    }

    /** Mostra o mesmo formulário de preenchimento em uma janela, durante a execução. */
    private void ajustarValores() {
        ViewGroup origem = (ViewGroup) preenchimento.getParent();
        origem.removeView(preenchimento);
        FrameLayout moldura = new FrameLayout(this);
        int margem = Math.round(20 * getResources().getDisplayMetrics().density);
        moldura.setPadding(margem, 0, margem, 0);
        moldura.addView(preenchimento);
        ScrollView rolavel = new ScrollView(this);
        rolavel.addView(moldura);
        new AlertDialog.Builder(this)
                .setTitle("Modo e valores")
                .setView(rolavel)
                .setPositiveButton("Pronto", null)
                .setOnDismissListener(d -> {
                    moldura.removeView(preenchimento);
                    origem.addView(preenchimento);
                })
                .show();
    }

    private void mostrarNumeros() {
        long s = (SystemClock.elapsedRealtime() - comeco) / 1000;
        mostrarNumero(R.id.num_fichas, String.valueOf(fichas), true);
        mostrarNumero(R.id.num_linhas, String.valueOf(linhas), true);
        mostrarNumero(R.id.num_tempo, s < 3600 ? String.format(Locale.ROOT, "%02d:%02d", s / 60, s % 60)
                : String.format(Locale.ROOT, "%d:%02d:%02d", s / 3600, s / 60 % 60, s % 60), false);
        ((TextView) findViewById(R.id.linha_cheia)).setText(
                estadoTexto.getText() + "    Fichas salvas: " + fichas + "    Linhas: " + linhas);
    }

    /** Troca o número; se ele subiu, dá um pequeno salto e acende. */
    private void mostrarNumero(int id, String valor, boolean animar) {
        TextView t = findViewById(id);
        String antes = t.getText().toString();
        if (antes.equals(valor)) return;
        t.setText(valor);
        if (!animar || antes.isEmpty() || valor.equals("0")) return;
        t.setTextColor(getColor(R.color.verde));
        t.setPivotX(0);
        t.setScaleX(1.25f);
        t.setScaleY(1.25f);
        t.animate().scaleX(1f).scaleY(1f).setDuration(350)
                .withEndAction(() -> t.setTextColor(getColor(R.color.texto)));
    }

    /** Põe na fila; escrever() mostra aos poucos, como se fosse digitado. */
    private void registrar(String nivel, String mensagem) {
        int cor = getColor(nivel.equals("ok") ? R.color.verde : nivel.equals("erro") ? R.color.coral
                : nivel.equals("aviso") ? R.color.sol : R.color.suave);
        if (nivel.equals("erro")) ultimoErro = mensagem;
        if (nivel.equals("aviso")) ultimoAviso = mensagem;
        String marca = nivel.equals("ok") ? "✓ " : nivel.equals("erro") ? "× " : nivel.equals("aviso") ? "! " : "› ";
        String hora = new SimpleDateFormat("HH:mm:ss", Locale.ROOT).format(new Date());
        fila.add(new Object[]{hora, marca + mensagem + "\n", cor});
        if (!escrevendo) {
            escrevendo = true;
            escrita.post(this::escrever);
        }
    }

    private void escrever() {
        if (digitando.isEmpty()) {
            Object[] proxima = fila.poll();
            if (proxima == null) {
                escrevendo = false;
                return;
            }
            acrescentar(proxima[0] + "  ", getColor(R.color.apagado));
            digitando = (String) proxima[1];
            corDigitando = (int) proxima[2];
        }
        // Com mensagens na fila, escreve mais rápido para nunca ficar para trás.
        int quantos = fila.size() > 3 ? digitando.length() : Math.min(digitando.length(), 2 + 4 * fila.size());
        acrescentar(digitando.substring(0, quantos), corDigitando);
        digitando = digitando.substring(quantos);
        if (texto.length() > 12000) texto.delete(0, texto.length() - 9000);

        boolean continua = !digitando.isEmpty() || !fila.isEmpty();
        SpannableStringBuilder visivel = new SpannableStringBuilder(texto);
        if (continua) {
            visivel.append("▌");
            visivel.setSpan(new ForegroundColorSpan(getColor(R.color.verde)), visivel.length() - 1, visivel.length(),
                    Spanned.SPAN_EXCLUSIVE_EXCLUSIVE);
            escrita.postDelayed(this::escrever, 30);
        } else {
            escrevendo = false;
        }
        registro.setText(visivel);
        ScrollView rolagem = findViewById(R.id.rolagem);
        rolagem.post(() -> rolagem.scrollTo(0, registro.getHeight()));
    }

    private void acrescentar(String trecho, int cor) {
        int inicio = texto.length();
        texto.append(trecho);
        texto.setSpan(new ForegroundColorSpan(cor), inicio, texto.length(), Spanned.SPAN_EXCLUSIVE_EXCLUSIVE);
    }

    private void avisar(String mensagem) {
        if (isFinishing()) return;
        new AlertDialog.Builder(this).setMessage(mensagem).setPositiveButton("OK", null).show();
    }

    private void esconderTeclado() {
        View foco = getCurrentFocus();
        if (foco != null) {
            getSystemService(InputMethodManager.class).hideSoftInputFromWindow(foco.getWindowToken(), 0);
            foco.clearFocus();
        }
    }

    // ---- avisos do GitHub ----

    @Override
    public void aoControlar(boolean ativo, String mensagem) {
        if (ativo == !bloqueado) return;
        bloqueado = !ativo;
        iniciar.setEnabled(ativo);
        iniciar.setAlpha(ativo ? 1f : .5f);
        if (bloqueado) {
            encerrar("Sistema bloqueado: " + mensagem);
            mostrarFaixa("Sistema bloqueado: " + mensagem, R.color.sol_claro, R.color.sol, null);
        } else {
            faixa.setVisibility(View.GONE);
        }
    }

    @Override
    public void aoSairVersao(String versao) {
        if (bloqueado) return;
        mostrarFaixa("Versão " + versao + " disponível. Toque para baixar.", R.color.verde_claro, R.color.verde,
                v -> startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(Vigia.URL_APK))));
    }

    private void mostrarFaixa(String mensagem, int fundo, int cor, View.OnClickListener acao) {
        faixa.setText(mensagem);
        faixa.setBackgroundColor(getColor(fundo));
        faixa.setTextColor(getColor(cor));
        faixa.setOnClickListener(acao);
        faixa.setClickable(acao != null);
        faixa.setVisibility(View.VISIBLE);
    }
}
