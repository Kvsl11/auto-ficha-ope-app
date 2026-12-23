"""Gera versao.json, que os apps instalados leem para saber se há versão nova.

Uso: python ferramentas/manifesto.py PASTA_COM_OS_PROGRAMAS
"""

import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from autoficha import VERSAO  # noqa: E402

OBRIGATORIOS = ("AutoFichaOPE.exe", "AutoFichaOPE-linux")
PROGRAMAS = (
    *OBRIGATORIOS,
    "AutoFichaOPE-mac-arm64",
    "AutoFichaOPE-mac-intel",
    "AutoFichaOPE-android.apk",
)

pasta = Path(sys.argv[1])
arquivos = {}
for nome in PROGRAMAS:
    if nome not in OBRIGATORIOS and not (pasta / nome).exists():
        continue  # Mac e Android podem ser acrescentados ao release mais tarde
    dados = (pasta / nome).read_bytes()
    arquivos[nome] = {"sha256": hashlib.sha256(dados).hexdigest(), "tamanho": len(dados)}

# As versões 5.0.x e a migração leem o SHA-256 do Windows direto na raiz.
manifesto = {"versao": VERSAO, **arquivos["AutoFichaOPE.exe"], "arquivos": arquivos}
(pasta / "versao.json").write_text(json.dumps(manifesto, indent=2), "utf-8")
print(json.dumps(manifesto, indent=2))
