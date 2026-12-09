# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import (
    collect_all,
    collect_data_files,
    collect_submodules,
    copy_metadata,
)

block_cipher = None

# Coleta metadados exigidos em runtime pelo HuggingFace / Sentence Transformers / ChromaDB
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

# Coleta dados e submódulos de ChromaDB e Sentence Transformers sem puxar lixo desnecessário
chroma_datas, chroma_binaries, chroma_hidden = collect_all("chromadb")
sbert_datas = collect_data_files("sentence_transformers")
sbert_hidden = collect_submodules("sentence_transformers")

datas += chroma_datas + sbert_datas
binaries = list(chroma_binaries)

hiddenimports = [
    # Interface
    "PySide6.QtCore",
    "PySide6.QtGui",
    "PySide6.QtWidgets",
    "PySide6.QtSvg",
    # LangChain / RAG
    "langchain_chroma",
    "langchain_huggingface",
    "langchain_community.document_loaders",
    "langchain_text_splitters",
    # ChromaDB / SQLite / Sentence Transformers
    "sqlite3",
    "pysqlite3",
    "onnxruntime",
    "tokenizers",
    "huggingface_hub",
    "transformers",
] + chroma_hidden + sbert_hidden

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
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon="assets/logo.ico",
)