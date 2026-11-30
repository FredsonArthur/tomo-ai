import random
import tempfile
import unittest
from pathlib import Path

from rpgassistant.core.agent import AgenteTomo
from rpgassistant.core.tools import criar_catalogo_padrao


class AgenteTomoTest(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp_dir.cleanup)
        self.catalogo = criar_catalogo_padrao(
            lambda consulta, livro: {"trechos": [f"Regra sobre {consulta}"], "fontes": [livro or "PHB"]},
            Path(self.tmp_dir.name),
            rng=random.Random(10),
        )

    def test_encadeia_ferramentas_e_registra_trajetoria(self):
        def provedor(ctx):
            if not ctx["observacoes"]:
                return {"ferramenta": "buscar_regras_e_lore", "argumentos": {"consulta": "Agarrado"}}
            if len(ctx["observacoes"]) == 1:
                return {"ferramenta": "rolar_dados", "argumentos": {"expressao": "1d20+3"}}
            return {"resposta": "Condição consultada e teste rolado."}

        agente = AgenteTomo(self.catalogo, provedor, max_iteracoes=5)
        res = agente.executar("Cheque Agarrado e role 1d20+3", historico=[])

        self.assertFalse(res.aguardando_confirmacao)
        self.assertEqual(res.resposta, "Condição consultada e teste rolado.")
        self.assertEqual(res.trajetoria.total_passos, 2)
        self.assertEqual([p.ferramenta for p in res.trajetoria.passos], ["buscar_regras_e_lore", "rolar_dados"])
        self.assertFalse(res.trajetoria.atingiu_limite)

    def test_respeita_limite_de_iteracoes(self):
        provedor = lambda ctx: {"ferramenta": "rolar_dados", "argumentos": {"expressao": "1d6"}}
        agente = AgenteTomo(self.catalogo, provedor, max_iteracoes=3)
        res = agente.executar("Role infinitamente", historico=[])

        self.assertTrue(res.trajetoria.atingiu_limite)
        self.assertEqual(res.trajetoria.total_passos, 3)
        self.assertIn("Limite de 3 passos atingido", res.resposta)

    def test_pausa_e_retoma_apos_confirmacao_humana(self):
        def provedor(ctx):
            if not ctx["observacoes"]:
                return {
                    "ferramenta": "salvar_rascunho_sessao",
                    "argumentos": {"nome_arquivo": "sessao_02", "conteudo": "# Sessão 2\nResumo."},
                }
            return {"resposta": "Rascunho salvo com sucesso."}

        agente = AgenteTomo(self.catalogo, provedor, max_iteracoes=5)
        pausa = agente.executar("Salve o resumo da sessão 2", historico=[])

        self.assertTrue(pausa.aguardando_confirmacao)
        self.assertEqual(pausa.acao_pendente.ferramenta, "salvar_rascunho_sessao")
        self.assertFalse((Path(self.tmp_dir.name) / "sessao_02.md").exists())

        final = agente.resolver_confirmacao(
            pendente=pausa.acao_pendente,
            confirmado=True,
            mensagem_usuario="Salve o resumo da sessão 2",
            historico=[],
            trajetoria_anterior=pausa.trajetoria,
        )
        self.assertFalse(final.aguardando_confirmacao)
        self.assertEqual(final.resposta, "Rascunho salvo com sucesso.")
        self.assertTrue((Path(self.tmp_dir.name) / "sessao_02.md").exists())


if __name__ == "__main__":
    unittest.main()