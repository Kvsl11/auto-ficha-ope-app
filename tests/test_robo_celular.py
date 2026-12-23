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


def ate(d, estado, limite=45):
    fim = time.monotonic() + limite
    while True:
        eventos = d.execute_script("return ev")
        estados = [v for t, v in eventos if t == "estado"]
        if estados and estados[-1] == estado:
            return eventos
        assert time.monotonic() < fim, eventos
        time.sleep(0.05)


def test_zeradas(navegador):
    abrir(navegador, "?fichas=2")
    eventos = ate(navegador, "aguardando")
    assert navegador.execute_script("return salvas") == [[[7, 8, 9]] * 3] * 2
    assert [v for t, v in eventos if t == "contadores"][-1][0] == 2
    navegador.execute_script("roboAutoFicha.parar()")
    ate(navegador, "ocioso", 5)


def test_parciais_duas_abas(navegador):
    abrir(navegador, "?modo=parciais&fichas=1&aba=1", "parciais", ("", "", ""))
    ate(navegador, "aguardando")
    certa = [[101, 2, 33]] * 3 + [["", "", ""]] + [[101, 2, 33]]
    assert navegador.execute_script("return salvas") == [certa, certa]


def test_menu_instavel_depois_do_login(navegador):
    abrir(navegador, "?fichas=1&instavel=1")
    ate(navegador, "aguardando")
    assert navegador.execute_script("return salvas") == [[[7, 8, 9]] * 3]


def test_pausar_e_continuar_com_valores_novos(navegador):
    abrir(navegador, "?fichas=2")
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
