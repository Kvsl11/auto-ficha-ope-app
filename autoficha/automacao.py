"""Robô que preenche as fichas do operador no portal.

Roda em uma thread própria e nunca toca na interface: tudo o que a tela precisa
saber sai por `ao_evento(tipo, valor)`.
"""

import logging
import os
import re
import shutil
import subprocess
import threading
import time
from collections import Counter
from dataclasses import dataclass, replace

from selenium.common.exceptions import (
    JavascriptException,
    NoSuchElementException,
    NoSuchWindowException,
    StaleElementReferenceException,
    TimeoutException,
    WebDriverException,
)
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait
from urllib3.exceptions import HTTPError

from . import config, visao

log = logging.getLogger(__name__)

# Estados
OCIOSO = "ocioso"
ABRINDO = "abrindo"
EXECUTANDO = "executando"
PAUSADO = "pausado"
AGUARDANDO = "aguardando"
PARANDO = "parando"

# Modos
ZERADAS = "zeradas"  # usa os valores digitados na tela
PARCIAIS = "parciais"  # copia os valores das linhas vizinhas

# Endereços dos elementos no portal
X_USUARIO = "/html/body/div[1]/div/div/div/div/form/fieldset/section[1]/label[2]/input"
X_SENHA = "/html/body/div[1]/div/div/div/div/form/fieldset/section[2]/label[2]/input"
X_LOGIN = "/html/body/div[1]/div/div/div/div/form/footer/button"
X_FERRAMENTAS = '//*[@id="left-panel"]/div/nav/ul/li[10]/a'
X_FICHA_OPERADOR = '//*[@id="left-panel"]/div/nav/ul/li[10]/ul/li[1]/a'
X_LISTA = '//*[@id="maintable"]'
X_CORPO_LISTA = '//*[@id="maintable"]/tbody'
X_PROXIMA = (
    '//*[@id="maintable"]/following::li'
    '[normalize-space(.)="›" or normalize-space(.)="»"][1]'
)
X_TABELA = "/html/body/div[1]/div/div/div/div[3]/div[1]/table/tbody"
X_SELECIONAR_TODAS = (
    "/html/body/div[1]/div/div/div/div[3]/div[1]/table/thead/tr/th[1]/label"
)
X_SELECIONAR_LINHA = ".//input[@type='checkbox']"
X_CAMPOS = ('//*[@id="fazenda"]', '//*[@id="zona"]', '//*[@id="talhao"]')
X_ALTERAR = "/html/body/div[1]/div/div/div/div[2]/form/div/div[3]/button"
X_SALVAR = "/html/body/div[1]/div/div/div/div[3]/div[2]/button[2]"
X_CANCELAR = "/html/body/div[1]/div/div/div/div[3]/div[2]/button[1]"
X_ABA = "/html/body/div[1]/div/div/div/div[3]/div[1]/nav/span/ul/li[3]/a"
CSS_ANIMACAO = "div.router-animation-container"

ETAPAS = ("Abrir a ficha", "Preencher as linhas", "Salvar", "Voltar para a lista")
NOMES = ("Fazenda", "Zona", "Talhão")
COLUNAS = (4, 5, 6)

# Mostra o elemento rolando só a lista onde ele está. O scrollIntoView rola também
# a janela das fichas, que sobe e fica presa no alto da tela.
JS_ROLAR = """
const e = arguments[0];
let p = e.parentElement;
while (p && p !== document.body && !(p.scrollHeight > p.clientHeight + 1
       && /auto|scroll/.test(getComputedStyle(p).overflowY))) p = p.parentElement;
if (p && p !== document.body) {
  const a = e.getBoundingClientRect(), b = p.getBoundingClientRect();
  if (a.top < b.top || a.bottom > b.top + p.clientHeight)
    p.scrollTop += a.top - b.top - (p.clientHeight - a.height) / 2;
}
"""
JS_CLICAR = JS_ROLAR + "e.click();"
# Desfaz a rolagem de tudo o que está em volta da lista.
JS_ENDIREITAR = """
for (let q = p && p.parentElement; q; q = q.parentElement) if (q.scrollTop) q.scrollTop = 0;
"""

# Um mouse desenhado por cima da página, para quem está vendo o Chrome acompanhar.
# Não recebe cliques e some sozinho quando o robô para. O robô nunca espera por ele:
# cada ação entra numa fila, e o cursor passa por elas no ritmo dele.
JS_MOUSE = """
const legenda = arguments[1];
let m = document.getElementById('autofix-mouse');
if (!m) {
  m = document.createElement('div');
  m.id = 'autofix-mouse';
  m.style.cssText = 'position:fixed;left:0;top:0;z-index:2147483647;pointer-events:none;opacity:0';
  const raiz = m.attachShadow({mode: 'open'}), estilo = new CSSStyleSheet();
  // Assim funciona mesmo que o portal proíba estilos escritos na página.
  estilo.replaceSync(`
    svg{position:absolute;overflow:visible;opacity:0;fill:#fff;stroke:#1C2B29;stroke-width:1.8;
      stroke-linejoin:round;stroke-linecap:round;filter:drop-shadow(0 2px 3px rgba(0,0,0,.35))}
    i{position:absolute;left:-17px;top:-17px;width:34px;height:34px;border-radius:50%;background:#2F7A72;opacity:0}
    b{position:absolute;left:22px;top:24px;padding:5px 11px;border-radius:4px 12px 12px 12px;background:#2F7A72;
      color:#fff;font:600 14px/1.3 'Segoe UI',Arial,sans-serif;white-space:nowrap;box-shadow:0 3px 10px rgba(0,0,0,.25)}
    b.esq{left:auto;right:8px;border-radius:12px 4px 12px 12px} b:empty{display:none}
    .seta{left:-3px;top:-2px;width:26px;height:32px}.mao{left:-11px;top:-3px;width:26px;height:32px}
    .texto{left:-10px;top:-14px;width:20px;height:28px}
    .em-seta .seta,.em-mao .mao,.em-texto .texto{opacity:1}`);
  raiz.adoptedStyleSheets = [estilo];
  const traco = 'M4 2h2.5c2.3 0 3.5 1.2 3.5 3v18c0 1.8-1.2 3-3.5 3H4M16 2h-2.5c-2.3 0-3.5 1.2-3.5 3'
    + 'M16 26h-2.5c-2.3 0-3.5-1.2-3.5-3';
  raiz.innerHTML = `<i></i><div class="em-seta">
    <svg class="seta" viewBox="0 0 26 32"><path d="M3 2v23l6-5.5 4 9 4.2-1.9-3.9-8.800H22z"/></svg>
    <svg class="mao" viewBox="0 0 26 32"><path d="M8.5 5a2.2 2.2 0 0 1 4.4 0v8a2 2 0 0 1 3.9-.2v1a1.9 1.9 0
      0 1 3.7 0v1.200a1.8 1.8 0 0 1 3.5.3V21c0 5.2-2.8 8.5-7.7 8.500h-2.300c-2.9 0-4.7-1.2-6.2-3.600L3.2
      19.300c-1.3-2.1 1.2-3.9 2.9-2.300l2.4 2.300z"/><path d="M12.9 13v4M16.8 13.800v3.400M20.5 15v2.6" fill="none"/></svg>
    <svg class="texto" viewBox="0 0 20 28"><g fill="none"><path stroke="#fff" stroke-width="5"
      d="${traco}"/><path stroke-width="2" d="${traco}"/></g></svg></div><b></b>`;
  m.style.transform = `translate(${innerWidth / 2}px, ${innerHeight / 2}px)`;
  document.documentElement.append(m);
  m.getBoundingClientRect();
}
const r = e.getBoundingClientRect(), dentro = (v, max) => Math.min(Math.max(v, 8), max - 40);
const x = dentro(r.left + Math.min(r.width / 2, 60), innerWidth), y = dentro(r.top + r.height * .6, innerHeight);
const fila = m.fila = m.fila || [];
const botoes = ['button', 'submit', 'reset', 'checkbox', 'radio', 'file', 'image'];
const forma = e.tagName === 'TEXTAREA' || e.tagName === 'INPUT' && !botoes.includes(e.type) ? 'texto'
  : e.closest('button, a, label, input, select, [onclick]') || getComputedStyle(e).cursor === 'pointer'
  ? 'mao' : 'seta';
fila.push([x, y, legenda, forma]);
function andar() {
  const passo = fila.shift();
  if (!passo) { m.andando = false; return; }
  m.andando = true;
  const [x, y, legenda, forma] = passo, tempo = Math.max(90, 190 - 40 * fila.length);
  m.style.transition = `transform ${tempo}ms cubic-bezier(.3,.1,.2,1), opacity .15s`;
  m.style.opacity = 1;
  m.style.transform = `translate(${x}px, ${y}px)`;
  const desenho = m.shadowRoot.querySelector('div');
  // Flecha no caminho e, ao chegar, a forma certa. Em ações seguidas não dá tempo de
  // ver a troca: já sai com a forma do próximo lugar.
  if (!fila.length && desenho.className !== 'em-' + forma) desenho.className = 'em-seta';
  else desenho.className = 'em-' + forma;
  setTimeout(() => { desenho.className = 'em-' + forma; }, tempo * .5);
  const balao = m.shadowRoot.querySelector('b');
  balao.textContent = legenda;
  balao.className = x > innerWidth - 220 ? 'esq' : '';
  setTimeout(() => {
    m.shadowRoot.querySelector('i').animate(
      [{opacity: .55, transform: 'scale(.2)'}, {opacity: 0, transform: 'scale(1.3)'}], 380);
    andar();
  }, tempo + 20);
}
if (!m.andando) andar();
clearTimeout(window.autofixMouse);
window.autofixMouse = setTimeout(() => { m.style.opacity = 0; }, 2500);
"""


class Cancelado(Exception):
    """O usuário pediu para parar."""


class FalhaLogin(Exception):
    pass


class FalhaFicha(Exception):
    """Algo na ficha não pôde ser feito; o usuário decide se tenta de novo."""


@dataclass(frozen=True)
class Dados:
    usuario: str = ""
    senha: str = ""
    modo: str = ZERADAS
    fazenda: str = ""
    zona: str = ""
    talhao: str = ""
    segundo_plano: bool = False

    @property
    def valores(self):
        return (self.fazenda, self.zona, self.talhao)


def validar(dados):
    """Devolve a mensagem do primeiro problema, ou None se estiver tudo certo."""
    if not dados.usuario or not dados.senha:
        return "Informe o usuário e a senha do portal."
    return validar_valores(dados)


def validar_valores(dados):
    for nome, valor in zip(NOMES, dados.valores):
        if valor and not re.fullmatch(r"[0-9]+", valor):
            return f"{nome} deve conter apenas números."
    if dados.modo == ZERADAS and not any(dados.valores):
        return (
            "No modo Zeradas, preencha pelo menos um campo entre "
            "Fazenda, Zona e Talhão."
        )
    return None


def ler_numero(texto):
    """Converte o texto da célula; None se vazia ou não numérica."""
    texto = re.sub(r"\s+", "", texto or "")
    if "," in texto and "." not in texto:
        texto = texto.replace(",", ".")
    try:
        return float(texto)
    except ValueError:
        return None


def vizinho_preenchido(valores, atual):
    """Valor > 0 mais próximo: primeiro para cima, depois para baixo."""
    for i in [*range(atual - 1, -1, -1), *range(atual + 1, len(valores))]:
        if valores[i] is not None and valores[i] > 0:
            return valores[i]
    return None


class Automacao:
    def __init__(self, ao_evento, url=config.URL_PORTAL, criar_driver=None):
        self._ao_evento = ao_evento
        self._url = url
        self._criar_driver = criar_driver or abrir_chrome
        self._dados = Dados()
        self._driver = None
        self._thread = None
        self._parar = threading.Event()
        self._liberado = threading.Event()  # desligado = pausado
        self.mostrar_mouse = True  # só com o Chrome à vista
        self.visao = None  # ligação que mostra o Chrome dentro do app
        self.estado = OCIOSO
        self.fichas = 0
        self.linhas = 0

    # ---- comandos chamados pela interface ----

    @property
    def ativo(self):
        return self._thread is not None and self._thread.is_alive()

    def iniciar(self, dados):
        if self.ativo:
            return
        self._dados = dados
        self._parar.clear()
        self._liberado.set()
        self.fichas = self.linhas = 0
        self._contadores()
        self._mudar_estado(ABRINDO)
        self._thread = threading.Thread(target=self._executar, daemon=True)
        self._thread.start()

    def pausar(self):
        if self.estado == EXECUTANDO:
            self._liberado.clear()
            self._mudar_estado(PAUSADO)

    def continuar(self, dados):
        """Retoma usando os valores que estão na tela agora."""
        if self.estado in (PAUSADO, AGUARDANDO):
            self._dados = replace(
                dados, usuario=self._dados.usuario, senha=self._dados.senha
            )
            self._mudar_estado(EXECUTANDO)
            self._liberado.set()

    def parar(self):
        if self.ativo:
            self._mudar_estado(PARANDO)
            self._parar.set()
            self._liberado.set()

    def encerrar(self, espera=8):
        """Usado ao fechar o app: para tudo e fecha o navegador."""
        self.parar()
        if self._thread:
            self._thread.join(espera)
        self._fechar_driver()

    # ---- comunicação ----

    def _dizer(self, nivel, texto):
        log.info("[%s] %s", nivel, texto)
        self._ao_evento("log", (nivel, texto))

    def _mudar_estado(self, estado):
        if self._parar.is_set() and estado != OCIOSO:
            return  # depois de Encerrar, o único próximo estado é ocioso
        self.estado = estado
        self._ao_evento("estado", estado)

    def _contadores(self):
        self._ao_evento("contadores", (self.fichas, self.linhas))

    def _etapa(self, numero):
        """Posição em ETAPAS."""
        self._ao_evento("etapa", numero)

    def _ficha(self, acao, *dados):
        """O que aconteceu com a ficha atual, para a lista de fichas."""
        self._ao_evento("ficha", (acao, *dados))

    def _foco(self, legenda):
        """O que o robô acabou de escrever ou clicar, para a tela mostrar."""
        self._ao_evento("foco", legenda)

    # ---- controle ----

    def _ponto(self):
        """Ponto seguro: aqui o robô obedece Pausar e Encerrar."""
        if self._parar.is_set():
            raise Cancelado
        if not self._liberado.is_set():
            self._dizer("info", "Execução pausada.")
            self._liberado.wait()
            if self._parar.is_set():
                raise Cancelado
            self._dizer("info", "Execução retomada.")

    def _aguardar_usuario(self):
        self._liberado.clear()
        # Um Encerrar que chegou antes do clear() não pode ficar preso aqui.
        if not self._parar.is_set():
            self._mudar_estado(AGUARDANDO)
            self._liberado.wait()
        if self._parar.is_set():
            raise Cancelado

    def _dormir(self, segundos):
        if self._parar.wait(segundos):
            raise Cancelado

    def _esperar(self, condicao, segundos=30):
        def verificar(driver):
            if self._parar.is_set():
                raise Cancelado
            return condicao(driver)

        return WebDriverWait(
            self._driver,
            segundos,
            poll_frequency=0.1,
            ignored_exceptions=[NoSuchElementException, StaleElementReferenceException],
        ).until(verificar)

    # ---- ações na página ----

    # O portal redesenha pedaços da tela a qualquer momento. Por isso achar o
    # elemento e agir ficam dentro da mesma espera: se ele for trocado no meio,
    # _esperar ignora o erro e tudo é refeito com o elemento novo.

    def _mouse(self, elemento, legenda="", rolar=JS_ROLAR):
        """Mostra o mouse indo ao elemento, sem esperar, se alguém vê o Chrome."""
        if not (self.mostrar_mouse and self.visao and self.visao.visivel):
            return False
        try:
            self._driver.execute_script(rolar + JS_MOUSE, elemento, legenda)
        except JavascriptException:  # é só enfeite: o trabalho continua sem ele
            log.warning("Cursor não desenhado", exc_info=True)
            self.mostrar_mouse = False
            return False
        return True

    def _clicar(self, xpath, segundos=30, legenda=""):
        """Clique por JavaScript: funciona mesmo com algo cobrindo o botão."""

        def clicar(driver):
            elemento = driver.find_element(By.XPATH, xpath)
            self._mouse(elemento, legenda)
            driver.execute_script(JS_CLICAR, elemento)
            return True

        self._esperar(clicar, segundos)
        self._foco(legenda)

    def _clicar_liberado(self, xpath, segundos=30, legenda=""):
        """Clique normal, só quando o botão está visível e habilitado."""

        def clicar(driver):
            elemento = EC.element_to_be_clickable((By.XPATH, xpath))(driver)
            if not elemento:
                return False
            self._mouse(elemento, legenda)
            elemento.click()
            return True

        self._esperar(clicar, segundos)
        self._foco(legenda)

    def _escrever(self, xpath, texto, segundos=30, legenda=""):
        def escrever(driver):
            campo = driver.find_element(By.XPATH, xpath)
            if not campo.is_displayed():
                return False
            self._mouse(campo, legenda)
            campo.clear()
            campo.send_keys(texto)
            return True

        self._esperar(escrever, segundos)
        self._foco(legenda)

    def _pagina_pronta(self):
        self._esperar(
            lambda d: d.execute_script("return document.readyState") == "complete"
        )

    # ---- fluxo ----

    def _executar(self):
        try:
            self._dizer("info", "Abrindo o Chrome...")
            self._driver = self._criar_driver(self._dados, self._dizer, self._parar)
            self._ligar_visao()
            self._paradas = {}  # ver _escolher
            self._minimo = 0
            self._anterior = None
            self._vezes = 0
            self._dados_paradas = self._dados
            self._entrar()
            self._aguardar_filtros()
            self._percorrer_fichas()
        except Cancelado:
            self._dizer("info", "Execução encerrada pelo usuário.")
        except FalhaLogin as erro:
            self._dizer("erro", str(erro))
            self._ao_evento("alerta", str(erro))
        except Exception as erro:
            log.exception("Execução interrompida")
            if self._parar.is_set():
                self._dizer("info", "Execução encerrada pelo usuário.")
            elif navegador_fechado(erro):
                self._dizer("erro", "O Chrome foi fechado. Clique em Iniciar para abrir de novo.")
            else:
                texto = f"Execução interrompida: {resumo(erro)}"
                self._dizer("erro", texto)
                self._ao_evento("alerta", texto)
        finally:
            self._fechar_driver()
            self._mudar_estado(OCIOSO)

    def _ligar_visao(self):
        try:
            self.visao = visao.Visao(
                self._driver.capabilities["goog:chromeOptions"]["debuggerAddress"],
                self._driver.current_window_handle,
            )
            self.visao.mostrar(not self._dados.segundo_plano)
            self._ao_evento("visao", self.visao)
        except Exception:
            log.warning("Sem imagem ao vivo do Chrome", exc_info=True)
            if self.visao:
                self.visao.fechar()
                self.visao = None
            if self._dados.segundo_plano:
                self._dizer("aviso", "O segundo plano não funcionou. O Chrome ficará visível.")
            try:
                self._driver.maximize_window()
            except WebDriverException:
                log.debug("Não foi possível maximizar", exc_info=True)

    def _fechar_driver(self):
        ligada, self.visao = self.visao, None
        if ligada:
            self._ao_evento("visao", None)
            ligada.fechar()
        driver, self._driver = self._driver, None
        if driver:
            try:
                driver.quit()
            except Exception:
                log.debug("Chrome já estava fechado", exc_info=True)

    def _entrar(self):
        self._dizer("info", "Acessando o portal...")
        self._driver.get(self._url)
        self._dormir(1)
        self._pagina_pronta()
        try:
            self._escrever(X_USUARIO, self._dados.usuario, legenda="Usuário")
            self._escrever(X_SENHA, self._dados.senha, legenda="Senha")
            self._clicar(X_LOGIN, legenda="Entrar")
        except TimeoutException:
            raise FalhaLogin(
                "A tela de login do portal não apareceu. Verifique a internet."
            ) from None
        try:
            self._abrir_lista()
        except TimeoutException:
            raise FalhaLogin(
                "O portal não liberou o acesso. Confira o usuário e a senha."
            ) from None
        self._dizer("ok", "Login realizado.")

    def _abrir_lista(self):
        # Logo após o login o menu ainda está sendo montado e o clique pode se
        # perder, ou a lista abrir e sumir. Só segue quando ela continuar aberta.
        for _ in range(4):
            endereco = self._driver.current_url

            def abriu(driver):
                return driver.current_url != endereco or driver.find_elements(By.XPATH, X_LISTA)

            self._clicar(X_FERRAMENTAS, legenda="Menu")
            self._clicar(X_FICHA_OPERADOR, legenda="Ficha do operador")
            try:
                self._esperar(abriu, 4)
            except TimeoutException:
                pass
            self._dormir(1)
            if abriu(self._driver):
                return

    def _aguardar_filtros(self):
        """Pausa obrigatória: só o usuário sabe quais fichas devem ser abertas."""
        self._dizer(
            "aviso",
            "Coloque os filtros no portal e depois clique em Continuar "
            "para começar a abrir as fichas.",
        )
        self._aguardar_usuario()

    def _percorrer_fichas(self):
        while True:
            self._ponto()
            try:
                self._esperar(lambda _d: any(self._ler_lista()), 20)
            except TimeoutException:
                self._dizer(
                    "aviso",
                    "Nenhuma ficha pendente na lista. Ajuste o filtro no portal e "
                    "clique em Continuar, ou clique em Encerrar.",
                )
                self._aguardar_usuario()
                continue

            try:
                if self._escolher(self._ler_lista()) is None:
                    if self._proxima_pagina():
                        continue
                    self._dizer(
                        "aviso",
                        "As fichas que restam na lista já foram preenchidas. Ajuste o "
                        "filtro no portal e clique em Continuar, ou clique em Encerrar.",
                    )
                    self._aguardar_usuario()
                    continue
                self._processar_ficha()
            except (FalhaFicha, WebDriverException) as erro:
                if navegador_fechado(erro):
                    raise
                self._dizer("erro", f"Ficha não concluída: {resumo(erro)}")
                self._ficha("falhou", resumo(erro))
                self._dizer(
                    "aviso",
                    "Volte para a lista de fichas no Chrome e clique em Continuar.",
                )
                self._aguardar_usuario()

    def _ler_lista(self):
        """O que identifica a ficha em cada linha da lista.

        São as 7 primeiras colunas (até a data); as outras mudam depois do
        ajuste. None se não dá para abrir: o portal desabilita o botão Alterar
        de algumas.
        """
        return self._driver.execute_script(
            "const t = document.evaluate(arguments[0], document, null, 9, null)"
            ".singleNodeValue;"
            "return t ? [...t.children].filter(l => l.tagName === 'TR').map(l =>"
            " l.cells[11] && l.cells[11].querySelector('button:enabled')"
            " ? [...l.cells].slice(0, 7).map(c => c.textContent.trim()).join('|')"
            " : null) : [];",
            X_CORPO_LISTA,
        )

    def _escolher(self, lista):
        """Posição da primeira ficha ainda não preenchida, ou None.

        Normalmente a ficha salva some e a de baixo sobe. Com o equipamento
        inativo ela continua na lista: fica anotada em _paradas e é pulada. A
        anotação é pelo texto da linha, e não pela posição, para nenhuma ficha
        ser pulada quando as outras sobem.
        """
        if self._dados != self._dados_paradas:
            # Com outro modo ou valores, vale a pena abrir de novo as que ficaram.
            self._paradas.clear()
            self._minimo = 0
            self._dados_paradas = self._dados
        vistas = Counter()
        for indice, texto in enumerate(lista):
            if texto is None or indice < self._minimo:
                continue
            vistas[texto] += 1
            quantas, total = self._paradas.get(texto, (0, 0))
            # Se sumiram linhas iguais depois da anotação, o portal só demorou.
            if vistas[texto] > quantas - max(0, total - lista.count(texto)):
                return indice
        return None

    def _abrir_ficha(self):
        def abrir(driver):
            lista = self._ler_lista()
            indice = self._escolher(lista)
            if indice is None:
                return False
            botao = driver.find_element(
                By.XPATH, f"{X_CORPO_LISTA}/tr[{indice + 1}]/td[12]//button"
            )
            self._mouse(botao, "Abrir ficha", JS_ROLAR + JS_ENDIREITAR)
            driver.execute_script(JS_CLICAR + JS_ENDIREITAR, botao)
            self._foco("Abrir ficha")
            return lista[indice], indice, lista.count(lista[indice])

        return self._esperar(abrir)

    def _conferir_saida(self, texto, indice, iguais, corrigidas, conteudo):
        """Depois de salvar: a ficha saiu da lista ou ficou parada nela?"""
        self._etapa(3)
        try:
            self._esperar(lambda _d: any(self._ler_lista()), 20)
        except TimeoutException:
            return

        def saiu(_driver):
            lista = self._ler_lista()
            return any(lista) and lista.count(texto) < iguais

        # Abriu a mesma ficha de novo: ela estava em outra página da lista, ou o
        # texto dela mudou na lista.
        repetida = not corrigidas and self._anterior == (indice, conteudo)
        self._vezes = self._vezes + 1 if repetida else 1
        self._anterior = (indice, conteudo)
        parada = repetida
        try:
            # A lista antiga pode aparecer um instante antes de ser atualizada.
            self._esperar(saiu, 3)
            if repetida:
                self._minimo = indice + 1
        except TimeoutException:
            parada = True
        if parada:
            self._paradas[texto] = (self._paradas.get(texto, (0, 0))[0] + 1, iguais)
            self._dizer("info", "Esta ficha continua na lista. Passando para a seguinte.")
            self._ficha("parada")
        elif texto in self._paradas:  # saiu uma igual às que ficaram paradas
            self._paradas[texto] = (self._paradas[texto][0], iguais - 1)
        if self._vezes >= 4:
            self._anterior = None
            raise FalhaFicha("a mesma ficha voltou várias vezes")

    def _proxima_pagina(self):
        """Todas desta página já foram preenchidas: tenta a página seguinte."""
        itens = self._driver.find_elements(By.XPATH, X_PROXIMA)
        if not itens or "disabled" in (itens[0].get_attribute("class") or "").split():
            return False
        antes = self._ler_lista()
        self._driver.execute_script(
            "(arguments[0].querySelector('a, button') || arguments[0]).click();", itens[0]
        )

        def mudou(_driver):
            lista = self._ler_lista()
            return any(lista) and lista != antes

        try:
            self._esperar(mudou, 20)
        except TimeoutException:
            return False
        self._minimo = 0
        return True

    def _processar_ficha(self):
        self._etapa(0)
        self._dizer("info", f"Abrindo a ficha {self.fichas + 1}...")
        ficha = self._abrir_ficha()
        colunas = ficha[0].split("|")  # as três últimas: equipamento, tipo e data
        self._ficha("abrir", colunas[-3] or f"Ficha {self.fichas + 1}", colunas[-1])
        self._pagina_pronta()
        try:
            self._esperar(lambda d: d.find_elements(By.XPATH, X_TABELA + "/tr"))
        except TimeoutException:
            raise FalhaFicha("a tabela da ficha não carregou") from None

        self._etapa(1)
        aberta = time.monotonic()
        self._sem_resposta = False
        corrigidas = self._corrigir_linhas()
        if self._abrir_segunda_aba(aberta):
            corrigidas += self._corrigir_linhas()

        self._ponto()
        conteudo = self._ler_tabela()
        self._etapa(2)
        try:
            self._clicar_liberado(X_SALVAR, 30 if corrigidas else 3, "Salvar")
        except (TimeoutException, WebDriverException) as erro:
            if navegador_fechado(erro):
                raise
            # Sem nada para preencher, o portal pode não liberar o Salvar.
            if not corrigidas and self._driver.find_elements(By.XPATH, X_CANCELAR):
                self._clicar(X_CANCELAR, legenda="Cancelar")
                self._dizer("info", "Nada para preencher nesta ficha.")
                self._ficha("salva", 0, time.monotonic() - aberta)
                self._conferir_saida(*ficha, corrigidas, conteudo)
                return
            raise FalhaFicha("não foi possível clicar em Salvar") from erro
        self._esperar_salvar()

        self.fichas += 1
        self._contadores()
        self._ficha("salva", corrigidas, time.monotonic() - aberta)
        self._dizer(
            "ok",
            f"Ficha {self.fichas} salva em {time.monotonic() - aberta:.0f} s "
            f"({corrigidas} {'correção' if corrigidas == 1 else 'correções'}).",
        )
        self._conferir_saida(*ficha, corrigidas, conteudo)

    def _linhas(self):
        return self._driver.find_elements(By.XPATH, X_TABELA + "/tr")

    def _ler_tabela(self):
        """Texto de todas as células de uma vez: bem mais rápido que uma a uma."""
        return self._driver.execute_script(
            "const t = document.evaluate(arguments[0], document, null, 9, null)"
            ".singleNodeValue;"
            "return t ? [...t.children].filter(l => l.tagName === 'TR')"
            ".map(l => [...l.cells].map(c => c.innerText)) : [];",
            X_TABELA,
        )

    def _corrigir_linhas(self):
        corrigidas = 0
        for indice in range(len(self._ler_tabela())):
            for tentativa in range(3):
                self._ponto()
                try:
                    corrigidas += self._corrigir_linha(indice)
                    break
                except StaleElementReferenceException:
                    # O portal redesenhou a tabela: lê a linha de novo.
                    self._dormir(0.5)
                except TimeoutException:
                    raise FalhaFicha(
                        f"não foi possível alterar a linha {indice + 1}"
                    ) from None
                except NoSuchElementException:
                    raise FalhaFicha(
                        f"um campo não foi encontrado na linha {indice + 1}"
                    ) from None
            else:
                raise FalhaFicha(f"a linha {indice + 1} não parou de mudar")
        return corrigidas

    def _corrigir_linha(self, indice):
        tabela = self._ler_tabela()
        if indice >= len(tabela) or len(tabela[indice]) < 7:
            return 0
        antes = tabela[indice]
        zeros = [ler_numero(antes[c]) == 0 for c in COLUNAS]
        if not any(zeros):
            return 0

        zeradas = self._dados.modo == ZERADAS
        # Em "Zeradas" o portal aplica os valores à tabela inteira de uma vez.
        celula = self._linhas()[indice].find_element(By.TAG_NAME, "td")
        caixa = celula.find_element(
            By.XPATH, X_SELECIONAR_TODAS if zeradas else X_SELECIONAR_LINHA
        )
        if not (caixa.is_displayed() and caixa.is_enabled()):
            self._dizer("aviso", f"Linha {indice + 1}: não foi possível selecionar.")
            return 0

        if zeradas:
            valores = [int(v) if v else None for v in self._dados.valores]
        else:
            valores = [self._valor_vizinho(tabela, c, indice) for c in COLUNAS]
            if not any(valores):
                self._dizer(
                    "aviso", f"Linha {indice + 1}: nenhuma linha vizinha com valores."
                )
                return 0

        # Sem valor para as colunas zeradas, alterar não mudaria nada nesta linha.
        if not any(zero and valor for zero, valor in zip(zeros, valores)):
            return 0

        if not caixa.is_selected():
            self._mouse(caixa, "Selecionar")
            caixa.click()
        for nome, xpath, valor in zip(NOMES, X_CAMPOS, valores):
            if valor is not None:
                self._escrever(xpath, str(valor), 10, f"{nome} {valor}")
        self._esperar(EC.element_to_be_clickable((By.XPATH, X_ALTERAR)), 10)
        self._clicar(X_ALTERAR, 10, "Alterar")

        # Sem esperar o portal redesenhar, a próxima linha ainda pareceria zerada
        # e o mesmo trabalho seria repetido.
        def mudou(_driver):
            tabela = self._ler_tabela()
            return indice >= len(tabela) or tabela[indice] != antes

        try:
            self._esperar(mudou, 0.5 if self._sem_resposta else 3)
        except TimeoutException:
            self._sem_resposta = True  # não espera tudo isso de novo nas próximas
            self._dizer(
                "aviso",
                f"Linha {indice + 1}: o portal não mostrou a alteração. Confira esta ficha.",
            )

        self._ficha(
            "valores", [(n, v) for n, v in zip(NOMES, valores) if v is not None]
        )
        self.linhas += 1
        self._contadores()
        descricao = ", ".join(
            f"{nome} {valor}" for nome, valor in zip(NOMES, valores) if valor is not None
        )
        self._dizer("ok", f"Linha {indice + 1}: {descricao}")
        return 1

    def _valor_vizinho(self, tabela, coluna, indice):
        valores = [
            ler_numero(linha[coluna]) if coluna < len(linha) else None
            for linha in tabela
        ]
        achado = vizinho_preenchido(valores, indice)
        return None if achado is None else int(achado)

    def _abrir_segunda_aba(self, aberta):
        # A segunda página pode aparecer um pouco depois da tabela. O tempo gasto
        # corrigindo as linhas já conta para essa espera.
        falta = max(0, 1.5 - (time.monotonic() - aberta))
        try:
            self._esperar(EC.element_to_be_clickable((By.XPATH, X_ABA)), falta)
        except TimeoutException:
            return False
        item = self._driver.find_element(By.XPATH, X_ABA + "/..")
        if "disabled" in (item.get_attribute("class") or "").split():
            return False
        primeira = self._ler_tabela()
        self._clicar_liberado(X_ABA, legenda="Segunda página")
        # Páginas com linhas iguais não mudam o texto: nesse caso, segue após 1 s.
        try:
            self._esperar(lambda _d: self._ler_tabela() != primeira, 1)
        except TimeoutException:
            pass
        self._esperar(lambda _d: self._ler_tabela())
        return True

    def _esperar_salvar(self):
        """Espera o portal sair da ficha e terminar a animação de tela."""

        def animando(driver):
            return driver.execute_script(
                "const e = document.querySelector(arguments[0]);"
                "return !!e && e.classList.contains('active')"
                " && getComputedStyle(e).overflow === 'hidden';",
                CSS_ANIMACAO,
            )

        def saiu_da_ficha(driver):
            return animando(driver) or not driver.find_elements(By.XPATH, X_CAMPOS[0])

        try:
            self._esperar(saiu_da_ficha)
            self._esperar(lambda d: not animando(d))
        except TimeoutException:
            raise FalhaFicha("o portal não confirmou o salvamento") from None


def resumo(erro):
    texto = str(getattr(erro, "msg", None) or erro).strip()
    return texto.splitlines()[0][:200] if texto else type(erro).__name__


def navegador_fechado(erro):
    # Os dois últimos: o programa que controla o Chrome parou de responder.
    if isinstance(erro, (NoSuchWindowException, ConnectionError, HTTPError)):
        return True
    texto = str(erro).lower()
    return any(
        trecho in texto
        for trecho in (
            "invalid session id",
            "disconnected",
            "not connected to devtools",
            "connection refused",
            "max retries exceeded",
        )
    )


# ---- abertura do Chrome ----


def _versao_pelo_programa():
    import undetected_chromedriver as uc

    try:
        saida = subprocess.run(
            [uc.find_chrome_executable(), "--version"],
            capture_output=True,
            text=True,
            timeout=15,
        ).stdout
        return int(re.search(r"(\d+)\.\d", saida)[1])
    except (OSError, TypeError, subprocess.TimeoutExpired):
        return None


def versao_do_chrome():
    """Versão principal do Chrome instalado, ou None."""
    if not config.WINDOWS:
        return _versao_pelo_programa()
    import winreg

    for raiz in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            with winreg.OpenKey(raiz, r"Software\Google\Chrome\BLBeacon") as chave:
                return int(winreg.QueryValueEx(chave, "version")[0].split(".")[0])
        except (OSError, ValueError):
            continue
    return None


def _limpar_driver_antigo():
    if not config.WINDOWS:
        return
    subprocess.run(
        ["taskkill", "/f", "/im", "undetected_chromedriver.exe", "/t"],
        capture_output=True,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    shutil.rmtree(
        os.path.join(os.environ.get("APPDATA", ""), "undetected_chromedriver"),
        ignore_errors=True,
    )


def _opcoes(classe, dados):
    # Cria sempre um objeto novo: o driver recusa opções já usadas.
    opcoes = classe()
    argumentos = [
        "--disable-gpu",
        "--no-sandbox",
        "--disable-dev-shm-usage",
        "--force-device-scale-factor=1",
        *visao.ARGUMENTOS,
    ]
    if dados.segundo_plano:  # já nasce escondido, sem piscar na tela
        largura, altura = visao.TAMANHO
        argumentos += [f"--window-size={largura},{altura}", f"--window-position={visao.FORA},0"]
    else:
        argumentos += ["--window-size=1920,1080", "--start-maximized"]
    for argumento in argumentos:
        opcoes.add_argument(argumento)
    return opcoes


def abrir_chrome(dados, dizer, parar):
    import undetected_chromedriver as uc
    from selenium import webdriver

    versao = versao_do_chrome()
    if versao:
        dizer("info", f"Chrome {versao} encontrado.")

    def principal():
        return uc.Chrome(
            options=_opcoes(uc.ChromeOptions, dados), version_main=versao
        )

    def reserva():
        return webdriver.Chrome(options=_opcoes(webdriver.ChromeOptions, dados))

    # No Mac, só o driver padrão tem versão para processadores Apple.
    ordem = (reserva, reserva, principal) if config.MAC else (principal, principal, reserva)
    ultimo = None
    for numero, abrir in enumerate(ordem, start=1):
        if parar.is_set():
            raise Cancelado
        try:
            _limpar_driver_antigo()
            driver = abrir()
            time.sleep(1)
            driver.switch_to.window(driver.window_handles[0])
            return driver
        except Exception as erro:
            log.exception("Tentativa %s de abrir o Chrome falhou", numero)
            dizer("aviso", f"Chrome não abriu (tentativa {numero} de 3): {resumo(erro)}")
            ultimo = erro
            time.sleep(2)
    raise RuntimeError(
        f"Não foi possível abrir o Chrome. Ele está instalado? Detalhe: {resumo(ultimo)}"
    )
