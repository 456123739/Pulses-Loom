# -*- mode: python ; coding: utf-8 -*-
# Pulses Loom v1.5.0 — the UI is customtkinter; the processing core is the
# audited v6 implementation in ntlg_lootgen.py.
from PyInstaller.utils.hooks import collect_data_files

block_cipher = None

datas = collect_data_files('customtkinter')
# Keep the vendored packages available to the package loader on all platforms.
datas += [('vendor/customtkinter/assets', 'vendor/customtkinter/assets'), ('assets', 'assets')]

a = Analysis(
    ['pulses_loom.py'],
    pathex=['.', 'vendor'],
    binaries=[],
    datas=datas,
    hiddenimports=[
        'tkinter', 'tkinter.ttk', 'tkinter.scrolledtext', 'tkinter.filedialog',
        'tkinter.messagebox', 'tkinter.font',
        'customtkinter', 'darkdetect', 'packaging',
        'tlg_ui', 'tlg_ui.theme', 'tlg_ui.components', 'tlg_ui.modern_gui', 'tlg_ui.settings_store',
        'tlg_ui.workbench', 'tlg_ui.drafts', 'tlg_ui.issue_board', 'tlg_ui.issues',
        'tlg_ui.log_view', 'tlg_ui.fonts',
        'tlg', 'tlg.version', 'tlg.models', 'tlg.service', 'tlg.jobs',
        'tlg.domain', 'tlg.domain.catalog', 'tlg.domain.parsing',
        'tlg.domain.blacklist', 'tlg.domain.loot', 'tlg.domain.duplicates',
        'tlg.api', 'tlg.api.server',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['numpy', 'pandas', 'matplotlib', 'PIL', 'test', 'unittest'],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)
pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name='Pulses-Loom',
    icon='assets/pulses-loom.ico',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
