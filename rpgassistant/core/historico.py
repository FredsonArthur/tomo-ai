"""
Histórico enviado ao modelo (Tomo AI)
------------------------------------
Os tipos do histórico (uma lista de mensagens com "role" e "content") e a função que escolhe quais
mensagens recentes vão ao modelo em cada turno.
"""

from __future__ import annotations

from typing import Dict, List, Sequence

Mensagem = Dict[str, str]
Historico = List[Mensagem]


def _clonar_mensagem(mensagem: Mensagem) -> Mensagem:
    return {
        "role": str(mensagem.get("role", "")),
        "content": str(mensagem.get("content", "")),
    }


def janela_historico(chat_history: Sequence[Mensagem], tamanho: int) -> Historico:
    """
    Seleciona as mensagens que vão ao modelo: no máximo `tamanho`, sempre preservando a
    primeira (a abertura da cena) e as mais recentes. Assim, uma conversa longa não perde
    o ponto de partida da aventura. O recorte mantém a alternância usuário/assistente.

    Pressupõe que a conversa ABRE com uma fala do assistente (a abertura da cena do Mestre ou a saudação
    do Jogador). Em uma conversa que abre com o usuário, como a do modo Assistente, o recorte deixaria duas
    falas do usuário seguidas; por isso o Assistente não usa esta função (veja modes/assistente.py).
    """
    if tamanho <= 0 or not chat_history:
        return []

    mensagens = [_clonar_mensagem(m) for m in chat_history]
    if len(mensagens) <= tamanho:
        return mensagens

    if tamanho == 1:
        return [mensagens[-1]]

    recentes = mensagens[-(tamanho - 1) :]
    if recentes[0].get("role") == "assistant":
        recentes = recentes[1:]

    return [mensagens[0]] + recentes