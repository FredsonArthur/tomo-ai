"""
Falhas na consulta aos livros (rpgassistant/services/rag.py)
------------------------------------------------------------
O Mestre consulta os livros a cada turno por `rag.recuperar_contexto`, que promete nunca levantar erro.
Estes testes conferem que a promessa vale para qualquer falha da busca (Chroma, embeddings, disco), e não
só para a base ainda não indexada, e que um turno do Mestre não deixa a pergunta do jogador solta no chat.
"""

from __future__ import annotations

import logging
import types
import unittest
from typing import Any, List, Tuple
from unittest import mock

from rpgassistant.core.chats import GerenciadorDeChats
from rpgassistant.core.controller import ControladorDeChat
from rpgassistant.services import rag
from rpgassistant.storage.database import Database
from rpgassistant.storage.repository import RepositorioChats
from tests.helpers import BaseTeste, OllamaFalso, RelogioFalso, modelo


class BancoQueFalha:
    """Base vetorial de mentira cuja busca sempre falha, como um Chroma com problema."""

    def __init__(self) -> None:
        self._collection: Any = types.SimpleNamespace(metadata=None)

    def similarity_search_with_score(self, _query: str, k: int = 4, **_kwargs: Any) -> List[Any]:
        raise RuntimeError("erro interno do Chroma")


class RecuperarContextoComFalhaTest(BaseTeste):
    """Testes de resiliência na consulta de contexto de regras em `rag`."""

    def test_falha_na_busca_nao_levanta_erro(self) -> None:
        with mock.patch.object(rag, "_vector_store", BancoQueFalha()):
            contexto, fontes = rag.recuperar_contexto("agarrar")
        self.assertIn("não puderam ser consultados", contexto)
        self.assertEqual(fontes, "Nenhuma fonte")

    def test_falha_ao_carregar_a_base_nao_levanta_erro(self) -> None:
        """Por exemplo: não foi possível carregar o modelo de embeddings."""
        with mock.patch.object(
            rag,
            "load_vector_store",
            side_effect=OSError("sem rede para baixar os embeddings"),
        ):
            contexto, fontes = rag.recuperar_contexto("agarrar")
        self.assertIn("não puderam ser consultados", contexto)
        self.assertEqual(fontes, "Nenhuma fonte")

    def test_a_falha_e_registrada_no_log(self) -> None:
        logging.disable(logging.NOTSET)
        self.addCleanup(logging.disable, logging.CRITICAL)
        with (
            mock.patch.object(rag, "_vector_store", BancoQueFalha()),
            self.assertLogs(rag.logger, "WARNING") as logs,
        ):
            rag.recuperar_contexto("agarrar")
        self.assertIn("erro interno do Chroma", "\n".join(logs.output))

    def test_base_nao_indexada_continua_com_o_aviso_proprio(self) -> None:
        with mock.patch.object(rag, "_vector_store", None):
            contexto, fontes = rag.recuperar_contexto("agarrar")
        self.assertIn("Base vetorial não inicializada", contexto)
        self.assertEqual(fontes, "Nenhuma fonte")

    def test_buscar_contexto_continua_levantando_o_erro(self) -> None:
        """Só a versão tolerante engole a falha: o Assistente precisa saber que a busca não funcionou."""
        with mock.patch.object(rag, "_vector_store", BancoQueFalha()):
            with self.assertRaises(RuntimeError):
                rag.buscar_contexto("agarrar")


class MestreSemOsLivrosTest(BaseTeste):
    """Testes do fluxo do modo Mestre quando a consulta aos livros falha durante a aventura."""

    ger: GerenciadorDeChats
    c: ControladorDeChat
    falso: OllamaFalso
    chat_id: int

    def setUp(self) -> None:
        super().setUp()
        self.ger = GerenciadorDeChats(RepositorioChats(Database(":memory:"), agora=RelogioFalso()))
        self.addCleanup(self.ger.fechar)
        self.c = ControladorDeChat(self.ger)
        self.falso = self.usar_ollama(OllamaFalso(responder=modelo))
        patch_banco = mock.patch.object(rag, "_vector_store", BancoQueFalha())
        patch_banco.start()
        self.addCleanup(patch_banco.stop)

        chat = self.ger.repositorio.criar_chat(
            modo="mestre",
            estado={"cenario": "Tumba", "personagem": "Guerreiro", "estado_combate": ""},
        )
        self.ger.registrar(chat.id, "assistant", "Você vê um corredor escuro. O que você faz?")
        self.chat_id = chat.id

    def rotulos(self) -> List[Tuple[str, str]]:
        return [(m.papel, m.tipo) for m in self.ger.mensagens(self.chat_id)]

    def test_o_turno_segue_sem_os_livros_e_nao_deixa_a_pergunta_solta(self) -> None:
        turno = self.c.enviar(self.chat_id, "Ataco o goblin")
        list(turno.tokens())
        resposta = turno.concluir()
        assert resposta is not None
        self.assertEqual(resposta.extras["fontes"], "Nenhuma fonte")
        self.assertEqual(
            self.rotulos(),
            [("assistant", "fala"), ("user", "fala"), ("assistant", "fala")],
        )
        sistema = self.falso.chamadas[-1]["messages"][0]["content"]
        self.assertIn("não puderam ser consultados", sistema)

    def test_a_acao_seguinte_tambem_funciona(self) -> None:
        for acao in ("Ataco o goblin", "Ataco de novo"):
            turno = self.c.enviar(self.chat_id, acao)
            list(turno.tokens())
            turno.concluir()
        self.assertEqual(len(self.rotulos()), 5)


if __name__ == "__main__":
    unittest.main()