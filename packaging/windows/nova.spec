# PyInstaller spec for Nova Macro on Windows (built by .github/workflows/windows.yml under MSYS2 UCRT64)
import os
ROOT = os.path.abspath(os.path.join(SPECPATH, "..", ".."))

a = Analysis(
    [os.path.join(SPECPATH, "nova_main.py")],
    pathex=[ROOT],
    datas=[(os.path.join(ROOT, "nova", "data"), os.path.join("nova", "data"))],
    hiddenimports=["nova.gui", "nova.core.win", "mss", "mss.windows"],
    hooksconfig={"gi": {"module-versions": {"Gtk": "4.0", "Adw": "1"}, "icons": ["Adwaita"], "themes": ["Adwaita"]}},
    excludes=["evdev", "tkinter"],
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="Nova", console=False,
          icon=os.path.join(SPECPATH, "nova.ico"))
coll = COLLECT(exe, a.binaries, a.datas, name="Nova")
