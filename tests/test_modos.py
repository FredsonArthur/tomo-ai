from __future__ import annotations

import unittest
from typing import Optional, Tuple

from rpgassistant.core import modos
from rpgassistant.core.modos import (
    MODO_ASSISTENTE as ASSISTENTE,
    MODO_JOGADOR as JOGADOR,
    MODO_MESTRE as MESTRE,
)


class DetectarPedidoDeModoTest(unittest.TestCase):
    """Testes unitários para detecção de intenção explícita de modo em `modos.detectar_pedido_de_modo`."""

    def conferir(self, texto: str, esperado: Optional[str]) -> None:
        self.assertEqual(modos.detectar_pedido_de_modo(texto), esperado, repr(texto))

    def test_pedidos_para_a_ia_virar_mestre(self) -> None:
        casos: Tuple[str, ...] = (
            "seja meu mestre",
            "Quero que você seja o mestre de uma aventura",
            "atue como mestre",
            "Pode ser meu mestre?",
            "vamos jogar uma aventura solo",
            "Quero jogar uma aventura",
            "quero ser o jogador",
            "faça o papel de mestre",
            "Inicie uma aventura numa masmorra",
            "você será o mestre",
        )
        for texto in casos:
            with self.subTest(texto=texto):
                self.conferir(texto, MESTRE)

    def test_pedidos_para_a_ia_virar_jogador(self) -> None:
        casos: Tuple[str, ...] = (
            "seja meu jogador",
            "atue como um jogador iniciante",
            "quero ser o mestre",
            "eu vou mestrar",
            "Quero treinar como mestre",
            "Quero que você seja um jogador tático",
            "quero mestrar",
            "pode ser meu jogador?",
        )
        for texto in casos:
            with self.subTest(texto=texto):
                self.conferir(texto, JOGADOR)

    def test_perguntas_e_mensagens_comuns_nao_sao_pedidos(self) -> None:
        casos: Tuple[str, ...] = (
            "Como funciona a ação de Agarrar?",
            "Qual o papel do mestre em um combate?",
            "Como ser um bom mestre?",
            "O mestre pode negar um teste?",
            "O jogador pode usar duas reações?",
            "crie um NPC mestre de guilda",
            "Quero jogar D&D, quais são as regras básicas?",
            "Quero ser mestre, por onde começar?",
            "Quero jogar uma partida de D&D, como funciona a iniciativa?",
            "O que é uma rede neural?",
            "oi",
            "Explique o que um jogador iniciante deve saber",
        )
        for texto in casos:
            with self.subTest(texto=texto):
                self.conferir(texto, None)

    def test_texto_longo_nao_e_pedido(self) -> None:
        self.conferir("seja meu mestre " + "e " * 150, None)

    def test_pedidos_contraditorios_nao_escolhem_modo(self) -> None:
        self.conferir("quero que você seja meu mestre e eu vou mestrar", None)


class NormalizarTest(unittest.TestCase):
    """Testes unitários para normalização de texto em `modos.normalizar`."""

    def test_sem_acentos_e_em_minusculas(self) -> None:
        self.assertEqual(modos.normalizar("Você É o MESTRE? Ação!"), "voce e o mestre? acao!")


class ConstantesTest(unittest.TestCase):
    """Testes de integridade das constantes públicas de modos e rótulos."""

    def test_modos_e_rotulos(self) -> None:
        self.assertEqual(list(modos.MODOS), [ASSISTENTE, MESTRE, JOGADOR])
        self.assertEqual(set(modos.ROTULOS_MODO), set(modos.MODOS))


if __name__ == "__main__":
    unittest.main()