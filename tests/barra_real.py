"""Confere, no Windows de verdade, se a barra flutuante abre no centro da parte de
baixo da tela em várias resoluções e zooms. Muda a tela da máquina: só para o CI."""

import ctypes
import os
import subprocess
import sys
import tempfile
import time
from ctypes import wintypes
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
TELAS = [(1024, 768, 100), (1366, 768, 100), (1920, 1080, 100), (1920, 1080, 125), (1920, 1080, 150)]
ZOOMS = [100, 125, 150, 175, 200, 225, 250, 300, 350, 400, 450, 500]


def resolucao(largura, altura):
    modo = ctypes.create_string_buffer(220)  # DEVMODEW
    ctypes.c_ushort.from_buffer(modo, 68).value = 220
    user32 = ctypes.WinDLL("user32")
    user32.EnumDisplaySettingsW(None, -1, modo)
    ctypes.c_uint.from_buffer(modo, 72).value = 0x80000 | 0x100000
    ctypes.c_uint.from_buffer(modo, 172).value = largura
    ctypes.c_uint.from_buffer(modo, 176).value = altura
    return user32.ChangeDisplaySettingsW(modo, 0) == 0


def zoom(desejado):
    """O mesmo que mudar a escala nas Configurações do Windows."""
    user32 = ctypes.WinDLL("user32")
    n, m = ctypes.c_uint(), ctypes.c_uint()
    user32.GetDisplayConfigBufferSizes(2, ctypes.byref(n), ctypes.byref(m))
    caminhos = ctypes.create_string_buffer(72 * n.value)
    modos = ctypes.create_string_buffer(64 * m.value)
    if user32.QueryDisplayConfig(2, ctypes.byref(n), caminhos, ctypes.byref(m), modos, None):
        return False
    tela = [ctypes.c_int.from_buffer(caminhos, i).value for i in (0, 4, 8)]
    ler = (ctypes.c_int * 8)(-3, 32, *tela)
    if user32.DisplayConfigGetDeviceInfo(ler):
        return False
    menor, _atual, maior = ler[5:8]
    passo = ZOOMS.index(desejado) + menor  # contado a partir do recomendado
    if passo > maior:
        return False
    return user32.DisplayConfigSetDeviceInfo((ctypes.c_int * 6)(-4, 24, *tela, passo)) == 0


def conferir():
    """Em um processo novo, como quem acabou de abrir o app."""
    from autoficha import interface, visao

    app = interface.Janela(servicos=False)
    app.update()
    app.visao = SimpleNamespace(
        na_frente=lambda: True, tela=visao.medida_da_tela, visivel=True, fechar=lambda: None
    )
    app._mostrar_flutuante(True)
    fim = time.monotonic() + 3
    while time.monotonic() < fim:
        app.update()
        time.sleep(0.02)
    user32, lugar = ctypes.WinDLL("user32"), wintypes.RECT()
    user32.GetWindowRect(wintypes.HWND(int(app.flutuante.wm_frame(), 16)), ctypes.byref(lugar))
    largura, altura = user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)
    escala = user32.GetDpiForSystem() * 100 // 96, round(app._get_window_scaling() * 100)
    desvio = (lugar.left + lugar.right - largura) / 2
    sobra = altura - lugar.bottom
    print(
        f"tela {largura}x{altura}, zoom {escala}; o tkinter diz {app.winfo_screenwidth()}x"
        f"{app.winfo_screenheight()}; barra {lugar.right - lugar.left}x{lugar.bottom - lugar.top},"
        f" fora do centro {desvio}, sobra embaixo {sobra}",
        flush=True,
    )
    assert abs(desvio) <= 2 and 0 <= sobra <= 12
    assert lugar.left >= 0 and lugar.right <= largura


if __name__ == "__main__":
    if sys.argv[1:]:
        conferir()
        os._exit(0)
    ctypes.WinDLL("shcore").SetProcessDpiAwareness(2)
    falhas = 0
    for largura, altura, porcento in TELAS:
        ok = resolucao(largura, altura), zoom(porcento)
        time.sleep(2)
        print(f"--- {largura}x{altura} {porcento}%  mudou: {ok}", flush=True)
        ambiente = {**os.environ, "AUTOFICHA_PASTA": tempfile.mkdtemp()}
        falhas += subprocess.run([sys.executable, __file__, "x"], env=ambiente, timeout=90).returncode != 0
    zoom(100)
    print("OK" if not falhas else f"{falhas} telas com a barra fora do lugar")
    sys.exit(bool(falhas))
