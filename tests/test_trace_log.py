import json
import random
import tempfile
import unittest
from pathlib import Path

from rpgassistant.core.agent import AgenteTomo
from rpgassistant.core.trace_log import (
    RegistradorTrajetoria,
    formatar_trajetoria,
    montar_pedido_confirmacao,
)
from rpgassistant.core.tools import criar_catalogo_padrao


class TraceLogTest(unittest.TestCase):
    def test_registra_jsonl_e_formata_trajetoria(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            catalogo = criar_catalogo_padrao(
                lambda c, l: {"trechos": [f"Info {c}"], "fontes": [l or "DMG"]},
                tmp_path / "rascunhos",
                rng=random.Random(3),
            )
            provedor = lambda ctx: (
                {"ferramenta": "buscar_regras_e_lore", "argumentos": {"consulta": "Perigo"}}
                if not ctx["observacoes"]
                else {"resposta": "Pronto."}
            )
            agente = AgenteTomo(catalogo, provedor, max_iteracoes=4)
            res = agente.executar("Busque perigo", historico=[], estado_sessao={"cenario": "Ruínas"})

            log_path = tmp_path / "logs" / "trajetoria.jsonl"
            registrador = RegistradorTrajetoria(log_path)
            registrador.registrar(res, chat_id=10, modo="mestre")

            self.assertTrue(log_path.exists())
            linhas = log_path.read_text(encoding="utf-8").strip().splitlines()
            self.assertEqual(len(linhas), 1)
            payload = json.loads(linhas[0])
            self.assertEqual(payload["chat_id"], 10)
            self.assertEqual(payload["trajetoria"]["total_passos"], 1)
            self.assertEqual(payload["memoria"]["estrategia"], "janela_deslizante")

            texto_ui = formatar_trajetoria(res)
            self.assertIn("buscar_regras_e_lore", texto_ui)
            self.assertIn("1/4", texto_ui)

    def test_montar_pedido_confirmacao_exibe_ferramenta_e_acao(self):
        with tempfile.TemporaryDirectory() as tmp:
            catalogo = criar_catalogo_padrao(lambda c, l: {}, Path(tmp))
            provedor = lambda ctx: (
                {
                    "ferramenta": "salvar_rascunho_sessao",
                    "argumentos": {"nome_arquivo": "cena1", "conteudo": "Texto"},
                }
                if not ctx["observacoes"]
                else {"resposta": "Salvo."}
            )
            agente = AgenteTomo(catalogo, provedor)
            pausa = agente.executar("Salve cena1", historico=[])
            self.assertIsNotNone(pausa.acao_pendente)

            aviso = montar_pedido_confirmacao(pausa.acao_pendente)
            self.assertIn("salvar_rascunho_sessao", aviso)
            self.assertIn("cena1", aviso)


if __name__ == "__main__":
    unittest.main()