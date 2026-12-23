# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for Capture Studio (optimised v1.1.0+).

Build modes (set env CS_ONEFILE=1 for the portable single-file EXE):
  onedir (installer payload, fast start - no _MEI extraction on every launch):
      pyinstaller --noconfirm --clean --distpath dist packaging/CaptureStudio.spec
  onefile (portable EXE):
      CS_ONEFILE=1 pyinstaller --noconfirm --clean --distpath dist_portable packaging/CaptureStudio.spec

Only QtCore/QtGui/QtWidgets are imported by the app. Unused PyQt5 modules,
stdlib modules, Qt DLLs/plugins/translations are excluded/pruned to shrink both
artifacts and cut memory and start-up time. The full offline AI stack
(OpenCV DNN + bundled ONNX models + haarcascade face cascade) is kept intact:
  - models/u2netp.onnx                    (smart cutout / background removal)
  - models/realesr-general-x4v3.onnx      (AI upscale HD~4K)
  - cv2/data/haarcascade_frontalface_default.xml (AI face mosaic)
UPX stays off (avoids decompression delay and antivirus false positives).
"""

import os
import sys

ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))
SRC = os.path.join(ROOT, "src")
MODELS = os.path.join(SRC, "models")
ICON = os.path.join(ROOT, "installer", "capture_studio.ico")
ONEFILE = os.environ.get("CS_ONEFILE") == "1"

# --- bundled AI models (must never be dropped) ---
MODEL_DATAS = []
for _name in ("u2netp.onnx", "realesr-general-x4v3.onnx"):
    _p = os.path.join(MODELS, _name)
    if not os.path.isfile(_p):
        raise SystemExit(f"[capture-studio] missing AI model: {_p}")
    MODEL_DATAS.append((_p, "models"))

# --- OpenCV Haar cascade for local face mosaic (ship explicitly so pruning cannot remove it) ---
CASCADE_DATAS = []
try:
    import importlib.util as _ilu

    _cv2_spec = _ilu.find_spec("cv2")
    if _cv2_spec and _cv2_spec.submodule_search_locations:
        for _cv2_dir in list(_cv2_spec.submodule_search_locations):
            _cand = os.path.join(_cv2_dir, "data", "haarcascade_frontalface_default.xml")
            if os.path.isfile(_cand):
                CASCADE_DATAS.append((_cand, os.path.join("cv2", "data")))
                break
except Exception as _e:  # pragma: no cover
    print("[capture-studio] cascade lookup skipped: %r" % (_e,))

# --- unused PyQt5 modules (app imports only QtCore, QtGui, QtWidgets) ---
QT_EXCLUDES = [
    "PyQt5.QtBluetooth",
    "PyQt5.QtDBus",
    "PyQt5.QtDesigner",
    "PyQt5.QtHelp",
    "PyQt5.QtLocation",
    "PyQt5.QtMultimedia",
    "PyQt5.QtMultimediaWidgets",
    "PyQt5.QtNetwork",
    "PyQt5.QtNfc",
    "PyQt5.QtOpenGL",
    "PyQt5.QtPositioning",
    "PyQt5.QtPrintSupport",
    "PyQt5.QtQml",
    "PyQt5.QtQuick",
    "PyQt5.QtQuick3D",
    "PyQt5.QtQuickWidgets",
    "PyQt5.QtRemoteObjects",
    "PyQt5.QtSensors",
    "PyQt5.QtSerialPort",
    "PyQt5.QtSql",
    "PyQt5.QtSvg",
    "PyQt5.QtTest",
    "PyQt5.QtTextToSpeech",
    "PyQt5.QtWebChannel",
    "PyQt5.QtWebEngine",
    "PyQt5.QtWebEngineCore",
    "PyQt5.QtWebEngineWidgets",
    "PyQt5.QtWebSockets",
    "PyQt5.QtWinExtras",
    "PyQt5.QtX11Extras",
    "PyQt5.QtXml",
    "PyQt5.QtXmlPatterns",
]

# --- unused Python standard library / 3rd-party modules ---
# NOTE: subprocess, tempfile, sqlite3, ctypes, html, winreg, xml? -> the OCR/AI stack uses
# subprocess (Tesseract / Windows OCR PowerShell), sqlite3 (storage), datetime, uuid, json.
# zipfile/shutil/pathlib are kept because PyInstaller's pyi_rth_inspect hook imports zipfile
# at startup. numpy/cv2 need the rest of the core stdlib, so only clearly-unused packages
# are excluded here.
STDLIB_EXCLUDES = [
    "unittest", "pydoc", "pydoc_data", "tkinter", "_tkinter", "turtle", "turtledemo",
    "email", "http", "xml", "xmlrpc", "ftplib", "netrc",
    "ssl", "_ssl",
    "asyncio", "concurrent", "multiprocessing", "webbrowser", "socketserver",
    "imaplib", "poplib", "smtplib", "telnetlib", "wsgiref", "curses", "dbm",
    "doctest", "ensurepip", "idlelib", "lib2to3", "pdb", "profile", "pstats",
    "shelve", "venv", "wave", "zoneinfo",
    "PIL", "scipy", "matplotlib", "pandas", "IPython", "pytest", "notebook",
]

# --- DLLs / plugins / translations never loaded by this app ---
DROP_BIN_NAMES = {
    "opengl32sw.dll", "d3dcompiler_47.dll", "libegl.dll", "libglesv2.dll",
    "qt5quick.dll", "qt5quickwidgets.dll", "qt5qml.dll", "qt5qmlmodels.dll",
    "qt5network.dll", "qt5dbus.dll", "qt5svg.dll", "qt5websockets.dll",
    "qt5webchannel.dll", "qt5xml.dll", "qt5printsupport.dll", "qt5sql.dll",
    "qt5test.dll", "qt5multimedia.dll", "qt5opengl.dll",
    "libcrypto-3.dll", "libssl-3.dll", "libcrypto-3-x64.dll", "libssl-3-x64.dll",
    "_ssl.pyd", "_hashlib.pyd", "_socket.pyd", "select.pyd", "pyexpat.pyd",
    "_elementtree.pyd", "_decimal.pyd", "_bz2.pyd", "_lzma.pyd", "unicodedata.pyd",
}
# OpenCV's ffmpeg video I/O backend (~25MB) is only for cv2.VideoCapture/VideoWriter,
# which this app never calls; OpenCV DNN (ONNX models) does not need it.
DROP_BIN_PREFIXES = ("opencv_videoio_ffmpeg", "opencv_ffmpeg")
KEEP_QT_PLUGINS = {
    # Windows release set
    "qwindows.dll", "qoffscreen.dll", "qminimal.dll", "qwindowsvistastyle.dll",
    "qico.dll", "qjpeg.dll", "qwebp.dll", "qgif.dll",
    # Linux equivalents (only used for local smoke builds; absent on Windows)
    "libqoffscreen.so", "libqxcb.so", "libqminimal.so",
}
# Only this Haar cascade is used (detect_faces_local); other cv2/data XMLs are dropped.
KEEP_CV2_DATA = {"haarcascade_frontalface_default.xml"}

# PyQt5 5.15 wheels bundle an old Visual C++ runtime (14.26, VS2019) under PyQt5/Qt5/bin.
# Loading that old msvcp140.dll first mixes it with the newer vcruntime140.dll/python311.dll
# and causes intermittent 0xC0000005 access violations on startup. Drop the PyQt5 copies and
# ship one consistent, newer set from the build machine's System32 at the archive root instead.
CRT_DLLS = {
    "msvcp140.dll", "msvcp140_1.dll", "msvcp140_2.dll", "msvcp140_atomic_wait.dll",
    "vcruntime140.dll", "vcruntime140_1.dll", "concrt140.dll",
}


def should_drop(entry_name: str) -> bool:
    n = entry_name.replace("\\", "/").lower()
    base = n.rsplit("/", 1)[-1]
    if base in DROP_BIN_NAMES:
        return True
    if base.startswith(DROP_BIN_PREFIXES):
        return True
    if "pyqt5/" in n and base in CRT_DLLS:
        return True
    if "/qt5/translations/" in n:
        return True
    if "/qt5/plugins/" in n:
        return base not in KEEP_QT_PLUGINS
    if "/cv2/data/" in n and base not in KEEP_CV2_DATA and not base.endswith(".py") and not base.endswith(".pyc"):
        return True
    # never drop the bundled ONNX models
    if "/models/" in n and base.endswith(".onnx"):
        return False
    return False


# --- Guard against PyInstaller's QtLibraryInfo occasionally failing / resolving a wrong Qt prefix ---
def _ensure_qt_locations():
    try:
        import importlib.util
        import json as _json
        import pathlib
        import subprocess as _sp
        from PyInstaller.utils.hooks import qt as _pqt

        info = _pqt.get_qt_library_info("PyQt5")
        spec = importlib.util.find_spec("PyQt5")
        if not spec or not spec.submodule_search_locations:
            return
        pkg_dir = None
        qt5 = None
        for cand_pkg in list(spec.submodule_search_locations):
            cand = os.path.join(cand_pkg, "Qt5")
            if os.path.isdir(os.path.join(cand, "plugins")):
                pkg_dir = cand_pkg
                qt5 = cand
                break
        if not qt5:
            return
        try:
            cur_loc = getattr(info, "location", None)
        except Exception:
            cur_loc = None
        cur_ver = getattr(info, "version", None)
        cur_ok = (
            isinstance(cur_loc, dict)
            and os.path.isdir(str(cur_loc.get("PluginsPath", "")))
            and os.path.isdir(str(cur_loc.get("TranslationsPath", "")))
            and cur_ver is not None
        )
        if cur_ok:
            return
        probe = (
            "import json\n"
            "from PyQt5.QtCore import QLibraryInfo as Q\n"
            "names = ['PrefixPath','DocumentationPath','HeadersPath','LibrariesPath','BinariesPath',"
            "'PluginsPath','ImportsPath','Qml2ImportsPath','ArchDataPath','DataPath','TranslationsPath',"
            "'ExamplesPath','TestsPath','SettingsPath']\n"
            "loc = {}\n"
            "for n in names:\n"
            "    try:\n"
            "        loc[n] = Q.location(getattr(Q, n))\n"
            "    except Exception:\n"
            "        pass\n"
            "print(json.dumps({'version': Q.version().segments(), 'location': loc}))\n"
        )
        probed = None
        try:
            res = _sp.run([sys.executable, "-c", probe], capture_output=True, text=True, timeout=60)
            if res.returncode == 0 and res.stdout.strip():
                probed = _json.loads(res.stdout.strip().splitlines()[-1])
        except Exception:
            probed = None
        if probed and probed.get("version"):
            version = probed["version"]
            loc = dict(probed.get("location") or {})
        else:
            version = [5, 15, 2]
            loc = {}
        if not os.path.isdir(str(loc.get("PluginsPath", ""))):
            loc.update({
                "PrefixPath": qt5,
                "BinariesPath": os.path.join(qt5, "bin"),
                "LibrariesPath": os.path.join(qt5, "lib"),
                "PluginsPath": os.path.join(qt5, "plugins"),
                "TranslationsPath": os.path.join(qt5, "translations"),
                "DataPath": qt5,
                "LibraryExecutablesPath": os.path.join(qt5, "bin"),
            })
        info.version = version
        info.is_debug_build = False
        info.location = loc
        info.package_location = pathlib.Path(pkg_dir).resolve()
        info.qt_inside_package = True
        info.qt_lib_dir = pathlib.Path(qt5, "bin").resolve()
        print("[capture-studio] patched QtLibraryInfo: version=%s plugins=%s" % (version, loc.get("PluginsPath")))
    except Exception as _e:  # never let diagnostics break the build
        print("[capture-studio] QtLibraryInfo check skipped: %r" % (_e,))


_ensure_qt_locations()

a = Analysis(
    [os.path.join(SRC, "main.py")],
    pathex=[SRC],
    binaries=[],
    datas=MODEL_DATAS + CASCADE_DATAS,
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=QT_EXCLUDES + STDLIB_EXCLUDES,
    noarchive=False,
    optimize=0,
)

# Drop unused Qt DLLs/plugins/translations and OpenCV ffmpeg/unused cascade data.
_before_bins = len(a.binaries)
a.binaries = [b for b in a.binaries if not should_drop(b[0])]
_dropped_bins = _before_bins - len(a.binaries)
_before_datas = len(a.datas)
a.datas = [d for d in a.datas if not should_drop(d[0])]
_dropped_datas = _before_datas - len(a.datas)

print(
    f"[capture-studio] spec pruning: pure {len(a.pure)}, binaries {_before_bins}->{len(a.binaries)} "
    f"(dropped {_dropped_bins}), datas {_before_datas}->{len(a.datas)} (dropped {_dropped_datas}), onefile={ONEFILE}"
)
print("[capture-studio] bundled AI datas:")
for _d in list(a.datas):
    _dn = str(_d[0]).replace("\\", "/").lower()
    if "models/" in _dn or "haarcascade" in _dn:
        print("   ", _d[0], "->", _d[1])
print("[capture-studio] largest binaries:")
for _b, _sz in sorted(
    ((str(b[0]), os.path.getsize(b[1]) if os.path.isfile(b[1]) else 0) for b in a.binaries),
    key=lambda x: -x[1],
)[:15]:
    print(f"    {_sz/1048576:7.2f} MB  {_b}")

# Replace the bundled VC runtime with one consistent newer set from System32 (Windows builds).
_system_crt_dir = os.environ.get("CS_SYSTEM_CRT_DIR", "")
if os.name == "nt" and _system_crt_dir and os.path.isdir(_system_crt_dir):
    for _crt in ("msvcp140.dll", "msvcp140_1.dll", "vcruntime140.dll", "vcruntime140_1.dll"):
        _src = os.path.join(_system_crt_dir, _crt)
        if os.path.isfile(_src):
            a.binaries = [b for b in a.binaries if b[0].replace("\\", "/").lower() != _crt]
            a.binaries.append((_crt, _src, "BINARY"))
    print("[capture-studio] system VC runtime added at archive root from " + _system_crt_dir)

pyz = PYZ(a.pure)

if ONEFILE:
    exe = EXE(
        pyz,
        a.scripts,
        a.binaries,
        a.datas,
        [],
        name="CaptureStudio",
        debug=False,
        bootloader_ignore_signals=False,
        strip=False,
        upx=False,
        upx_exclude=[],
        runtime_tmpdir=None,
        console=False,
        disable_windowed_traceback=False,
        argv_emulation=False,
        target_arch=None,
        codesign_identity=None,
        entitlements_file=None,
        icon=ICON if sys.platform.startswith("win") else None,
    )
else:
    exe = EXE(
        pyz,
        a.scripts,
        [],
        exclude_binaries=True,
        name="CaptureStudio",
        debug=False,
        bootloader_ignore_signals=False,
        strip=False,
        upx=False,
        console=False,
        disable_windowed_traceback=False,
        argv_emulation=False,
        target_arch=None,
        codesign_identity=None,
        entitlements_file=None,
        icon=ICON if sys.platform.startswith("win") else None,
    )
    coll = COLLECT(
        exe,
        a.binaries,
        a.datas,
        strip=False,
        upx=False,
        upx_exclude=[],
        name="CaptureStudio",
    )
