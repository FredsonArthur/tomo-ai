from __future__ import annotations

import json
import random
import unittest
from typing import Any, Dict, List, Optional

from rpgassistant.core.agent import AgenteTomo
from rpgassistant.core.tools import criar_catalogo_padrao
from rpgassistant.core.trace_log import (
    RegistradorTrajetoria,
    formatar_trajetoria,
    montar_pedido_confirmacao,
)
from tests.helpers import BaseTeste


class TraceLogTest(BaseTeste):
    """Testes de integração para registro de trajetória em JSONL, formatação e confirmação."""

    def test_registra_jsonl_e_formata_trajetoria(self) -> None:
        def buscador(consulta: str, livro: Optional[str] = None) -> Dict[str, Any]:
            return {"trechos": [f"Info {consulta}"], "fontes": [livro or "DMG"]}

        def provedor(ctx: Dict[str, Any]) -> Dict[str, Any]:
            if not ctx["observacoes"]:
                return {
                    "ferramenta": "buscar_regras_e_lore",
                    "argumentos": {"consulta": "Perigo"},
                }
            return {"resposta": "Pronto."}

        catalogo = criar_catalogo_padrao(
            buscador,
            self.pasta / "rascunhos",
            rng=random.Random(3),
        )
        agente = AgenteTomo(catalogo, provedor, max_iteracoes=4)
        res = agente.executar("Busque perigo", historico=[], estado_sessao={"cenario": "Ruínas"})

        log_path = self.pasta / "logs" / "trajetoria.jsonl"
        registrador = RegistradorTrajetoria(log_path)
        registrador.registrar(res, chat_id=10, modo="mestre")

        self.assertTrue(log_path.exists())
        linhas: List[str] = log_path.read_text(encoding="utf-8").strip().splitlines()
        self.assertEqual(len(linhas), 1)
        payload: Dict[str, Any] = json.loads(linhas[0])
        self.assertEqual(payload["chat_id"], 10)
        self.assertEqual(payload["trajetoria"]["total_passos"], 1)
        self.assertEqual(payload["memoria"]["estrategia"], "janela_deslizante")

        texto_ui = formatar_trajetoria(res)
        self.assertIn("buscar_regras_e_lore", texto_ui)
        self.assertIn("1/4", texto_ui)

    def test_montar_pedido_confirmacao_exibe_ferramenta_e_acao(self) -> None:
        def buscador(_consulta: str, _livro: Optional[str] = None) -> Dict[str, Any]:
            return {}

        def provedor(ctx: Dict[str, Any]) -> Dict[str, Any]:
            if not ctx["observacoes"]:
                return {
                    "ferramenta": "salvar_rascunho_sessao",
                    "argumentos": {"nome_arquivo": "cena1", "conteudo": "Texto"},
                }
            return {"resposta": "Salvo."}

        catalogo = criar_catalogo_padrao(buscador, self.pasta)
        agente = AgenteTomo(catalogo, provedor)
        pausa = agente.executar("Salve cena1", historico=[])
        self.assertIsNotNone(pausa.acao_pendente)
        assert pausa.acao_pendente is not None

        aviso = montar_pedido_confirmacao(pausa.acao_pendente)
        self.assertIn("salvar_rascunho_sessao", aviso)
        self.assertIn("cena1", aviso)


if __name__ == "__main__":
    unittest.main()