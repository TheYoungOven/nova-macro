"""Entry point for the Windows build (PyInstaller)."""
import os
import sys

if getattr(sys, "frozen", False):
    base = os.path.dirname(sys.executable)
    tess = os.path.join(base, "tesseract")
    os.environ["PATH"] = tess + os.pathsep + os.environ.get("PATH", "")
    os.environ.setdefault("TESSDATA_PREFIX", os.path.join(tess, "tessdata"))

from nova.__main__ import main  # noqa: E402

main()
