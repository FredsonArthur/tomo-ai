from __future__ import annotations

import string
import unittest
from typing import Dict, List

from rpgassistant.core import policy
from rpgassistant.services import prompts


def campos(template: str) -> List[str]:
    return sorted({nome for _, nome, _, _ in string.Formatter().parse(template) if nome})


class PromptsTest(unittest.TestCase):
    """Testes unitários para integridade dos templates de prompt e arquétipos em `rpgassistant.services.prompts`."""

    def test_placeholders_de_cada_prompt(self) -> None:
        esperados: Dict[str, List[str]] = {
            "LIVROS_PROMPT": ["context"],
            "MASTER_PROMPT": ["character", "context", "dados", "estado", "scenario"],
            "PLAYER_PROMPT": ["archetype", "character", "dados"],
            "FEEDBACK_PROMPT": ["history"],
            "REWRITE_PROMPT": ["history", "question"],
        }
        for nome, esperado in esperados.items():
            with self.subTest(prompt=nome):
                template: str = getattr(prompts, nome)
                self.assertEqual(campos(template), esperado)

    def test_exemplo_do_jogador_termina_corretamente(self) -> None:
        self.assertTrue(prompts.PLAYER_PROMPT.rstrip().endswith('dele?"'))

    def test_prompt_dos_livros_manda_responder_com_a_sentinela(self) -> None:
        self.assertIn(policy.SENTINELA, prompts.LIVROS_PROMPT)
        self.assertIn("SOMENTE", prompts.LIVROS_PROMPT)
        self.assertNotIn("conhecimento geral", prompts.LIVROS_PROMPT)

    def test_arquetipos(self) -> None:
        self.assertEqual(list(prompts.ARCHETYPES), ["Iniciante", "Tático", "Roleplay"])


if __name__ == "__main__":
    unittest.main()