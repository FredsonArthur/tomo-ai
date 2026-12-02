from __future__ import annotations

import random
import unittest
from typing import Any, Dict, Tuple

from rpgassistant.core.tools import (
    DefinicaoFerramenta,
    ErroValidacaoFerramenta,
    ParametroFerramenta,
    RegistroFerramentas,
    RequerConfirmacaoHumana,
    criar_ferramenta_salvar_rascunho,
    rolar_dados,
)
from tests.helpers import BaseTeste


class FerramentasBaseTest(BaseTeste):
    """Testes unitários e de integração para ferramentas, registro e confirmação humana."""

    def test_rolar_dados_valido_com_semente(self) -> None:
        res = rolar_dados("2d6+3", rng=random.Random(42))
        self.assertEqual(res["rolagens"], [6, 1])
        self.assertEqual(res["modificador"], 3)
        self.assertEqual(res["total"], 10)

    def test_rolar_dados_rejeita_expressao_invalida(self) -> None:
        invalidas: Tuple[str, ...] = ("", "abc", "0d20", "1d1", "1d20; import os")
        for expr in invalidas:
            with self.subTest(expr=expr):
                with self.assertRaises(ErroValidacaoFerramenta):
                    rolar_dados(expr)

    def test_registro_valida_argumentos_e_tipos(self) -> None:
        def manipular_item(args: Dict[str, Any]) -> Dict[str, Any]:
            return {"item": args["nome"], "qtd": args["quantidade"]}

        reg = RegistroFerramentas()
        reg.registrar(
            DefinicaoFerramenta(
                nome="consultar_item",
                descricao="Consulta um item.",
                parametros=[
                    ParametroFerramenta("nome", "str", "Nome do item"),
                    ParametroFerramenta("quantidade", "int", "Qtd", obrigatorio=False, padrao=1),
                ],
                manipulador=manipular_item,
            )
        )
        ok = reg.executar("consultar_item", {"nome": "Poção"})
        self.assertTrue(ok.sucesso)
        self.assertEqual(ok.dados, {"item": "Poção", "qtd": 1})

        falta_obrigatorio = reg.executar("consultar_item", {})
        self.assertFalse(falta_obrigatorio.sucesso)

        tipo_errado = reg.executar("consultar_item", {"nome": "Poção", "quantidade": "dois"})
        self.assertFalse(tipo_errado.sucesso)

    def test_acao_com_efeito_exige_confirmacao_antes_de_gravar(self) -> None:
        reg = RegistroFerramentas()
        reg.registrar(criar_ferramenta_salvar_rascunho(self.pasta))

        args: Dict[str, Any] = {"nome_arquivo": "diario.md", "conteudo": "# Capítulo 1\nInício da jornada."}
        with self.assertRaises(RequerConfirmacaoHumana) as ctx:
            reg.executar("salvar_rascunho_sessao", args, confirmado=False)

        self.assertEqual(ctx.exception.pendente.ferramenta, "salvar_rascunho_sessao")
        destino = self.pasta / "diario.md"
        self.assertFalse(destino.exists())

        resultado = reg.executar("salvar_rascunho_sessao", args, confirmado=True)
        self.assertTrue(resultado.sucesso)
        self.assertTrue(destino.exists())
        self.assertIn("Capítulo 1", destino.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()