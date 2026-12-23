"""Atualização automática do executável.

1. Lê versao.json do último release do GitHub.
2. Baixa o novo .exe para a pasta do app e confere o SHA-256.
3. Executa o novo .exe com --autoteste. Se ele não abrir, é descartado.
4. Troca os arquivos. O Windows permite renomear um .exe em uso, por isso não
   é preciso .bat nem programa auxiliar.
5. A nova versão vale na próxima abertura (ou ao clicar em Reiniciar).
"""

import logging
import os
import re
import subprocess
import time
from pathlib import Path

from . import VERSAO, config, rede

log = logging.getLogger(__name__)

SUFIXO_ANTERIOR = ".anterior"


class ErroAtualizacao(Exception):
    pass


def comparavel(versao):
    if not re.fullmatch(r"\d+(\.\d+){0,3}", str(versao)):
        raise ErroAtualizacao(f"Versão inválida: {versao!r}")
    partes = [int(p) for p in str(versao).split(".")]
    return tuple(partes + [0] * (4 - len(partes)))


def procurar(versao_atual=VERSAO):
    """Devolve os dados da nova versão, ou None se já estiver atualizado."""
    dados = rede.ler_json(config.URL_VERSAO)
    if comparavel(dados["versao"]) <= comparavel(versao_atual):
        return None
    arquivo = dados.get("arquivos", {}).get(config.ARQUIVO)
    if arquivo is None:
        return None  # ainda não saiu para este sistema
    if not re.fullmatch(r"[0-9a-f]{64}", str(arquivo.get("sha256", ""))):
        raise ErroAtualizacao(f"versao.json sem SHA-256 válido para {config.ARQUIVO}")
    return {"versao": dados["versao"], **arquivo}


def ambiente_limpo():
    """Ambiente para abrir outra cópia do .exe como um processo independente."""
    return {**os.environ, "PYINSTALLER_RESET_ENVIRONMENT": "1"}


def testar(exe, versao_esperada):
    """Abre o novo .exe em modo de teste antes de confiar nele."""
    resultado = Path(f"{exe}.teste")
    resultado.unlink(missing_ok=True)
    try:
        processo = subprocess.run(
            [str(exe), "--autoteste", str(resultado)],
            env=ambiente_limpo(),
            timeout=180,
        )
        informada = resultado.read_text("utf-8") if resultado.exists() else ""
        if processo.returncode != 0 or informada != versao_esperada:
            raise ErroAtualizacao(
                f"A nova versão não passou no teste (código {processo.returncode}, "
                f"versão informada {informada!r})"
            )
    except (OSError, subprocess.TimeoutExpired) as erro:
        raise ErroAtualizacao(f"A nova versão não abriu: {erro}") from erro
    finally:
        resultado.unlink(missing_ok=True)


def trocar(novo, atual):
    """Coloca `novo` no lugar de `atual`; se falhar, desfaz."""
    novo, atual = Path(novo), Path(atual)
    anterior = None
    if atual.exists():
        anterior = _nome_livre(atual)
        _insistir(os.rename, atual, anterior)
    try:
        _insistir(os.replace, novo, atual)
    except OSError:
        if anterior:
            os.rename(anterior, atual)
        raise


def _insistir(acao, origem, destino):
    """O antivírus costuma segurar por instantes um .exe recém-criado."""
    for espera in (0.5, 1, 2, 4):
        try:
            return acao(origem, destino)
        except PermissionError:
            time.sleep(espera)
    return acao(origem, destino)


def _nome_livre(atual):
    n = 0
    while True:
        candidato = atual.with_name(f"{atual.name}{SUFIXO_ANTERIOR}{n or ''}")
        try:
            candidato.unlink(missing_ok=True)
            return candidato
        except OSError:  # ainda em uso por uma janela antiga
            n += 1


def limpar_sobras(exe):
    exe = Path(exe)
    for padrao in (f"{exe.name}{SUFIXO_ANTERIOR}*", f"{exe.stem}.novo*"):
        for sobra in exe.parent.glob(padrao):
            try:
                sobra.unlink()
            except OSError:
                pass  # em uso; fica para a próxima abertura


def baixar_e_instalar(dados, exe, ao_progredir=None):
    exe = Path(exe)
    versao = dados["versao"]
    novo = exe.with_name(f"{exe.stem}.novo.exe")
    try:
        soma = rede.baixar(
            config.URL_EXE.format(versao=versao),
            novo,
            ao_progredir,
            dados.get("tamanho", 0),
        )
        if soma != dados["sha256"]:
            raise ErroAtualizacao("O arquivo baixado está corrompido (SHA-256 diferente)")
        if not config.WINDOWS:
            novo.chmod(0o755)
        testar(novo, versao)
        trocar(novo, exe)
        log.info("Versão %s instalada em %s", versao, exe)
    finally:
        try:
            novo.unlink(missing_ok=True)
        except OSError:
            pass


def abrir(exe, *argumentos):
    subprocess.Popen(
        [str(exe), *argumentos],
        env=ambiente_limpo(),
        cwd=str(Path(exe).parent),
        close_fds=True,
    )
