"""Acesso à internet, sempre com verificação de certificado."""

import hashlib
import json
import urllib.request

from . import VERSAO


def ativar_certificados_do_sistema():
    """Usa os certificados do Windows, inclusive os instalados pela empresa.

    É o que dispensa desligar a verificação SSL em redes com proxy corporativo.
    """
    import truststore

    truststore.inject_into_ssl()


def _abrir(url, timeout):
    pedido = urllib.request.Request(
        url,
        headers={"User-Agent": f"AutoFichaOPE/{VERSAO}", "Cache-Control": "no-cache"},
    )
    return urllib.request.urlopen(pedido, timeout=timeout)


def ler_json(url, timeout=15):
    with _abrir(url, timeout) as resposta:
        return json.loads(resposta.read().decode("utf-8-sig"))


def baixar(url, destino, ao_progredir=None, tamanho=0, timeout=60):
    """Baixa para `destino` e devolve o SHA-256 do que foi gravado."""
    soma = hashlib.sha256()
    recebido = 0
    with _abrir(url, timeout) as resposta, open(destino, "wb") as arquivo:
        total = int(resposta.headers.get("Content-Length") or tamanho or 0)
        while bloco := resposta.read(256 * 1024):
            arquivo.write(bloco)
            soma.update(bloco)
            recebido += len(bloco)
            if ao_progredir and total:
                ao_progredir(min(recebido / total, 1.0))
    return soma.hexdigest()
