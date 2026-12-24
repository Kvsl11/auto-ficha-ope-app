/*
 * Robô do celular: roda dentro da página do portal. Segue os mesmos passos de
 * autoficha/automacao.py; se o portal mudar, atualize os endereços nos dois.
 *
 * O app injeta este arquivo a cada página carregada e chama
 * roboAutoFicha.iniciar(dados, avisar).
 */
window.roboAutoFicha = window.roboAutoFicha || (function () {
  "use strict";

  var X = {
    usuario: "/html/body/div[1]/div/div/div/div/form/fieldset/section[1]/label[2]/input",
    senha: "/html/body/div[1]/div/div/div/div/form/fieldset/section[2]/label[2]/input",
    entrar: "/html/body/div[1]/div/div/div/div/form/footer/button",
    ferramentas: '//*[@id="left-panel"]/div/nav/ul/li[10]/a',
    fichaOperador: '//*[@id="left-panel"]/div/nav/ul/li[10]/ul/li[1]/a',
    lista: '//*[@id="maintable"]',
    inserir: '//*[@id="maintable"]/tbody/tr[1]/td[12]/button',
    tabela: "/html/body/div[1]/div/div/div/div[3]/div[1]/table/tbody",
    todas: "/html/body/div[1]/div/div/div/div[3]/div[1]/table/thead/tr/th[1]/label",
    campos: ['//*[@id="fazenda"]', '//*[@id="zona"]', '//*[@id="talhao"]'],
    alterar: "/html/body/div[1]/div/div/div/div[2]/form/div/div[3]/button",
    salvar: "/html/body/div[1]/div/div/div/div[3]/div[2]/button[2]",
    aba: "/html/body/div[1]/div/div/div/div[3]/div[1]/nav/span/ul/li[3]/a"
  };
  var NOMES = ["Fazenda", "Zona", "Talhão"];
  var COLUNAS = [4, 5, 6];

  function Cancelado() {}
  function Tempo() {}
  function Retomar() {}
  function Falha(texto) { this.texto = texto; }
  function FalhaLogin(texto) { this.texto = texto; }

  var dados, avisar, estado = "ocioso", parou, liberar = null, pausado, salvando;
  var fichas = 0, linhas = 0, semResposta;

  function dizer(nivel, texto) { avisar("log", [nivel, texto]); }
  function mudar(novo) { estado = novo; avisar("estado", novo); }
  function contar() { avisar("contadores", [fichas, linhas]); }
  function achar(xpath) {
    return document.evaluate(xpath, document, null, XPathResult.FIRST_ORDERED_NODE_TYPE, null).singleNodeValue;
  }
  function dormir(ms) {
    return new Promise(function (ok) { setTimeout(ok, ms); }).then(ponto);
  }

  /* Repete até a condição devolver algo verdadeiro. */
  async function esperar(condicao, segundos) {
    var fim = Date.now() + (segundos || 30) * 1000;
    for (;;) {
      if (parou) throw new Cancelado();
      var valor = condicao();
      if (valor) return valor;
      if (Date.now() > fim) throw new Tempo();
      await dormir(40);
    }
  }

  /*
   * Ponto seguro: aqui o robô obedece Assumir controle e Parar. Enquanto a
   * pessoa está no controle ela pode ter mudado de tela, então ao voltar o robô
   * recomeça olhando onde o portal está (ver percorrer).
   */
  async function ponto() {
    if (parou) throw new Cancelado();
    if (!pausado || salvando) return;  // um salvamento iniciado vai até o fim
    dizer("info", "Você está no controle.");
    await new Promise(function (ok) { liberar = ok; });
    if (parou) throw new Cancelado();
    dizer("info", "O robô voltou a trabalhar.");
    throw new Retomar();
  }

  function fichaAberta() {
    return achar(X.campos[0]) && achar(X.alterar) && lerLinhas().length > 0;
  }

  async function aguardarUsuario() {
    pausado = true;
    mudar("aguardando");
    await new Promise(function (ok) { liberar = ok; });
    if (parou) throw new Cancelado();
  }

  function soltar() {
    pausado = false;
    var f = liberar; liberar = null;
    if (f) f();
  }

  async function clicar(xpath, segundos) {
    await esperar(function () {
      var e = achar(xpath);
      if (!e || e.disabled) return false;
      e.scrollIntoView({ block: "center" });
      e.click();
      return true;
    }, segundos);
  }

  async function escrever(xpath, texto, segundos) {
    await esperar(function () {
      var e = achar(xpath);
      if (!e || e.disabled) return false;
      // O portal só percebe a digitação pelos eventos.
      e.focus();
      e.value = texto;
      ["input", "change"].forEach(function (nome) {
        e.dispatchEvent(new Event(nome, { bubbles: true }));
      });
      e.blur();
      return true;
    }, segundos);
  }

  function lerNumero(texto) {
    texto = (texto || "").replace(/\s+/g, "");
    if (texto.indexOf(",") >= 0 && texto.indexOf(".") < 0) texto = texto.replace(",", ".");
    return texto === "" || isNaN(texto) ? null : Number(texto);
  }

  function lerLinhas() {
    var tabela = achar(X.tabela);
    return tabela ? Array.prototype.filter.call(tabela.children, function (e) { return e.tagName === "TR"; }) : [];
  }
  function lerValor(linha, coluna) {
    return lerNumero(linha.cells[coluna] && linha.cells[coluna].textContent);
  }

  /* Valor > 0 mais próximo: primeiro para cima, depois para baixo. */
  function vizinho(todas, coluna, atual) {
    var ordem = [], i;
    for (i = atual - 1; i >= 0; i--) ordem.push(i);
    for (i = atual + 1; i < todas.length; i++) ordem.push(i);
    for (i = 0; i < ordem.length; i++) {
      var v = lerValor(todas[ordem[i]], coluna);
      if (v !== null && v > 0) return Math.trunc(v);
    }
    return null;
  }

  async function corrigirLinha(indice) {
    var todas = lerLinhas(), linha = todas[indice];
    if (!linha || linha.cells.length < 7) return 0;
    var zeros = COLUNAS.map(function (c) { return lerValor(linha, c) === 0; });
    if (zeros.indexOf(true) < 0) return 0;

    var zeradas = dados.modo === "zeradas";
    var valores = zeradas
      ? dados.valores.map(function (v) { return v === "" ? null : parseInt(v, 10); })
      : COLUNAS.map(function (c) { return vizinho(todas, c, indice); });
    if (!valores.some(function (v) { return v !== null; })) {
      dizer("aviso", "Linha " + (indice + 1) + ": nenhuma linha vizinha com valores.");
      return 0;
    }
    // Sem valor para as colunas zeradas, alterar não mudaria nada nesta linha.
    if (!zeros.some(function (z, i) { return z && valores[i]; })) return 0;
    // Em "Zeradas" o portal aplica os valores à tabela inteira de uma vez.
    var caixa = zeradas ? achar(X.todas) : linha.cells[0].querySelector("input[type=checkbox]");
    if (!caixa) throw new Falha("a caixa de seleção da linha " + (indice + 1) + " não foi encontrada");
    // Já pode estar marcada, se a pessoa assumiu o controle no meio desta linha.
    var marca = linha.cells[0].querySelector("input[type=checkbox]");
    if (!(marca && marca.checked)) caixa.click();
    await dormir(40);
    for (var i = 0; i < 3; i++) {
      if (valores[i] !== null) await escrever(X.campos[i], String(valores[i]), 10);
    }
    await dormir(40);
    var antes = linha.textContent;
    await clicar(X.alterar, 10);
    // O portal leva um instante para redesenhar a linha.
    try {
      await esperar(function () {
        var nova = lerLinhas()[indice];
        return !nova || nova.textContent !== antes;
      }, semResposta ? 0.5 : 3);
    } catch (e) {
      if (!(e instanceof Tempo)) throw e;
      semResposta = true;  // não espera tudo isso de novo nas próximas linhas
      dizer("aviso", "Linha " + (indice + 1) + ": o portal não mostrou a alteração. Confira esta ficha.");
    }

    linhas++; contar();
    dizer("ok", "Linha " + (indice + 1) + ": " + valores.map(function (v, n) {
      return v === null ? "" : NOMES[n] + " " + v;
    }).filter(Boolean).join(", "));
    return 1;
  }

  async function corrigirLinhas() {
    var corrigidas = 0, total = lerLinhas().length;
    for (var i = 0; i < total; i++) {
      await ponto();
      corrigidas += await corrigirLinha(i);
    }
    return corrigidas;
  }

  async function processarFicha() {
    if (fichaAberta()) dizer("info", "Continuando a ficha aberta...");
    else {
      dizer("info", "Abrindo a ficha " + (fichas + 1) + "...");
      await clicar(X.inserir);
    }
    try { await esperar(function () { return lerLinhas().length; }); }
    catch (e) { throw e instanceof Tempo ? new Falha("a tabela da ficha não carregou") : e; }
    var aberta = Date.now();
    semResposta = false;
    await dormir(100);
    var corrigidas = await corrigirLinhas();

    // A segunda página pode aparecer um pouco depois da tabela. O tempo gasto
    // corrigindo as linhas já conta para essa espera.
    var temAba = true;
    try { await esperar(function () { return achar(X.aba); }, Math.max(0, 1.5 - (Date.now() - aberta) / 1000)); }
    catch (e) { if (!(e instanceof Tempo)) throw e; temAba = false; }
    if (temAba && !achar(X.aba).parentElement.classList.contains("disabled")) {
      var texto = function () { return lerLinhas().map(function (l) { return l.textContent; }).join("|"); };
      var primeira = texto();
      await clicar(X.aba);
      // Páginas com linhas iguais não mudam o texto: nesse caso, segue após 1 s.
      try { await esperar(function () { return texto() !== primeira; }, 1); }
      catch (e) { if (!(e instanceof Tempo)) throw e; }
      await dormir(100);
      await esperar(function () { return lerLinhas().length; });
      corrigidas += await corrigirLinhas();
    }

    await ponto();
    try { await clicar(X.salvar); }
    catch (e) { throw e instanceof Tempo ? new Falha("não foi possível clicar em Salvar") : e; }
    salvando = true;
    function animando() {
      var e = document.querySelector("div.router-animation-container");
      return e && e.classList.contains("active") && getComputedStyle(e).overflow === "hidden";
    }
    try {
      await esperar(function () { return animando() || !achar(X.campos[0]); });
      await esperar(function () { return !animando(); });
    } catch (e) { throw e instanceof Tempo ? new Falha("o portal não confirmou o salvamento") : e; }
    finally { salvando = false; }
    fichas++; contar();
    dizer("ok", "Ficha " + fichas + " salva em " + Math.round((Date.now() - aberta) / 1000) + " s (" + corrigidas + " correções).");
  }

  async function entrar() {
    // O portal pode recarregar a página depois do login: nesse caso o app injeta
    // o robô de novo e o menu já está aqui.
    await esperar(function () { return achar(X.usuario) || achar(X.ferramentas); })
      .catch(function (e) {
        throw e instanceof Tempo ? new FalhaLogin("O portal não carregou. Verifique a internet.") : e;
      });
    if (!achar(X.ferramentas)) {
      var recusado = "O portal não liberou o acesso. Confira o usuário e a senha.";
      if (dados.loginEnviado) throw new FalhaLogin(recusado);
      await escrever(X.usuario, dados.usuario);
      await escrever(X.senha, dados.senha);
      await dormir(200);
      avisar("login", true);
      await clicar(X.entrar);
      try { await esperar(function () { return achar(X.ferramentas); }); }
      catch (e) { throw e instanceof Tempo ? new FalhaLogin(recusado) : e; }
    }
    // Logo após o login o menu ainda está sendo montado e o clique pode se
    // perder, ou a lista abrir e sumir. Só segue quando ela continuar aberta.
    for (var n = 0; n < 4; n++) {
      var endereco = location.href;
      var abriu = function () { return location.href !== endereco || achar(X.lista); };
      await clicar(X.ferramentas);
      await clicar(X.fichaOperador);
      try { await esperar(abriu, 4); }
      catch (e) { if (!(e instanceof Tempo)) throw e; }
      await dormir(1000);
      if (abriu()) break;
    }
    dizer("ok", "Login realizado.");
  }

  async function percorrer() {
    for (;;) {
      try { await esperar(function () { return fichaAberta() || achar(X.inserir); }, 20); }
      catch (e) {
        if (e instanceof Retomar) continue;
        if (!(e instanceof Tempo)) throw e;
        dizer("aviso", "Nenhuma ficha pendente na lista. Ajuste o filtro no portal e toque em Continuar, ou toque em Parar.");
        await aguardarUsuario();
        continue;
      }
      try { await processarFicha(); }
      catch (e) {
        if (e instanceof Cancelado) throw e;
        if (e instanceof Retomar) continue;
        dizer("erro", "Ficha não concluída: " + (e.texto || (e instanceof Tempo ? "o portal não respondeu" : e.message)));
        dizer("aviso", "Volte para a lista de fichas no portal e toque em Continuar.");
        await aguardarUsuario();
      }
    }
  }

  return {
    iniciar: async function (novos, funcao) {
      if (estado !== "ocioso") return;
      dados = novos; avisar = funcao;
      fichas = novos.fichas || 0; linhas = novos.linhas || 0;
      parou = pausado = salvando = false; liberar = null;
      estado = "abrindo";
      try {
        await entrar();
        // Pausa obrigatória: só o usuário sabe quais fichas devem ser abertas.
        dizer("aviso", "Coloque os filtros no portal e depois toque em Continuar para começar a abrir as fichas.");
        await aguardarUsuario();
        await percorrer();
      } catch (e) {
        if (e instanceof Cancelado) dizer("info", "Execução encerrada.");
        else {
          var texto = e.texto || "Execução interrompida: " + (e.message || "o portal não respondeu");
          dizer("erro", texto);
          avisar("alerta", texto);
        }
      }
      mudar("ocioso");
    },
    pausar: function () { if (estado === "executando") { pausado = true; mudar("pausado"); } },
    continuar: function (novos) {
      if (estado !== "pausado" && estado !== "aguardando") return;
      dados.modo = novos.modo; dados.valores = novos.valores;
      mudar("executando"); soltar();
    },
    parar: function () { parou = true; soltar(); }
  };
})();
