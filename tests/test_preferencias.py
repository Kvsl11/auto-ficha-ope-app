import pytest

from autoficha import preferencias


@pytest.fixture(autouse=True)
def pasta(tmp_path, monkeypatch):
    monkeypatch.setenv("AUTOFICHA_PASTA", str(tmp_path))
    return tmp_path


def test_segundo_plano_vem_ligada_e_lembra_quando_desligam():
    assert preferencias.carregar() == {"segundo_plano": True}
    preferencias.salvar(segundo_plano=False)
    assert preferencias.carregar() == {"segundo_plano": False}


@pytest.mark.parametrize("texto", ["", "[]", '{"segundo_plano": "x"}'])
def test_arquivo_estragado_volta_ao_padrao(pasta, texto):
    (pasta / "preferencias.json").write_text(texto)
    assert preferencias.carregar() == {"segundo_plano": True}
