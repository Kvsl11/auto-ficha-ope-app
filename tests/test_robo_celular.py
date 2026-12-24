"""Testa o robô do app Android no mesmo portal simulado do computador."""

import time
from pathlib import Path

import pytest
from selenium import webdriver

PASTA = Path(__file__).parent
ROBO = (PASTA.parent / "android/app/src/main/assets/robo.js").read_text("utf-8")


@pytest.fixture(scope="module")
def navegador():
    opcoes = webdriver.ChromeOptions()
    for a in ("--headless=new", "--no-sandbox"):
        opcoes.add_argument(a)
    driver = webdriver.Chrome(options=opcoes)
    yield driver
    driver.quit()


def abrir(d, consulta, modo="zeradas", valores=("7", "8", "9"), senha="certa"):
    d.get((PASTA / "portal_falso.html").as_uri() + consulta)
    d.execute_script(ROBO)
    d.execute_script(
        "window.ev = []; roboAutoFicha.iniciar(arguments[0], (t, v) => ev.push([t, v]))",
        {"usuario": "user", "senha": senha, "modo": modo, "valores": list(valores)},
    )


def ate(d, estado, limite=90):
    fim = time.monotonic() + limite
    while True:
        eventos = d.execute_script("return ev")
        estados = [v for t, v in eventos if t == "estado"]
        if estados and estados[-1] == estado:
            return eventos
        assert time.monotonic() < fim, eventos
        time.sleep(0.05)


CONTINUAR = "roboAutoFicha.continuar({modo: arguments[0], valores: arguments[1]})"


def comecar(d, consulta, modo="zeradas", valores=("7", "8", "9")):
    """Inicia e passa pela pausa dos filtros."""
    abrir(d, consulta, modo, valores)
    ate(d, "aguardando")
    d.execute_script(CONTINUAR, modo, list(valores))


def test_espera_o_usuario_filtrar(navegador):
    abrir(navegador, "?fichas=2&filtro=1")
    eventos = ate(navegador, "aguardando")
    assert "filtros" in [v for t, v in eventos if t == "log"][-1][1]
    navegador.find_element("id", "filtrar").click()
    time.sleep(2.5)
    assert len(navegador.execute_script("return ev")) == len(eventos)
    navegador.execute_script(CONTINUAR, "zeradas", ["7", "8", "9"])
    ate(navegador, "aguardando")
    assert len(navegador.execute_script("return salvas")) == 2


def test_zeradas(navegador):
    comecar(navegador, "?fichas=2")
    eventos = ate(navegador, "aguardando")
    assert navegador.execute_script("return salvas") == [[[7, 8, 9]] * 3] * 2
    assert [v for t, v in eventos if t == "contadores"][-1][0] == 2
    cartoes = [v for t, v in eventos if t == "ficha"]
    assert [c[0] for c in cartoes] == ["abrir", "valores", "salva"] * 2
    assert cartoes[0][1:] == ["2107 - COLHEDORA", "23/12/2026"]
    assert cartoes[1] == ["valores", ["Fazenda 7", "Zona 8", "Talhão 9"]] and cartoes[2][1] == 1
    navegador.execute_script("roboAutoFicha.parar()")
    ate(navegador, "ocioso", 5)


def test_parciais_duas_abas(navegador):
    comecar(navegador, "?modo=parciais&fichas=1&aba=1", "parciais", ("", "", ""))
    ate(navegador, "aguardando")
    certa = [[101, 2, 33]] * 3 + [["", "", ""]] + [[101, 2, 33]]
    assert navegador.execute_script("return salvas") == [certa, certa]


def test_campo_em_branco_nao_repete_a_cada_linha(navegador):
    inicio = time.monotonic()
    comecar(navegador, "?fichas=1&linhas=30", valores=("7", "", "9"))
    while not navegador.execute_script("return salvas.length"):
        assert time.monotonic() - inicio < 15
        time.sleep(0.05)
    assert navegador.execute_script("return salvas") == [[[7, 0, 9]] * 30]
    logs = [v[1] for t, v in navegador.execute_script("return ev") if t == "log"]
    assert sum(l.startswith("Linha") for l in logs) == 1


# (consulta, ids na ordem em que devem ser salvos)
PARADAS = [
    ("?fichas=4&paradas=1,2", [1, 2, 3, 4]),
    ("?fichas=3&paradas=1&iguais=1", [1, 2, 3]),
    ("?fichas=5&paradas=1,2,4&porpagina=2", [1, 2, 3, 4, 4, 5]),
    ("?fichas=3&travadas=1&paradas=2&carimbo=11", [2, 3]),
    ("?fichas=3&cheias=1,2", [3]),
]


@pytest.mark.parametrize("consulta, ordem", PARADAS)
def test_ficha_que_continua_na_lista_e_pulada(navegador, consulta, ordem):
    comecar(navegador, consulta)
    ate(navegador, "aguardando")
    assert navegador.execute_script("return quais") == ordem


def test_ficha_parada_cujo_texto_muda_na_lista(navegador):
    comecar(navegador, "?fichas=3&paradas=1&carimbo=1")
    ate(navegador, "aguardando")
    assert navegador.execute_script("return quais") == [1, 1, 2, 3]


def test_menu_instavel_depois_do_login(navegador):
    comecar(navegador, "?fichas=1&instavel=1")
    ate(navegador, "aguardando")
    assert navegador.execute_script("return salvas") == [[[7, 8, 9]] * 3]


def test_assumir_o_controle_no_meio_da_ficha(navegador):
    comecar(navegador, "?fichas=2")
    fim = time.monotonic() + 20
    while not navegador.execute_script("return !!document.getElementById('talhao')"):
        assert time.monotonic() < fim
    navegador.execute_script("roboAutoFicha.pausar()")
    time.sleep(0.5)
    # A pessoa termina e salva esta ficha com as próprias mãos.
    navegador.execute_script("linhas = [[1, 1, 1], [1, 1, 1], [1, 1, 1]]; salvar()")
    time.sleep(1.5)
    assert len(navegador.execute_script("return salvas")) == 1  # o robô esperou
    navegador.execute_script(CONTINUAR, "zeradas", ["7", "8", "9"])
    ate(navegador, "aguardando")
    assert navegador.execute_script("return salvas") == [[[1, 1, 1]] * 3, [[7, 8, 9]] * 3]


def test_continuar_com_a_ficha_ainda_aberta(navegador):
    comecar(navegador, "?fichas=1")
    fim = time.monotonic() + 20
    while not navegador.execute_script("return sel && sel.size > 0"):
        assert time.monotonic() < fim
    navegador.execute_script("roboAutoFicha.pausar()")
    time.sleep(1)
    navegador.execute_script(CONTINUAR, "zeradas", ["7", "8", "9"])
    ate(navegador, "aguardando")
    assert navegador.execute_script("return salvas") == [[[7, 8, 9]] * 3]


def test_pausar_e_continuar_com_valores_novos(navegador):
    comecar(navegador, "?fichas=2")
    ate(navegador, "executando")
    navegador.execute_script("roboAutoFicha.pausar()")
    time.sleep(1.5)
    antes = navegador.execute_script("return [salvas.length, ev.length]")
    time.sleep(1.5)
    assert navegador.execute_script("return [salvas.length, ev.length]") == antes
    navegador.execute_script(
        "roboAutoFicha.continuar({modo: 'zeradas', valores: ['55', '', '']})"
    )
    ate(navegador, "aguardando")
    assert navegador.execute_script("return salvas")[1][0][0] == 55


def test_senha_errada(navegador):
    abrir(navegador, "", senha="errada")
    eventos = ate(navegador, "ocioso")
    assert "usuário e a senha" in [v for t, v in eventos if t == "alerta"][0]
