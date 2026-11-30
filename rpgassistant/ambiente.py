"""
Verificação de ambiente do Tomo AI
-----------------------------------
Valida a versão do Python e a disponibilidade das bibliotecas necessárias antes de rodar
a aplicação, a indexação ou os diagnósticos.
"""

from __future__ import annotations

import importlib.metadata
import platform
import sys
from dataclasses import dataclass
from typing import Callable, List, Optional, Tuple

PYTHON_MINIMO: Tuple[int, int, int] = (3, 10, 0)
PYTHON_RECOMENDADO: Tuple[int, int, int] = (3, 11, 0)
COMANDO_INSTALAR = "pip install -r requirements.txt"

# (nome_amigavel, nome_no_importlib_metadata)
DEPENDENCIAS: Tuple[Tuple[str, str], ...] = (
    ("PySide6", "PySide6"),
    ("Ollama", "ollama"),
    ("ChromaDB", "chromadb"),
    ("Sentence Transformers", "sentence-transformers"),
)


@dataclass(frozen=True)
class ProblemaAmbiente:
    """Representa um problema encontrado no ambiente de execução."""

    codigo: str
    texto: str
    critico: bool = True


def _formatar_versao(versao: Tuple[int, ...]) -> str:
    return ".".join(str(parte) for parte in versao[:3])


def versao_atual_python() -> Tuple[int, int, int]:
    """Retorna a versão atual do interpretador Python como tupla `(major, minor, micro)`."""
    info = sys.version_info
    return (info.major, info.minor, info.micro)


def verificar_python(versao: Optional[Tuple[int, int, int]] = None) -> List[ProblemaAmbiente]:
    """Verifica se a versão do Python atende ao mínimo exigido e recomenda versões mais recentes."""
    atual = versao if versao is not None else versao_atual_python()
    problemas: List[ProblemaAmbiente] = []

    if atual < PYTHON_MINIMO:
        problemas.append(
            ProblemaAmbiente(
                codigo="python_incompativel",
                texto=(
                    f"Python {_formatar_versao(atual)} não é suportado pelo Tomo AI. "
                    f"Use Python {_formatar_versao(PYTHON_MINIMO)} ou superior."
                ),
                critico=True,
            )
        )
    elif atual < PYTHON_RECOMENDADO:
        problemas.append(
            ProblemaAmbiente(
                codigo="python_antigo",
                texto=(
                    f"Você está usando Python {_formatar_versao(atual)}. "
                    f"Recomendamos Python {_formatar_versao(PYTHON_RECOMENDADO)} ou superior para melhor desempenho."
                ),
                critico=False,
            )
        )

    return problemas


def versao_instalada(pacote: str) -> Optional[str]:
    """Retorna a versão instalada de um pacote ou `None` se ele não estiver disponível."""
    nome = (pacote or "").strip()
    if not nome:
        return None
    try:
        return importlib.metadata.version(nome)
    except importlib.metadata.PackageNotFoundError:
        return None
    except Exception:
        return None


def dependencias_ausentes(
    versao_do_pacote: Callable[[str], Optional[str]] = versao_instalada,
) -> List[Tuple[str, str]]:
    """Retorna os pares `(rotulo, pacote_metadata)` que não estão instalados."""
    ausentes: List[Tuple[str, str]] = []
    for rotulo, pacote in DEPENDENCIAS:
        if versao_do_pacote(pacote) is None:
            ausentes.append((rotulo, pacote))
    return ausentes


def verificar_ambiente(
    versao_do_pacote: Callable[[str], Optional[str]] = versao_instalada,
    versao_python: Optional[Tuple[int, int, int]] = None,
) -> List[ProblemaAmbiente]:
    """Executa as verificações básicas de Python e dependências do Tomo AI."""
    achados = list(verificar_python(versao_python))
    ausentes = dependencias_ausentes(versao_do_pacote)
    if ausentes:
        nomes = ", ".join(rotulo for rotulo, _ in ausentes)
        achados.append(
            ProblemaAmbiente(
                codigo="dependencias_ausentes",
                texto=f"Dependências não instaladas ({nomes}). Rode: {COMANDO_INSTALAR}",
                critico=True,
            )
        )
    return achados


def resumo_sistema() -> str:
    """Retorna uma descrição curta do ambiente para logs e diagnósticos."""
    return f"Python {platform.python_version()} em {platform.system()} {platform.release()}"