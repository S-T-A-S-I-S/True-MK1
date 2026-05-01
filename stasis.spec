# S.T.A.S.I.S. PyInstaller Build Spec
# -------------------------------------
# Run with: pyinstaller stasis.spec
#
# What this does:
#   - Bundles Python + all dependencies into a single folder (dist/STASIS/)
#   - User double-clicks STASIS.exe — no Python required
#   - Data folders (memory, voices, assets) are included

import os
from pathlib import Path

PROJECT_ROOT = Path(SPECPATH)

a = Analysis(
    ['main.py'],
    pathex=[str(PROJECT_ROOT)],
    binaries=[],
    datas=[
        # Include config and assets
        ('config',  'config'),
        ('assets',  'assets'),
        # Include empty data dirs (memory fills at runtime)
        ('data',    'data'),
    ],
    hiddenimports=[
        # These are dynamically imported and PyInstaller might miss them
        'tkinter',
        'tkinter.ttk',
        'tkinter.scrolledtext',
        'ttkbootstrap',
        'requests',
        'json',
        'threading',
        'pathlib',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        # Exclude heavy unused packages to shrink the build
        'matplotlib',
        'numpy',
        'pandas',
        'scipy',
        'PIL',
    ],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='STASIS',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,           # Compress — requires UPX installed
    console=False,      # No terminal window for end users
    disable_windowed_traceback=False,
    # icon='assets/stasis.ico',   # Uncomment when you have an icon
)

# One-folder mode (easier to debug than one-file)
coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='STASIS',
)
