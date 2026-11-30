import tempfile
import unittest
from pathlib import Path

from rpgassistant.core.runtime import criar_coordenador_padrao


class RuntimeCoordenadorTest(unittest.TestCase):
    def test_turno_com_confirmacao_e_log_jsonl(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)

            def provedor(ctx):
                if not ctx["observacoes"]:
                    return {
                        "ferramenta": "salvar_rascunho_sessao",
                        "argumentos": {"nome_arquivo": "cap1", "conteudo": "Resumo do capítulo 1"},
                    }
                return {"resposta": "Rascunho gravado com sucesso."}

            coord = criar_coordenador_padrao(
                buscador=lambda c, l: {"trechos": [], "fontes": []},
                provedor_decisao=provedor,
                diretorio_base=base,
            )

            pausa = coord.rodar_turno("Salve o resumo do capítulo 1", historico=[], chat_id=1, modo="mestre")
            self.assertTrue(pausa.aguardando_confirmacao)
            self.assertIsNotNone(pausa.acao_pendente)
            self.assertIn("Confirmação necessária", pausa.texto_principal)

            final = coord.confirmar_acao(
                pendente=pausa.acao_pendente,
                confirmado=True,
                mensagem_usuario="Salve o resumo do capítulo 1",
                historico=[],
                trajetoria_anterior=pausa.trajetoria,
                chat_id=1,
                modo="mestre",
            )
            self.assertFalse(final.aguardando_confirmacao)
            self.assertIn("Rascunho gravado com sucesso.", final.texto_principal)
            self.assertTrue((base / "rascunhos" / "cap1.md").exists())
            self.assertTrue((base / "logs" / "trajetoria.jsonl").exists())


if __name__ == "__main__":
    unittest.main()