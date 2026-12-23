import json

import pytest

from autoficha import config, credenciais


@pytest.fixture(autouse=True)
def pasta(tmp_path, monkeypatch):
    monkeypatch.setenv("AUTOFICHA_PASTA", str(tmp_path / "app"))
    if not config.WINDOWS:  # DPAPI só existe no Windows
        monkeypatch.setattr(credenciais, "_proteger", lambda b: b[::-1])
        monkeypatch.setattr(credenciais, "_desproteger", lambda b: b[::-1])
    return tmp_path


def test_salvar_carregar_remover(pasta):
    credenciais.salvar("maria", "çã 123")
    assert credenciais.carregar() == ("maria", "çã 123")
    assert b"maria" not in (pasta / "app" / "credenciais.dat").read_bytes()
    credenciais.remover()
    assert credenciais.carregar() == ("", "")


def test_arquivo_estragado_nao_derruba(pasta):
    credenciais.salvar("a", "b")
    (pasta / "app" / "credenciais.dat").write_bytes(b"xx")
    assert credenciais.carregar() == ("", "")


def test_importar_da_versao_antiga(pasta):
    antigo = pasta / "credenciais.json"
    antigo.write_text(json.dumps({"usuario": "u", "senha": "s"}))
    credenciais.importar(antigo)
    assert credenciais.carregar() == ("u", "s")
    assert not antigo.exists()
