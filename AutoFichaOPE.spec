# Gera um único arquivo, com Python e bibliotecas dentro. No Mac, também o .app.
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
    datas=[("recursos/icone.ico", "recursos"), ("recursos/icone.png", "recursos")],
    hiddenimports=["PIL._tkinter_finder", "undetected_chromedriver", "setuptools", "distutils", "distutils.version"]
    + (["win32com.client", "pythoncom"] if sys.platform == "win32" else ["keyring"]),
    excludes=["pytest", "PIL.ImageQt", "numpy"],
)
exe = EXE(
    PYZ(a.pure),
    a.scripts,
    a.binaries,
    a.datas,
    name="AutoFichaOPE",
    icon="recursos/icone.ico" if sys.platform == "win32" else None,
    version=propriedades,
    console=False,
    upx=False,
)
if sys.platform == "darwin":
    app = BUNDLE(
        exe,
        name="AutoFichaOPE.app",
        icon="recursos/icone.png",
        bundle_identifier="io.github.kvsl11.autofichaope",
        version=versao,
        info_plist={"CFBundleDisplayName": "AUTO. FICHA - OPE", "NSHighResolutionCapable": True},
    )
