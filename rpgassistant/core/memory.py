"""Memória de curto prazo e estratégia declarada para o agente (Tomo AI)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Sequence

from rpgassistant.core.models import MensagemChat

ESTRATEGIA_JANELA_DESLIZANTE = "janela_deslizante"

JUSTIFICATIVA_MEMORIA = (
    "Estratégia de janela deslizante sobre as mensagens recentes combinada ao estado "
    "estruturado da sessão: evita estourar o contexto do modelo local e reduz latência "
    "em conversas longas, preservando dados persistidos (cenário, ficha, combate ou perfil)."
)


@dataclass(frozen=True)
class MemoriaCurtoPrazo:
    """Representa o recorte de contexto entregue ao agente em um turno."""

    estrategia: str
    justificativa: str
    max_mensagens: int
    mensagens_selecionadas: List[MensagemChat]
    total_historico: int
    estado_sessao: Dict[str, Any]


def montar_memoria_curto_prazo(
    historico: Sequence[MensagemChat],
    estado_sessao: Dict[str, Any] | None = None,
    max_mensagens: int = 12,
) -> MemoriaCurtoPrazo:
    """Seleciona as últimas `max_mensagens` mensagens mantendo o estado estruturado."""
    if max_mensagens < 1:
        raise ValueError("max_mensagens deve ser maior ou igual a 1.")

    lista = list(historico)
    selecionadas = lista[-max_mensagens:]
    return MemoriaCurtoPrazo(
        estrategia=ESTRATEGIA_JANELA_DESLIZANTE,
        justificativa=JUSTIFICATIVA_MEMORIA,
        max_mensagens=max_mensagens,
        mensagens_selecionadas=selecionadas,
        total_historico=len(lista),
        estado_sessao=dict(estado_sessao or {}),
    )