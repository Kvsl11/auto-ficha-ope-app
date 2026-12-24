"""Mostra a página do Chrome dentro do app e repassa o mouse e o teclado.

Usa uma ligação própria com o Chrome (DevTools), separada da do robô, para uma
nunca esperar pela outra. É ela também que esconde e mostra a janela do Chrome.
"""

import base64
import json
import logging
import os
import queue
import threading
import urllib.request

import websocket

from . import config

log = logging.getLogger(__name__)

# Fora da área visível: o Chrome continua desenhando a página, ao contrário de
# quando está minimizado.
FORA = -20000
TAMANHO = (1366, 860)

# Sem isto o Chrome para de desenhar janelas que ninguém está vendo.
ARGUMENTOS = [
    "--disable-features=CalculateNativeWinOcclusion",
    "--disable-backgrounding-occluded-windows",
    "--disable-renderer-backgrounding",
    "--disable-background-timer-throttling",
]

# tecla do tkinter: (key, code, código do Windows, texto)
TECLAS = {
    "Return": ("Enter", "Enter", 13, "\r"),
    "KP_Enter": ("Enter", "Enter", 13, "\r"),
    "BackSpace": ("Backspace", "Backspace", 8, ""),
    "Tab": ("Tab", "Tab", 9, ""),
    "Delete": ("Delete", "Delete", 46, ""),
    "Escape": ("Escape", "Escape", 27, ""),
    "Left": ("ArrowLeft", "ArrowLeft", 37, ""),
    "Up": ("ArrowUp", "ArrowUp", 38, ""),
    "Right": ("ArrowRight", "ArrowRight", 39, ""),
    "Down": ("ArrowDown", "ArrowDown", 40, ""),
    "Home": ("Home", "Home", 36, ""),
    "End": ("End", "End", 35, ""),
    "Prior": ("PageUp", "PageUp", 33, ""),
    "Next": ("PageDown", "PageDown", 34, ""),
}


def _janela(processo):
    """No Windows, a janela principal deste Chrome."""
    if not (config.WINDOWS and processo):
        return None
    import ctypes
    from ctypes import wintypes

    user32, achadas = ctypes.WinDLL("user32"), []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def olhar(janela, _):
        janela = wintypes.HWND(janela)
        classe, lugar = ctypes.create_unicode_buffer(64), wintypes.RECT()
        user32.GetClassNameW(janela, classe, 64)
        user32.GetWindowRect(janela, ctypes.byref(lugar))
        if (
            classe.value == "Chrome_WidgetWin_1"
            and lugar.right - lugar.left > 400
            and user32.IsWindowVisible(janela)
            and _dono(user32, janela) == processo
        ):
            achadas.append(janela.value)
        return True

    user32.EnumWindows(olhar, 0)
    return achadas[0] if achadas else None


def medida_da_tela(janela=None):
    """No Windows, (esquerda, topo, direita, base) da tela onde a janela está.

    Pergunta direto ao Windows: com zoom na tela (125%, 150%), o tkinter guarda uma
    medida menor que a real, e só conhece a tela principal.
    """
    if not config.WINDOWS:
        return None
    import ctypes
    from ctypes import wintypes

    class Tela(ctypes.Structure):
        _fields_ = [
            ("tamanho", wintypes.DWORD),
            ("inteira", wintypes.RECT),
            ("livre", wintypes.RECT),  # sem a barra de tarefas
            ("marcas", wintypes.DWORD),
        ]

    user32, tela, lugar = ctypes.WinDLL("user32"), Tela(), wintypes.RECT()
    tela.tamanho = ctypes.sizeof(tela)
    user32.MonitorFromWindow.restype = wintypes.HMONITOR
    PRINCIPAL, MAIS_PERTO = 1, 2
    monitor = user32.MonitorFromWindow(wintypes.HWND(janela), MAIS_PERTO if janela else PRINCIPAL)
    if not user32.GetMonitorInfoW(wintypes.HMONITOR(monitor), ctypes.byref(tela)):
        return None
    area = tela.inteira
    if janela and user32.GetWindowRect(wintypes.HWND(janela), ctypes.byref(lugar)):
        if lugar.bottom - lugar.top < area.bottom - area.top:  # saiu da tela cheia
            area = tela.livre
    return area.left, area.top, area.right, area.bottom


def _dono(user32, janela):
    import ctypes
    from ctypes import wintypes

    processo = wintypes.DWORD()
    user32.GetWindowThreadProcessId(janela, ctypes.byref(processo))
    return processo.value


def _processo_do_chrome(abrir, endereco):
    """Número do processo, para reconhecer as janelas deste Chrome entre outras."""
    with abrir(f"http://{endereco}/json/version", timeout=10) as resposta:
        url = json.load(resposta)["webSocketDebuggerUrl"]
    ws = websocket.create_connection(
        url, timeout=10, suppress_origin=True, http_no_proxy=["127.0.0.1", "localhost"]
    )
    try:
        ws.send(json.dumps({"id": 1, "method": "SystemInfo.getProcessInfo"}))
        while True:
            mensagem = json.loads(ws.recv())
            if mensagem.get("id") == 1:
                processos = mensagem["result"]["processInfo"]
                return next(p["id"] for p in processos if p["type"] == "browser")
    finally:
        ws.close()


def _na_barra(janela, mostrar):
    """Põe ou tira a janela da barra de tarefas e do Alt+Tab do Windows."""
    import ctypes
    from ctypes import wintypes

    ESTILO, FERRAMENTA, APLICATIVO = -20, 0x80, 0x40000
    ESCONDER, MOSTRAR_SEM_ATIVAR = 0, 8
    user32, janela = ctypes.WinDLL("user32"), wintypes.HWND(janela)
    antes = user32.GetWindowLongW(janela, ESTILO)
    depois = antes & ~FERRAMENTA if mostrar else (antes | FERRAMENTA) & ~APLICATIVO
    if depois == antes:
        return
    user32.ShowWindow(janela, ESCONDER)  # a barra só olha o estilo quando a janela aparece
    user32.SetWindowLongW(janela, ESTILO, depois)
    user32.ShowWindow(janela, MOSTRAR_SEM_ATIVAR)


def _trazer_para_frente(janela):
    """O Windows só obedece a quem está em uso, que é o app: o Chrome não consegue."""
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.WinDLL("user32")
    user32.BringWindowToTop(wintypes.HWND(janela))
    user32.SetForegroundWindow(wintypes.HWND(janela))


class Visao:
    def __init__(self, endereco, pagina=None):
        """endereco: o debuggerAddress que o Chrome informou, ex. 127.0.0.1:9222."""
        # Só fala com este computador: ignora o proxy da empresa.
        abrir = urllib.request.build_opener(urllib.request.ProxyHandler({})).open
        with abrir(f"http://{endereco}/json", timeout=10) as resposta:
            paginas = [p for p in json.load(resposta) if p.get("type") == "page"]
        # A que o robô controla, se houver mais de uma.
        paginas.sort(key=lambda p: p.get("id") != pagina)
        self.janela = None  # a do Chrome, no Windows
        self._ws = websocket.create_connection(
            paginas[0]["webSocketDebuggerUrl"],
            timeout=10,
            suppress_origin=True,
            http_no_proxy=["127.0.0.1", "localhost"],
        )
        self._ws.settimeout(None)
        try:
            self.processo = _processo_do_chrome(abrir, endereco)
        except Exception:
            log.warning("Processo do Chrome não identificado", exc_info=True)
            self.processo = None
        self._trava = threading.Lock()
        self._numero = 0
        self._respostas = {}
        self._quadro = None
        self.aberta = True
        self.visivel = None
        self._transmitindo = False
        self._fila = queue.Queue()
        threading.Thread(target=self._receber, daemon=True).start()
        threading.Thread(target=self._trabalhar, daemon=True).start()
        self.enviar("Page.enable")

    # ---- conversa com o Chrome ----

    def fazer(self, acao, *dados):
        """Executa em ordem, em outra thread: a janela do app nunca espera."""
        self._fila.put((acao, dados))

    def _trabalhar(self):
        while True:
            acao, dados = self._fila.get()
            if acao is None:
                return
            try:
                acao(*dados)
            except Exception:
                log.warning("Ação na página falhou", exc_info=self.aberta)

    def enviar(self, metodo, **dados):
        return self._enviar(metodo, dados, None)

    def pedir(self, metodo, **dados):
        """Como enviar, mas espera a resposta."""
        if not self.aberta:
            raise ConnectionError("o Chrome foi fechado")
        chegou = threading.Event()
        numero = self._enviar(metodo, dados, chegou)
        if not chegou.wait(10):
            raise TimeoutError(metodo)
        resposta = self._respostas.pop(numero)
        if "error" in resposta:
            raise RuntimeError(f"{metodo}: {resposta['error'].get('message')}")
        return resposta.get("result", {})

    def _enviar(self, metodo, dados, chegou):
        with self._trava:
            self._numero += 1
            if chegou:
                self._respostas[self._numero] = chegou
            self._ws.send(json.dumps({"id": self._numero, "method": metodo, "params": dados}))
            return self._numero

    def _receber(self):
        try:
            while True:
                texto = self._ws.recv()
                if not texto:
                    break
                mensagem = json.loads(texto)
                if mensagem.get("method") == "Page.screencastFrame":
                    dados = mensagem["params"]
                    medidas = dados["metadata"]
                    self._quadro = (
                        base64.b64decode(dados["data"]),
                        medidas["deviceWidth"],
                        medidas["deviceHeight"],
                    )
                    self.enviar("Page.screencastFrameAck", sessionId=dados["sessionId"])
                elif isinstance(self._respostas.get(mensagem.get("id")), threading.Event):
                    chegou = self._respostas[mensagem["id"]]
                    self._respostas[mensagem["id"]] = mensagem
                    chegou.set()
        except Exception as erro:  # o Chrome fechou
            log.debug("Visão encerrada: %s", erro)
        self.aberta = False
        self._fila.put((None, ()))

    def transmitir(self, ligar):
        """Liga a imagem só quando alguém está olhando para ela."""
        if ligar == self._transmitindo:
            return
        self._transmitindo = ligar
        if ligar:
            self.enviar(
                "Page.startScreencast", format="jpeg", quality=75, maxWidth=1600, maxHeight=1000
            )
        else:
            self.enviar("Page.stopScreencast")
            self._quadro = None

    def quadro_novo(self):
        """(jpeg, largura, altura) da página, ou None se nada mudou."""
        quadro, self._quadro = self._quadro, None
        return quadro

    def fechar(self):
        try:
            self._ws.close()
        except Exception:
            log.debug("Visão já estava fechada", exc_info=True)

    # ---- janela do Chrome ----

    def na_frente(self):
        """Se o usuário está neste Chrome (ou no próprio app), e não em outro programa."""
        if not (config.WINDOWS and self.processo):
            return True  # sem como saber
        import ctypes
        from ctypes import wintypes

        user32 = ctypes.WinDLL("user32")
        user32.GetForegroundWindow.restype = wintypes.HWND
        janela = user32.GetForegroundWindow()
        if not janela:
            return None  # no meio de uma troca de janela
        return _dono(user32, wintypes.HWND(janela)) in (self.processo, os.getpid())

    def tela(self):
        return medida_da_tela(self.janela)

    def mostrar(self, visivel):
        janela = self.pedir("Browser.getWindowForTarget")
        numero, estado = janela["windowId"], janela["bounds"].get("windowState")

        def ajustar(**medidas):
            self.pedir("Browser.setWindowBounds", windowId=numero, bounds=medidas)

        if estado != "normal":  # só uma janela normal pode ser movida
            ajustar(windowState="normal")
        largura, altura = TAMANHO
        chrome = self.janela = _janela(self.processo)
        if chrome and visivel:
            _na_barra(chrome, True)
        ajustar(left=0 if visivel else FORA, top=0, width=largura, height=altura)
        self.visivel = visivel
        if chrome and not visivel:
            _na_barra(chrome, False)
        if visivel:
            ajustar(windowState="fullscreen")
            self.enviar("Page.bringToFront")
            if chrome:
                _trazer_para_frente(chrome)

    # ---- mouse e teclado, em pontos da página ----

    def _mouse(self, tipo, x, y, **mais):
        self.enviar("Input.dispatchMouseEvent", type=tipo, x=x, y=y, **mais)

    def mover(self, x, y):
        self._mouse("mouseMoved", x, y)

    def apertar(self, x, y, vezes=1):
        self._mouse("mousePressed", x, y, button="left", buttons=1, clickCount=vezes)

    def arrastar(self, x, y):
        self._mouse("mouseMoved", x, y, button="left", buttons=1)

    def soltar(self, x, y, vezes=1):
        self._mouse("mouseReleased", x, y, button="left", clickCount=vezes)

    def rolar(self, x, y, dx, dy):
        self._mouse("mouseWheel", x, y, deltaX=dx, deltaY=dy)

    def opcoes(self, x, y):
        """Textos e posição atual da lista suspensa neste ponto, ou None.

        O Chrome abre listas em uma janela à parte, que não aparece na imagem.
        """
        return self._na_pagina(
            f"(e => e && e.tagName === 'SELECT' && !e.disabled ?"
            f" [[...e.options].map(o => o.text), e.selectedIndex] : null)"
            f"(document.elementFromPoint({x}, {y}))"
        )

    def ponteiro(self, x, y):
        """Nome CSS do ponteiro que o Chrome mostraria neste ponto."""
        return self._na_pagina(
            "((x, y) => { const e = document.elementFromPoint(x, y); if (!e) return 'default';"
            " const c = getComputedStyle(e).cursor; if (c !== 'auto') return c;"
            " if (e.closest('a[href]')) return 'pointer';"
            " const botoes = ['button', 'submit', 'reset', 'checkbox', 'radio', 'file',"
            " 'image', 'range', 'color'];"
            " return e.isContentEditable || e.tagName === 'TEXTAREA' ||"
            " e.tagName === 'INPUT' && !botoes.includes(e.type) ? 'text' : 'default'; })"
            f"({x}, {y})"
        )

    def escolher(self, x, y, indice):
        self._na_pagina(
            f"(e => {{ e.selectedIndex = {indice}; for (const t of ['input', 'change'])"
            f" e.dispatchEvent(new Event(t, {{bubbles: true}})); }})"
            f"(document.elementFromPoint({x}, {y}))"
        )

    def _na_pagina(self, codigo):
        resposta = self.pedir("Runtime.evaluate", expression=codigo, returnByValue=True)
        return resposta.get("result", {}).get("value")

    def colar(self, texto):
        self.enviar("Input.insertText", text=texto)

    def selecionar_tudo(self):
        self.enviar(
            "Input.dispatchKeyEvent", type="keyDown", key="a", code="KeyA",
            windowsVirtualKeyCode=65, modifiers=2, commands=["selectAll"],
        )
        self.enviar("Input.dispatchKeyEvent", type="keyUp", key="a", code="KeyA", modifiers=2)

    def tecla(self, nome, letra):
        """nome e letra como no evento do tkinter (keysym e char)."""
        if nome in TECLAS:
            key, code, numero, texto = TECLAS[nome]
            dados = {"key": key, "code": code, "windowsVirtualKeyCode": numero}
            if texto:
                dados["text"] = texto
        elif letra and letra.isprintable():
            dados = {"key": letra, "text": letra}
        else:
            return
        tipo = "keyDown" if "text" in dados else "rawKeyDown"
        self.enviar("Input.dispatchKeyEvent", type=tipo, **dados)
        dados.pop("text", None)
        self.enviar("Input.dispatchKeyEvent", type="keyUp", **dados)
