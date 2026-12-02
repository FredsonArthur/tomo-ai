"""
Testes dos comandos do chat que começam com "/" (core/controller.py: ler_comando e enviar).

Regra: é comando um texto que começa com um comando conhecido ou uma palavra só que começa com "/".
Um texto com várias palavras, como "/me ataca o goblin", é uma mensagem normal e vai ao modelo.
"""

from __future__ import annotations

import unittest
from typing import Callable, Tuple

from rpgassistant.core import controller as ctl
from tests.test_controller import ControladorBase, executar


class LerComandoTest(unittest.TestCase):
    """Testes unitários para o reconhecimento e normalização de comandos em `ler_comando`."""

    def test_comandos_conhecidos(self) -> None:
        comandos: Tuple[str, ...] = ("/ajuda", "/feedback", "/assistente", "/mestre", "/jogador")
        for texto in comandos:
            with self.subTest(texto=texto):
                self.assertEqual(ctl.ler_comando(texto), texto)

    def test_ignora_maiusculas_acentos_e_espacos(self) -> None:
        self.assertEqual(ctl.ler_comando("/AJUDA"), "/ajuda")
        self.assertEqual(ctl.ler_comando("/Assistênte"), "/assistente")
        self.assertEqual(ctl.ler_comando("  /MESTRE  "), "/mestre")

    def test_comando_conhecido_com_texto_depois_continua_sendo_comando(self) -> None:
        self.assertEqual(ctl.ler_comando("/ajuda por favor"), "/ajuda")
        self.assertEqual(ctl.ler_comando("/feedback da sessão"), "/feedback")

    def test_uma_palavra_desconhecida_ainda_e_comando(self) -> None:
        """Um erro de digitação como '/ajud' mostra a ajuda, em vez de ir ao modelo."""
        self.assertEqual(ctl.ler_comando("/ajud"), "/ajud")
        self.assertEqual(ctl.ler_comando("/xyz"), "/xyz")
        self.assertEqual(ctl.ler_comando("/"), "/")

    def test_varias_palavras_desconhecidas_nao_sao_comando(self) -> None:
        frases: Tuple[str, ...] = (
            "/me ataca o goblin",
            "/me sorri",
            "/rola d20 para Percepção",
        )
        for texto in frases:
            with self.subTest(texto=texto):
                self.assertEqual(ctl.ler_comando(texto), "")

    def test_texto_comum_nao_e_comando(self) -> None:
        textos: Tuple[str, ...] = (
            "",
            "   ",
            "Ataco o goblin",
            "oi",
            "Como funciona agarrar?",
            "a barra / no meio não conta",
        )
        for texto in textos:
            with self.subTest(texto=texto):
                self.assertEqual(ctl.ler_comando(texto), "")


class ComandosNoChatTest(ControladorBase):
    """Testes de integração entre comandos com '/' e o fluxo de turnos em `ControladorDeChat`."""

    def test_acao_com_barra_vai_ao_modelo_no_modo_mestre(self) -> None:
        chat_id = self.chat_mestre()
        turno = self.c.enviar(chat_id, "/me ataca o goblin")
        self.assertTrue(turno.precisa_modelo)
        _, resp = executar(turno)
        self.assertIsNotNone(resp)
        assert resp is not None
        self.assertEqual(self.rotulos(chat_id)[-2:], [("user", "fala"), ("assistant", "fala")])
        self.assertEqual(self.ger.mensagens(chat_id)[-2].conteudo, "/me ataca o goblin")
        self.assertNotEqual(resp.tipo, "ajuda")

    def test_fala_com_barra_vai_ao_modelo_no_modo_jogador(self) -> None:
        chat_id = self.chat_jogador()
        turno = self.c.enviar(chat_id, "/me abre a porta da taverna")
        self.assertTrue(turno.precisa_modelo)
        executar(turno)
        self.assertEqual(self.ger.historico_para_llm(chat_id)[-2]["content"], "/me abre a porta da taverna")

    def test_pergunta_com_barra_vai_ao_modelo_no_modo_assistente(self) -> None:
        chat_id = self.novo_chat("1")
        turno = self.c.enviar(chat_id, "/regra Como funciona a condição Agarrado?")
        self.assertTrue(turno.precisa_modelo)

    def test_uma_palavra_desconhecida_mostra_a_ajuda_em_qualquer_modo(self) -> None:
        aberturas: Tuple[Callable[[], int], ...] = (
            lambda: self.novo_chat("1"),
            self.chat_mestre,
            self.chat_jogador,
        )
        for abrir in aberturas:
            with self.subTest(abrir=abrir):
                chat_id = abrir()
                turno = self.c.enviar(chat_id, "/ajud")
                self.assertFalse(turno.precisa_modelo)
                self.assertEqual(turno.salvas[-1].tipo, "ajuda")

    def test_ajuda_com_texto_depois_mostra_a_ajuda(self) -> None:
        chat_id = self.chat_mestre()
        turno = self.c.enviar(chat_id, "/ajuda por favor")
        self.assertFalse(turno.precisa_modelo)
        self.assertEqual(turno.salvas[-1].tipo, "ajuda")

    def test_a_ajuda_explica_a_regra(self) -> None:
        turno = self.c.enviar(self.novo_chat("1"), "/ajuda")
        self.assertIn("/me ataca", turno.salvas[-1].conteudo)

    def test_comandos_nao_sao_enviados_ao_modelo(self) -> None:
        chat_id = self.chat_mestre()
        antes = len(self.falso.chamadas)
        self.c.enviar(chat_id, "/ajuda")
        self.c.enviar(chat_id, "/xyz")
        self.assertEqual(len(self.falso.chamadas), antes)
        self.assertEqual(self.ger.historico_para_llm(chat_id)[-1]["role"], "assistant")


if __name__ == "__main__":
    unittest.main()