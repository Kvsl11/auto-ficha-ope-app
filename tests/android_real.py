"""Usa o app Android em um celular emulado, tocando na tela como uma pessoa.

Uso: python3 tests/android_real.py CAMINHO_DO_APK
O APK precisa ter sido gerado com -Pportal=http://10.0.2.2:8123/portal_falso.html?fichas=30
"""

import re
import subprocess
import sys
import threading
import time
import xml.etree.ElementTree as ET
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

PACOTE = "io.github.kvsl11.autofichaope"
TELAS = Path("telas")


def adb(*args):
    return subprocess.run(["adb", *args], capture_output=True, timeout=120).stdout


def itens():
    adb("shell", "uiautomator", "dump", "/sdcard/tela.xml")
    try:
        raiz = ET.fromstring(adb("exec-out", "cat", "/sdcard/tela.xml"))
    except ET.ParseError:
        return {}
    return {n.get("resource-id").split("/")[-1]: n for n in raiz.iter("node") if n.get("resource-id")}


def esperar(nome, contem="", limite=60):
    fim = time.monotonic() + limite
    while True:
        tudo = itens()
        if nome in tudo and contem in tudo[nome].get("text"):
            return tudo[nome]
        if time.monotonic() > fim:
            foto("falha")
            raise AssertionError((nome, contem, {k: v.get("text") for k, v in tudo.items()}))
        time.sleep(0.5)


def tocar(nome):
    x1, y1, x2, y2 = map(int, re.findall(r"\d+", esperar(nome).get("bounds")))
    adb("shell", "input", "tap", str((x1 + x2) // 2), str((y1 + y2) // 2))
    time.sleep(0.6)


def digitar(nome, texto):
    tocar(nome)
    adb("shell", "input", "text", texto)


def foto(nome):
    (TELAS / f"{nome}.png").write_bytes(adb("exec-out", "screencap", "-p"))


def abrir():
    adb("shell", "am", "start", "-W", "-n", f"{PACOTE}/.Tela")
    esperar("usuario")


def main():
    TELAS.mkdir(exist_ok=True)
    servidor = ThreadingHTTPServer(
        ("0.0.0.0", 8123),
        partial(SimpleHTTPRequestHandler, directory=str(Path(__file__).parent)),
    )
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    print(adb("install", "-r", sys.argv[1]).decode())
    adb("shell", "settings", "put", "secure", "show_ime_with_hard_keyboard", "0")

    abrir()
    foto("1-inicio")
    digitar("usuario", "user")
    digitar("senha", "certa")
    tocar("ver_senha")
    esperar("senha", "certa")  # o olhinho mostra
    foto("1b-senha-a-vista")
    tocar("ver_senha")
    assert "certa" not in esperar("senha").get("text")  # e esconde
    tocar("lembrar")
    for campo, valor in (("fazenda", "7"), ("zona", "8"), ("talhao", "9")):
        digitar(campo, valor)
    adb("shell", "input", "swipe", "500", "1500", "500", "600", "300")
    foto("2-preenchido")
    tocar("iniciar")
    esperar("instrucao", "Coloque os filtros", 90)
    foto("3-filtros")
    tocar("ajustar")
    foto("4-valores")
    adb("shell", "input", "keyevent", "4")
    time.sleep(1)
    tocar("expandir")
    foto("5-tela-cheia")
    tocar("girar")
    time.sleep(2)
    foto("6-deitada")
    tocar("girar")
    time.sleep(2)
    tocar("pausar")  # nessa hora o botão é Continuar
    tocar("expandir")
    time.sleep(6)
    foto("7-executando")
    esperar("ficha_atual", "Ficha ")  # os dados da ficha, sem o portal
    tocar("detalhes")
    esperar("registro", "Abrindo a ficha")
    foto("7b-registro")
    tocar("detalhes")
    esperar("nome")
    foto("7c-fichas")
    tocar("expandir")
    esperar("linha_cheia", "Sua vez    Fichas salvas: 30    Linhas: 30", 240)
    tocar("expandir")
    esperar("instrucao", "Nenhuma ficha pendente")
    foto("8-terminado")
    tocar("parar")
    esperar("iniciar")

    # Fecha de verdade e confere se a senha criptografada volta.
    adb("shell", "am", "force-stop", PACOTE)
    abrir()
    esperar("usuario", "user")
    assert len(esperar("senha").get("text")) == len("certa")
    print("OK: preencheu 30 fichas e lembrou o acesso")


if __name__ == "__main__":
    try:
        main()
    finally:
        print(adb("logcat", "-d", "-s", "AutoFicha", "AndroidRuntime", "chromium").decode()[-6000:])
