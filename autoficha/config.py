"""Nomes, caminhos e endereços usados pelo app."""

import os
import platform
import sys
from pathlib import Path

# Usado em arquivos, pasta e links de download: mudar quebraria as atualizações.
NOME = "AutoFichaOPE"
TITULO = "Autofix OPE"
TITULO_ANTIGO = "AUTO. FICHA - OPE"  # até a versão 5.4

WINDOWS = sys.platform == "win32"
MAC = sys.platform == "darwin"

# Nome do programa no release, um para cada sistema.
if WINDOWS:
    ARQUIVO = f"{NOME}.exe"
elif MAC:
    ARQUIVO = f"{NOME}-mac-{'arm64' if platform.machine() == 'arm64' else 'intel'}"
else:
    ARQUIVO = f"{NOME}-linux"

# O GitHub Actions grava _build.py com o nome real do repositório, então cada
# .exe procura atualizações no repositório que o publicou. SERVIDOR só muda no
# teste de atualização (tests/atualizacao_real.py).
try:
    from . import _build
except ImportError:
    _build = None

REPO = getattr(_build, "REPO", "Kvsl11/auto-ficha-ope-app")
_SERVIDOR = getattr(_build, "SERVIDOR", None)
_GITHUB = _SERVIDOR or "https://github.com"
_BRUTO = _SERVIDOR or "https://raw.githubusercontent.com"

URL_VERSAO = f"{_GITHUB}/{REPO}/releases/latest/download/versao.json"
URL_EXE = f"{_GITHUB}/{REPO}/releases/download/v{{versao}}/{ARQUIVO}"
URL_CONTROLE = f"{_BRUTO}/{REPO}/main/controle.json"

URL_PORTAL = "https://adecoagro.saas-solinftec.com/#!/login/"

EMPACOTADO = bool(getattr(sys, "frozen", False))


def pasta_app() -> Path:
    """Pasta do usuário onde ficam o programa, o log e as credenciais."""
    if os.environ.get("AUTOFICHA_PASTA"):
        pasta = Path(os.environ["AUTOFICHA_PASTA"])
    elif WINDOWS:
        pasta = Path(os.environ["LOCALAPPDATA"]) / NOME
    elif MAC:
        pasta = Path.home() / "Library" / "Application Support" / NOME
    else:
        pasta = Path.home() / ".local" / "share" / NOME
    pasta.mkdir(parents=True, exist_ok=True)
    return pasta


def exe_instalado() -> Path:
    return pasta_app() / (f"{NOME}.exe" if WINDOWS else NOME)


def recurso(nome: str) -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    return base / "recursos" / nome
