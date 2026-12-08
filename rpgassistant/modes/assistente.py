"""
Modo Assistente (UC01, UC02, UC03 — Tomo AI)
--------------------------------------------
Responde dúvidas de regras e lore, e cria conteúdo (NPCs, encontros, itens), apenas com o que está nas
fontes da base vetorial da conversa (veja core/policy.py), com memória da conversa.

Fluxo: `preparar` reescreve a pergunta com o histórico, busca nas fontes da conversa e aplica a barreira
de relevância; `iniciar_stream` chama o modelo para as perguntas que passaram.
"""

from __future__ import annotations

import inspect
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional

from rpgassistant import config
from rpgassistant.core import policy
from rpgassistant.core.historico import Historico, Mensagem
from rpgassistant.services import llm, rag
from rpgassistant.services.prompts import LIVROS_PROMPT


@dataclass(frozen=True)
class Consulta:
    """Uma pergunta já pesquisada nas fontes da conversa, pronta para o modelo (ou já recusada, sem chamá-lo)."""

    pergunta: str
    consulta_busca: str  # a pergunta reescrita usada na busca
    fontes: str
    melhor_similaridade: Optional[float]
    mensagens: List[Mensagem]  # vazio quando a pergunta foi recusada
    recusada: bool
    motivo_recusa: str = ""


def formatar_metricas(
    prompt_tokens: int,
    completion_tokens: int,
    consulta: str,
    pergunta: str,
) -> str:
    """Texto de métricas exibido ao usuário (tokens usados e, se houve, a busca reescrita)."""
    metricas = f"Prompt Tokens: {prompt_tokens} | Completion Tokens: {completion_tokens}"
    if consulta != pergunta:
        metricas += f" | Busca reescrita: {consulta}"
    return metricas


def _recortar_historico_assistente(historico: Historico) -> List[Mensagem]:
    """
    Seleciona as últimas mensagens da conversa do Assistente preservando a alternância.
    O histórico do Assistente abre com fala do usuário e contém pares pergunta/resposta;
    por isso usamos recorte final em vez de `janela_historico` (feita para aberturas do assistente).
    """
    janela = max(0, int(config.settings.history_window))
    if janela == 0 or not historico:
        return []
    return [
        {"role": str(msg["role"]), "content": str(msg["content"])}
        for msg in historico[-janela:]
    ]


def _chamar_buscar_contexto(
    buscar_fn: Callable[..., Any],
    consulta: str,
    k: int,
    chat_id: Optional[str | int] = None,
) -> Any:
    """Chama `buscar_contexto` passando `chat_id` apenas quando aceito pela assinatura."""
    if chat_id is None:
        return buscar_fn(consulta, k=k)
    try:
        params = inspect.signature(buscar_fn).parameters
    except (TypeError, ValueError):
        return buscar_fn(consulta, k=k, chat_id=chat_id)

    aceita_chat_id = "chat_id" in params or any(
        p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values()
    )
    if aceita_chat_id:
        return buscar_fn(consulta, k=k, chat_id=chat_id)
    return buscar_fn(consulta, k=k)


def preparar(
    pergunta: str,
    historico: Optional[Historico] = None,
    prompt_template: str = LIVROS_PROMPT,
    chat_id: Optional[str | int] = None,
) -> Consulta:
    """
    Reescreve a pergunta com o histórico, busca nas fontes da conversa e aplica a barreira de relevância.
    Levanta BaseVaziaError se a base da conversa ainda não foi indexada. Não chama o modelo para responder.
    """
    texto_pergunta = (pergunta or "").strip()
    hist_base = list(historico or [])
    consulta_busca = rag.reescrever_pergunta(texto_pergunta, hist_base)
    resultado = _chamar_buscar_contexto(
        rag.buscar_contexto,
        consulta_busca,
        k=config.settings.top_k_assistente,
        chat_id=chat_id,
    )

    minimo = config.settings.relevancia_minima
    if not policy.avaliar_relevancia(resultado.melhor_similaridade, minimo):
        return Consulta(
            pergunta=texto_pergunta,
            consulta_busca=consulta_busca,
            fontes="",
            melhor_similaridade=resultado.melhor_similaridade,
            mensagens=[],
            recusada=True,
            motivo_recusa=policy.motivo_da_recusa(resultado.melhor_similaridade, minimo),
        )

    mensagens: List[Mensagem] = [
        {"role": "system", "content": prompt_template.format(context=resultado.contexto)}
    ]
    mensagens.extend(_recortar_historico_assistente(hist_base))
    mensagens.append({"role": "user", "content": texto_pergunta})

    return Consulta(
        pergunta=texto_pergunta,
        consulta_busca=consulta_busca,
        fontes=resultado.fontes,
        melhor_similaridade=resultado.melhor_similaridade,
        mensagens=mensagens,
        recusada=False,
    )


def iniciar_stream(consulta: Consulta) -> llm.RespostaEmStream:
    """Chama o modelo, em streaming, para uma consulta que não foi recusada."""
    return llm.chat_llm_stream(
        consulta.mensagens,
        temperature=config.settings.temperatura_assistente,
    )


def buscar_para_ferramenta(
    consulta: str,
    livro: Optional[str] = None,
    chat_id: Optional[str | int] = None,
) -> Dict[str, Any]:
    """
    Adaptador para ferramentas agênticas (ex.: `buscar_regras_e_lore`) consultarem as fontes
    da conversa respeitando o limiar de relevância configurado.
    """
    termo = (consulta or "").strip()
    if livro and livro.strip():
        termo = f"{termo} (livro: {livro.strip()})"

    resultado = _chamar_buscar_contexto(
        rag.buscar_contexto,
        termo,
        k=config.settings.top_k_assistente,
        chat_id=chat_id,
    )
    minimo = config.settings.relevancia_minima
    relevante = policy.avaliar_relevancia(resultado.melhor_similaridade, minimo)
    return {
        "relevante": relevante,
        "melhor_similaridade": resultado.melhor_similaridade,
        "fontes": resultado.fontes if relevante else "",
        "contexto": resultado.contexto if relevante else "",
        "motivo": "" if relevante else policy.motivo_da_recusa(resultado.melhor_similaridade, minimo),
    }