# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import (
    collect_all,
    collect_data_files,
    collect_submodules,
    copy_metadata,
)

block_cipher = None

datas = [
    ("assets", "assets"),
]
for pkg in (
    "chromadb",
    "sentence_transformers",
    "transformers",
    "huggingface_hub",
    "tokenizers",
    "safetensors",
    "tqdm",
    "regex",
    "requests",
    "packaging",
    "filelock",
    "numpy",
    "torch",
):
    try:
        datas += copy_metadata(pkg)
    except Exception:
        pass

pyside6_datas, pyside6_binaries, pyside6_hidden = collect_all("PySide6")
chroma_datas, chroma_binaries, chroma_hidden = collect_all("chromadb")
sbert_datas = collect_data_files("sentence_transformers")
sbert_hidden = collect_submodules("sentence_transformers")

datas += pyside6_datas + chroma_datas + sbert_datas
binaries = list(pyside6_binaries) + list(chroma_binaries)

hiddenimports = [
    "langchain_chroma",
    "langchain_huggingface",
    "langchain_community.document_loaders",
    "langchain_text_splitters",
    "sqlite3",
    "pysqlite3",
    "onnxruntime",
    "tokenizers",
    "huggingface_hub",
    "transformers",
] + pyside6_hidden + chroma_hidden + sbert_hidden

excludes = [
    "nvidia",
    "triton",
    "torch.utils.tensorboard",
    "tensorboard",
    "matplotlib",
    "IPython",
    "jupyter",
    "notebook",
    "pytest",
    "tkinter",
]

a = Analysis(
    ["main.py"],
    pathex=["."],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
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
    name="tomo-ai",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon="assets/logo.ico",
)
