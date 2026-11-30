"""
Indexação de livros do Tomo AI
------------------------------
Lê os documentos da pasta de livros configurada, divide o texto em trechos (chunks)
com sobreposição e grava/atualiza a coleção vetorial usada na consulta de regras e lore.

Uso:
  python -m rpgassistant.indexar
  python -m rpgassistant.indexar --livros caminho/livros --chroma caminho/chroma
"""

from __future__ import annotations

import argparse
import hashlib
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Tuple

from rpgassistant import config
from rpgassistant.logs import configurar_logs

EXTENSOES_SUPORTADAS: Tuple[str, ...] = (".txt", ".md", ".markdown", ".pdf")

_ESPACOS_RE = re.compile(r"[ \t]+")
_QUEBRAS_MULTIPLAS_RE = re.compile(r"\n{3,}")


@dataclass(frozen=True)
class TrechoLivro:
    """Representa um trecho pronto para indexação vetorial."""

    id_trecho: str
    livro: str
    fonte: str
    indice_trecho: int
    texto: str
    metadados: Dict[str, Any]


@dataclass(frozen=True)
class ResultadoIndexacao:
    """Resumo de uma execução de indexação."""

    pasta_livros: Path
    pasta_chroma: Path
    colecao: str
    arquivos_encontrados: int
    arquivos_indexados: int
    total_trechos: int
    arquivos_ignorados: Tuple[str, ...] = ()

    def formatar_texto(self) -> str:
        linhas = [
            "INDEXAÇÃO DE LIVROS — TOMO AI",
            "",
            f"Pasta de livros:      {self.pasta_livros}",
            f"Base vetorial:        {self.pasta_chroma}",
            f"Coleção:              {self.colecao}",
            f"Arquivos encontrados:  {self.arquivos_encontrados}",
            f"Arquivos indexados:    {self.arquivos_indexados}",
            f"Total de trechos:     {self.total_trechos}",
        ]
        if self.arquivos_ignorados:
            linhas.append(f"Arquivos ignorados:   {len(self.arquivos_ignorados)}")
            for nome in self.arquivos_ignorados:
                linhas.append(f"  - {nome}")
        return "\n".join(linhas)


LeitorArquivo = Callable[[Path], str]
GravadorVetores = Callable[[Path, str, str, List[TrechoLivro]], int]


def normalizar_texto_livro(texto: str) -> str:
    """Normaliza quebras de linha e excesso de espaços preservando parágrafos."""
    limpo = (texto or "").replace("\r\n", "\n").replace("\r", "\n")
    limpo = _ESPACOS_RE.sub(" ", limpo)
    limpo = _QUEBRAS_MULTIPLAS_RE.sub("\n\n", limpo)
    return limpo.strip()


def dividir_em_trechos(
    texto: str,
    *,
    chunk_size: int = 800,
    chunk_overlap: int = 120,
) -> List[str]:
    """
    Divide um texto longo em trechos de até `chunk_size` caracteres com `chunk_overlap`
    de sobreposição, tentando quebrar em fim de linha ou espaço quando possível.
    """
    tamanho = max(50, int(chunk_size))
    sobreposicao = max(0, min(int(chunk_overlap), tamanho // 2))
    passo = max(1, tamanho - sobreposicao)

    normalizado = normalizar_texto_livro(texto)
    if not normalizado:
        return []
    if len(normalizado) <= tamanho:
        return [normalizado]

    trechos: List[str] = []
    inicio = 0
    total = len(normalizado)

    while inicio < total:
        fim = min(inicio + tamanho, total)
        if fim < total:
            janela = normalizado[inicio:fim]
            corte_quebra = janela.rfind("\n")
            corte_espaco = janela.rfind(" ")
            corte = max(corte_quebra, corte_espaco)
            if corte > tamanho // 2:
                fim = inicio + corte

        trecho = normalizado[inicio:fim].strip()
        if trecho:
            trechos.append(trecho)

        if fim >= total:
            break
        inicio = max(inicio + 1, fim - sobreposicao) if sobreposicao > 0 else fim

    return trechos


def _ler_pdf(caminho: Path) -> str:
    """Extrai texto de PDF usando `pypdf` ou `pymupdf` (`fitz`), se disponível."""
    try:
        from pypdf import PdfReader  # type: ignore[import-not-found]

        leitor = PdfReader(str(caminho))
        paginas = [pagina.extract_text() or "" for pagina in leitor.pages]
        return "\n\n".join(p.strip() for p in paginas if p.strip())
    except ImportError:
        pass

    try:
        import fitz  # type: ignore[import-not-found]

        with fitz.open(str(caminho)) as doc:
            paginas = [pagina.get_text("text") or "" for pagina in doc]
        return "\n\n".join(p.strip() for p in paginas if p.strip())
    except ImportError as exc:
        raise RuntimeError(
            f"Não foi possível ler o PDF '{caminho.name}': instale 'pypdf' ou 'pymupdf'."
        ) from exc


def ler_arquivo_livro(caminho: Path) -> str:
    """Lê o conteúdo textual de um arquivo de livro (.txt, .md, .markdown ou .pdf)."""
    alvo = Path(caminho)
    ext = alvo.suffix.lower()
    if ext == ".pdf":
        return _ler_pdf(alvo)
    if ext in {".txt", ".md", ".markdown"}:
        return alvo.read_text(encoding="utf-8", errors="replace")
    raise ValueError(f"Extensão não suportada para indexação: {alvo.suffix}")


def listar_arquivos_livros(
    pasta_livros: Path,
    extensoes: Sequence[str] = EXTENSOES_SUPORTADAS,
) -> List[Path]:
    """Lista arquivos suportados recursivamente na pasta de livros em ordem determinística."""
    base = Path(pasta_livros)
    if not base.exists() or not base.is_dir():
        return []
    exts_norm = {e.lower() if e.startswith(".") else f".{e.lower()}" for e in extensoes}
    arquivos = [
        p
        for p in base.rglob("*")
        if p.is_file() and not p.name.startswith(".") and p.suffix.lower() in exts_norm
    ]
    return sorted(arquivos, key=lambda p: str(p).lower())


def montar_trechos_arquivo(
    caminho: Path,
    pasta_base: Path,
    *,
    chunk_size: int,
    chunk_overlap: int,
    leitor: LeitorArquivo = ler_arquivo_livro,
) -> List[TrechoLivro]:
    """Lê um arquivo e produz seus `TrechoLivro` com IDs estáveis."""
    conteudo = leitor(caminho)
    partes = dividir_em_trechos(conteudo, chunk_size=chunk_size, chunk_overlap=chunk_overlap)
    if not partes:
        return []

    try:
        relativo = caminho.resolve().relative_to(pasta_base.resolve())
        fonte = str(relativo).replace("\\", "/")
    except ValueError:
        fonte = caminho.name

    livro = caminho.stem
    trechos: List[TrechoLivro] = []
    for indice, parte in enumerate(partes):
        digest = hashlib.sha1(f"{fonte}:{indice}:{parte}".encode("utf-8")).hexdigest()[:12]
        trechos.append(
            TrechoLivro(
                id_trecho=f"{livro}_{indice}_{digest}",
                livro=livro,
                fonte=fonte,
                indice_trecho=indice,
                texto=parte,
                metadados={
                    "livro": livro,
                    "fonte": fonte,
                    "trecho": indice,
                },
            )
        )
    return trechos


def _gravar_chroma_padrao(
    pasta_chroma: Path,
    colecao: str,
    modelo_embedding: str,
    trechos: List[TrechoLivro],
) -> int:
    """Grava os trechos no ChromaDB usando embeddings via SentenceTransformer/Ollama."""
    try:
        import chromadb  # type: ignore[import-not-found]
    except ImportError as exc:
        raise RuntimeError(
            "ChromaDB não está instalado. Instale as dependências do ambiente para indexar."
        ) from exc

    destino = Path(pasta_chroma)
    destino.mkdir(parents=True, exist_ok=True)
    cliente = chromadb.PersistentClient(path=str(destino))

    # Recria a coleção para evitar trechos obsoletos quando arquivos mudam ou são removidos.
    try:
        cliente.delete_collection(name=colecao)
    except Exception:
        pass

    colecao_db = cliente.get_or_create_collection(name=colecao)
    if not trechos:
        return 0

    textos = [t.texto for t in trechos]
    ids = [t.id_trecho for t in trechos]
    metadados = [dict(t.metadados) for t in trechos]

    embeddings: Optional[List[List[float]]] = None
    try:
        from sentence_transformers import SentenceTransformer  # type: ignore[import-not-found]

        modelo = SentenceTransformer(modelo_embedding)
        vetores = modelo.encode(textos, show_progress_bar=False)
        embeddings = [v.tolist() if hasattr(v, "tolist") else list(v) for v in vetores]
    except Exception:
        embeddings = None

    if embeddings is not None:
        colecao_db.add(ids=ids, documents=textos, metadatas=metadados, embeddings=embeddings)
    else:
        colecao_db.add(ids=ids, documents=textos, metadatas=metadados)

    return len(trechos)


def indexar_livros(
    *,
    pasta_livros: Optional[Path] = None,
    pasta_chroma: Optional[Path] = None,
    colecao: Optional[str] = None,
    modelo_embedding: Optional[str] = None,
    chunk_size: Optional[int] = None,
    chunk_overlap: Optional[int] = None,
    leitor: LeitorArquivo = ler_arquivo_livro,
    gravador: GravadorVetores = _gravar_chroma_padrao,
) -> ResultadoIndexacao:
    """Executa o pipeline completo de leitura, chunking e persistência vetorial."""
    cfg = config.settings
    dir_livros = Path(pasta_livros) if pasta_livros is not None else cfg.livros_dir
    dir_chroma = Path(pasta_chroma) if pasta_chroma is not None else cfg.chroma_dir
    nome_colecao = colecao if colecao is not None else cfg.colecao_livros
    emb_model = modelo_embedding if modelo_embedding is not None else cfg.modelo_embedding
    tam_chunk = chunk_size if chunk_size is not None else cfg.chunk_size
    sobre_chunk = chunk_overlap if chunk_overlap is not None else cfg.chunk_overlap

    arquivos = listar_arquivos_livros(dir_livros)
    todos_trechos: List[TrechoLivro] = []
    indexados = 0
    ignorados: List[str] = []

    for arquivo in arquivos:
        try:
            trechos_arq = montar_trechos_arquivo(
                arquivo,
                dir_livros,
                chunk_size=tam_chunk,
                chunk_overlap=sobre_chunk,
                leitor=leitor,
            )
        except Exception:
            ignorados.append(arquivo.name)
            continue

        if not trechos_arq:
            ignorados.append(arquivo.name)
            continue

        todos_trechos.extend(trechos_arq)
        indexados += 1

    total_gravado = gravador(dir_chroma, nome_colecao, emb_model, todos_trechos)

    return ResultadoIndexacao(
        pasta_livros=dir_livros,
        pasta_chroma=dir_chroma,
        colecao=nome_colecao,
        arquivos_encontrados=len(arquivos),
        arquivos_indexados=indexados,
        total_trechos=total_gravado,
        arquivos_ignorados=tuple(ignorados),
    )


def _construir_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Indexa os livros do Tomo AI na base vetorial.")
    parser.add_argument("--livros", type=Path, default=None, help="Diretório dos livros.")
    parser.add_argument("--chroma", type=Path, default=None, help="Diretório de saída do ChromaDB.")
    parser.add_argument("--colecao", type=str, default=None, help="Nome da coleção vetorial.")
    parser.add_argument("--chunk-size", type=int, default=None, help="Tamanho máximo do trecho.")
    parser.add_argument("--chunk-overlap", type=int, default=None, help="Sobreposição entre trechos.")
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    configurar_logs()
    args = _construir_parser().parse_args(argv)
    resultado = indexar_livros(
        pasta_livros=args.livros,
        pasta_chroma=args.chroma,
        colecao=args.colecao,
        chunk_size=args.chunk_size,
        chunk_overlap=args.chunk_overlap,
    )
    print(resultado.formatar_texto())
    return 0


if __name__ == "__main__":
    sys.exit(main())