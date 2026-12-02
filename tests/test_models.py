from __future__ import annotations

import unittest
from typing import Tuple

from rpgassistant.core import models


class TituloTest(unittest.TestCase):
    """Testes unitários para validação e geração de títulos em `rpgassistant.core.models`."""

    def test_limpa_espacos(self) -> None:
        self.assertEqual(
            models.titulo_valido("  Como   funciona\n agarrar?  "),
            "Como funciona agarrar?",
        )

    def test_vazio_levanta_erro(self) -> None:
        vazios: Tuple[str, ...] = ("", "   ", "\n\t")
        for texto in vazios:
            with self.subTest(texto=texto):
                with self.assertRaises(ValueError):
                    models.titulo_valido(texto)

    def test_trunca_com_reticencias(self) -> None:
        titulo = models.titulo_valido("a" * 200)
        self.assertEqual(len(titulo), models.LIMITE_TITULO)
        self.assertTrue(titulo.endswith("…"))

    def test_titulo_no_limite_nao_e_alterado(self) -> None:
        texto = "b" * models.LIMITE_TITULO
        self.assertEqual(models.titulo_valido(texto), texto)

    def test_gerar_titulo_usa_o_padrao_se_vazio(self) -> None:
        casos: Tuple[Tuple[str, str], ...] = (
            ("   ", models.TITULO_PADRAO),
            ("\n\t", models.TITULO_PADRAO),
            ("Como funciona agarrar?", "Como funciona agarrar?"),
        )
        for entrada, esperado in casos:
            with self.subTest(entrada=entrada):
                self.assertEqual(models.gerar_titulo(entrada), esperado)


if __name__ == "__main__":
    unittest.main()