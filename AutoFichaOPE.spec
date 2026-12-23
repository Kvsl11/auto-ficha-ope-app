# Gera um único AutoFichaOPE.exe, com Python e bibliotecas dentro.
# Uso: pyinstaller AutoFichaOPE.spec
import re
import sys
from pathlib import Path

versao = re.search(r'VERSAO = "([\d.]+)"', Path("autoficha/__init__.py").read_text("utf-8"))[1]

propriedades = None
if sys.platform == "win32":
    from PyInstaller.utils.win32 import versioninfo as vi

    numeros = tuple((list(map(int, versao.split("."))) + [0] * 4)[:4])
    propriedades = vi.VSVersionInfo(
        ffi=vi.FixedFileInfo(filevers=numeros, prodvers=numeros),
        kids=[
            vi.StringFileInfo(
                [
                    vi.StringTable(
                        "041604B0",
                        [
                            vi.StringStruct("FileDescription", "AUTO. FICHA - OPE"),
                            vi.StringStruct("ProductName", "AUTO. FICHA - OPE"),
                            vi.StringStruct("FileVersion", versao),
                            vi.StringStruct("ProductVersion", versao),
                            vi.StringStruct("OriginalFilename", "AutoFichaOPE.exe"),
                        ],
                    )
                ]
            ),
            vi.VarFileInfo([vi.VarStruct("Translation", [0x0416, 1200])]),
        ],
    )

a = Analysis(
    ["principal.py"],
    datas=[("recursos/icone.ico", "recursos")],
    hiddenimports=["undetected_chromedriver", "setuptools", "distutils", "distutils.version"]
    + (["win32com.client", "pythoncom"] if sys.platform == "win32" else []),
    excludes=["pytest", "PIL.ImageQt", "numpy"],
)
exe = EXE(
    PYZ(a.pure),
    a.scripts,
    a.binaries,
    a.datas,
    name="AutoFichaOPE.exe" if sys.platform != "win32" else "AutoFichaOPE",
    icon="recursos/icone.ico",
    version=propriedades,
    console=False,
    upx=False,
)
