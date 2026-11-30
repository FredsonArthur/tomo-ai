import random
import tempfile
import unittest
from pathlib import Path

from rpgassistant.core.tools import (
    DefinicaoFerramenta,
    ErroValidacaoFerramenta,
    ParametroFerramenta,
    RegistroFerramentas,
    RequerConfirmacaoHumana,
    criar_ferramenta_salvar_rascunho,
    rolar_dados,
)


class FerramentasBaseTest(unittest.TestCase):
    def test_rolar_dados_valido_com_semente(self):
        res = rolar_dados("2d6+3", rng=random.Random(42))
        self.assertEqual(res["rolagens"], [6, 1])
        self.assertEqual(res["modificador"], 3)
        self.assertEqual(res["total"], 10)

    def test_rolar_dados_rejeita_expressao_invalida(self):
        for expr in ("", "abc", "0d20", "1d1", "1d20; import os"):
            with self.subTest(expr=expr):
                with self.assertRaises(ErroValidacaoFerramenta):
                    rolar_dados(expr)

    def test_registro_valida_argumentos_e_tipos(self):
        reg = RegistroFerramentas()
        reg.registrar(
            DefinicaoFerramenta(
                nome="consultar_item",
                descricao="Consulta um item.",
                parametros=[
                    ParametroFerramenta("nome", "str", "Nome do item"),
                    ParametroFerramenta("quantidade", "int", "Qtd", obrigatorio=False, padrao=1),
                ],
                manipulador=lambda a: {"item": a["nome"], "qtd": a["quantidade"]},
            )
        )
        ok = reg.executar("consultar_item", {"nome": "Poção"})
        self.assertTrue(ok.sucesso)
        self.assertEqual(ok.dados, {"item": "Poção", "qtd": 1})

        falta_obrigatorio = reg.executar("consultar_item", {})
        self.assertFalse(falta_obrigatorio.sucesso)

        tipo_errado = reg.executar("consultar_item", {"nome": "Poção", "quantidade": "dois"})
        self.assertFalse(tipo_errado.sucesso)

    def test_acao_com_efeito_exige_confirmacao_antes_de_gravar(self):
        with tempfile.TemporaryDirectory() as tmp:
            reg = RegistroFerramentas()
            reg.registrar(criar_ferramenta_salvar_rascunho(Path(tmp)))

            args = {"nome_arquivo": "diario.md", "conteudo": "# Capítulo 1\nInício da jornada."}
            with self.assertRaises(RequerConfirmacaoHumana) as ctx:
                reg.executar("salvar_rascunho_sessao", args, confirmado=False)

            self.assertEqual(ctx.exception.pendente.ferramenta, "salvar_rascunho_sessao")
            self.assertFalse((Path(tmp) / "diario.md").exists())

            resultado = reg.executar("salvar_rascunho_sessao", args, confirmado=True)
            self.assertTrue(resultado.sucesso)
            self.assertTrue((Path(tmp) / "diario.md").exists())
            self.assertIn("Capítulo 1", (Path(tmp) / "diario.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()