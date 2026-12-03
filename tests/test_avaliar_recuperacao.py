"""
Testes da avaliação de recuperação (rpgassistant/avaliar_recuperacao.py) e da busca em `rag.buscar_trechos`.
"""

from __future__ import annotations

import contextlib
import io
import json
import types
import unittest
from dataclasses import replace
from typing import Any, Dict, List, Optional, Tuple
from unittest import mock

from rpgassistant import avaliar_recuperacao as av
from rpgassistant import config
from rpgassistant.avaliar_recuperacao import (
    AvaliacaoConsulta,
    CasoConsulta,
    RelatorioRecuperacao,
    ResultadoRecuperado,
    avaliar_recuperacao,
    carregar_casos_json,
)
from rpgassistant.services import rag
from rpgassistant.services.rag import Trecho
from tests.helpers import BaseTeste


def _item(
    fonte: str,
    similaridade: Optional[float] = 0.8,
    distancia: Optional[float] = None,
) -> ResultadoRecuperado:
    dados: ResultadoRecuperado = {"fonte": fonte}
    if similaridade is not None:
        dados["similaridade"] = similaridade
    if distancia is not None:
        dados["distancia"] = distancia
    return dados


class CarregarCasosJsonTest(BaseTeste):
    """Testes de leitura e validação de datasets JSON em `carregar_casos_json`."""

    def test_carrega_casos_validos_e_aceita_aliases(self) -> None:
        arquivo = self.pasta / "casos.json"
        arquivo.write_text(
            json.dumps([
                {"consulta": "Como funciona agarrar?", "esperados": ["Player's Handbook"]},
                {"pergunta": "Descanso longo", "fontes_esperadas": ["PHB", "Xanathar"]},
            ]),
            encoding="utf-8",
        )
        casos = carregar_casos_json(arquivo)
        self.assertEqual(
            casos,
            [
                ("Como funciona agarrar?", ("Player's Handbook",)),
                ("Descanso longo", ("PHB", "Xanathar")),
            ],
        )

    def test_dataset_nao_lista_levanta_value_error(self) -> None:
        arquivo = self.pasta / "invalido.json"
        arquivo.write_text('{"consulta": "x"}', encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "lista JSON"):
            carregar_casos_json(arquivo)

    def test_item_sem_consulta_levanta_value_error(self) -> None:
        arquivo = self.pasta / "sem_consulta.json"
        arquivo.write_text('[{"esperados": ["PHB"]}]', encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "consulta"):
            carregar_casos_json(arquivo)


class AvaliarRecuperacaoTest(BaseTeste):
    """Testes de métricas (Hit@K, MRR, similaridade e limiar) em `avaliar_recuperacao`."""

    def test_calcula_hit_rate_mrr_e_abaixo_do_limiar(self) -> None:
        casos: List[CasoConsulta] = [
            ("agarrar", ["PHB"]),
            ("furtividade", ["DMG"]),
            ("sem acerto", ["PHB"]),
        ]

        def buscar(consulta: str, _k: int, _livro: Optional[str]) -> List[ResultadoRecuperado]:
            if consulta == "agarrar":
                return [_item("PHB", similaridade=0.9), _item("DMG", similaridade=0.5)]
            if consulta == "furtividade":
                return [_item("PHB", similaridade=0.8), _item("DMG", similaridade=0.7)]
            return [_item("Outro", similaridade=0.2)]

        relatorio: RelatorioRecuperacao = avaliar_recuperacao(
            casos,
            buscar=buscar,
            top_k=2,
            limiar_relevancia=0.5,
        )
        self.assertEqual(relatorio.total_consultas, 3)
        self.assertEqual(relatorio.top_k, 2)
        self.assertAlmostEqual(relatorio.hit_rate, 2 / 3)
        self.assertAlmostEqual(relatorio.mrr, (1.0 + 0.5 + 0.0) / 3)
        self.assertEqual(relatorio.abaixo_do_limiar, 1)
        self.assertEqual(len(relatorio.detalhes), 3)
        self.assertIsInstance(relatorio.detalhes[0], AvaliacaoConsulta)
        self.assertTrue(relatorio.detalhes[0].acertou_top_k)
        self.assertEqual(relatorio.detalhes[1].reciprocal_rank, 0.5)
        self.assertFalse(relatorio.detalhes[2].acertou_top_k)

    def test_sem_casos_retorna_relatorio_zerado(self) -> None:
        relatorio = avaliar_recuperacao([], buscar=lambda _q, _k, _l: [], top_k=3, limiar_relevancia=0.4)
        self.assertEqual(relatorio.total_consultas, 0)
        self.assertEqual(relatorio.hit_rate, 0.0)
        self.assertEqual(relatorio.mrr, 0.0)
        self.assertEqual(relatorio.media_melhor_similaridade, 0.0)
        self.assertEqual(relatorio.abaixo_do_limiar, 0)

    def test_formatar_texto_inclui_metricas_e_status(self) -> None:
        relatorio = avaliar_recuperacao(
            [("agarrar", ["PHB"])],
            buscar=lambda _q, _k, _l: [_item("PHB", similaridade=0.75)],
            top_k=3,
            limiar_relevancia=0.5,
        )
        texto = relatorio.formatar_texto()
        self.assertIn("AVALIAÇÃO DE RECUPERAÇÃO", texto)
        self.assertIn("Hit@K", texto)
        self.assertIn("MRR", texto)
        self.assertIn("[OK]", texto)


class MainAvaliacaoTest(BaseTeste):
    """Testes da CLI em `avaliar_recuperacao.main`."""

    def executar(self, argv: List[str]) -> Tuple[int, str]:
        saida = io.StringIO()
        with contextlib.redirect_stdout(saida):
            codigo = av.main(argv)
        return codigo, saida.getvalue()

    def test_sem_dataset_retorna_erro_e_explica(self) -> None:
        codigo, saida = self.executar([])
        self.assertEqual(codigo, 1)
        self.assertIn("--dataset", saida)

    def test_executa_com_dataset_e_busca_mockada(self) -> None:
        dataset = self.pasta / "dataset.json"
        dataset.write_text(
            json.dumps([{"consulta": "agarrar", "esperados": ["PHB"]}]),
            encoding="utf-8",
        )
        with mock.patch.object(
            av,
            "avaliar_recuperacao",
            return_value=RelatorioRecuperacao(
                total_consultas=1,
                top_k=3,
                limiar_relevancia=0.5,
                hit_rate=1.0,
                mrr=1.0,
                media_melhor_similaridade=0.8,
                abaixo_do_limiar=0,
                detalhes=[],
            ),
        ):
            codigo, saida = self.executar(["--dataset", str(dataset), "--k", "3"])
        self.assertEqual(codigo, 0)
        self.assertIn("Hit@K", saida)


class Doc:
    """Trecho de livro de mentira: só o que a busca lê."""

    def __init__(self, page_content: str, metadata: Dict[str, Any]) -> None:
        self.page_content: str = page_content
        self.metadata: Dict[str, Any] = metadata


class BancoFalso:
    """Base vetorial de mentira: devolve `(documento, distância)`."""

    def __init__(self, pares: List[Tuple[Doc, float]]) -> None:
        self.pares: List[Tuple[Doc, float]] = pares
        self.ultima: Optional[Tuple[str, int]] = None
        self._collection: Any = types.SimpleNamespace(metadata=None)

    def similarity_search_with_score(self, query: str, k: int) -> List[Tuple[Doc, float]]:
        self.ultima = (query, k)
        return self.pares


class BuscarTrechosTest(BaseTeste):
    """Testes de `rag.buscar_trechos` com dublê de base vetorial."""

    def test_devolve_os_trechos_em_ordem_com_fonte_pagina_e_similaridade(self) -> None:
        banco = BancoFalso([
            (Doc("  texto A  ", {"source": "/x/rulebooks/core/PHB.pdf", "page": 0}), 0.6),
            (Doc("texto B", {"source": "/x/rulebooks/suplements/Tasha.md"}), 1.2),
        ])
        with mock.patch.object(rag, "_vector_store", banco):
            trechos: List[Trecho] = rag.buscar_trechos("agarrar", k=2)
        self.assertEqual([t.texto for t in trechos], ["texto A", "texto B"])
        self.assertEqual([t.fonte for t in trechos], ["Core | PHB - pág. 1", "Suplemento | Tasha"])
        self.assertAlmostEqual(trechos[0].similaridade or 0.0, 1 - 0.36 / 2)
        self.assertAlmostEqual(trechos[1].similaridade or 0.0, 1 - 1.44 / 2)
        self.assertEqual(banco.ultima, ("agarrar", 2))

    def test_clamp_de_similaridade_em_zero_para_distancias_grandes(self) -> None:
        banco = BancoFalso([(Doc("texto distante", {"source": "/x/rulebooks/core/PHB.md"}), 5.0)])
        with mock.patch.object(rag, "_vector_store", banco):
            trechos = rag.buscar_trechos("agarrar", k=1)
        self.assertEqual(trechos[0].similaridade, 0.0)

    def test_k_padrao_vem_da_configuracao(self) -> None:
        banco = BancoFalso([(Doc("A", {"source": "/x/rulebooks/core/PHB.md"}), 0.5)])
        with (
            mock.patch.object(config, "settings", replace(self.cfg, top_k_assistente=5)),
            mock.patch.object(rag, "_vector_store", banco),
        ):
            rag.buscar_trechos("agarrar")
        assert banco.ultima is not None
        self.assertEqual(banco.ultima[1], 5)

    def test_sem_resultados_devolve_lista_vazia(self) -> None:
        with mock.patch.object(rag, "_vector_store", BancoFalso([])):
            self.assertEqual(rag.buscar_trechos("x"), [])


if __name__ == "__main__":
    unittest.main()