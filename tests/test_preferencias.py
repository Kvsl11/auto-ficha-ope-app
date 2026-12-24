import pytest

from autoficha import preferencias


@pytest.fixture(autouse=True)
def pasta(tmp_path, monkeypatch):
    monkeypatch.setenv("AUTOFICHA_PASTA", str(tmp_path))
    return tmp_path


def test_vem_tudo_ligado_e_lembra_quando_desligam():
    assert preferencias.carregar() == preferencias.PADRAO
    preferencias.salvar(segundo_plano=False)
    assert preferencias.carregar() == {**preferencias.PADRAO, "segundo_plano": False}


@pytest.mark.parametrize("texto", ["", "[]", '{"segundo_plano": "x"}'])
def test_arquivo_estragado_volta_ao_padrao(pasta, texto):
    (pasta / "preferencias.json").write_text(texto)
    assert preferencias.carregar() == preferencias.PADRAO
