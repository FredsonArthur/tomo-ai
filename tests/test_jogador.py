"""
Testes do modo Jogador (rpgassistant/modes/jogador.py): formato, perfis e histórico do feedback.
A fala e o feedback em streaming são testados em tests/test_jogador_stream.py.
"""

from __future__ import annotations

import unittest
from typing import Dict, List, Tuple

from rpgassistant.modes import jogador
from rpgassistant.services import prompts
from tests.helpers import VALIDA, BaseTeste, OllamaFalso

Mensagem = Dict[str, str]


def historico(n: int) -> List[Mensagem]:
    """Histórico de `n` mensagens alternando assistente e usuário, como o do chat."""
    return [{"role": "assistant" if i % 2 == 0 else "user", "content": f"m{i}"} for i in range(n)]


class FormatoTest(unittest.TestCase):
    """Testes unitários para reconhecimento de falas estruturadas em `formato_valido`."""

    def test_formato_valido(self) -> None:
        casos: Tuple[str, ...] = (VALIDA, "[ação]: x\n[fala]: y", "[Acao]: x\n[FALA]: y")
        for texto in casos:
            with self.subTest(texto=texto):
                self.assertTrue(jogador.formato_valido(texto))

    def test_formato_invalido(self) -> None:
        casos: Tuple[str, ...] = ("Lia se afasta e diz oi.", "[Ação]: só ação")
        for texto in casos:
            with self.subTest(texto=texto):
                self.assertFalse(jogador.formato_valido(texto))


class PerfilTest(unittest.TestCase):
    """Testes para blocos de arquétipo, saudação inicial e ausência de acoplamento com RAG."""

    def test_bloco_do_arquetipo(self) -> None:
        self.assertEqual(jogador.bloco_arquetipo("Tático"), prompts.ARCHETYPES["Tático"])
        self.assertEqual(jogador.bloco_arquetipo("Personalizado", "  muito desconfiado  "), "muito desconfiado")
        self.assertEqual(jogador.bloco_arquetipo("Personalizado", "  "), jogador.PERFIL_NEUTRO)
        self.assertEqual(jogador.bloco_arquetipo("Inexistente"), jogador.PERFIL_NEUTRO)

    def test_saudacao_usa_o_nome(self) -> None:
        self.assertIn("Lia", jogador.saudacao_inicial("Lia", "Iniciante"))
        self.assertIn("Lia", jogador.saudacao_inicial("Lia", "Qualquer"))

    def test_o_modo_nao_consulta_os_livros(self) -> None:
        self.assertFalse(hasattr(jogador, "recuperar_contexto"))
        self.assertFalse(hasattr(jogador, "rag"))


class PerfilNoTurnoTest(BaseTeste):
    """Como o perfil escolhido muda a chamada ao modelo."""

    def test_temperatura_por_perfil(self) -> None:
        casos: Tuple[Tuple[str, float], ...] = (
            ("Iniciante", 0.5),
            ("Tático", 0.3),
            ("Personalizado", 0.6),
            ("Outro", 0.5),
        )
        for perfil, esperado in casos:
            with self.subTest(perfil=perfil):
                falso = self.usar_ollama(OllamaFalso(VALIDA))
                resposta = jogador.run_player_simulator_turn_stream("x", "c", [], perfil, "perfil")
                list(resposta.tokens())
                self.assertEqual(falso.chamadas[0]["options"]["temperature"], esperado)

    def test_trocar_de_perfil_muda_so_o_prompt_do_sistema(self) -> None:
        falso = self.usar_ollama(OllamaFalso(VALIDA))
        for perfil in ("Iniciante", "Tático"):
            list(jogador.run_player_simulator_turn_stream("x", "c", historico(6), perfil).tokens())
        primeira, segunda = (c["messages"] for c in falso.chamadas)
        self.assertIn(prompts.ARCHETYPES["Iniciante"], primeira[0]["content"])
        self.assertIn(prompts.ARCHETYPES["Tático"], segunda[0]["content"])
        self.assertEqual(primeira[1:], segunda[1:])  # o histórico e a fala do Mestre são os mesmos


class HistoricoDoFeedbackTest(unittest.TestCase):
    """Testes para validação de tamanho mínimo e formatação do histórico enviado ao mentor."""

    CURTO: Tuple[Mensagem, ...] = (
        {"role": "assistant", "content": "oi"},
        {"role": "user", "content": "cena"},
    )
    LONGO: Tuple[Mensagem, ...] = (
        {"role": "assistant", "content": "saudação"},
        {"role": "user", "content": "Vocês entram na taverna."},
        {"role": "assistant", "content": VALIDA},
        {"role": "user", "content": "Role Percepção CD 12."},
    )

    def test_historico_curto_nao_basta(self) -> None:
        self.assertFalse(jogador.historico_suficiente(list(self.CURTO)))

    def test_duas_falas_do_mestre_bastam(self) -> None:
        self.assertTrue(jogador.historico_suficiente(list(self.LONGO)))

    def test_formata_quem_falou_cada_trecho(self) -> None:
        texto = jogador.formatar_historico(list(self.LONGO))
        self.assertIn("Mestre (usuário): Vocês entram na taverna.", texto)
        self.assertIn("Jogador (IA): [Ação]: Lia olha ao redor.", texto)

    def test_historico_enorme_e_cortado_pelo_inicio(self) -> None:
        enorme: List[Mensagem] = [
            {"role": "user" if i % 2 else "assistant", "content": "z" * 1000 + str(i)}
            for i in range(40)
        ]
        texto = jogador.formatar_historico(enorme)
        self.assertTrue(texto.startswith("[início da sessão omitido]"))
        self.assertLessEqual(len(texto), jogador.LIMITE_HISTORICO_FEEDBACK + 40)
        self.assertTrue(texto.endswith("39"))


if __name__ == "__main__":
    unittest.main()