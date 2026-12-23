"""Nomes, caminhos e endereços usados pelo app."""

import os
import sys
from pathlib import Path

NOME = "AutoFichaOPE"
TITULO = "AUTO. FICHA - OPE"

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
URL_EXE = f"{_GITHUB}/{REPO}/releases/download/v{{versao}}/{NOME}.exe"
URL_CONTROLE = f"{_BRUTO}/{REPO}/main/controle.json"

URL_PORTAL = "https://adecoagro.saas-solinftec.com/#!/login/"

WINDOWS = os.name == "nt"
EMPACOTADO = bool(getattr(sys, "frozen", False))


def pasta_app() -> Path:
    """Pasta do usuário onde ficam o programa, o log e as credenciais."""
    if os.environ.get("AUTOFICHA_PASTA"):
        pasta = Path(os.environ["AUTOFICHA_PASTA"])
    elif WINDOWS:
        pasta = Path(os.environ["LOCALAPPDATA"]) / NOME
    else:
        pasta = Path.home() / ".local" / "share" / NOME
    pasta.mkdir(parents=True, exist_ok=True)
    return pasta


def exe_instalado() -> Path:
    return pasta_app() / f"{NOME}.exe"


def recurso(nome: str) -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    return base / "recursos" / nome
