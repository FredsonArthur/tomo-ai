from __future__ import annotations

import random
from pathlib import Path
from typing import Any, Dict

from rpgassistant.core.agent import AgenteTomo
from rpgassistant.core.tools import criar_catalogo_padrao
from tests.helpers import BaseTeste


class AgenteTomoTest(BaseTeste):
    """Testes unitários e de fluxo para o loop agêntico de `AgenteTomo`."""

    def setUp(self) -> None:
        super().setUp()
        self.diretorio_rascunhos: Path = self.pasta / "rascunhos"
        self.diretorio_rascunhos.mkdir(parents=True, exist_ok=True)
        self.catalogo = criar_catalogo_padrao(
            lambda consulta, livro: {
                "trechos": [f"Regra sobre {consulta}"],
                "fontes": [livro or "PHB"],
            },
            self.diretorio_rascunhos,
            rng=random.Random(10),
        )

    def test_encadeia_ferramentas_e_registra_trajetoria(self) -> None:
        def provedor(ctx: Dict[str, Any]) -> Dict[str, Any]:
            observacoes = ctx.get("observacoes") or []
            if not observacoes:
                return {
                    "ferramenta": "buscar_regras_e_lore",
                    "argumentos": {"consulta": "Agarrado"},
                }
            if len(observacoes) == 1:
                return {
                    "ferramenta": "rolar_dados",
                    "argumentos": {"expressao": "1d20+3"},
                }
            return {"resposta": "Condição consultada e teste rolado."}

        agente = AgenteTomo(self.catalogo, provedor, max_iteracoes=5)
        res = agente.executar("Cheque Agarrado e role 1d20+3", historico=[])

        self.assertFalse(res.aguardando_confirmacao)
        self.assertEqual(res.resposta, "Condição consultada e teste rolado.")
        self.assertEqual(res.trajetoria.total_passos, 2)
        self.assertEqual(
            [passo.ferramenta for passo in res.trajetoria.passos],
            ["buscar_regras_e_lore", "rolar_dados"],
        )
        self.assertFalse(res.trajetoria.atingiu_limite)

    def test_respeita_limite_de_iteracoes(self) -> None:
        provedor = lambda _ctx: {
            "ferramenta": "rolar_dados",
            "argumentos": {"expressao": "1d6"},
        }
        agente = AgenteTomo(self.catalogo, provedor, max_iteracoes=3)
        res = agente.executar("Role infinitamente", historico=[])

        self.assertTrue(res.trajetoria.atingiu_limite)
        self.assertEqual(res.trajetoria.total_passos, 3)
        self.assertIn("Limite de 3 passos atingido", res.resposta)

    def test_pausa_e_retoma_apos_confirmacao_humana(self) -> None:
        def provedor(ctx: Dict[str, Any]) -> Dict[str, Any]:
            observacoes = ctx.get("observacoes") or []
            if not observacoes:
                return {
                    "ferramenta": "salvar_rascunho_sessao",
                    "argumentos": {
                        "nome_arquivo": "sessao_02",
                        "conteudo": "# Sessão 2\nResumo.",
                    },
                }
            return {"resposta": "Rascunho salvo com sucesso."}

        agente = AgenteTomo(self.catalogo, provedor, max_iteracoes=5)
        pausa = agente.executar("Salve o resumo da sessão 2", historico=[])

        self.assertTrue(pausa.aguardando_confirmacao)
        self.assertIsNotNone(pausa.acao_pendente)
        assert pausa.acao_pendente is not None
        self.assertEqual(pausa.acao_pendente.ferramenta, "salvar_rascunho_sessao")
        arquivo_destino = self.diretorio_rascunhos / "sessao_02.md"
        self.assertFalse(arquivo_destino.exists())

        final = agente.resolver_confirmacao(
            pendente=pausa.acao_pendente,
            confirmado=True,
            mensagem_usuario="Salve o resumo da sessão 2",
            historico=[],
            trajetoria_anterior=pausa.trajetoria,
        )
        self.assertFalse(final.aguardando_confirmacao)
        self.assertEqual(final.resposta, "Rascunho salvo com sucesso.")
        self.assertTrue(arquivo_destino.exists())

    def test_recusa_confirmacao_humana_nao_persiste_rascunho(self) -> None:
        def provedor(ctx: Dict[str, Any]) -> Dict[str, Any]:
            observacoes = ctx.get("observacoes") or []
            if not observacoes:
                return {
                    "ferramenta": "salvar_rascunho_sessao",
                    "argumentos": {
                        "nome_arquivo": "sessao_negada",
                        "conteudo": "# Rascunho não salvo",
                    },
                }
            return {"resposta": "Ação cancelada pelo usuário."}

        agente = AgenteTomo(self.catalogo, provedor, max_iteracoes=5)
        pausa = agente.executar("Salve o rascunho", historico=[])
        assert pausa.acao_pendente is not None

        resultado = agente.resolver_confirmacao(
            pendente=pausa.acao_pendente,
            confirmado=False,
            mensagem_usuario="Salve o rascunho",
            historico=[],
            trajetoria_anterior=pausa.trajetoria,
        )

        self.assertFalse(resultado.aguardando_confirmacao)
        self.assertFalse((self.diretorio_rascunhos / "sessao_negada.md").exists())