"""Seleção inicial de modo a partir da mensagem do usuário (Tomo AI)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Dict, Optional

from rpgassistant.core import modos
from rpgassistant.core.modos import MODO_ASSISTENTE, MODO_JOGADOR, MODO_MESTRE

MSG_BOAS_VINDAS = (
    "Como você quer usar o **Tomo AI**?\n\n"
    "1. **Assistente** — tira dúvidas de regras e lore com base nos livros e ferramentas.\n"
    "2. **Mestre** — conduz uma aventura solo, cenas, dados e combates.\n"
    "3. **Jogador** — interpreta um personagem na sua mesa ou aventura."
)

MSG_REPETIR = (
    "Não entendi. Escolha uma das três opções para começar:\n"
    "1. **Assistente** · 2. **Mestre** · 3. **Jogador** (ou use `/assistente`, `/mestre`, `/jogador` ou `/ajuda`)."
)

_COMANDOS_MODO: Dict[str, str] = {
    "/assistente": MODO_ASSISTENTE,
    "/mestre": MODO_MESTRE,
    "/jogador": MODO_JOGADOR,
}

_MAPA_DIRETO: Dict[str, str] = {
    "1": MODO_ASSISTENTE,
    "1)": MODO_ASSISTENTE,
    "1.": MODO_ASSISTENTE,
    "assistente": MODO_ASSISTENTE,
    "modo assistente": MODO_ASSISTENTE,
    "opcao 1": MODO_ASSISTENTE,
    "escolho o assistente": MODO_ASSISTENTE,
    "quero o assistente": MODO_ASSISTENTE,
    "2": MODO_MESTRE,
    "2)": MODO_MESTRE,
    "2.": MODO_MESTRE,
    "mestre": MODO_MESTRE,
    "modo mestre": MODO_MESTRE,
    "opcao 2": MODO_MESTRE,
    "escolho o mestre": MODO_MESTRE,
    "quero o mestre": MODO_MESTRE,
    "3": MODO_JOGADOR,
    "3)": MODO_JOGADOR,
    "3.": MODO_JOGADOR,
    "jogador": MODO_JOGADOR,
    "modo jogador": MODO_JOGADOR,
    "opcao 3": MODO_JOGADOR,
    "escolho o jogador": MODO_JOGADOR,
    "quero o jogador": MODO_JOGADOR,
}

_PADRAO_PERGUNTA = re.compile(
    r"\b(como|o que|qual|quais|quando|onde|por que|porque|explique|crie|posso|pode)\b"
)


@dataclass(frozen=True)
class EscolhaModo:
    modo: Optional[str] = None
    pergunta: bool = False
    ajuda: bool = False


def parece_pergunta(texto: str) -> bool:
    limpo = (texto or "").strip()
    if not limpo or limpo == "?":
        return False
    if "?" in limpo:
        return True
    norm = modos.normalizar(limpo)
    return bool(_PADRAO_PERGUNTA.search(norm))


def escolher_modo(texto: str) -> EscolhaModo:
    limpo = (texto or "").strip()
    norm = modos.normalizar(limpo)

    if norm.startswith("/"):
        comando = norm.split()[0]
        modo_cmd = _COMANDOS_MODO.get(comando)
        if modo_cmd is not None:
            return EscolhaModo(modo=modo_cmd)
        return EscolhaModo(ajuda=True)

    modo_direto = _MAPA_DIRETO.get(norm)
    if modo_direto is not None:
        return EscolhaModo(modo=modo_direto)

    pedido = modos.detectar_pedido_de_modo(limpo)
    if pedido is not None:
        return EscolhaModo(modo=pedido)

    if parece_pergunta(limpo):
        return EscolhaModo(modo=MODO_ASSISTENTE, pergunta=True)

    return EscolhaModo(modo=None)