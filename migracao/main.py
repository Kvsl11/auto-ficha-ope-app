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
import threading
import tkinter as tk
import urllib.request
from tkinter import messagebox, ttk

REPO_NOVO = "Kvsl11/auto-ficha-ope-app"
VERSAO_ANTIGA = (
    "https://raw.githubusercontent.com/Kvsl11/auto_fix_sgpa/"
    "2977fc73331042432242dfd8ebc5fa8c37e7d3c6/main.py"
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
    # Nome único: a pessoa pode clicar duas vezes no atalho.
    baixado = os.path.join(PASTA_ANTIGA, f"AutoFichaOPE-{os.getpid()}.exe")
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


def apagar_baixados():
    for nome in os.listdir(PASTA_ANTIGA):
        if nome.startswith("AutoFichaOPE-") and nome.endswith(".exe"):
            try:
                os.remove(os.path.join(PASTA_ANTIGA, nome))
            except OSError:
                pass  # ainda em uso


def executar():
    """Devolve a mensagem de erro, ou None se algum app foi aberto."""
    try:
        migrar()
    except Exception as erro:
        registrar(erro)
        try:
            abrir_antigo()
        except Exception as erro2:
            registrar(erro2)
            return "Não foi possível abrir o app. Verifique a internet e tente de novo."
    return None


def main():
    if os.path.exists(INSTALADO):
        subprocess.Popen([INSTALADO], cwd=PASTA_NOVA)
        apagar_baixados()
        return

    janela = tk.Tk()
    janela.title("AUTO. FICHA - OPE")
    janela.resizable(False, False)
    tk.Label(
        janela,
        text="Instalando a nova versão do app.\nIsso acontece só uma vez e pode levar alguns minutos.",
        font=("Segoe UI", 11),
        padx=32,
        pady=18,
    ).pack()
    barra = ttk.Progressbar(janela, mode="indeterminate", length=320)
    barra.pack(padx=32, pady=(0, 24))
    barra.start(12)
    janela.eval("tk::PlaceWindow . center")

    resultado = []
    tarefa = threading.Thread(target=lambda: resultado.append(executar()), daemon=True)
    tarefa.start()

    def conferir():
        if tarefa.is_alive():
            janela.after(200, conferir)
            return
        janela.withdraw()
        if resultado and resultado[0]:
            messagebox.showerror("AUTO. FICHA - OPE", resultado[0])
        janela.destroy()

    conferir()
    # Fechar a janela no meio não pode deixar uma instalação pela metade.
    janela.protocol("WM_DELETE_WINDOW", janela.iconify)
    janela.mainloop()


if __name__ == "__main__":
    main()
