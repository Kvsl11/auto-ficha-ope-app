"""O Chrome escondido de verdade: precisa de uma tela (no Linux do GitHub, Xvfb)."""

import time
from pathlib import Path

import pytest
from selenium import webdriver

from autoficha import automacao, config, credenciais, visao
from autoficha.automacao import Dados

PORTAL = (Path(__file__).parent / "portal_falso.html").as_uri()
PAGINA = """data:text/html,<body style="margin:0">
<input id="a" style="position:absolute;left:100px;top:100px;width:300px;height:40px">
<select id="s" style="position:absolute;left:100px;top:200px;width:300px;height:40px"
 onchange="document.title=this.value"><option>um</option><option>dois</option></select>
<a href="about:blank" style="position:absolute;left:100px;top:300px;font-size:40px">Link</a>
<h1 id="h">0</h1><script>let n=0;setInterval(()=>h.textContent=n++,50)</script>"""


def abrir(dados):
    return webdriver.Chrome(options=automacao._opcoes(webdriver.ChromeOptions, dados))


def ate(condicao, limite=20, passo=lambda: None):
    fim = time.monotonic() + limite
    while not condicao():
        assert time.monotonic() < fim, "não aconteceu a tempo"
        passo()
        time.sleep(0.01)


@pytest.fixture
def chrome():
    driver = abrir(Dados(segundo_plano=True))
    driver.get(PAGINA)
    vista = visao.Visao(
        driver.capabilities["goog:chromeOptions"]["debuggerAddress"],
        driver.current_window_handle,
    )
    vista.transmitir(True)
    yield driver, vista
    vista.fechar()
    driver.quit()


def quadros(vista, segundos=2):
    fim, total = time.monotonic() + segundos, 0
    while time.monotonic() < fim:
        total += vista.quadro_novo() is not None
        time.sleep(0.01)
    return total


def na_barra(vista):
    """Se o Windows mostra o Chrome na barra de tarefas."""
    import ctypes
    from ctypes import wintypes

    janela = visao._janela(vista.processo)
    assert janela
    return not ctypes.WinDLL("user32").GetWindowLongW(wintypes.HWND(janela), -20) & 0x80


def test_escondido_continua_ao_vivo_e_volta_a_aparecer(chrome):
    driver, vista = chrome
    lado = "return screenX + outerWidth"
    for visivel in (False, True, False):
        vista.mostrar(visivel)
        time.sleep(1.5)  # no Mac, entrar e sair da tela cheia é animado
        assert (driver.execute_script(lado) > 100) == visivel
        assert quadros(vista) >= 6
        if config.WINDOWS:
            assert na_barra(vista) == visivel
            assert vista.na_frente() in (True, False, None)


def test_mouse_teclado_e_lista(chrome):
    driver, vista = chrome
    vista.mostrar(False)
    vista.apertar(150, 120)
    vista.soltar(150, 120)
    for letra in "Olá 12":
        vista.tecla("", letra)
    vista.tecla("BackSpace", "")
    ate(lambda: driver.execute_script("return a.value") == "Olá 1")
    vista.selecionar_tudo()
    vista.colar("ação")
    ate(lambda: driver.execute_script("return a.value") == "ação")
    assert [vista.ponteiro(150, y) for y in (120, 320, 420)] == ["text", "pointer", "default"]
    assert vista.opcoes(150, 120) is None
    assert vista.opcoes(150, 220) == [["um", "dois"], 0]
    vista.escolher(150, 220, 1)
    ate(lambda: driver.execute_script("return [s.value, document.title]") == ["dois"] * 2)


def test_clicar_na_lista_nao_desloca_a_janela(chrome):
    driver, _vista = chrome
    driver.get(
        "data:text/html,<div id=fora style='height:300px;overflow:hidden'><div style='height:200px'>"
        "topo</div><div id=lista style='height:200px;overflow:auto'><div style='height:900px'></div>"
        "<button id=b onclick='document.title=1'>Alterar</button><div style='height:900px'></div>"
        "</div></div>"
    )
    driver.execute_script("fora.scrollTop = 60")
    botao = driver.find_element("id", "b")
    driver.execute_script(automacao.JS_CLICAR + automacao.JS_ENDIREITAR, botao)
    assert driver.title == "1"
    assert driver.execute_script("return fora.scrollTop") == 0
    assert 750 < driver.execute_script("return lista.scrollTop") < 900


def test_cursor_do_robo_muda_de_forma(chrome):
    driver, _vista = chrome
    driver.get("data:text/html,<p id=p>Oi</p><input id=i><button id=b>x</button><input id=c type=checkbox>")
    forma = "return document.getElementById('autofix-mouse').shadowRoot.querySelector('div').className"
    for alvo, esperada in (("i", "texto"), ("b", "mao"), ("c", "mao"), ("p", "seta")):
        elemento = driver.find_element("id", alvo)
        inicio = time.monotonic()
        driver.execute_script(automacao.JS_ROLAR + automacao.JS_MOUSE, elemento, alvo)
        assert time.monotonic() - inicio < 1  # o robô não espera o cursor
        time.sleep(0.4)
        assert driver.execute_script(forma) == "em-" + esperada


def test_janela_do_app_em_segundo_plano(monkeypatch, tmp_path):
    from autoficha import interface

    monkeypatch.setenv("AUTOFICHA_PASTA", str(tmp_path))
    monkeypatch.setattr(credenciais, "carregar", lambda: ("user", "certa"))
    monkeypatch.setattr(credenciais, "salvar", lambda *_: None)
    erros = []
    monkeypatch.setattr(interface.log, "exception", lambda *a: erros.append(a))
    app = interface.Janela(servicos=False)
    app.report_callback_exception = lambda *a: erros.append(a)
    robo = app.robo
    robo._url = PORTAL + "?fichas=6&filtro=1"
    robo._criar_driver = lambda dados, *_: abrir(dados)
    for campo, valor in zip(app.campos_valor, "789"):
        campo.insert(0, valor)

    senha = app.campo_senha
    app.update()
    assert senha._entry.cget("show") == "•"
    for escondida in ("", "•"):  # o olhinho mostra e esconde
        senha.olho.invoke()
        assert senha._entry.cget("show") == escondida
    assert senha._entry.winfo_x() + senha._entry.winfo_width() <= senha.olho.winfo_x()

    app._iniciar()
    ate(lambda: robo.estado == automacao.AGUARDANDO and app.ampliado, 40, app.update)
    ate(lambda: app.palco._quadro, 10, app.update)
    na_pagina = robo._driver.execute_script(
        "const r = document.getElementById('filtrar').getBoundingClientRect();"
        "return [r.left + r.width / 2, r.top + r.height / 2]"
    )

    def mexer():
        # A janela ainda pode estar crescendo: o lugar na tela muda com ela.
        x, y = map(round, app.palco._para_tela(*na_pagina))
        app.palco.event_generate("<Motion>", x=x, y=y)
        app.update()

    # O ponteiro do app acompanha o que a página pede naquele ponto.
    estilo = "document.getElementById('filtrar').style.cursor = arguments[0]"
    for css, esperado in (("text", "xterm"), ("pointer", "hand2"), ("", "arrow")):
        robo._driver.execute_script(estilo, css)
        ate(lambda: app.palco.cget("cursor") == esperado, 10, mexer)
    x, y = map(round, app.palco._para_tela(*na_pagina))
    app.palco.event_generate("<ButtonPress-1>", x=x, y=y)
    app.palco.event_generate("<ButtonRelease-1>", x=x, y=y)
    linhas = "return document.querySelectorAll('#maintable tr').length"
    ate(lambda: robo._driver.execute_script(linhas) == 6, 10, app.update)

    desenhos, desenhar = [], robo._mouse
    monkeypatch.setattr(robo, "_mouse", lambda *a, **k: desenhos.append(desenhar(*a, **k)))
    app._continuar()
    ate(lambda: not app.ampliado and app.andamento.winfo_manager(), 10, app.update)
    assert not app.palco.winfo_manager()  # em segundo plano, nada do Chrome
    app._alternar_chrome()
    ate(lambda: app.flutuante and app.state() == "withdrawn", 15, app.update)
    assert app.visao.processo
    ate(lambda: True in desenhos, 30, app.update)  # o cursor do robô

    def no_lugar():  # no centro da parte de baixo da tela
        b = app.flutuante
        sobra = b.winfo_screenheight() - b.winfo_y() - b.winfo_height()
        meio = b.winfo_x() + b.winfo_width() / 2
        return 0 <= sobra <= 12 and abs(meio - b.winfo_screenwidth() / 2) <= 2

    # Outro teste pode pôr o Chrome dele na frente, e aí a barra se esconde.
    na_frente_mesmo = app.visao.na_frente()
    monkeypatch.setattr(app.visao, "na_frente", lambda: True)
    try:
        ate(no_lugar, 5, app.update)
    except AssertionError:
        b = app.flutuante
        raise AssertionError((b.geometry(), b.winfo_screenwidth(), b.winfo_screenheight(),
                              app.visao.tela(), na_frente_mesmo)) from None
    for na_frente in (False, True):  # foi a outro programa e voltou
        monkeypatch.setattr(app.visao, "na_frente", lambda: na_frente)
        ate(lambda: (app.flutuante.winfo_y() < 10000) == na_frente, 5, app.update)
    app._alternar_chrome()
    ate(lambda: not app.flutuante and app.state() != "withdrawn", 15, app.update)
    ate(lambda: robo.estado == automacao.AGUARDANDO, 60, app.update)
    assert robo._driver.execute_script("return salvas") == [[[7, 8, 9]] * 3] * 6
    # O cursor foi desenhado enquanto o Chrome estava à vista, e há um cartão por ficha.
    cursor = "return document.getElementById('autofix-mouse').shadowRoot.textContent.trim()"
    assert robo._driver.execute_script(cursor)
    app.update()
    assert [f["estado"] for f in app.lista.fichas] == ["corrigida"] * 6
    assert app.lista.fichas[0]["valores"] == [("Fazenda", 7), ("Zona", 8), ("Talhão", 9)]
    app._alternar_detalhes()
    assert app.registro.winfo_manager() and not app.lista.winfo_manager()
    app._alternar_detalhes()

    robo.parar()
    ate(lambda: robo.estado == automacao.OCIOSO and not app.visao, 20, app.update)
    assert app.formulario.winfo_manager() and not erros
    app.after_cancel(app._ciclo)
    app.after_cancel(app._animacao)
    app.destroy()
