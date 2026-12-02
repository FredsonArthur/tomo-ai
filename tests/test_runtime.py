from __future__ import annotations

import unittest
from typing import Any, Dict, Optional

from rpgassistant.core.runtime import criar_coordenador_padrao
from tests.helpers import BaseTeste


class RuntimeCoordenadorTest(BaseTeste):
    """Testes de integração do coordenador padrão (`criar_coordenador_padrao`) com confirmação humana e logs."""

    def test_turno_com_confirmacao_e_log_jsonl(self) -> None:
        def provedor(ctx: Dict[str, Any]) -> Dict[str, Any]:
            if not ctx["observacoes"]:
                return {
                    "ferramenta": "salvar_rascunho_sessao",
                    "argumentos": {"nome_arquivo": "cap1", "conteudo": "Resumo do capítulo 1"},
                }
            return {"resposta": "Rascunho gravado com sucesso."}

        def buscador(_consulta: str, _livro: Optional[str] = None) -> Dict[str, Any]:
            return {"trechos": [], "fontes": []}

        coord = criar_coordenador_padrao(
            buscador=buscador,
            provedor_decisao=provedor,
            diretorio_base=self.pasta,
        )

        pausa = coord.rodar_turno(
            "Salve o resumo do capítulo 1",
            historico=[],
            chat_id=1,
            modo="mestre",
        )
        self.assertTrue(pausa.aguardando_confirmacao)
        self.assertIsNotNone(pausa.acao_pendente)
        assert pausa.acao_pendente is not None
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
        self.assertTrue((self.pasta / "rascunhos" / "cap1.md").exists())
        self.assertTrue((self.pasta / "logs" / "trajetoria.jsonl").exists())


if __name__ == "__main__":
    unittest.main()