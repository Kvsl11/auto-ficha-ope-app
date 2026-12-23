import hashlib
import json

import pytest

from autoficha import atualizador, config, rede

pytestmark = pytest.mark.skipif(config.WINDOWS, reason="usa scripts de shell")


def programa(versao, codigo=0):
    return f'#!/bin/sh\nprintf "{versao}" > "$2"\nexit {codigo}\n'.encode()


@pytest.fixture
def publicado(tmp_path, monkeypatch):
    """Simula um release no disco e um app instalado na versão 5.0.0."""
    release = tmp_path / "release"
    release.mkdir()
    instalado = tmp_path / "app" / "AutoFichaOPE.exe"
    instalado.parent.mkdir()
    instalado.write_bytes(b"antigo")
    monkeypatch.setattr(config, "URL_VERSAO", (release / "versao.json").as_uri())
    monkeypatch.setattr(config, "URL_EXE", release.as_uri() + "/{versao}.exe")

    def publicar(versao, conteudo, sha=None):
        (release / f"{versao}.exe").write_bytes(conteudo)
        sha = sha or hashlib.sha256(conteudo).hexdigest()
        (release / "versao.json").write_text(json.dumps({"versao": versao, "arquivos": {config.ARQUIVO: {"sha256": sha}}}))

    return publicar, instalado


def test_atualiza_e_limpa(publicado):
    publicar, exe = publicado
    publicar("5.0.1", programa("5.0.1"))
    progresso = []
    atualizador.baixar_e_instalar(atualizador.procurar("5.0.0"), exe, progresso.append)
    assert exe.read_bytes() == programa("5.0.1")
    assert progresso[-1] == 1.0
    atualizador.limpar_sobras(exe)
    assert [p.name for p in exe.parent.iterdir()] == [exe.name]


@pytest.mark.parametrize("publicada", ["5.0.0", "4.6.6", "5.0"])
def test_ignora_versao_igual_ou_menor(publicado, publicada):
    publicado[0](publicada, b"x")
    assert atualizador.procurar("5.0.0") is None


def test_versao_ainda_sem_programa_para_este_sistema(publicado, monkeypatch):
    publicado[0]("5.0.1", b"x")
    monkeypatch.setattr(config, "ARQUIVO", "AutoFichaOPE-outro")
    assert atualizador.procurar("5.0.0") is None


def test_compara_como_numero():
    assert atualizador.comparavel("5.0.10") > atualizador.comparavel("5.0.9")


@pytest.mark.parametrize(
    "conteudo, sha",
    [
        (programa("5.0.1"), "0" * 64),  # corrompido
        (programa("5.0.1", 1), None),  # não abre
        (programa("5.0.0"), None),  # versão trocada: causaria reinício sem fim
        (b"lixo", None),  # não é programa
    ],
)
def test_versao_ruim_nao_substitui_a_atual(publicado, conteudo, sha):
    publicar, exe = publicado
    publicar("5.0.1", conteudo, sha)
    with pytest.raises(atualizador.ErroAtualizacao):
        atualizador.baixar_e_instalar(atualizador.procurar("5.0.0"), exe)
    assert exe.read_bytes() == b"antigo"
    assert [p.name for p in exe.parent.iterdir()] == [exe.name]


def test_troca_desfaz_se_falhar(publicado, tmp_path):
    exe = publicado[1]
    with pytest.raises(OSError):
        atualizador.trocar(tmp_path / "nao_existe", exe)
    assert exe.read_bytes() == b"antigo"


def test_sem_internet_gera_erro_normal(monkeypatch):
    monkeypatch.setattr(config, "URL_VERSAO", "http://127.0.0.1:9/versao.json")
    with pytest.raises(OSError):
        rede.ler_json(config.URL_VERSAO, timeout=2)
