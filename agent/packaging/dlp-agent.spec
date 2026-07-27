# PyInstaller spec building two executables from one codebase:
#   dlp-agent.exe      - console/service worker (no window when run by the SCM)
#   dlp-agent-tray.exe - windowed tray application
#
# Build:  pyinstaller packaging/dlp-agent.spec --noconfirm
block_cipher = None

_hidden = [
    "win32timezone",      # pywin32 needs this at runtime and it is not auto-detected
    "pkg_resources",
]

service_a = Analysis(
    ["../src/service_entry.py"],
    pathex=[".."],
    binaries=[],
    datas=[],
    hiddenimports=_hidden,
    hookspath=[],
    runtime_hooks=[],
    excludes=["tkinter", "matplotlib", "numpy", "pandas"],
    cipher=block_cipher,
)
service_pyz = PYZ(service_a.pure, service_a.zipped_data, cipher=block_cipher)
service_exe = EXE(
    service_pyz,
    service_a.scripts,
    service_a.binaries,
    service_a.zipfiles,
    service_a.datas,
    name="dlp-agent",
    console=True,        # required: the Service Control Manager hosts this
    debug=False,
    strip=False,
    upx=False,
)

tray_a = Analysis(
    ["../src/tray_entry.py"],
    pathex=[".."],
    binaries=[],
    datas=[],
    hiddenimports=_hidden + ["pystray._win32", "PIL.Image", "PIL.ImageDraw"],
    hookspath=[],
    runtime_hooks=[],
    excludes=["matplotlib", "numpy", "pandas"],
    cipher=block_cipher,
)
tray_pyz = PYZ(tray_a.pure, tray_a.zipped_data, cipher=block_cipher)
tray_exe = EXE(
    tray_pyz,
    tray_a.scripts,
    tray_a.binaries,
    tray_a.zipfiles,
    tray_a.datas,
    name="dlp-agent-tray",
    console=False,       # no console window - this is the point
    debug=False,
    strip=False,
    upx=False,
)
