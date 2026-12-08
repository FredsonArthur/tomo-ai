"""
RAG: fontes por conversa, trechos, embeddings e busca (Tomo AI)
---------------------------------------------------------------
Pipeline de recuperação de contexto do assistente:
1. Leitura das fontes da conversa (PDF, Markdown e imagens), com busca recursiva em subpastas.
2. Divisão do texto em trechos (chunking).
3. Embeddings multilíngues (HuggingFace) e base vetorial local por conversa (ChromaDB).
4. Busca por similaridade, com o rótulo da fonte e página/seção quando disponível.

As bibliotecas pesadas (LangChain, Chroma, sentence-transformers) só são importadas quando
usadas, para a aplicação abrir rápido e o restante do código ser testável sem elas.
"""

from __future__ import annotations

import logging
import os
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, Dict, List, Optional, Tuple

from rpgassistant import config
from rpgassistant.core.historico import Historico
from rpgassistant.errors import BaseVaziaError
from rpgassistant.services import llm
from rpgassistant.services.prompts import REWRITE_PROMPT

if TYPE_CHECKING:  # só para as anotações de tipo
    from langchain_chroma import Chroma
    from langchain_core.documents import Document
    from langchain_huggingface import HuggingFaceEmbeddings

logger = logging.getLogger(__name__)

# Quantos trechos são indexados por vez (permite mostrar o progresso da indexação)
BATCH_INDEXACAO: int = 256

# Trechos com menos letras que isto são descartados na indexação: são restos de formatação do Markdown
# (linhas de tabela, separadores, títulos soltos), sem conteúdo. Sem o filtro, um trecho que é só "|" chegava
# a ser o melhor resultado de uma busca.
MIN_LETRAS_POR_TRECHO: int = 20

EXTENSOES_IMAGEM: Tuple[str, ...] = ("png", "jpg", "jpeg", "webp")

# Instâncias carregadas sob demanda e reaproveitadas entre as perguntas
# (carregar o modelo de embeddings e abrir o Chroma a cada pergunta é lento).
_embeddings: Optional[Any] = None
_vector_stores: Dict[str, Any] = {}
# Gancho de compatibilidade para testes que fazem `patch.object(rag, "_vector_store", ...)`.
_vector_store: Optional[Any] = None


def _resolver_pasta_fontes(chat_id: Optional[str | int] = None) -> Optional[Path]:
    if chat_id is None:
        return None
    return config.settings.chat_fontes_dir(chat_id)


def _resolver_pasta_vectordb(chat_id: Optional[str | int] = None) -> Optional[Path]:
    if chat_id is None:
        return None
    return config.settings.chat_vectordb_dir(chat_id)


def limpar_cache_rag(chat_id: Optional[str | int] = None) -> None:
    """Reseta as instâncias em memória da base vetorial (de todas as conversas ou de um chat específico)."""
    global _vector_stores, _vector_store
    if chat_id is None:
        _vector_stores.clear()
        _vector_store = None
        return
    pasta = _resolver_pasta_vectordb(chat_id)
    if pasta is not None:
        _vector_stores.pop(os.path.abspath(str(pasta)), None)


def get_embeddings() -> "HuggingFaceEmbeddings":
    """Retorna o modelo de embeddings multilíngue, carregando-o só na primeira vez."""
    global _embeddings
    if _embeddings is None:
        from langchain_huggingface import HuggingFaceEmbeddings

        _embeddings = HuggingFaceEmbeddings(
            model_name=config.settings.embedding_model,
            model_kwargs={"device": "cpu"},
            encode_kwargs={"normalize_embeddings": True},
        )
    return _embeddings


def _relatar_arquivos_lidos(documents: "List[Document]", pasta_fontes: Path) -> None:
    """Informa quantos arquivos foram lidos e quais foram pulados, para uma falha não passar despercebida."""
    lidos = {os.path.abspath(str(d.metadata.get("source", ""))) for d in documents}
    for extensao in ("pdf", "md", *EXTENSOES_IMAGEM):
        esperados = sorted(
            os.path.abspath(str(p)) for p in pasta_fontes.rglob(f"*.{extensao}")
        )
        if not esperados:
            continue
        faltando = [os.path.basename(p) for p in esperados if p not in lidos]
        logger.info(
            "Arquivos .%s lidos: %d de %d",
            extensao,
            len(esperados) - len(faltando),
            len(esperados),
        )
        for nome in faltando:
            logger.warning("Não foi possível ler: %s", nome)


def _carregar_imagens(pasta_fontes: Path) -> "List[Document]":
    """Extrai texto via OCR de imagens na pasta de fontes, quando dependências estiverem disponíveis."""
    from langchain_core.documents import Document

    imagens: List[Path] = []
    for ext in EXTENSOES_IMAGEM:
        imagens.extend(pasta_fontes.rglob(f"*.{ext}"))
    if not imagens:
        return []

    try:
        from PIL import Image
        import pytesseract
    except ImportError:
        logger.warning(
            "Encontradas %d imagem(ns) em %s, mas Pillow/pytesseract não estão instalados; pulando OCR.",
            len(imagens),
            pasta_fontes,
        )
        return []

    docs: List[Document] = []
    for caminho in sorted(set(imagens)):
        try:
            with Image.open(caminho) as img:
                texto = (pytesseract.image_to_string(img) or "").strip()
            if texto:
                docs.append(
                    Document(
                        page_content=texto,
                        metadata={"source": str(caminho), "tipo_fonte": "imagem"},
                    )
                )
        except Exception as exc:
            logger.warning("Falha ao processar imagem %s: %s", caminho.name, exc)
    return docs


def trecho_tem_texto(documento: Any) -> bool:
    """O trecho tem letras suficientes para valer a pena indexar? ("|", "___" e "> >" não têm.)"""
    conteudo = getattr(documento, "page_content", "") or ""
    return sum(1 for caractere in str(conteudo) if caractere.isalpha()) >= MIN_LETRAS_POR_TRECHO


def descartar_trechos_sem_texto(trechos: List[Any]) -> Tuple[List[Any], int]:
    """Separa os trechos que têm texto dos que são só formatação. Devolve (os que ficam, quantos foram descartados)."""
    mantidos = [trecho for trecho in trechos if trecho_tem_texto(trecho)]
    return mantidos, len(trechos) - len(mantidos)


def build_vector_store(chat_id: Optional[str | int] = None) -> "Optional[Chroma]":
    """
    Lê as fontes (PDF, Markdown e imagens) da pasta da conversa indicada (`chat_id`), divide em trechos,
    gera os embeddings e cria/recria o banco vetorial próprio daquele chat no ChromaDB.
    Não cria banco global quando `chat_id` é None e devolve None se não houver fontes com texto.
    """
    if chat_id is None:
        logger.info("Base global desativada: informe um chat_id para criar a base vetorial da conversa.")
        return None

    from langchain_chroma import Chroma
    from langchain_community.document_loaders import DirectoryLoader, PyPDFLoader, TextLoader
    from langchain_text_splitters import RecursiveCharacterTextSplitter

    cfg = config.settings
    pasta_fontes = _resolver_pasta_fontes(chat_id)
    pasta_vectordb = _resolver_pasta_vectordb(chat_id)
    assert pasta_fontes is not None and pasta_vectordb is not None

    logger.info("Lendo documentos do chat %s em: %s", chat_id, pasta_fontes)

    if not pasta_fontes.exists():
        pasta_fontes.mkdir(parents=True, exist_ok=True)
        logger.warning("Pasta %s criada. Adicione fontes em PDF, Markdown ou imagem nela.", pasta_fontes)
        return None

    pdf_loader = DirectoryLoader(
        str(pasta_fontes),
        glob="**/*.pdf",
        loader_cls=PyPDFLoader,
        recursive=True,
        silent_errors=True,
    )
    md_loader = DirectoryLoader(
        str(pasta_fontes),
        glob="**/*.md",
        loader_cls=TextLoader,
        loader_kwargs={"encoding": "utf-8"},
        recursive=True,
        silent_errors=True,
    )

    documents: "List[Document]" = []
    for nome, loader in (("PDF", pdf_loader), ("Markdown", md_loader)):
        try:
            documents.extend(loader.load())
        except Exception as exc:
            logger.info("Nenhum arquivo %s carregado ou aviso: %s", nome, exc)

    documents.extend(_carregar_imagens(pasta_fontes))

    chat_id_str = str(chat_id)
    for doc in documents:
        doc.metadata = {**(doc.metadata or {}), "chat_id": chat_id_str}

    if not documents:
        logger.warning("Nenhum arquivo PDF, Markdown ou imagem com texto encontrado em %s.", pasta_fontes)
        return None

    _relatar_arquivos_lidos(documents, pasta_fontes)

    logger.info("Dividindo %d documento(s) em trechos...", len(documents))
    text_splitter = RecursiveCharacterTextSplitter(
        chunk_size=cfg.chunk_size,
        chunk_overlap=cfg.chunk_overlap,
        separators=["\n\n", "\n", " ", ""],
    )
    chunks, descartados = descartar_trechos_sem_texto(text_splitter.split_documents(documents))
    logger.info(
        "Total de trechos gerados: %d (%d descartados por não terem texto, só formatação)",
        len(chunks),
        descartados,
    )
    if not chunks:
        logger.warning("Nenhum trecho com texto para indexar.")
        return None

    logger.info("Carregando o modelo de embeddings...")
    embeddings = get_embeddings()

    chave = os.path.abspath(str(pasta_vectordb))
    _vector_stores.pop(chave, None)

    if pasta_vectordb.exists():
        shutil.rmtree(pasta_vectordb)
    pasta_vectordb.mkdir(parents=True, exist_ok=True)

    vector_store = Chroma(persist_directory=str(pasta_vectordb), embedding_function=embeddings)
    total = len(chunks)
    passo = max(1, int(BATCH_INDEXACAO))
    logger.info("Gerando embeddings e gravando no ChromaDB (pode demorar)...")
    for inicio in range(0, total, passo):
        vector_store.add_documents(chunks[inicio : inicio + passo])
        logger.info("%d/%d trechos indexados", min(inicio + passo, total), total)

    _vector_stores[chave] = vector_store
    logger.info("Base vetorial do chat %s construída com sucesso em %s!", chat_id, pasta_vectordb)
    return vector_store


def load_vector_store(chat_id: Optional[str | int] = None) -> "Optional[Chroma]":
    """
    Retorna a base vetorial persistida no disco para o `chat_id` informado, abrindo-a só na primeira vez.
    Se `_vector_store` estiver injetado em teste, devolve-o diretamente.
    Se `chat_id` for None ou a base da conversa ainda não existir, devolve None.
    """
    if _vector_store is not None:
        return _vector_store

    if chat_id is None:
        return None

    pasta = _resolver_pasta_vectordb(chat_id)
    if pasta is None:
        return None

    chave = os.path.abspath(str(pasta))
    if chave not in _vector_stores:
        if pasta.exists() and any(pasta.iterdir()):
            from langchain_chroma import Chroma

            instancia = Chroma(
                persist_directory=str(pasta),
                embedding_function=get_embeddings(),
            )
            _vector_stores[chave] = instancia
        else:
            return None
    return _vector_stores.get(chave)


def rotulo_fonte(source: str) -> str:
    """Monta o rótulo legível de uma fonte a partir do caminho do arquivo."""
    bruto = str(source or "")
    normalizado = bruto.replace("\\", "/").lower()
    partes = bruto.replace("\\", "/").split("/")
    nome = os.path.splitext(partes[-1])[0] or "Fonte"

    if "/core/" in normalizado:
        categoria = "Core"
    elif "/suplements/" in normalizado or "/supplements/" in normalizado:
        categoria = "Suplemento"
    elif bruto:
        categoria = "Livro"
    else:
        categoria = "Fonte"
    return f"{categoria} | {nome}"


@dataclass(frozen=True)
class ResultadoBusca:
    """Resultado de uma busca nas fontes: o contexto montado, as fontes e quão relevante foi o melhor trecho."""

    contexto: str
    fontes: str
    melhor_similaridade: Optional[float]  # de 0 a 1 (None se nenhum trecho foi encontrado)
    trechos: int


def distancia_para_similaridade(distancia: float, espaco: str = "l2") -> float:
    """
    Converte a distância devolvida pelo Chroma em similaridade (1 = idêntico, 0 = sem relação).
    Os embeddings são normalizados, então, no espaço L2 (o padrão do Chroma), d² = 2 (1 - cos).
    """
    if espaco == "cosine":
        similaridade = 1.0 - float(distancia)
    else:
        similaridade = 1.0 - (float(distancia) ** 2) / 2.0
    return max(0.0, min(1.0, similaridade))


def _espaco_da_base(db: Any) -> str:
    try:
        colecao = getattr(db, "_collection", None)
        metadados = getattr(colecao, "metadata", None) or {}
        return str(metadados.get("hnsw:space", "l2"))
    except Exception:
        return "l2"


@dataclass(frozen=True)
class Trecho:
    """Um trecho devolvido pela busca, com o quanto ele se parece com a pergunta."""

    texto: str
    fonte: str  # rótulo da fonte, com a página quando houver (ex.: "Core | PHB - pág. 1")
    similaridade: float  # de 0 a 1


def buscar_trechos(
    query: str,
    k: Optional[int] = None,
    chat_id: Optional[str | int] = None,
) -> List[Trecho]:
    """
    Busca por similaridade semântica nas fontes da conversa (`chat_id`) e devolve os `k` trechos mais
    parecidos com `query`, do mais para o menos parecido. Levanta BaseVaziaError se não houver `chat_id`
    (a menos que `_vector_store` tenha sido injetado em teste) ou se a base da conversa ainda não tiver sido criada.
    """
    limite_k = max(1, int(k if k is not None else config.settings.top_k_assistente))
    db = load_vector_store(chat_id=chat_id)
    if not db:
        if chat_id is None:
            raise BaseVaziaError(
                "Base vetorial não inicializada. Adicione fontes na conversa ou rode `python -m rpgassistant.indexar` para criar a base."
            )
        raise BaseVaziaError(
            "Base vetorial não inicializada para esta conversa. Adicione fontes na conversa ou rode `python -m rpgassistant.indexar` para criar a base."
        )

    pares = db.similarity_search_with_score(query, k=limite_k)
    if not pares:
        return []

    espaco = _espaco_da_base(db)
    trechos: List[Trecho] = []
    for doc, distancia in pares:
        metadados = getattr(doc, "metadata", None) or {}
        rotulo = rotulo_fonte(str(metadados.get("source", "")))
        page = metadados.get("page")  # só existe em PDFs; a página 0 também conta
        if page is not None:
            rotulo += f" - pág. {int(page) + 1}"
        conteudo = str(getattr(doc, "page_content", "") or "").strip()
        trechos.append(Trecho(conteudo, rotulo, distancia_para_similaridade(distancia, espaco)))
    return trechos


def buscar_contexto(
    query: str,
    k: Optional[int] = None,
    chat_id: Optional[str | int] = None,
) -> ResultadoBusca:
    """
    Busca por similaridade semântica nas fontes da conversa. Devolve os trechos mais relevantes (cada um com o
    rótulo da fonte), as fontes e a similaridade do melhor trecho. `k` padrão: top_k_assistente.
    Levanta BaseVaziaError se a base da conversa ainda não foi indexada.
    """
    trechos = buscar_trechos(query, k, chat_id=chat_id)
    if not trechos:
        return ResultadoBusca("Nenhum trecho relevante encontrado.", "Desconhecido", None, 0)

    fontes_encontradas: List[str] = []
    for trecho in trechos:
        if trecho.fonte not in fontes_encontradas:
            fontes_encontradas.append(trecho.fonte)

    contexto = "\n\n---\n\n".join(f"📖 [Fonte: {trecho.fonte}]\n{trecho.texto}" for trecho in trechos)
    melhor = max(trecho.similaridade for trecho in trechos)
    return ResultadoBusca(contexto, ", ".join(fontes_encontradas), melhor, len(trechos))


def recuperar_contexto(
    query: str,
    k: Optional[int] = None,
    chat_id: Optional[str | int] = None,
) -> Tuple[str, str]:
    """
    Como `buscar_contexto`, mas devolve só (contexto, fontes) e NUNCA levanta erro: se a base da conversa
    ainda não existir ou não puder ser consultada, o próprio contexto avisa e a conversa segue sem trechos.
    """
    try:
        resultado = buscar_contexto(query, k, chat_id=chat_id)
    except BaseVaziaError:
        return (
            "⚠️ Base vetorial não inicializada para esta conversa. Adicione fontes e rode a indexação.",
            "Nenhuma fonte",
        )
    except Exception as exc:
        logger.warning(
            "Os trechos desta conversa não puderam ser consultados; o turno segue sem trechos: %s",
            exc,
            exc_info=True,
        )
        return (
            "⚠️ Os trechos desta conversa não puderam ser consultados agora. Siga a cena sem trechos de apoio: "
            "se precisar de valores de monstros ou regras, crie valores simples e coerentes.",
            "Nenhuma fonte",
        )
    return resultado.contexto, resultado.fontes


def reescrever_pergunta(question: str, chat_history: Historico) -> str:
    """
    Transforma uma pergunta que depende da conversa ("e se eu estiver cego?") em uma pergunta
    autônoma, para que a busca vetorial encontre os trechos certos. Sem histórico, ou se algo
    falhar, devolve a pergunta original.
    """
    if not chat_history:
        return question

    transcricao = "\n".join(
        f"{'Usuário' if msg.get('role') == 'user' else 'Assistente'}: {str(msg.get('content', ''))[:500]}"
        for msg in chat_history[-4:]
    )
    prompt = REWRITE_PROMPT.format(history=transcricao, question=question)

    try:
        response = llm.chat_llm(
            [{"role": "user", "content": prompt}],
            temperature=0,
            num_predict=100,
        )
        texto_resposta = llm.extrair_texto_resposta(response)
        linhas = texto_resposta.strip().strip('"').splitlines()
        reescrita = linhas[0].strip().strip('"') if linhas else ""
        if 3 <= len(reescrita) <= 300:
            return reescrita
    except Exception as exc:
        logger.debug("Reescrita da pergunta ignorada: %s", exc)
    return question