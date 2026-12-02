from __future__ import annotations

import random
import unittest
from typing import Any, Dict, List, Optional, Tuple

from rpgassistant.core.memory import ESTRATEGIA_JANELA_DESLIZANTE, montar_memoria_curto_prazo
from rpgassistant.core.models import MensagemChat
from rpgassistant.core.tools import RequerConfirmacaoHumana, criar_catalogo_padrao
from tests.helpers import BaseTeste


def _msg(idx: int, conteudo: str) -> MensagemChat:
    return MensagemChat(
        id=idx,
        chat_id=1,
        ordem=idx,
        papel="user",
        tipo="texto",
        conteudo=conteudo,
        criado_em="2026-01-01T00:00:00Z",
    )


class MemoriaECatalogoTest(BaseTeste):
    """Testes unitários para memória de curto prazo e catálogo padrão de ferramentas."""

    def test_janela_deslizante_preserva_ultimas_mensagens_e_estado(self) -> None:
        historico: List[MensagemChat] = [_msg(i, f"msg {i}") for i in range(1, 16)]
        mem = montar_memoria_curto_prazo(
            historico,
            estado_sessao={"cenario": "Tumba"},
            max_mensagens=5,
        )

        self.assertEqual(mem.estrategia, ESTRATEGIA_JANELA_DESLIZANTE)
        self.assertTrue(len(mem.justificativa) > 20)
        self.assertEqual(mem.total_historico, 15)
        self.assertEqual(
            [m.conteudo for m in mem.mensagens_selecionadas],
            ["msg 11", "msg 12", "msg 13", "msg 14", "msg 15"],
        )
        self.assertEqual(mem.estado_sessao, {"cenario": "Tumba"})

    def test_catalogo_padrao_executa_rag_dados_e_pede_confirmacao_no_rascunho(self) -> None:
        chamadas_busca: List[Tuple[str, Optional[str]]] = []

        def buscador(consulta: str, livro: Optional[str] = None) -> Dict[str, Any]:
            chamadas_busca.append((consulta, livro))
            return {"trechos": ["Agarrado reduz deslocamento a 0."], "fontes": ["PHB"]}

        catalogo = criar_catalogo_padrao(buscador, self.pasta, rng=random.Random(7))
        schemas = catalogo.listar_schemas()
        self.assertGreaterEqual(len(schemas), 3)

        res_rag = catalogo.executar("buscar_regras_e_lore", {"consulta": "Agarrado", "livro": "PHB"})
        self.assertTrue(res_rag.sucesso)
        self.assertEqual(chamadas_busca, [("Agarrado", "PHB")])

        res_dado = catalogo.executar("rolar_dados", {"expressao": "1d20+2"})
        self.assertTrue(res_dado.sucesso)
        self.assertIn("total", res_dado.dados)

        with self.assertRaises(RequerConfirmacaoHumana):
            catalogo.executar(
                "salvar_rascunho_sessao",
                {"nome_arquivo": "resumo.md", "conteudo": "Resumo da sessão"},
            )


if __name__ == "__main__":
    unittest.main()