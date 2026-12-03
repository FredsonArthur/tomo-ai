from __future__ import annotations

import contextlib
import io
import json
import unittest
from typing import Any, Dict, List, Optional
from unittest import mock

from rpgassistant import calibrar
from rpgassistant.calibrar import (
    RelatorioCalibracao,
    ResultadoBusca,
    calibrar_relevancia,
    carregar_dataset_calibracao,
)
from tests.helpers import BaseTeste


def _item(similaridade: Optional[float]) -> ResultadoBusca:
    if similaridade is None:
        return {}
    return {"similaridade": similaridade}


class CalibrarRelevanciaTest(BaseTeste):
    """Testes unitários para cálculo de limiar e leitura de dataset em `calibrar`."""

    def test_grupos_separados_sugere_um_valor_entre_eles(self) -> None:
        notas: Dict[str, Optional[float]] = {
            "d1": 0.5,
            "d2": 0.6,
            "d3": 0.7,
            "f1": 0.1,
            "f2": 0.2,
            "f3": 0.3,
        }

        def buscar(pergunta: str, _k: int) -> List[ResultadoBusca]:
            return [_item(notas[pergunta])]

        relatorio = calibrar_relevancia(
            ["d1", "d2", "d3"],
            ["f1", "f2", "f3"],
            buscar=buscar,
            top_k=1,
            limiar_atual=0.3,
        )
        self.assertEqual(relatorio.min_dentro, 0.5)
        self.assertEqual(relatorio.max_fora, 0.3)
        self.assertAlmostEqual(relatorio.margem_separacao, 0.2)
        self.assertGreater(relatorio.limiar_sugerido, 0.3)
        self.assertLessEqual(relatorio.limiar_sugerido, 0.5)
        self.assertEqual((relatorio.falsos_negativos, relatorio.falsos_positivos), (0, 0))

    def test_grupos_sobrepostos_minimiza_erros(self) -> None:
        notas: Dict[str, Optional[float]] = {
            "d1": 0.2,
            "d2": 0.6,
            "d3": 0.7,
            "d4": 0.8,
            "f1": 0.3,
            "f2": 0.1,
            "f3": 0.15,
        }

        def buscar(pergunta: str, _k: int) -> List[ResultadoBusca]:
            return [_item(notas[pergunta])]

        relatorio = calibrar_relevancia(
            ["d1", "d2", "d3", "d4"],
            ["f1", "f2", "f3"],
            buscar=buscar,
            top_k=1,
            limiar_atual=0.3,
        )
        self.assertLessEqual(relatorio.limiar_sugerido, 0.3)
        self.assertEqual(relatorio.falsos_negativos + relatorio.falsos_positivos, 1)

    def test_precisa_dos_dois_grupos(self) -> None:
        with self.assertRaises(ValueError):
            calibrar_relevancia([], ["f1"], buscar=lambda _p, _k: [])
        with self.assertRaises(ValueError):
            calibrar_relevancia(["d1"], [], buscar=lambda _p, _k: [])

    def test_carregar_dataset_calibracao(self) -> None:
        arquivo = self.pasta / "calibracao.json"
        arquivo.write_text(
            json.dumps({
                "dentro": ["Como funciona agarrar?", "  Qual o dano de queda?  "],
                "fora": ["Receita de bolo", ""],
            }),
            encoding="utf-8",
        )
        dentro, fora = carregar_dataset_calibracao(arquivo)
        self.assertEqual(dentro, ["Como funciona agarrar?", "Qual o dano de queda?"])
        self.assertEqual(fora, ["Receita de bolo"])


class RelatorioECliCalibrarTest(BaseTeste):
    """Testes de formatação do relatório e execução via CLI em `calibrar`."""

    def test_relatorio_e_sugestao(self) -> None:
        notas: Dict[str, Optional[float]] = {"d1": 0.6, "d2": 0.55, "f1": 0.1, "f2": 0.2}

        def buscar(pergunta: str, _k: int) -> List[ResultadoBusca]:
            return [_item(notas[pergunta])]

        saida = io.StringIO()
        with contextlib.redirect_stdout(saida):
            relatorio = calibrar_relevancia(
                ["d1", "d2"],
                ["f1", "f2"],
                buscar=buscar,
                top_k=1,
                limiar_atual=0.3,
            )
            print(relatorio.formatar_texto())

        texto = saida.getvalue()
        self.assertIn("Limiar atual (config):    0.30", texto)
        self.assertIn("aceita", texto)
        self.assertIn("recusa", texto)
        self.assertIn(f"RPG_RELEVANCIA_MINIMA={relatorio.limiar_sugerido:.2f}", texto)

    def test_pergunta_sem_trechos_conta_como_zero(self) -> None:
        def buscar(pergunta: str, _k: int) -> List[ResultadoBusca]:
            if pergunta == "f1":
                return []
            return [_item(0.5)]

        relatorio = calibrar_relevancia(["d1"], ["f1"], buscar=buscar, top_k=1, limiar_atual=0.3)
        self.assertEqual(relatorio.max_fora, 0.0)

    def test_main_com_dataset_e_busca_mockada(self) -> None:
        dataset = self.pasta / "dataset.json"
        dataset.write_text(
            json.dumps({"dentro": ["d1"], "fora": ["f1"]}),
            encoding="utf-8",
        )
        saida = io.StringIO()
        relatorio_falso = RelatorioCalibracao(
            limiar_atual=0.3,
            limiar_sugerido=0.4,
            min_dentro=0.6,
            media_dentro=0.6,
            max_fora=0.2,
            media_fora=0.2,
            margem_separacao=0.4,
            falsos_negativos=0,
            falsos_positivos=0,
            amostras=[],
        )
        with (
            mock.patch.object(calibrar, "calibrar_relevancia", return_value=relatorio_falso),
            contextlib.redirect_stdout(saida),
        ):
            codigo: Any = calibrar.main(["--dataset", str(dataset)])

        self.assertEqual(codigo, 0)
        self.assertIn("RPG_RELEVANCIA_MINIMA=0.40", saida.getvalue())


if __name__ == "__main__":
    unittest.main()