"""Ponto de entrada do app.

Sem argumentos: instala-se na primeira vez e abre o app.
--autoteste ARQUIVO: confere se esta cópia abre e grava a versão em ARQUIVO.
--importar ARQUIVO: traz o credenciais.json da versão antiga.
"""

import argparse
import logging
import multiprocessing
import sys
import time
from logging.handlers import RotatingFileHandler

from autoficha import VERSAO, config


def ler_argumentos():
    leitor = argparse.ArgumentParser(prog=config.NOME)
    leitor.add_argument("--autoteste", metavar="ARQUIVO")
    leitor.add_argument("--importar", metavar="ARQUIVO")
    leitor.add_argument("--reiniciado", action="store_true")
    return leitor.parse_known_args()[0]


def configurar_log():
    destino = RotatingFileHandler(
        config.pasta_app() / "autoficha.log",
        maxBytes=1_000_000,
        backupCount=2,
        encoding="utf-8",
    )
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=[destino],
    )
    for barulhento in ("undetected_chromedriver", "selenium", "urllib3", "uc"):
        logging.getLogger(barulhento).setLevel(logging.WARNING)


def autoteste(arquivo):
    """Monta o app inteiro, sem mostrar nada nem acessar a internet."""
    import undetected_chromedriver  # noqa: F401
    from selenium import webdriver  # noqa: F401

    from autoficha import credenciais, rede
    from autoficha.interface import Janela

    rede.ativar_certificados_do_sistema()
    if config.WINDOWS:
        import win32com.client  # noqa: F401

        if credenciais._desproteger(credenciais._proteger(b"teste")) != b"teste":
            raise RuntimeError("DPAPI não funcionou")
    else:
        import keyring  # noqa: F401
    janela = Janela(servicos=False)
    janela.withdraw()
    janela.update()
    janela.after_cancel(janela._ciclo)
    janela.destroy()
    with open(arquivo, "w", encoding="utf-8") as saida:
        saida.write(VERSAO)


def _trava_de_arquivo(espera):
    import fcntl

    arquivo = open(config.pasta_app() / "aberto.lock", "w")
    limite = time.monotonic() + espera
    while True:
        try:
            fcntl.flock(arquivo, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return arquivo
        except OSError:
            if time.monotonic() > limite:
                return None
            time.sleep(0.3)


def instancia_unica(espera):
    """Impede duas janelas. Devolve o mutex, que deve ficar vivo, ou None."""
    if not config.WINDOWS:
        return _trava_de_arquivo(espera)
    import win32api
    import win32event
    import winerror

    limite = time.monotonic() + espera
    while True:
        mutex = win32event.CreateMutex(None, False, f"Local\\{config.NOME}")
        if win32api.GetLastError() != winerror.ERROR_ALREADY_EXISTS:
            return mutex
        win32api.CloseHandle(mutex)
        if time.monotonic() > limite:
            return None
        time.sleep(0.3)


def avisar(texto):
    import tkinter as tk
    from tkinter import messagebox

    raiz = tk.Tk()
    raiz.withdraw()
    raiz.attributes("-topmost", True)
    messagebox.showinfo(config.TITULO, texto, parent=raiz)
    raiz.destroy()


def main():
    argumentos = ler_argumentos()
    if argumentos.autoteste:
        try:
            autoteste(argumentos.autoteste)
        except Exception as erro:
            # Sair com código 1, e não com a janela de erro do PyInstaller, que
            # ficaria esperando um clique durante a atualização.
            with open(argumentos.autoteste, "w", encoding="utf-8") as saida:
                saida.write(f"FALHA: {erro!r}")
            sys.exit(1)
        return

    configurar_log()
    log = logging.getLogger("principal")
    log.info("Iniciando versão %s", VERSAO)

    from autoficha import atualizador, credenciais, instalador, rede

    if argumentos.importar:
        credenciais.importar(argumentos.importar)

    if config.EMPACOTADO and not instalador.rodando_instalado():
        try:
            atualizador.abrir(instalador.instalar())
            return
        except OSError:
            log.exception("Instalação falhou; abrindo a partir de %s", sys.executable)

    trava = instancia_unica(espera=20 if argumentos.reiniciado else 0)
    if not trava:
        avisar("O app já está aberto. Procure a janela na barra de tarefas.")
        return

    if config.EMPACOTADO:
        atualizador.limpar_sobras(sys.executable)
        if instalador.rodando_instalado():
            if instalador.versao_instalada() != VERSAO:
                instalador.renomear_atalhos(sys.executable)
            instalador.registrar_versao()

    rede.ativar_certificados_do_sistema()

    from autoficha.interface import Janela

    Janela().mainloop()


if __name__ == "__main__":
    multiprocessing.freeze_support()
    try:
        main()
    except Exception:
        logging.getLogger("principal").exception("Erro fatal")
        raise
