"""Usuário e senha protegidos pelo sistema.

Windows: arquivo criptografado com DPAPI, que só a mesma conta, na mesma máquina,
consegue ler. Mac e Linux: a senha fica no chaveiro do sistema (Keychain ou
Secret Service). Se não houver chaveiro, nada é salvo.
"""

import json
import logging
from pathlib import Path

from . import config

log = logging.getLogger(__name__)


def _arquivo():
    return config.pasta_app() / "credenciais.dat"


def _dpapi(funcao, dados: bytes) -> bytes:
    import ctypes
    from ctypes import wintypes

    class Bloco(ctypes.Structure):
        _fields_ = [("tamanho", wintypes.DWORD), ("dados", ctypes.POINTER(ctypes.c_char))]

    crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    chamar = getattr(crypt32, funcao)
    chamar.argtypes = [
        ctypes.POINTER(Bloco),
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_void_p,
        wintypes.DWORD,
        ctypes.POINTER(Bloco),
    ]
    chamar.restype = wintypes.BOOL

    memoria = ctypes.create_string_buffer(dados, len(dados))
    entrada = Bloco(len(dados), ctypes.cast(memoria, ctypes.POINTER(ctypes.c_char)))
    saida = Bloco()
    sem_janela = 0x1  # CRYPTPROTECT_UI_FORBIDDEN
    if not chamar(
        ctypes.byref(entrada), None, None, None, None, sem_janela, ctypes.byref(saida)
    ):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        return ctypes.string_at(saida.dados, saida.tamanho)
    finally:
        kernel32.LocalFree(saida.dados)


def _proteger(dados):
    if not config.WINDOWS:
        import keyring

        keyring.set_password(config.NOME, "acesso", dados.decode("utf-8"))
        return b"chaveiro"
    return _dpapi("CryptProtectData", dados)


def _desproteger(dados):
    if not config.WINDOWS:
        import keyring

        return (keyring.get_password(config.NOME, "acesso") or "").encode("utf-8")
    return _dpapi("CryptUnprotectData", dados)


def salvar(usuario, senha):
    dados = json.dumps({"usuario": usuario, "senha": senha}).encode("utf-8")
    _arquivo().write_bytes(_proteger(dados))


def carregar():
    try:
        dados = json.loads(_desproteger(_arquivo().read_bytes()))
        return dados["usuario"], dados["senha"]
    except FileNotFoundError:
        return "", ""
    except Exception:
        log.exception("Credenciais salvas ilegíveis; será preciso digitar de novo")
        return "", ""


def remover():
    if not _arquivo().exists():
        return
    if not config.WINDOWS:
        import keyring

        try:
            keyring.delete_password(config.NOME, "acesso")
        except keyring.errors.KeyringError:
            log.warning("Senha não encontrada no chaveiro")
    _arquivo().unlink(missing_ok=True)


def importar(caminho):
    """Traz o credenciais.json (texto puro) da versão antiga e apaga o original."""
    caminho = Path(caminho)
    try:
        dados = json.loads(caminho.read_text("utf-8"))
        if dados.get("usuario") and dados.get("senha"):
            if not _arquivo().exists():
                salvar(dados["usuario"], dados["senha"])
            caminho.unlink()
            log.info("Credenciais da versão antiga importadas")
    except FileNotFoundError:
        pass
    except Exception:
        log.exception("Não foi possível importar as credenciais antigas")
