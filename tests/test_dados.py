from __future__ import annotations

import random
import unittest
from typing import Dict, List, Set

from rpgassistant.services import dados


class BandejaDeDadosTest(unittest.TestCase):
    """Testes unitários para `rpgassistant.services.dados.bandeja_de_dados`."""

    def analisar(self, bandeja: str) -> Dict[str, List[int]]:
        resultado: Dict[str, List[int]] = {}
        for parte in bandeja.split(" | "):
            dado, lista_str = parte.split(": ", maxsplit=1)
            resultado[dado] = [int(item) for item in lista_str.split(", ")]
        return resultado

    def test_quantidade_de_cada_dado(self) -> None:
        valores = self.analisar(dados.bandeja_de_dados(random.Random(1)))
        self.assertEqual(
            {dado: len(rolagens) for dado, rolagens in valores.items()},
            {"d20": 4, "d12": 2, "d10": 2, "d8": 3, "d6": 4, "d4": 2},
        )

    def test_valores_dentro_das_faces(self) -> None:
        for semente in range(50):
            with self.subTest(semente=semente):
                for dado, rolagens in self.analisar(dados.bandeja_de_dados(random.Random(semente))).items():
                    faces = int(dado[1:])
                    self.assertTrue(all(1 <= valor <= faces for valor in rolagens), (dado, rolagens))

    def test_reprodutivel_com_a_mesma_semente(self) -> None:
        self.assertEqual(
            dados.bandeja_de_dados(random.Random(7)),
            dados.bandeja_de_dados(random.Random(7)),
        )

    def test_d20_cobre_todos_os_valores(self) -> None:
        rng = random.Random(3)
        vistos: Set[int] = {
            valor
            for _ in range(300)
            for valor in self.analisar(dados.bandeja_de_dados(rng))["d20"]
        }
        self.assertEqual(vistos, set(range(1, 21)))

    def test_funciona_sem_semente(self) -> None:
        saida = dados.bandeja_de_dados()
        self.assertIn("d20: ", saida)
        self.assertIn("d4: ", saida)


if __name__ == "__main__":
    unittest.main()