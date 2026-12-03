"""
Robustez do banco de chats e da busca nos livros
------------------------------------------------
Testes de proteção (contra regressão) para dois comportamentos que já funcionam e que alguém poderia
quebrar sem querer:

1. Dois escritores no mesmo arquivo de chats: o segundo ESPERA o primeiro terminar, em vez de falhar na
   hora. (O `sqlite3.connect` do Python espera até 5 segundos por padrão; isso vale também para dois
   processos abrindo o mesmo `chats.db`.)
2. A conversão de distância em similaridade não depende de um atributo privado do Chroma: se ele sumir
   numa versão futura, a base é tratada como L2, que é como o app sempre a cria.
"""

from __future__ import annotations

import threading
import time
import types
import unittest
from pathlib import Path
from typing import Any, Dict, List, Tuple
from unittest import mock

from rpgassistant.services import rag
from rpgassistant.storage.database import Database
from tests.helpers import BaseTeste

INSERIR: str = "INSERT INTO chats (titulo, criado_em, atualizado_em) VALUES (?, 'x', 'x')"
Metadados = Dict[str, Any]


class Doc:
    """Trecho de livro de mentira: só o que a busca lê."""

    page_content: str
    metadata: Metadados

    def __init__(self, page_content: str, metadata: Metadados) -> None:
        self.page_content = page_content
        self.metadata = metadata


class BancoSemColecao:
    """Base vetorial sem o atributo privado `_collection`, como num Chroma que o tenha renomeado."""

    def similarity_search_with_score(
        self, _query: str, k: int = 4, **_kwargs: Any
    ) -> List[Tuple[Doc, float]]:
        return [(Doc("A", {"source": "/x/rulebooks/core/PHB.md"}), 0.6)]


class DoisEscritoresTest(BaseTeste):
    """Testes de concorrência de escrita no mesmo arquivo SQLite de chats."""

    def test_o_segundo_escritor_espera_o_primeiro_terminar(self) -> None:
        caminho = self.pasta / "chats.db"
        primeiro = Database(caminho)
        segundo = Database(caminho)
        self.addCleanup(primeiro.fechar)
        self.addCleanup(segundo.fechar)

        segurando = threading.Event()
        erro_thread: List[BaseException] = []

        def segurar() -> None:
            try:
                with primeiro.transaction():
                    primeiro.executar(INSERIR, ("do primeiro",))
                    segurando.set()
                    time.sleep(1.0)  # mantém o banco bloqueado por um instante
            except BaseException as exc:
                erro_thread.append(exc)
                segurando.set()

        thread = threading.Thread(target=segurar)
        self.addCleanup(lambda: thread.join(timeout=5.0))
        thread.start()
        segurando.wait(timeout=5.0)
        assert not erro_thread, f"Falha na thread de escrita: {erro_thread[0]!r}"

        # Não pode levantar "database is locked": a gravação espera a transação do primeiro acabar.
        segundo.executar(INSERIR, ("do segundo",))
        thread.join(timeout=5.0)
        self.assertFalse(thread.is_alive())
        self.assertEqual(segundo.valor("SELECT COUNT(*) FROM chats"), 2)


class EspacoDaBaseTest(BaseTeste):
    """Testes de resiliência na detecção do espaço de distância e cálculo de similaridade."""

    def test_sem_o_atributo_privado_a_base_e_tratada_como_l2(self) -> None:
        self.assertEqual(rag._espaco_da_base(BancoSemColecao()), "l2")

    def test_metadado_ausente_tambem_e_l2(self) -> None:
        base = types.SimpleNamespace(_collection=types.SimpleNamespace(metadata=None))
        self.assertEqual(rag._espaco_da_base(base), "l2")

    def test_metadado_de_cosseno_e_respeitado(self) -> None:
        base = types.SimpleNamespace(
            _collection=types.SimpleNamespace(metadata={"hnsw:space": "cosine"})
        )
        self.assertEqual(rag._espaco_da_base(base), "cosine")

    def test_a_similaridade_continua_certa_sem_o_atributo_privado(self) -> None:
        with mock.patch.object(rag, "_vector_store", BancoSemColecao()):
            resultado = rag.buscar_contexto("agarrar", k=1)
        self.assertAlmostEqual(resultado.melhor_similaridade, 1 - 0.36 / 2)  # distância 0.6 em L2


if __name__ == "__main__":
    unittest.main()