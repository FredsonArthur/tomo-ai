"""
Configurações globais
---------------------
Reúne caminhos, parâmetros do RAG, do modelo e do agente em um objeto tipado e imutável (`settings`).
Nada acontece ao importar este módulo: as pastas só são criadas quando `garantir_pastas()` é chamado.

Variáveis de ambiente:
- OLLAMA_MODEL          modelo do Ollama (padrão: llama3)
- OLLAMA_NUM_CTX        janela de contexto em tokens (padrão: 8192)
- RPG_DATA_DIR          pasta de dados (padrão: <projeto>/data)
- RPG_RELEVANCIA_MINIMA limiar do Assistente "só os livros" (0 a 1; veja python -m rpgassistant.calibrar)
- TOMO_MAX_ITERACOES    limite de passos por turno do agente (padrão: 5)
- TOMO_MEMORIA_JANELA   quantidade de mensagens recentes na memória de curto prazo do agente (padrão: 12)
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Mapping

BASE_DIR = Path(__file__).resolve().parent.parent

_CHAT_ID_SEGURO = re.compile(r"^[A-Za-z0-9_-]+$")

# Temperatura por perfil de jogador (UC07). Valores iniciais, a ajustar nos testes.
_TEMPERATURAS_ARQUETIPO: Dict[str, float] = {
    "Iniciante": 0.5,       # previsível, focado em tirar dúvidas
    "Tático": 0.3,          # preciso e objetivo
    "Roleplay": 0.8,        # criativo, rico em falas
    "Personalizado": 0.6,   # perfil escrito pelo usuário
}


def normalizar_chat_id(chat_id: str | int) -> str:
    """Valida e normaliza um identificador de chat para uso seguro em caminhos."""
    valor = str(chat_id).strip()
    if not valor or not _CHAT_ID_SEGURO.fullmatch(valor):
        raise ValueError(f"chat_id inválido para caminho de armazenamento: {chat_id!r}")
    return valor


def _inteiro_do_ambiente(nome: str, padrao: int, minimo: int = 1) -> int:
    valor = os.getenv(nome)
    if valor is None or not valor.strip():
        return padrao
    try:
        numero = int(valor)
    except ValueError as e:
        raise ValueError(f"A variável de ambiente {nome} precisa ser um número inteiro (recebi {valor!r}).") from e
    if numero < minimo:
        raise ValueError(f"A variável de ambiente {nome} precisa ser maior ou igual a {minimo} (recebi {valor!r}).")
    return numero


def _decimal_do_ambiente(nome: str, padrao: float) -> float:
    valor = os.getenv(nome)
    if valor is None or not valor.strip():
        return padrao
    try:
        numero = float(valor.replace(",", "."))
    except ValueError as e:
        raise ValueError(f"A variável de ambiente {nome} precisa ser um número (recebi {valor!r}).") from e
    if not 0.0 <= numero <= 1.0:
        raise ValueError(f"A variável de ambiente {nome} precisa estar entre 0 e 1 (recebi {valor!r}).")
    return numero


@dataclass(frozen=True)
class Config:
    """Configuração do Tomo AI. Para testes, crie uma nova com `dataclasses.replace`."""

    data_dir: Path = BASE_DIR / "data"

    # RAG. ATENÇÃO: mudar embedding_model, chunk_size ou chunk_overlap deixa a base vetorial antiga
    # incompatível; depois de mudar qualquer um deles, rode a indexação de novo (python -m rpgassistant.indexar).
    # O modelo de embeddings lê só os primeiros 128 tokens (cerca de 500 caracteres) de cada trecho: o que passa
    # disso não influi na busca. Por isso o trecho tem 500 caracteres. Medido com
    # python -m rpgassistant.avaliar_recuperacao, o MRR subiu de 0.16 (trechos de 1500) para 0.41 (de 500).
    chunk_size: int = 500           # tamanho do trecho, em caracteres
    chunk_overlap: int = 100        # sobreposição entre trechos vizinhos, em caracteres
    embedding_model: str = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
    top_k_assistente: int = 8       # trechos recuperados para o Assistente
    top_k_mestre: int = 3           # trechos recuperados para o Mestre
    # Assistente "só os livros": se o melhor trecho encontrado tiver similaridade (de 0 a 1) abaixo deste
    # limiar, a pergunta é recusada sem chamar o modelo. 0 desliga a barreira. O valor padrão é apenas um
    # palpite: calibre com os seus livros usando  python -m rpgassistant.calibrar
    relevancia_minima: float = 0.30

    # Quantidade de mensagens recentes enviadas ao modelo (Mestre e Jogador)
    history_window: int = 10

    # Parâmetros do agente (2ª Unidade: laço controlado, memória de curto prazo, rascunhos e logs)
    max_iteracoes_agente: int = 5
    memoria_janela_agente: int = 12

    # Ollama. O padrão do Ollama para a janela de contexto é baixo (2048 a 4096 tokens) e, quando o
    # prompt estoura, o início (o prompt do sistema) é cortado. O Llama 3 suporta até 8192.
    ollama_model: str = "qwen2.5:3b"
    ollama_num_ctx: int = 8192

    # Temperaturas (valores iniciais, a ajustar nos testes)
    temperatura_assistente: float = 0.3   # regras: precisão e pouca invenção
    temperatura_mestre: float = 0.7       # narrativa: mais criatividade
    temperatura_feedback: float = 0.4     # feedback pedagógico (UC09): analítico
    temperatura_arquetipos: Mapping[str, float] = field(default_factory=lambda: dict(_TEMPERATURAS_ARQUETIPO))
    temperatura_arquetipo_padrao: float = 0.5

    @property
    def chats_dir(self) -> Path:
        """Diretório raiz para dados isolados de cada chat."""
        return self.data_dir / "chats"

    def chat_dir(self, chat_id: str | int) -> Path:
        """Diretório base de um chat específico."""
        return self.chats_dir / normalizar_chat_id(chat_id)

    def chat_fontes_dir(self, chat_id: str | int) -> Path:
        """Pasta de fontes próprias (PDF, Markdown, imagens) de um chat."""
        return self.chat_dir(chat_id) / "fontes"

    def chat_vectordb_dir(self, chat_id: str | int) -> Path:
        """Diretório do índice vetorial isolado de um chat."""
        return self.chat_dir(chat_id) / "vectordb"

    def garantir_pastas_do_chat(self, chat_id: str | int) -> tuple[Path, Path]:
        """Cria (se necessário) as pastas de fontes e base vetorial de um chat específico."""
        fontes = self.chat_fontes_dir(chat_id)
        vectordb = self.chat_vectordb_dir(chat_id)
        fontes.mkdir(parents=True, exist_ok=True)
        vectordb.mkdir(parents=True, exist_ok=True)
        return fontes, vectordb

    @property
    def rulebooks_dir(self) -> Path:
        return self.data_dir / "rulebooks"

    @property
    def vectordb_dir(self) -> Path:
        return self.data_dir / "vectordb"

    @property
    def chats_db(self) -> Path:
        return self.data_dir / "chats.db"

    @property
    def logs_dir(self) -> Path:
        return self.data_dir / "logs"

    @property
    def rascunhos_dir(self) -> Path:
        return self.data_dir / "rascunhos"

    @property
    def trace_log_path(self) -> Path:
        return self.logs_dir / "trajetoria.jsonl"

    def temperatura_do_arquetipo(self, arquetipo: str) -> float:
        return self.temperatura_arquetipos.get(arquetipo, self.temperatura_arquetipo_padrao)

    def garantir_pastas(self) -> None:
        """Cria as pastas base de dados, chats, livros, logs e rascunhos, se ainda não existirem."""
        self.rulebooks_dir.mkdir(parents=True, exist_ok=True)
        self.chats_dir.mkdir(parents=True, exist_ok=True)
        self.logs_dir.mkdir(parents=True, exist_ok=True)
        self.rascunhos_dir.mkdir(parents=True, exist_ok=True)

    @classmethod
    def from_env(cls) -> "Config":
        """Monta a configuração padrão, aplicando as variáveis de ambiente."""
        pasta = os.getenv("RPG_DATA_DIR")
        return cls(
            data_dir=Path(pasta).expanduser() if pasta else BASE_DIR / "data",
            ollama_model=os.getenv("OLLAMA_MODEL") or "qwen2.5:3b",
            ollama_num_ctx=_inteiro_do_ambiente("OLLAMA_NUM_CTX", 8192),
            relevancia_minima=_decimal_do_ambiente("RPG_RELEVANCIA_MINIMA", 0.30),
            max_iteracoes_agente=_inteiro_do_ambiente("TOMO_MAX_ITERACOES", 5),
            memoria_janela_agente=_inteiro_do_ambiente("TOMO_MEMORIA_JANELA", 12),
        )


settings = Config.from_env()