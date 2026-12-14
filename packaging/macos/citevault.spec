# -*- mode: python ; coding: utf-8 -*-
import os
from pathlib import Path
from PyInstaller.utils.hooks import collect_submodules

ROOT = Path(SPECPATH).resolve().parents[1]
FRONTEND_DIST = ROOT / "frontend" / "dist"
APP_VERSION = os.environ.get("CITEVAULT_VERSION", "0.2.1")

hiddenimports = (
    collect_submodules("citevault")
    + collect_submodules("uvicorn")
    + collect_submodules("fastapi")
    + collect_submodules("starlette")
    + collect_submodules("pydantic")
    + [
        "multipart",
        "python_multipart",
        "bibtexparser",
        "rispy",
        "pypdf",
        "yaml",
        "httpx",
        "httpcore",
        "anyio",
        "anyio._backends._asyncio",
        "sqlite3",
    ]
)

a = Analysis(
    [str(ROOT / "src" / "citevault" / "launcher.py")],
    pathex=[str(ROOT / "src")],
    binaries=[],
    datas=[
        (str(FRONTEND_DIST), "frontend_dist"),
        (str(ROOT / "LICENSE"), "."),
        (str(ROOT / "THIRD_PARTY_LICENSES.md"), "."),
    ],
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter", "matplotlib", "numpy", "scipy", "pandas"],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="CiteVault",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="CiteVault",
)

app = BUNDLE(
    coll,
    name="CiteVault.app",
    bundle_identifier="org.citevault.app",
    info_plist={
        "CFBundleName": "CiteVault",
        "CFBundleDisplayName": "CiteVault",
        "CFBundleShortVersionString": APP_VERSION,
        "CFBundleVersion": APP_VERSION,
        "NSHighResolutionCapable": True,
    },
)
