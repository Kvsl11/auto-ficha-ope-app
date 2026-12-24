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
    corpoLista: '//*[@id="maintable"]/tbody',
    proxima: '//*[@id="maintable"]/following::li[normalize-space(.)="›" or normalize-space(.)="»"][1]',
    tabela: "/html/body/div[1]/div/div/div/div[3]/div[1]/table/tbody",
    todas: "/html/body/div[1]/div/div/div/div[3]/div[1]/table/thead/tr/th[1]/label",
    campos: ['//*[@id="fazenda"]', '//*[@id="zona"]', '//*[@id="talhao"]'],
    alterar: "/html/body/div[1]/div/div/div/div[2]/form/div/div[3]/button",
    salvar: "/html/body/div[1]/div/div/div/div[3]/div[2]/button[2]",
    cancelar: "/html/body/div[1]/div/div/div/div[3]/div[2]/button[1]",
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
  var paradas, minimo, aberta, anterior;  // ver escolher()

  function dizer(nivel, texto) { avisar("log", [nivel, texto]); }
  function mudar(novo) { estado = novo; avisar("estado", novo); }
  function etapa(numero) { avisar("etapa", numero); }
  function foco(legenda) { if (legenda) avisar("foco", legenda); }
  function ficha() { avisar("ficha", Array.prototype.slice.call(arguments)); }  // para os cartões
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
   * Ponto seguro: aqui o robô obedece Assumir controle e Encerrar. Enquanto a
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

  /* Rola só a lista onde o elemento está; o scrollIntoView moveria a janela toda. */
  function rolar(e, endireitar) {
    var p = e.parentElement;
    while (p && p !== document.body && !(p.scrollHeight > p.clientHeight + 1
           && /auto|scroll/.test(getComputedStyle(p).overflowY))) p = p.parentElement;
    if (!p || p === document.body) return;
    var a = e.getBoundingClientRect(), b = p.getBoundingClientRect();
    if (a.top < b.top || a.bottom > b.top + p.clientHeight) {
      p.scrollTop += a.top - b.top - (p.clientHeight - a.height) / 2;
    }
    for (var q = p.parentElement; endireitar && q; q = q.parentElement) if (q.scrollTop) q.scrollTop = 0;
  }

  async function clicar(xpath, segundos, legenda) {
    await esperar(function () {
      var e = achar(xpath);
      if (!e || e.disabled) return false;
      rolar(e);
      e.click();
      return true;
    }, segundos);
    foco(legenda);
  }

  async function escrever(xpath, texto, segundos, legenda) {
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
    foco(legenda);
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
      if (valores[i] !== null) await escrever(X.campos[i], String(valores[i]), 10, NOMES[i] + " " + valores[i]);
    }
    await dormir(40);
    var antes = linha.textContent;
    await clicar(X.alterar, 10, "Alterar");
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

    ficha("valores", valores.map(function (v, n) { return v === null ? "" : NOMES[n] + " " + v; }).filter(Boolean));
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

  /*
   * O que identifica a ficha em cada linha da lista: as 7 primeiras colunas (até
   * a data). As outras mudam depois do ajuste. null se não dá para abrir: o
   * portal desabilita o botão Alterar de algumas.
   */
  function lerLista() {
    var corpo = achar(X.corpoLista);
    if (!corpo) return [];
    return Array.prototype.filter.call(corpo.children, function (e) { return e.tagName === "TR"; })
      .map(function (l) {
        var botao = l.cells[11] && l.cells[11].querySelector("button");
        if (!botao || botao.disabled) return null;
        return Array.prototype.slice.call(l.cells, 0, 7)
          .map(function (c) { return c.textContent.trim(); }).join("|");
      });
  }
  function temFichas() { return lerLista().some(function (t) { return t !== null; }); }
  function quantas(lista, texto) { return lista.filter(function (t) { return t === texto; }).length; }

  /*
   * Normalmente a ficha salva some e a de baixo sobe. Com o equipamento inativo
   * ela continua na lista: fica anotada em "paradas" e é pulada. A anotação é
   * pelo texto da linha, e não pela posição, para nenhuma ficha ser pulada
   * quando as outras sobem.
   */
  function escolher(lista) {
    var vistas = {};
    for (var i = minimo; i < lista.length; i++) {
      var t = lista[i];
      if (t === null) continue;
      vistas[t] = (vistas[t] || 0) + 1;
      // Se sumiram linhas iguais depois da anotação, o portal só demorou.
      var p = paradas[t];
      if (vistas[t] > (p ? p.n - Math.max(0, p.total - quantas(lista, t)) : 0)) return i;
    }
    return -1;
  }

  /* Depois de salvar: a ficha saiu da lista ou ficou parada nela? */
  async function conferirSaida(corrigidas, conteudo) {
    if (!aberta) return;
    var ultima = aberta; aberta = null;
    etapa(3);
    try { await esperar(temFichas, 20); }
    catch (e) { if (e instanceof Tempo) return; throw e; }
    var saiu = true;
    // A lista antiga pode aparecer por um instante antes de o portal atualizá-la.
    try { await esperar(function () { return temFichas() && quantas(lerLista(), ultima.texto) < ultima.iguais; }, 3); }
    catch (e) { if (!(e instanceof Tempo)) throw e; saiu = false; }
    // Abriu a mesma ficha de novo: ela estava em outra página da lista, ou o
    // texto dela mudou na lista.
    var repetida = corrigidas === 0 && anterior && anterior.indice === ultima.indice && anterior.conteudo === conteudo;
    var vezes = repetida ? anterior.vezes + 1 : 1;
    if (!saiu || repetida) {
      var p = paradas[ultima.texto];
      paradas[ultima.texto] = { n: (p ? p.n : 0) + 1, total: ultima.iguais };
      if (saiu) minimo = ultima.indice + 1;
      dizer("info", "Esta ficha continua na lista. Passando para a seguinte.");
      ficha("parada");
    } else if (paradas[ultima.texto]) {
      paradas[ultima.texto].total = ultima.iguais - 1;  // saiu uma igual às paradas
    }
    anterior = { indice: ultima.indice, conteudo: conteudo, vezes: vezes };
    if (vezes >= 4) {
      anterior = null;
      throw new Falha("a mesma ficha voltou várias vezes");
    }
  }

  /* Todas desta página já foram preenchidas: tenta a página seguinte da lista. */
  async function proximaPagina() {
    var item = achar(X.proxima);
    if (!item || item.classList.contains("disabled")) return false;
    var antes = lerLista().join("\n");
    (item.querySelector("a, button") || item).click();
    try { await esperar(function () { return temFichas() && lerLista().join("\n") !== antes; }, 20); }
    catch (e) { if (!(e instanceof Tempo)) throw e; return false; }
    minimo = 0;
    return true;
  }

  function conteudoFicha() {
    return lerLinhas().map(function (l) { return l.textContent; }).join("|");
  }

  async function processarFicha() {
    etapa(0);
    if (fichaAberta()) { dizer("info", "Continuando a ficha aberta..."); ficha("retomar", "Ficha " + (fichas + 1)); }
    else {
      dizer("info", "Abrindo a ficha " + (fichas + 1) + "...");
      await esperar(function () {
        var lista = lerLista(), i = escolher(lista);
        if (i < 0) return false;
        aberta = { texto: lista[i], indice: i, iguais: quantas(lista, lista[i]) };
        var linha = Array.prototype.filter.call(achar(X.corpoLista).children, function (e) { return e.tagName === "TR"; })[i];
        var botao = linha.cells[11].querySelector("button");
        rolar(botao, true);
        botao.click();
        return true;
      });
      var colunas = aberta.texto.split("|");  // as três últimas: equipamento, tipo e data
      ficha("abrir", colunas[4] || "Ficha " + (fichas + 1), colunas[6]);
    }
    try { await esperar(function () { return lerLinhas().length; }); }
    catch (e) { throw e instanceof Tempo ? new Falha("a tabela da ficha não carregou") : e; }
    etapa(1);
    var inicio = Date.now();
    semResposta = false;
    await dormir(100);
    var corrigidas = await corrigirLinhas();

    // A segunda página pode aparecer um pouco depois da tabela. O tempo gasto
    // corrigindo as linhas já conta para essa espera.
    var temAba = true;
    try { await esperar(function () { return achar(X.aba); }, Math.max(0, 1.5 - (Date.now() - inicio) / 1000)); }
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
    var conteudo = conteudoFicha();
    etapa(2);
    try { await clicar(X.salvar, corrigidas ? 30 : 3, "Salvar"); }
    catch (e) {
      // Sem nada para preencher, o portal pode não liberar o Salvar.
      if (e instanceof Tempo && !corrigidas && achar(X.cancelar)) {
        await clicar(X.cancelar, 30, "Cancelar");
        dizer("info", "Nada para preencher nesta ficha.");
        ficha("salva", 0, 0);
        await conferirSaida(corrigidas, conteudo);
        return;
      }
      throw e instanceof Tempo ? new Falha("não foi possível clicar em Salvar") : e;
    }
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
    ficha("salva", corrigidas, Math.round((Date.now() - inicio) / 1000));
    dizer("ok", "Ficha " + fichas + " salva em " + Math.round((Date.now() - inicio) / 1000) + " s (" + corrigidas + (corrigidas === 1 ? " correção)." : " correções)."));
    await conferirSaida(corrigidas, conteudo);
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
      try { await esperar(function () { return fichaAberta() || temFichas(); }, 20); }
      catch (e) {
        if (e instanceof Retomar) continue;
        if (!(e instanceof Tempo)) throw e;
        dizer("aviso", "Nenhuma ficha pendente na lista. Ajuste o filtro no portal e toque em Continuar, ou toque em Encerrar.");
        await aguardarUsuario();
        continue;
      }
      try {
        if (!fichaAberta() && escolher(lerLista()) < 0) {
          if (await proximaPagina()) continue;
          dizer("aviso", "As fichas que restam na lista já foram preenchidas. Ajuste o filtro no portal e toque em Continuar, ou toque em Encerrar.");
          await aguardarUsuario();
          continue;
        }
        await processarFicha();
      }
      catch (e) {
        if (e instanceof Cancelado) throw e;
        if (e instanceof Retomar) continue;
        var motivo = e.texto || (e instanceof Tempo ? "o portal não respondeu" : e.message);
        dizer("erro", "Ficha não concluída: " + motivo);
        ficha("falhou", motivo);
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
      paradas = {}; minimo = 0; aberta = anterior = null;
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
      // Com outro modo ou valores, vale a pena abrir de novo as que ficaram.
      if (novos.modo !== dados.modo || novos.valores.join() !== dados.valores.join()) paradas = {};
      minimo = 0;
      dados.modo = novos.modo; dados.valores = novos.valores;
      mudar("executando"); soltar();
    },
    parar: function () { parou = true; soltar(); }
  };
})();
