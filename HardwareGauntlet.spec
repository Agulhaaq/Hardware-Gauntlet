# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_submodules

hiddenimports = ['rich', 'psutil', 'hwscan', 'PIL', 'PIL.Image', 'PIL.ImageDraw', 'PIL.ImageTk', 'tkinter', 'tkinter.ttk']
hiddenimports += collect_submodules('hwscan')


a = Analysis(
    ['hwscan/__main__.py'],
    pathex=[],
    binaries=[],
    datas=[('assets', 'assets'), ('hwscan/locales', 'hwscan/locales')],
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='HardwareGauntlet',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=['assets/app.ico'],
)
