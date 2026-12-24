"""O atalho com o nome antigo vira o novo; o que não é do app fica em paz."""

import pytest

from autoficha import config, instalador


class Atalho:
    alvos = {}

    def __init__(self, caminho):
        self.caminho = caminho
        self.TargetPath = self.alvos.get(caminho, "")

    def Save(self):
        self.alvos[self.caminho] = self.TargetPath
        open(self.caminho, "w").close()


class Shell:
    def __init__(self, pasta):
        self.pasta = pasta

    def SpecialFolders(self, _nome):
        return str(self.pasta)

    CreateShortcut = staticmethod(Atalho)


@pytest.mark.parametrize("alvo, apaga", [("/app/x.exe", True), ("/outro/y.exe", False)])
def test_atalho_antigo(tmp_path, alvo, apaga):
    antigo = tmp_path / f"{config.TITULO_ANTIGO}.lnk"
    shell = Shell(tmp_path)
    assert not instalador._tirar_atalho_antigo(shell, "Desktop", "/app/x.exe")
    atalho = Atalho(str(antigo))
    atalho.TargetPath = alvo
    atalho.Save()
    assert instalador._tirar_atalho_antigo(shell, "Desktop", "/app/x.exe") == apaga
    assert antigo.exists() != apaga


@pytest.mark.skipif(not config.WINDOWS, reason="só no Windows")
def test_atalho_de_verdade(tmp_path):
    import pythoncom
    import win32com.client

    pythoncom.CoInitialize()
    real = win32com.client.Dispatch("WScript.Shell")

    class NaPasta(Shell):
        CreateShortcut = staticmethod(real.CreateShortcut)

    exe = tmp_path / "x.exe"
    exe.touch()
    atalho = real.CreateShortcut(str(tmp_path / f"{config.TITULO_ANTIGO}.lnk"))
    atalho.TargetPath = str(exe)
    atalho.Save()
    assert instalador._tirar_atalho_antigo(NaPasta(tmp_path), "Desktop", exe)
    instalador._salvar_atalho(NaPasta(tmp_path), "Desktop", exe)
    assert [p.name for p in tmp_path.glob("*.lnk")] == [f"{config.TITULO}.lnk"]
