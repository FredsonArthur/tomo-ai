"""Formatação de mensagens, títulos, selos e resumos para a interface (Tomo AI)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from rpgassistant.core.models import Chat, MensagemChat
from rpgassistant.core.modos import MODO_ASSISTENTE, MODO_JOGADOR, MODO_MESTRE

ESTILO_USUARIO: str = "usuario"
ESTILO_ASSISTENTE: str = "assistente"
ESTILO_AVISO: str = "aviso"
ESTILO_AJUDA: str = "ajuda"
ESTILO_FEEDBACK: str = "feedback"
ESTILO_RECUSA: str = "recusa"
ESTILO_ERRO: str = "erro"

_RE_QUEBRA_SIMPLES = re.compile(r"(?<!\n)\n(?!\n)")

_PREFIXOS_MODO: Dict[Optional[str], str] = {
    None: "·",
    MODO_ASSISTENTE: "A",
    MODO_MESTRE: "M",
    MODO_JOGADOR: "J",
}

_ROTULOS_MODO: Dict[Optional[str], str] = {
    MODO_ASSISTENTE: "Assistente",
    MODO_MESTRE: "Mestre",
    MODO_JOGADOR: "Jogador",
}


@dataclass(frozen=True)
class Bolha:
    """Representação visual de uma bolha de conversa antes da renderização no PySide6."""

    estilo: str
    autor: str
    texto: str
    rodape: str = ""


def autor_da_ia(modo: Optional[str], nome_personagem: Optional[str] = None) -> str:
    """Retorna o nome exibido para a IA conforme o modo ativo e o personagem."""
    if modo == MODO_MESTRE:
        return "Mestre"
    if modo == MODO_JOGADOR:
        nome_limpo = (nome_personagem or "").strip()
        return nome_limpo if nome_limpo else "Jogador IA"
    return "Assistente"


def titulo_do_chat(chat: Chat) -> str:
    """Formata o título do chat na lista lateral com o prefixo do modo."""
    prefixo = _PREFIXOS_MODO.get(chat.modo, "·")
    titulo_limpo = (chat.titulo or "").strip() or "Nova conversa"
    return f"[{prefixo}]  {titulo_limpo}"


def selo_do_modo(modo: Optional[str]) -> str:
    """Retorna o rótulo curto do modo atual para o cabeçalho."""
    return _ROTULOS_MODO.get(modo, "Escolha o modo")


def resumo_sessao(chat: Chat, configurar: bool) -> List[str]:
    """Monta as linhas de resumo do estado/configuração atual da sessão."""
    if chat.modo is None:
        return []
    if chat.modo == MODO_ASSISTENTE:
        return ["Consulta baseada nos livros indexados."]

    estado: Dict[str, Any] = chat.estado if isinstance(chat.estado, dict) else {}

    if chat.modo == MODO_MESTRE:
        linhas: List[str] = []
        if configurar:
            linhas.append("Falta configurar o cenário e a ficha inicial da aventura.")
        if estado.get("cenario"):
            linhas.append(f"Cenário: {estado['cenario']}")
        if estado.get("personagem"):
            linhas.append(f"Personagem: {estado['personagem']}")
        if estado.get("estado_combate"):
            linhas.append(f"Combate: {estado['estado_combate']}")
        return linhas

    if chat.modo == MODO_JOGADOR:
        if configurar:
            return ["Falta definir o personagem e o perfil de jogador da IA."]
        linhas_jogador: List[str] = []
        if estado.get("ficha"):
            linhas_jogador.append(f"Ficha: {estado['ficha']}")
        if estado.get("arquetipo"):
            linhas_jogador.append(f"Perfil: {estado['arquetipo']}")
        return linhas_jogador

    return []


def _montar_rodape(extras: Dict[str, Any]) -> str:
    """Monta o rodapé técnico da bolha (estado de combate, fontes e métricas)."""
    partes: List[str] = []
    if extras.get("estado"):
        partes.append(f"Estado do combate: {extras['estado']}")
    if extras.get("fontes"):
        partes.append(f"Fontes: {extras['fontes']}")
    if extras.get("metricas"):
        partes.append(str(extras["metricas"]))
    return "\n".join(partes)


def descrever_mensagem(
    mensagem: MensagemChat,
    modo: Optional[str],
    nome_personagem: Optional[str] = None,
) -> Bolha:
    """Converte uma `MensagemChat` persistida em uma `Bolha` pronta para a interface."""
    extras: Dict[str, Any] = mensagem.extras if isinstance(mensagem.extras, dict) else {}
    conteudo = str(mensagem.conteudo or "")

    if mensagem.papel == "user":
        autor = "Você (Mestre)" if modo == MODO_JOGADOR else "Você"
        return Bolha(ESTILO_USUARIO, autor, conteudo)

    if mensagem.tipo == "ajuda":
        return Bolha(ESTILO_AJUDA, "", conteudo)

    if mensagem.tipo == "feedback":
        return Bolha(ESTILO_FEEDBACK, "Mentor", conteudo)

    if mensagem.tipo == "aviso":
        if extras.get("recusada"):
            return Bolha(ESTILO_RECUSA, "", conteudo, str(extras.get("metricas", "")))
        if mensagem.papel == "sistema":
            return Bolha(ESTILO_AJUDA, "", conteudo)
        autor_aviso = "Tomo AI" if modo is None else autor_da_ia(modo, nome_personagem)
        return Bolha(ESTILO_AVISO, autor_aviso, conteudo)

    autor_ia = autor_da_ia(modo, nome_personagem)
    return Bolha(ESTILO_ASSISTENTE, autor_ia, conteudo, _montar_rodape(extras))


def markdown_para_exibir(texto: str) -> str:
    """Normaliza quebras de linha simples para exibição em Markdown sem alterar parágrafos."""
    if not texto:
        return texto
    return _RE_QUEBRA_SIMPLES.sub("  \n", texto)


def bolha_de_erro(mensagem: str) -> Bolha:
    """Cria uma bolha padronizada para mensagens de erro."""
    texto_erro = (mensagem or "").strip() or "Ocorreu um erro inesperado."
    return Bolha(ESTILO_ERRO, "", f"Erro: {texto_erro}")