"""
Testes da avaliação da busca (rpgassistant/avaliar_recuperacao.py) e da função de busca que ela usa
(rag.buscar_trechos). A avaliação de verdade precisa dos seus livros indexados; aqui a busca é trocada por uma falsa.
"""

from __future__ import annotations

import contextlib
import io
import types
import unittest
from dataclasses import replace
from typing import Any, Dict, List, Optional, Tuple
from unittest import mock

from rpgassistant import avaliar_recuperacao as av
from rpgassistant import config
from rpgassistant.avaliar_recuperacao import Pergunta
from rpgassistant.errors import BaseVaziaError
from rpgassistant.services import rag
from rpgassistant.services.rag import Trecho
from tests.helpers import BaseTeste


def trecho(
    texto: str,
    fonte: str = "Core | Player's Handbook",
    similaridade: Optional[float] = 0.5,
) -> Trecho:
    return Trecho(texto, fonte, similaridade)


class TrechoConfereTest(unittest.TestCase):
    """Testes para correspondência de termos, flexões e filtro de livro em `trecho_confere`."""

    def test_ignora_maiusculas_acentos_e_quebras_de_linha(self) -> None:
        pergunta = Pergunta("x", ("at least 8 hours", "Fúria"))
        self.assertTrue(av.trecho_confere(trecho("A Long Rest lasts at\nleast   8 hours."), pergunta))
        self.assertTrue(av.trecho_confere(trecho("A FURIA do bárbaro"), pergunta))

    def test_o_termo_precisa_comecar_no_inicio_de_uma_palavra(self) -> None:
        pergunta = Pergunta("x", ("Rage",))
        self.assertFalse(av.trecho_confere(trecho("The average damage of a courage check"), pergunta))
        self.assertTrue(av.trecho_confere(trecho("Barbarian Rage feature"), pergunta))

    def test_plurais_e_flexoes_contam(self) -> None:
        """Caso real: o termo 'two d20' não achava 'you roll two d20s', do Player's Handbook."""
        self.assertTrue(
            av.trecho_confere(trecho("you roll two d20s, but you use the higher"), Pergunta("x", ("two d20",)))
        )
        self.assertTrue(av.trecho_confere(trecho("Barbarians Rage often"), Pergunta("x", ("Rage",))))

    def test_trecho_real_da_morte_pelo_inicio_da_secao(self) -> None:
        """Caso real: o trecho certo começa a seção e não chega a 'three successes'; 'turn with 0 Hit Points' acerta."""
        pergunta = next(p for p in av.PERGUNTAS_DE_EXEMPLO if "morte" in p.texto)
        texto = "#### Death Saving Throws Whenever you start your turn with 0 Hit Points, you must make a Death Saving Throw"
        self.assertTrue(av.trecho_confere(trecho(texto), pergunta))

    def test_sem_nenhum_termo_nao_confere(self) -> None:
        self.assertFalse(av.trecho_confere(trecho("Texto sem relação"), Pergunta("x", ("Grappled", "Agarrado"))))

    def test_livro_opcional(self) -> None:
        pergunta = Pergunta("x", ("rage",), "Player")
        self.assertTrue(av.trecho_confere(trecho("Rage", fonte="Core | Player's Handbook - pág. 3"), pergunta))
        self.assertFalse(av.trecho_confere(trecho("Rage", fonte="Suplemento | Xanathar's Guide"), pergunta))


class LerPerguntasTest(BaseTeste):
    """Testes de leitura e validação de arquivos de perguntas em `ler_perguntas`."""

    def ler(self, conteudo: str) -> List[Pergunta]:
        arquivo = self.pasta / "perguntas.txt"
        arquivo.write_text(conteudo, encoding="utf-8")
        return av.ler_perguntas(arquivo)

    def test_formato_com_comentarios_e_livro_opcional(self) -> None:
        perguntas = self.ler(
            "# comentário\n\n"
            "Como funciona agarrar? | Grappled ; Agarrado\n"
            "Descanso longo? | at least 8 hours | Player's Handbook\n"
        )
        self.assertEqual(
            perguntas,
            [
                Pergunta("Como funciona agarrar?", ("Grappled", "Agarrado")),
                Pergunta("Descanso longo?", ("at least 8 hours",), "Player's Handbook"),
            ],
        )

    def test_linha_sem_barra_diz_a_linha(self) -> None:
        with self.assertRaisesRegex(ValueError, "Linha 2"):
            self.ler("Boa | termo\nsó a pergunta\n")

    def test_linha_sem_termos_diz_a_linha(self) -> None:
        with self.assertRaisesRegex(ValueError, "Linha 1"):
            self.ler("Pergunta | ;  ; \n")

    def test_arquivo_sem_perguntas(self) -> None:
        with self.assertRaisesRegex(ValueError, "nenhuma pergunta"):
            self.ler("# só comentário\n\n")


class AvaliarTest(unittest.TestCase):
    """Testes de posição do primeiro acerto e similaridade em `avaliar`."""

    PERGUNTA = Pergunta("Como funciona agarrar?", ("Grappled",))

    def test_posicao_do_primeiro_acerto_e_melhor_similaridade(self) -> None:
        trechos = [
            trecho("outro assunto", similaridade=0.7),
            trecho("Grappled: speed is 0", similaridade=0.6),
            trecho("Grappled de novo", similaridade=0.4),
        ]
        chamadas: List[Tuple[str, int]] = []

        def buscar(texto: str, k: int) -> List[Trecho]:
            chamadas.append((texto, k))
            return trechos

        [resultado] = av.avaliar([self.PERGUNTA], 3, buscar)
        self.assertEqual(resultado.posicao, 2)
        self.assertEqual(resultado.melhor_similaridade, 0.7)
        self.assertEqual(resultado.trecho_acertado, trechos[1])
        self.assertEqual(chamadas, [("Como funciona agarrar?", 3)])

    def test_pergunta_sem_acerto(self) -> None:
        trechos = [trecho("outro assunto", similaridade=0.3)]
        [resultado] = av.avaliar([self.PERGUNTA], 3, lambda _texto, _k: trechos)
        self.assertIsNone(resultado.posicao)
        self.assertEqual(resultado.primeiro_trecho, trechos[0])
        self.assertIsNone(resultado.trecho_acertado)

    def test_busca_sem_trechos(self) -> None:
        [resultado] = av.avaliar([self.PERGUNTA], 3, lambda _texto, _k: [])
        self.assertEqual(
            (resultado.posicao, resultado.melhor_similaridade, resultado.primeiro_trecho),
            (None, None, None),
        )


class ResumirTest(unittest.TestCase):
    """Testes de agregação de métricas (`acertos@k` e `MRR`) em `resumir`."""

    def resultados(self, *posicoes: Optional[int]) -> List[av.Resultado]:
        return [
            av.Resultado(Pergunta(f"p{i}", ("x",)), posicao, 0.5, None)
            for i, posicao in enumerate(posicoes)
        ]

    def test_contagens_e_mrr(self) -> None:
        resumo = av.resumir(self.resultados(1, 3, None, 2), k=5)
        self.assertEqual((resumo.total, resumo.k), (4, 5))
        self.assertEqual((resumo.acertos_em_1, resumo.acertos_em_3, resumo.acertos_em_k), (1, 3, 3))
        self.assertAlmostEqual(resumo.mrr, (1 + 1 / 3 + 0 + 1 / 2) / 4)

    def test_acerto_depois_do_terceiro_so_conta_em_k(self) -> None:
        resumo = av.resumir(self.resultados(4), k=5)
        self.assertEqual((resumo.acertos_em_1, resumo.acertos_em_3, resumo.acertos_em_k), (0, 0, 1))

    def test_sem_perguntas(self) -> None:
        resumo = av.resumir([], k=5)
        self.assertEqual((resumo.total, resumo.mrr), (0, 0.0))


class PerguntasDeExemploTest(unittest.TestCase):
    """Garante que `PERGUNTAS_DE_EXEMPLO` não tenha duplicatas nem termos vazios."""

    def test_estao_bem_formadas(self) -> None:
        textos = [p.texto for p in av.PERGUNTAS_DE_EXEMPLO]
        self.assertEqual(len(textos), len(set(textos)))
        for pergunta in av.PERGUNTAS_DE_EXEMPLO:
            with self.subTest(pergunta=pergunta.texto):
                self.assertTrue(pergunta.termos)
                self.assertTrue(all(termo.strip() for termo in pergunta.termos))


class MainTest(BaseTeste):
    """Testes da CLI de avaliação em `avaliar_recuperacao.main`."""

    def executar(self, argv: List[str]) -> Tuple[int, str]:
        saida = io.StringIO()
        with contextlib.redirect_stdout(saida):
            codigo = av.main(argv)
        return codigo, saida.getvalue()

    def test_sem_base_explica_e_retorna_erro(self) -> None:
        def sem_base(_texto: str, _k: int) -> List[Trecho]:
            raise BaseVaziaError("A base de livros ainda não foi indexada. Rode: python -m rpgassistant.indexar")

        with mock.patch.object(av.rag, "buscar_trechos", sem_base):
            codigo, saida = self.executar([])
        self.assertEqual(codigo, 1)
        self.assertIn("rpgassistant.indexar", saida)

    def test_relatorio_com_todos_os_acertos(self) -> None:
        por_texto = {p.texto: p for p in av.PERGUNTAS_DE_EXEMPLO}

        def buscar(texto: str, _k: int) -> List[Trecho]:
            return [trecho(" ".join(por_texto[texto].termos), similaridade=0.7)]

        with mock.patch.object(av.rag, "buscar_trechos", buscar):
            codigo, saida = self.executar([])
        total = len(av.PERGUNTAS_DE_EXEMPLO)
        self.assertEqual(codigo, 0)
        self.assertIn(f"{total} de {total} (100%)", saida)
        self.assertIn("MRR", saida)
        self.assertIn("[Core | Player's Handbook]", saida)
        self.assertNotIn("PERGUNTAS SEM ACERTO", saida)

    def test_relatorio_mostra_o_que_falhou(self) -> None:
        def buscar(_texto: str, _k: int) -> List[Trecho]:
            return [trecho("Um texto sobre outro assunto", fonte="Core | PHB - pág. 7", similaridade=0.31)]

        with mock.patch.object(av.rag, "buscar_trechos", buscar):
            codigo, saida = self.executar([])
        self.assertEqual(codigo, 0)
        self.assertIn("PERGUNTAS SEM ACERTO", saida)
        self.assertIn("termos esperados: Grappled ; Agarrado", saida)
        self.assertIn("Core | PHB - pág. 7 (0.31)", saida)

    def test_arquivo_invalido_retorna_erro_com_a_linha(self) -> None:
        arquivo = self.pasta / "ruim.txt"
        arquivo.write_text("pergunta sem barra\n", encoding="utf-8")
        codigo, saida = self.executar(["--perguntas", str(arquivo)])
        self.assertEqual(codigo, 1)
        self.assertIn("Linha 1", saida)

    def test_k_invalido(self) -> None:
        codigo, saida = self.executar(["--k", "0"])
        self.assertEqual(codigo, 1)
        self.assertIn("--k", saida)


class Doc:
    """Trecho de livro de mentira: só o que a busca lê."""

    def __init__(self, page_content: str, metadata: Dict[str, Any]) -> None:
        self.page_content: str = page_content
        self.metadata: Dict[str, Any] = metadata


class BancoFalso:
    """Base vetorial de mentira: devolve `(documento, distância)`, do mais próximo para o mais distante."""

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
            trechos = rag.buscar_trechos("agarrar", k=2)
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

    def test_sem_base_levanta_erro_com_instrucao(self) -> None:
        with mock.patch.object(rag, "_vector_store", None):
            with self.assertRaisesRegex(BaseVaziaError, "rpgassistant.indexar"):
                rag.buscar_trechos("x")


if __name__ == "__main__":
    unittest.main()