from __future__ import annotations

import contextlib
import io
import sys
import types
import unittest
from typing import Any, List, Optional, Set, Tuple
from unittest import mock

import main
from rpgassistant import ambiente
from rpgassistant.ambiente import ProblemaAmbiente
from tests.helpers import BaseTeste


class VerificarPythonTest(unittest.TestCase):
    """Testes para `rpgassistant.ambiente.verificar_python`."""

    def test_versoes_adequadas_e_recomendadas(self) -> None:
        versoes_ok: Tuple[Tuple[int, int, int], ...] = (
            (3, 11, 0),
            (3, 12, 4),
            (3, 13, 9),
        )
        for versao in versoes_ok:
            with self.subTest(versao=versao):
                self.assertEqual(ambiente.verificar_python(versao), [])

    def test_python_entre_minimo_e_recomendado_gera_aviso_nao_critico(self) -> None:
        problemas = ambiente.verificar_python((3, 10, 0))
        self.assertEqual(len(problemas), 1)
        self.assertEqual(problemas[0].codigo, "python_antigo")
        self.assertFalse(problemas[0].critico)
        self.assertIn("3.11.0", problemas[0].texto)

    def test_python_abaixo_do_minimo_e_critico(self) -> None:
        problemas = ambiente.verificar_python((3, 9, 18))
        self.assertEqual(len(problemas), 1)
        self.assertEqual(problemas[0].codigo, "python_incompativel")
        self.assertTrue(problemas[0].critico)
        self.assertIn("3.10.0", problemas[0].texto)


class DependenciasTest(unittest.TestCase):
    """Testes para detecção de dependências e verificação de ambiente."""

    def test_tudo_instalado(self) -> None:
        versao_ok = lambda _pacote: "1.0.0"
        self.assertEqual(ambiente.dependencias_ausentes(versao_ok), [])
        self.assertEqual(ambiente.verificar_ambiente(versao_ok, (3, 12, 0)), [])

    def test_lista_os_pacotes_que_faltam(self) -> None:
        ausentes: Set[str] = {"PySide6", "chromadb"}
        versao_fake = lambda pacote: None if pacote in ausentes else "0.1.0"
        self.assertEqual(
            ambiente.dependencias_ausentes(versao_fake),
            [("PySide6", "PySide6"), ("ChromaDB", "chromadb")],
        )

    def test_mensagem_de_erro_explica_o_que_fazer(self) -> None:
        problemas = ambiente.verificar_ambiente(lambda _pacote: None, (3, 12, 0))
        self.assertEqual(len(problemas), 1)
        self.assertEqual(problemas[0].codigo, "dependencias_ausentes")
        self.assertTrue(problemas[0].critico)
        self.assertIn(ambiente.COMANDO_INSTALAR, problemas[0].texto)
        self.assertIn("PySide6", problemas[0].texto)

    def test_python_antigo_com_dependencias_faltando_mostra_os_dois(self) -> None:
        problemas = ambiente.verificar_ambiente(lambda _pacote: None, (3, 10, 0))
        self.assertEqual([p.codigo for p in problemas], ["python_antigo", "dependencias_ausentes"])
        self.assertEqual([p.critico for p in problemas], [False, True])

    def test_dependencias_tem_rotulo_e_nome_de_pacote_validos(self) -> None:
        self.assertGreater(len(ambiente.DEPENDENCIAS), 0)
        for rotulo, pacote in ambiente.DEPENDENCIAS:
            with self.subTest(pacote=pacote):
                self.assertTrue(rotulo.strip())
                self.assertTrue(pacote.strip())

    def test_versao_instalada_inexistente_retorna_none(self) -> None:
        resultado: Optional[str] = ambiente.versao_instalada("pacote-que-nao-existe-xyz")
        self.assertIsNone(resultado)


class MainTest(BaseTeste):
    """Testes de fluxo de entrada em `main.main()` com ambiente isolado."""

    def test_erro_de_ambiente_para_com_mensagem_e_codigo_1(self) -> None:
        erro = io.StringIO()
        problemas: List[ProblemaAmbiente] = [
            ProblemaAmbiente("dependencias_ausentes", "Faltam bibliotecas: PySide6.", critico=True)
        ]
        with (
            mock.patch.object(ambiente, "verificar_ambiente", return_value=problemas),
            contextlib.redirect_stderr(erro),
        ):
            codigo = main.main()

        self.assertEqual(codigo, 1)
        saida_erro = erro.getvalue()
        self.assertIn("Faltam bibliotecas: PySide6.", saida_erro)

    def test_aviso_nao_impede_a_abertura(self) -> None:
        """Com só um aviso não crítico, o programa segue para a abertura da janela."""

        class Parou(Exception):
            pass

        def aplicativo_falso(*_args: Any, **_kwargs: Any) -> None:
            raise Parou()

        qt_widgets = types.ModuleType("PySide6.QtWidgets")
        qt_widgets.QApplication = aplicativo_falso  # type: ignore[attr-defined]
        qt_widgets.QMessageBox = mock.Mock()  # type: ignore[attr-defined]

        erro = io.StringIO()
        problemas: List[ProblemaAmbiente] = [
            ProblemaAmbiente("python_antigo", "Python antigo.", critico=False)
        ]
        modulos_falsos = {
            "PySide6": types.ModuleType("PySide6"),
            "PySide6.QtWidgets": qt_widgets,
        }

        with (
            mock.patch.object(ambiente, "verificar_ambiente", return_value=problemas),
            mock.patch.dict(sys.modules, modulos_falsos),
            contextlib.redirect_stderr(erro),
        ):
            with self.assertRaises((Parou, ImportError)):
                main.main()

        self.assertIn("Python antigo.", erro.getvalue())
        self.assertTrue(self.cfg.rulebooks_dir.is_dir())


if __name__ == "__main__":
    unittest.main()