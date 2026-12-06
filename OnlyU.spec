"""Build: python build_exe.py"""
from importlib.metadata import distribution
from pathlib import Path
from PyInstaller.utils.hooks import copy_metadata

package = Path(distribution("wechatauto-replica").locate_file("wechatauto"))
# Only the audited database module is shipped, not the upstream GUI/OCR tools.
database_sources = [(str(package / name), "wechatauto")
                    for name in ("db.py", "logger.py", "param.py")]

a = Analysis(
    ["app.py"],
    pathex=[], binaries=[],
    datas=database_sources + copy_metadata("wechatauto-replica") + [("LICENSE", "."), ("THIRD_PARTY_NOTICES.md", "."), ("third_party", "third_party"), ("assets/onlyu.ico", "assets"), ("assets/cat-sprite.png", "assets"), ("assets/cat-animation.json", "assets")],
    hiddenimports=[
        "cryptography.hazmat.primitives.ciphers", "win32crypt", "zstandard",
        "colorama", "sqlite3", "hashlib", "hmac", "base64", "glob",
        "shutil", "struct", "unicodedata",
    ],
    excludes=["uiautomation", "rapidocr_onnxruntime", "cv2", "numpy",
              "pyautogui", "PyQt6.QtQml", "PyQt6.QtQuick", "PyQt6.QtWebEngineCore"],
    hookspath=[], hooksconfig={}, runtime_hooks=[], noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, a.binaries, a.datas, [],
    name="OnlyU", debug=False, bootloader_ignore_signals=False,
    strip=False, upx=False, console=False,
    icon="assets/onlyu.ico",
)
