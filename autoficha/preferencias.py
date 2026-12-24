"""Escolhas da tela que o app lembra na próxima vez que abrir."""

import json
import logging

from . import config

log = logging.getLogger(__name__)

PADRAO = {"segundo_plano": True, "mostrar_mouse": True}


def _arquivo():
    return config.pasta_app() / "preferencias.json"


def carregar() -> dict:
    try:
        salvas = json.loads(_arquivo().read_text("utf-8"))
        return {k: salvas[k] if type(salvas.get(k)) is type(v) else v for k, v in PADRAO.items()}
    except FileNotFoundError:
        pass
    except (OSError, ValueError, AttributeError):
        log.warning("Preferências ilegíveis; usando o padrão", exc_info=True)
    return dict(PADRAO)


def salvar(**escolhas):
    try:
        _arquivo().write_text(json.dumps({**carregar(), **escolhas}), "utf-8")
    except OSError:
        log.warning("Preferências não salvas", exc_info=True)
