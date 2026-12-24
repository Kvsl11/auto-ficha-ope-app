"""Instalação por usuário, sem precisar de administrador."""

import logging
import os
import shutil
import sys
from pathlib import Path

from . import VERSAO, atualizador, config

log = logging.getLogger(__name__)


def _arquivo_versao():
    return config.pasta_app() / "versao_instalada.txt"


def versao_instalada():
    try:
        texto = _arquivo_versao().read_text("utf-8").strip()
        atualizador.comparavel(texto)
        return texto
    except (OSError, atualizador.ErroAtualizacao):
        return "0"


def registrar_versao():
    _arquivo_versao().write_text(VERSAO, "utf-8")


def rodando_instalado():
    return os.path.normcase(os.path.realpath(sys.executable)) == os.path.normcase(
        os.path.realpath(config.exe_instalado())
    )


def instalar():
    """Copia este .exe para a pasta do app. Devolve o caminho instalado."""
    destino = config.exe_instalado()
    ja_tem = destino.exists() and atualizador.comparavel(
        versao_instalada()
    ) >= atualizador.comparavel(VERSAO)
    if not ja_tem:
        copia = destino.with_name(f"{destino.stem}.novo.exe")
        shutil.copy(sys.executable, copia)
        atualizador.trocar(copia, destino)
        registrar_versao()
        log.info("Instalado em %s", destino)
    criar_atalhos(destino)
    return destino


def _salvar_atalho(shell, pasta, exe):
    caminho = Path(shell.SpecialFolders(pasta)) / f"{config.TITULO}.lnk"
    atalho = shell.CreateShortcut(str(caminho))
    atalho.TargetPath = str(exe)
    atalho.WorkingDirectory = str(Path(exe).parent)
    atalho.IconLocation = f"{exe},0"
    atalho.Save()


def _desktop_linux():
    return Path.home() / ".local" / "share" / "applications" / f"{config.NOME}.desktop"


def _criar_atalho_linux(exe):
    icone = Path(exe).with_name("icone.png")
    try:
        _desktop_linux().parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(config.recurso("icone.png"), icone)
        _desktop_linux().write_text(
            "[Desktop Entry]\nType=Application\n"
            f'Name={config.TITULO}\nExec="{exe}"\nIcon={icone}\n'
            "Terminal=false\nCategories=Office;\n",
            "utf-8",
        )
    except OSError:
        log.exception("Não foi possível criar o atalho")


def _tirar_atalho_antigo(shell, pasta, exe):
    """Apaga o atalho com o nome antigo, se for deste app. Diz se apagou."""
    antigo = Path(shell.SpecialFolders(pasta)) / f"{config.TITULO_ANTIGO}.lnk"
    if not antigo.exists():
        return False
    alvo = shell.CreateShortcut(str(antigo)).TargetPath
    if os.path.normcase(alvo) != os.path.normcase(str(exe)):
        return False
    antigo.unlink()
    return True


def renomear_atalhos(exe):
    """Depois de atualizar: troca o atalho com o nome antigo pelo novo.

    Quem apagou o atalho não ganha outro.
    """
    if config.WINDOWS:
        try:
            import pythoncom
            import win32com.client

            pythoncom.CoInitialize()
            shell = win32com.client.Dispatch("WScript.Shell")
            for pasta in ("Desktop", "Programs"):
                if _tirar_atalho_antigo(shell, pasta, exe):
                    _salvar_atalho(shell, pasta, exe)
        except Exception:
            log.exception("Não foi possível renomear os atalhos")
    elif not config.MAC and _desktop_linux().exists():
        _criar_atalho_linux(exe)


def criar_atalhos(exe):
    if config.MAC:
        return  # o AutoFichaOPE.app baixado já serve de atalho
    if not config.WINDOWS:
        _criar_atalho_linux(exe)
        return
    try:
        import pythoncom
        import win32com.client

        pythoncom.CoInitialize()
        shell = win32com.client.Dispatch("WScript.Shell")
        for pasta in ("Desktop", "Programs"):
            _tirar_atalho_antigo(shell, pasta, exe)
            _salvar_atalho(shell, pasta, exe)
    except Exception:  # atalho é conveniência: nunca impede o uso do app
        log.exception("Não foi possível criar os atalhos")
