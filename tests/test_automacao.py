import queue
import threading
import time
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace

import pytest
from selenium import webdriver
from selenium.common.exceptions import JavascriptException

from autoficha import automacao
from autoficha.automacao import Automacao, Dados

DADOS = Dados("user", "certa", automacao.ZERADAS, "7", "8", "9", False)


@pytest.fixture(scope="module")
def portal():
    class Silencioso(SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass

    servidor = ThreadingHTTPServer(
        ("127.0.0.1", 0), partial(Silencioso, directory=str(Path(__file__).parent))
    )
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{servidor.server_port}/portal_falso.html"
    servidor.shutdown()


class Execucao:
    def __init__(self, url):
        self.eventos = queue.Queue()
        self.logs = []
        self.alertas = []
        self.robo = Automacao(self._evento, url, self._chrome)

    def _evento(self, tipo, valor):
        if tipo == "log":
            self.logs.append(valor[1])
        elif tipo == "alerta":
            self.alertas.append(valor)

    def _chrome(self, *_):
        opcoes = webdriver.ChromeOptions()
        for a in ("--headless=new", "--no-sandbox", "--window-size=1400,900"):
            opcoes.add_argument(a)
        self.driver = webdriver.Chrome(options=opcoes)
        return self.driver

    def comecar(self, dados):
        """Inicia e passa pela pausa dos filtros."""
        self.robo.iniciar(dados)
        self.ate(automacao.AGUARDANDO)
        self.robo.continuar(dados)

    def ate(self, estado, limite=90):
        fim = time.monotonic() + limite
        while self.robo.estado != estado:
            parou = estado != automacao.OCIOSO and self.robo.estado == automacao.OCIOSO
            assert not parou and time.monotonic() < fim, (self.robo.estado, self.logs)
            time.sleep(0.02)

    def salvas(self):
        return self.driver.execute_script("return salvas")


@pytest.fixture
def executar(portal):
    criadas = []

    def criar(consulta=""):
        e = Execucao(portal + consulta)
        criadas.append(e)
        return e

    yield criar
    for e in criadas:
        e.robo.encerrar()


def test_zeradas_preenche_todas_as_fichas(executar):
    e = executar("?fichas=2")
    e.comecar(DADOS)
    e.ate(automacao.AGUARDANDO)
    assert e.salvas() == [[[7, 8, 9]] * 3] * 2
    assert e.robo.fichas == 2
    e.robo.parar()
    e.ate(automacao.OCIOSO, 10)


def test_espera_o_usuario_filtrar_antes_de_abrir_fichas(executar):
    e = executar("?fichas=2&filtro=1")
    e.robo.iniciar(DADOS)
    e.ate(automacao.AGUARDANDO)
    assert "filtros" in e.logs[-1]
    e.driver.find_element("id", "filtrar").click()
    time.sleep(2.5)  # a lista já apareceu, mas ele não pode começar sozinho
    assert e.robo.estado == automacao.AGUARDANDO and e.robo.linhas == 0
    e.robo.continuar(DADOS)
    e.ate(automacao.AGUARDANDO)
    assert e.robo.fichas == 2


def test_campo_em_branco_nao_repete_a_cada_linha(executar):
    e = executar("?fichas=1&linhas=30")
    e.comecar(Dados("user", "certa", automacao.ZERADAS, "7", "", "9", False))
    e.ate(automacao.AGUARDANDO)
    assert e.salvas() == [[[7, 0, 9]] * 30]
    assert e.robo.linhas == 1


# (consulta, ids na ordem em que devem ser salvos)
PARADAS = [
    ("?fichas=4&paradas=1,2", [1, 2, 3, 4]),
    ("?fichas=3&paradas=1&iguais=1", [1, 2, 3]),
    ("?fichas=5&paradas=1,2,4&porpagina=2", [1, 2, 3, 4, 4, 5]),
    ("?fichas=3&travadas=1&paradas=2&carimbo=11", [2, 3]),
    ("?fichas=3&cheias=1,2", [3]),
]


@pytest.mark.parametrize("consulta, ordem", PARADAS)
def test_ficha_que_continua_na_lista_e_pulada(executar, consulta, ordem):
    e = executar(consulta)
    e.comecar(DADOS)
    e.ate(automacao.AGUARDANDO)
    assert e.driver.execute_script("return quais") == ordem


def test_ficha_parada_cujo_texto_muda_na_lista(executar):
    e = executar("?fichas=3&paradas=1&carimbo=1")
    e.comecar(DADOS)
    e.ate(automacao.AGUARDANDO)
    assert e.driver.execute_script("return quais") == [1, 1, 2, 3]


def test_menu_redesenhado_depois_do_login(executar):
    e = executar("?fichas=1&instavel=1")
    e.comecar(DADOS)
    e.ate(automacao.AGUARDANDO)
    assert e.salvas() == [[[7, 8, 9]] * 3]


def test_parciais_copia_vizinhos_e_ignora_linha_vazia(executar):
    e = executar("?modo=parciais&fichas=1&aba=1")
    e.comecar(Dados("user", "certa", automacao.PARCIAIS, segundo_plano=False))
    e.ate(automacao.AGUARDANDO)
    certa = [[101, 2, 33]] * 3 + [["", "", ""]] + [[101, 2, 33]]
    assert e.salvas() == [certa, certa]  # as duas abas


def test_pausar_congela_e_continuar_usa_valores_novos(executar):
    e = executar("?fichas=2")
    e.comecar(DADOS)
    e.ate(automacao.EXECUTANDO)
    e.robo.pausar()
    time.sleep(1.5)  # a linha que já estava em andamento pode terminar
    antes = (e.robo.fichas, e.robo.linhas)
    time.sleep(1.5)
    assert (e.robo.fichas, e.robo.linhas) == antes
    assert e.robo.ativo and e.driver.title is not None  # o Chrome continua aberto
    e.robo.continuar(Dados(fazenda="55"))
    e.ate(automacao.AGUARDANDO)
    assert e.salvas()[1][0][0] == 55


def test_parar_responde_rapido(executar):
    e = executar("?travar=1")
    e.comecar(DADOS)
    e.ate(automacao.EXECUTANDO)
    time.sleep(3)  # preso esperando o portal salvar
    e.robo.parar()
    e.ate(automacao.OCIOSO, 8)
    assert not e.alertas


def test_senha_errada_avisa(executar, monkeypatch):
    original = Automacao._clicar
    monkeypatch.setattr(Automacao, "_clicar", lambda s, x, t=2, legenda="": original(s, x, 2))
    e = executar()
    e.robo.iniciar(Dados("user", "errada", automacao.ZERADAS, "7", segundo_plano=False))
    e.ate(automacao.OCIOSO)
    assert "usuário e a senha" in e.alertas[0]


def test_chrome_fechado_pelo_usuario(executar):
    e = executar("?travar=1")
    e.comecar(DADOS)
    e.ate(automacao.EXECUTANDO)
    time.sleep(2)
    e.driver.quit()
    e.ate(automacao.OCIOSO, 45)
    assert any("Chrome foi fechado" in t for t in e.logs), e.logs


@pytest.mark.parametrize(
    "dados, trecho",
    [
        (Dados("", "x"), "usuário"),
        (Dados("u", "s", automacao.ZERADAS), "pelo menos um"),
        (Dados("u", "s", automacao.ZERADAS, "12a"), "apenas números"),
        (Dados("u", "s", automacao.PARCIAIS), None),
        (Dados("u", "s", automacao.ZERADAS, "12"), None),
    ],
)
def test_validar(dados, trecho):
    problema = automacao.validar(dados)
    assert (trecho in problema) if trecho else problema is None


def test_ler_numero():
    casos = {"0": 0, " 1 2 ": 12, "0,00": 0, "3.5": 3.5, "": None, "abc": None, None: None}
    for texto, esperado in casos.items():
        assert automacao.ler_numero(texto) == esperado


def test_cursor_so_com_o_chrome_a_vista_e_nunca_atrapalha():
    class Pagina:
        chamadas = 0

        def execute_script(self, *_):
            self.chamadas += 1
            if self.chamadas == 2:
                raise JavascriptException("o portal não deixou")

    robo = Automacao(lambda *_: None)
    robo._driver = Pagina()
    robo.visao = SimpleNamespace(visivel=False)
    assert not robo._mouse(None)  # em segundo plano
    robo.visao.visivel = True
    robo.mostrar_mouse = False
    assert not robo._mouse(None) and robo._driver.chamadas == 0
    robo.mostrar_mouse = True
    assert robo._mouse(None) and robo._driver.chamadas == 1
    assert not robo._mouse(None) and not robo.mostrar_mouse  # falhou: desliga e segue
