from __future__ import annotations

import io
import sys
import unittest
from unittest import mock

from rpgassistant import logs


class SaidaUtf8Test(unittest.TestCase):
    """Testes unitários para a reconfiguração defensiva de saída UTF-8 em `rpgassistant.logs`."""

    def test_console_sem_utf8_nao_quebra_com_acentos_e_emojis(self) -> None:
        bruto = io.BytesIO()
        console = io.TextIOWrapper(bruto, encoding="cp1252", errors="strict")
        self.addCleanup(console.detach)

        with mock.patch.object(sys, "stdout", console), mock.patch.object(sys, "stderr", io.StringIO()):
            logs._saida_em_utf8()
            print("Atenção: 🎲 ação")  # em cp1252 estrito, o emoji levantaria UnicodeEncodeError
            console.flush()

        saida = bruto.getvalue()
        self.assertIn("Atenção".encode("utf-8"), saida)
        self.assertIn("🎲".encode("utf-8"), saida)

    def test_fluxo_sem_reconfigure_e_ignorado(self) -> None:
        class SemSuporte:
            pass

        with mock.patch.object(sys, "stdout", SemSuporte()), mock.patch.object(sys, "stderr", SemSuporte()):
            logs._saida_em_utf8()  # não deve levantar erro


if __name__ == "__main__":
    unittest.main()