# PyInstaller : dossier autonome (démarrage plus rapide qu'un exe unique).
from PyInstaller.utils.hooks import collect_all

datas, binaries, hiddenimports = collect_all("tdjson")

analysis = Analysis(
    ["main.py"],
    pathex=["."],
    binaries=binaries,
    datas=datas + [("resources/app.ico", "resources")],
    hiddenimports=hiddenimports + ["core.smoke"],
    excludes=["tkinter", "pytest", "PySide6.QtQml", "PySide6.QtQuick",
              "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.Qt3DCore"],
    noarchive=False,
)
pyz = PYZ(analysis.pure)
exe = EXE(
    pyz, analysis.scripts, [],
    exclude_binaries=True,
    name="MusicWidget",
    console=False,
    icon="resources/app.ico",
    upx=False,
)
coll = COLLECT(exe, analysis.binaries, analysis.datas, name="MusicWidget", upx=False)
