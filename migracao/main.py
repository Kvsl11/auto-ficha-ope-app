"""Ponte entre o app antigo (pasta com Python313 e .bat) e o AutoFichaOPE.exe.

Publicado como main.py no repositório ANTIGO, é baixado pelo atualizador que já
existe nas máquinas. Baixa o .exe novo, confere, instala levando as credenciais
e o abre. Nas próximas vezes, o atalho antigo só abre o .exe instalado.

Se algo falhar, abre a última versão antiga, para ninguém ficar sem trabalhar.
Usa somente a biblioteca padrão do Python.
"""

import hashlib
import json
import os
import ssl
import subprocess
import sys
import urllib.request

REPO_NOVO = "Kvsl11/auto-ficha-ope-app"
VERSAO_ANTIGA = (
    "https://raw.githubusercontent.com/Kvsl11/auto_fix_sgpa/"
    "2977fc7/main.py"
)
ULTIMO = f"https://github.com/{REPO_NOVO}/releases"

PASTA_ANTIGA = os.path.dirname(os.path.abspath(__file__))
PASTA_NOVA = os.path.join(
    os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), "AutoFichaOPE"
)
INSTALADO = os.path.join(PASTA_NOVA, "AutoFichaOPE.exe")


def contexto_ssl():
    # Usa os certificados do Windows; a flag estrita do Python 3.13 recusa
    # certificados de alguns proxies corporativos que o Windows aceita.
    contexto = ssl.create_default_context()
    contexto.verify_flags &= ~ssl.VERIFY_X509_STRICT
    return contexto


def baixar(url):
    with urllib.request.urlopen(url, timeout=60, context=contexto_ssl()) as r:
        return r.read()


def migrar():
    dados = json.loads(baixar(f"{ULTIMO}/latest/download/versao.json"))
    conteudo = baixar(f"{ULTIMO}/download/v{dados['versao']}/AutoFichaOPE.exe")
    if hashlib.sha256(conteudo).hexdigest() != dados["sha256"]:
        raise RuntimeError("arquivo baixado está corrompido")
    baixado = os.path.join(PASTA_ANTIGA, "AutoFichaOPE.exe")
    with open(baixado, "wb") as arquivo:
        arquivo.write(conteudo)
    subprocess.Popen(
        [baixado, "--importar", os.path.join(PASTA_ANTIGA, "credenciais.json")],
        cwd=PASTA_ANTIGA,
    )


def abrir_antigo():
    legado = os.path.join(PASTA_ANTIGA, "main_antigo.py")
    if not os.path.exists(legado):
        conteudo = baixar(VERSAO_ANTIGA)
        with open(legado, "wb") as arquivo:
            arquivo.write(conteudo)
    subprocess.Popen([sys.executable, legado], cwd=PASTA_ANTIGA)


def registrar(erro):
    with open(os.path.join(PASTA_ANTIGA, "migracao.log"), "a", encoding="utf-8") as f:
        f.write(f"{erro!r}\n")


def main():
    if os.path.exists(INSTALADO):
        subprocess.Popen([INSTALADO], cwd=PASTA_NOVA)
        return
    try:
        migrar()
    except Exception as erro:
        registrar(erro)
        try:
            abrir_antigo()
        except Exception as erro2:
            registrar(erro2)
            import tkinter as tk
            from tkinter import messagebox

            raiz = tk.Tk()
            raiz.withdraw()
            messagebox.showerror(
                "AUTO. FICHA - OPE",
                "Não foi possível abrir o app. Verifique a internet e tente de novo.",
            )
            raiz.destroy()


if __name__ == "__main__":
    main()
