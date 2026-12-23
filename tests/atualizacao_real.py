"""Teste de ponta a ponta da atualização, com executáveis de verdade.

Gera uma versão antiga e uma nova, publica a nova em um servidor local, abre a
antiga como se tivesse acabado de ser baixada e confere se ela se instala, se
atualiza e reabre sozinha na versão nova.

Uso: python tests/atualizacao_real.py
"""

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
REPO = "teste/teste"
ANTIGA, NOVA = "5.0.0", "99.0.0"
sys.path.insert(0, str(RAIZ))

from autoficha import config  # noqa: E402

PROGRAMA = config.exe_instalado().name


def gerar(pasta, versao, servidor):
    fonte = pasta / f"fonte-{versao}"
    fonte.mkdir()
    for nome in ("autoficha", "recursos"):
        shutil.copytree(RAIZ / nome, fonte / nome)
    for nome in ("principal.py", "AutoFichaOPE.spec"):
        shutil.copy(RAIZ / nome, fonte)
    (fonte / "autoficha" / "_build.py").write_text(
        f"REPO = {REPO!r}\nSERVIDOR = {servidor!r}\n"
    )
    inicio = fonte / "autoficha" / "__init__.py"
    texto = inicio.read_text("utf-8")
    inicio.write_text(re.sub(r'VERSAO = ".*"', f'VERSAO = "{versao}"', texto), "utf-8")
    return fonte, subprocess.Popen(
        [sys.executable, "-m", "PyInstaller", "--log-level", "ERROR", "AutoFichaOPE.spec"],
        cwd=fonte,
        # As duas versões são geradas ao mesmo tempo: cada uma com o seu cache.
        env={**os.environ, "PYINSTALLER_CONFIG_DIR": str(fonte / "cache")},
    )


def fechar_apps(app):
    if os.name == "nt":
        subprocess.run(["taskkill", "/f", "/im", app.name], capture_output=True)
        return
    subprocess.run(["pkill", "-9", "-f", str(app)])


def main():
    pasta = Path(tempfile.mkdtemp(prefix="autoficha-"))
    site = pasta / "site"
    site.mkdir()
    servidor = ThreadingHTTPServer(
        ("127.0.0.1", 0), partial(SimpleHTTPRequestHandler, directory=str(site))
    )
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    endereco = f"http://127.0.0.1:{servidor.server_port}"

    builds = {v: gerar(pasta, v, endereco) for v in (ANTIGA, NOVA)}
    exes = {}
    for versao, (fonte, processo) in builds.items():
        assert processo.wait() == 0, f"falhou ao gerar {versao}"
        exes[versao] = fonte / "dist" / PROGRAMA

    base = site / REPO
    (base / "releases/latest/download").mkdir(parents=True)
    (base / f"releases/download/v{NOVA}").mkdir(parents=True)
    (base / "main").mkdir()
    (base / "main/controle.json").write_text('{"ativo": true}')
    shutil.copy(exes[NOVA], base / f"releases/download/v{NOVA}/{config.ARQUIVO}")
    esperado = hashlib.sha256(exes[NOVA].read_bytes()).hexdigest()
    (base / "releases/latest/download/versao.json").write_text(
        json.dumps({"versao": NOVA, "arquivos": {config.ARQUIVO: {"sha256": esperado}}})
    )

    app = pasta / "instalado"
    downloads = pasta / "Downloads"
    downloads.mkdir()
    baixado = shutil.copy(exes[ANTIGA], downloads)
    instalado = app / PROGRAMA
    try:
        subprocess.Popen([baixado], env={**os.environ, "AUTOFICHA_PASTA": str(app)})
        limite = time.monotonic() + 150
        versao = app / "versao_instalada.txt"
        vistas = []
        while NOVA not in vistas:
            assert time.monotonic() < limite, f"não atualizou; versões vistas: {vistas}"
            time.sleep(0.2)
            try:
                atual = versao.read_text("utf-8")
            except OSError:
                continue
            if atual and atual not in vistas:
                vistas.append(atual)
        assert vistas == [ANTIGA, NOVA], vistas
        assert hashlib.sha256(instalado.read_bytes()).hexdigest() == esperado
        time.sleep(5)
        registro = (app / "autoficha.log").read_text("utf-8")
        assert registro.count("Iniciando versão") == 3, "reinício inesperado"
        assert "Traceback" not in registro
        print("OK: instalou, atualizou e reabriu na versão", NOVA)
    finally:
        if (app / "autoficha.log").exists():
            print((app / "autoficha.log").read_text("utf-8"))
        fechar_apps(instalado)
        servidor.shutdown()
        time.sleep(1)
        shutil.rmtree(pasta, ignore_errors=True)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
