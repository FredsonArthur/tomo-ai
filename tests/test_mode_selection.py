from __future__ import annotations

import unittest
from typing import Optional, Tuple

from rpgassistant.core import mode_selection
from rpgassistant.core.modos import (
    MODO_ASSISTENTE as ASSISTENTE,
    MODO_JOGADOR as JOGADOR,
    MODO_MESTRE as MESTRE,
)


class EscolherModoTest(unittest.TestCase):
    """Testes unitários para seleção de modo, comandos, intenções e detecção de perguntas."""

    def conferir(
        self,
        texto: str,
        modo: Optional[str],
        pergunta: bool = False,
        ajuda: bool = False,
    ) -> None:
        escolha = mode_selection.escolher_modo(texto)
        self.assertEqual(
            (escolha.modo, escolha.pergunta, escolha.ajuda),
            (modo, pergunta, ajuda),
            repr(texto),
        )

    def test_numero_ou_nome_da_opcao(self) -> None:
        casos: Tuple[Tuple[str, str], ...] = (
            ("1", ASSISTENTE),
            ("2", MESTRE),
            ("3", JOGADOR),
            ("1)", ASSISTENTE),
            ("2.", MESTRE),
            ("assistente", ASSISTENTE),
            ("Mestre", MESTRE),
            ("JOGADOR", JOGADOR),
            ("quero o jogador", JOGADOR),
            ("modo assistente", ASSISTENTE),
            ("opção 2", MESTRE),
            ("escolho o mestre", MESTRE),
            ("  3  ", JOGADOR),
        )
        for texto, modo in casos:
            with self.subTest(texto=texto):
                self.conferir(texto, modo)

    def test_comandos(self) -> None:
        casos: Tuple[Tuple[str, Optional[str], bool], ...] = (
            ("/mestre", MESTRE, False),
            ("/Jogador", JOGADOR, False),
            ("/assistente", ASSISTENTE, False),
            ("/ajuda", None, True),
            ("/xyz", None, True),
        )
        for texto, modo, ajuda in casos:
            with self.subTest(texto=texto):
                self.conferir(texto, modo, ajuda=ajuda)

    def test_pedidos_em_linguagem_natural(self) -> None:
        casos: Tuple[Tuple[str, str], ...] = (
            ("seja meu mestre", MESTRE),
            ("Quero que você seja o mestre de uma aventura", MESTRE),
            ("vamos jogar uma aventura solo", MESTRE),
            ("seja meu jogador", JOGADOR),
            ("quero ser o mestre", JOGADOR),
            ("eu vou mestrar", JOGADOR),
            ("atue como um jogador iniciante", JOGADOR),
        )
        for texto, modo in casos:
            with self.subTest(texto=texto):
                self.conferir(texto, modo)

    def test_pergunta_de_regras_vira_assistente_automaticamente(self) -> None:
        perguntas: Tuple[str, ...] = (
            "Como funciona a condição Agarrado?",
            "como funciona agarrar",
            "O que é vantagem?",
            "Qual o dano de uma queda",
            "explique a iniciativa",
            "Crie um NPC estalajadeiro",
            "Quero ser mestre, por onde começar?",
            "agarrar?",
            "Posso usar duas reações por turno",
            "Quais raças existem?",
        )
        for texto in perguntas:
            with self.subTest(texto=texto):
                self.conferir(texto, ASSISTENTE, pergunta=True)

    def test_mensagens_sem_pedido_nem_pergunta_repetem_as_opcoes(self) -> None:
        neutras: Tuple[str, ...] = (
            "oi",
            "olá",
            "bom dia",
            "teste",
            "quero jogar",
            "agarrar",
            "ok",
            "sim",
        )
        for texto in neutras:
            with self.subTest(texto=texto):
                self.conferir(texto, None)

    def test_parece_pergunta(self) -> None:
        self.assertTrue(mode_selection.parece_pergunta("como faço isso"))
        self.assertTrue(mode_selection.parece_pergunta("Como?"))
        self.assertFalse(mode_selection.parece_pergunta("comovente"))  # "como" só vale como palavra inteira
        self.assertFalse(mode_selection.parece_pergunta("?"))

    def test_mensagens_de_orientacao_citam_as_tres_opcoes(self) -> None:
        for texto in (mode_selection.MSG_BOAS_VINDAS, mode_selection.MSG_REPETIR):
            for palavra in ("Assistente", "Mestre", "Jogador"):
                with self.subTest(palavra=palavra):
                    self.assertIn(palavra, texto)


if __name__ == "__main__":
    unittest.main()