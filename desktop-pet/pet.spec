# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec：单文件、无控制台、剔除用不到的 Qt 原生库。

PyInstaller 命令行没有 --exclude-binary，必须在这里按 TOC 过滤。
"""
import os
import sys

block_cipher = None

# 必须排除的原生 DLL（路径分隔符用 / 或 \ 都兼容，这里统一成小写 basename 比较）
_DROP_DLL = {
    "opengl32sw.dll",
    "qt6quick.dll",
    "qt6qml.dll",
    "qt6qmlmodels.dll",
    "qt6qmlworkerscript.dll",
    "qt6pdf.dll",
    "qt6network.dll",
    "qt6opengl.dll",
    "qt6svg.dll",
    "qt6virtualkeyboard.dll",
    "qt6webenginecore.dll",
    "qt6multimedia.dll",
    "qt6multimediawidgets.dll",
    "qt6dbus.dll",
    "qt6designer.dll",
    "qt6shadertools.dll",
    "qt6quick3d.dll",
    "qt6quick3druntimerender.dll",
    "qt6quickcontrols2.dll",
    "qt6quickshapes.dll",
    "avcodec-63.dll",
    "avformat-63.dll",
    "avutil-61.dll",
    "swscale-8.dll",
    "swresample-6.dll",
}

# Qt 插件子目录：这些整目录都可以不要
_DROP_DIRS = (
    "pyinstaller/qt-plugins/",
    "pyinstaller/qt-plugins/imageformats/",
    "pyinstaller/qt-plugins/platforms/",
    "pyinstaller/qt-plugins/styles/",
    "pyinstaller/qt-plugins/iconengines/",
    "pyinstaller/qt-plugins/networkinformation/",
    "pyinstaller/qt-plugins/tls/",
    "pyinstaller/qt-plugins/generic/",
    "pyinstaller/qt-plugins/egldeviceintegrations/",
)

# 这两个插件目录必须保留（QWindows 平台插件 + 基础图片格式）
_KEEP_PLUGINS = (
    "qwindows.dll",
    "qjpeg.dll",
    "qico.dll",
    "qgif.dll",
    "qsvg.dll",
)


def _keep(dest: str) -> bool:
    low = dest.replace("\\", "/").lower()
    base = low.rsplit("/", 1)[-1]
    if base in _KEEP_PLUGINS:
        return True
    if base in _DROP_DLL:
        return False
    return True


a = Analysis(
    [os.path.join(SPECPATH, "pet.py")],
    pathex=[SPECPATH],
    binaries=[],
    # 动画素材不经过 datas（那会落到 _internal/anim，和运行时路径对不上），
    # 改由 build 后的拷贝步骤放到 exe 同级 anim/，见 _swap_dist.ps1 / _pack.ps1。
    datas=[],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "PySide6.QtWebEngineCore",
        "PySide6.QtWebEngineWidgets",
        "PySide6.QtWebEngineQuick",
        "PySide6.QtQml",
        "PySide6.QtQuick",
        "PySide6.QtQuick3D",
        "PySide6.QtQuickWidgets",
        "PySide6.Qt3DCore",
        "PySide6.Qt3DRender",
        "PySide6.QtMultimedia",
        "PySide6.QtMultimediaWidgets",
        "PySide6.QtCharts",
        "PySide6.QtDataVisualization",
        "PySide6.QtBluetooth",
        "PySide6.QtNfc",
        "PySide6.QtPositioning",
        "PySide6.QtSerialPort",
        "PySide6.QtSql",
        "PySide6.QtTest",
        "PySide6.QtPdf",
        "PySide6.QtPdfWidgets",
        "PySide6.QtDesigner",
        "PySide6.QtHelp",
        "PySide6.QtSvgWidgets",
        "PySide6.QtNetwork",
        "PySide6.QtOpenGL",
        "PySide6.QtOpenGLWidgets",
        # 注意：不要排除 email / http / urllib 相关模块！
        # urllib.request 内部 import email.parser / email.message，
        # 排除它们会导致启动时 ModuleNotFoundError: No module named 'email'。
        "tkinter",
        "unittest",
        "pydoc_data",
        "pdb",
    ],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

# ── 关键：按 dest 过滤 binaries ──
a.binaries = [b for b in a.binaries if _keep(b[0])]
a.datas = [d for d in a.datas if _keep(d[0])]

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

# 用 onedir（文件夹）模式，不用 onefile。
# onefile 每次启动都要把整个运行时解压到 %TEMP%\_MEIxxxx，
# 在部分机器上会失败并弹出 "Could not create temporary directory!"（已在本机复现）。
# onedir 只解包一次，启动更快，也更容易被安全软件接受。
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="DSH珍珠贝悬浮球",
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
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="DSH珍珠贝悬浮球",
)
